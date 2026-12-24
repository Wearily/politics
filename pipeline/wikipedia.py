"""Final results from Wikipedia's page for each race.

Wikipedia is not an election office, but its result tables cite one, and it is
the only free source that covers every state's primaries, runoffs and general
in one format. Each table is stored with the page it came from and the source
the table itself cites, so a number can always be traced. This is the finished
count only: nothing here says what the count looked like on the night.

    python -m pipeline wiki-results [--refresh]
"""

import json
import re
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

import psycopg
import requests

from . import roster
from .enrich import same_person
from .publish import slug

API = "https://en.wikipedia.org/w/api.php"
CACHE = Path(".cache/wikipedia")
MAJOR = {"republican": "REP", "democratic": "DEM"}


def page_title(state: str, special: bool, cycle: int = 2026, office: str = "us_senate") -> str:
    if office == "governor":
        return f"{cycle} {roster.STATE_NAMES[state]} gubernatorial election"
    return f"{cycle} United States Senate {'special ' if special else ''}election in {roster.STATE_NAMES[state]}"


def house_page_title(state: str, seats: int, cycle: int = 2026) -> str:
    """House races share one page per state."""
    place = {"DC": "the District of Columbia", "VI": "the United States Virgin Islands",
             "MP": "the Northern Mariana Islands"}.get(state, roster.STATE_NAMES[state])
    return f"{cycle} United States House of Representatives election{'s' if seats > 1 else ''} in {place}"


def district_sections(wikitext: str) -> dict[str, str]:
    """A state's House page cut into its districts: '07' -> that district's
    part of the page, with its headings raised so each part reads like a
    page about one race. A page with no district headings is one seat."""
    marks = [(m.start(), m.end(), int(m.group(1)))
             for m in re.finditer(r"^==\s*District (\d+)\s*==\s*$", wikitext, re.M)]
    if not marks:
        return {"00": wikitext}
    ends = [m.start() for m in re.finditer(r"^==[^=].*?==\s*$", wikitext, re.M)] + [len(wikitext)]
    parts = {}
    for start, body, number in marks:
        end = min(e for e in ends if e > start)
        parts[f"{number:02d}"] = re.sub(r"^=(=+.*?=+)=\s*$", r"\1", wikitext[body:end], flags=re.M)
    # The campaign sites are listed once, at the foot of the page, under a line for each district.
    for code, bullets in site_lists(wikitext).items():
        if f"{int(code):02d}" in parts:
            parts[f"{int(code):02d}"] += "\n== External links ==\n" + bullets
    return parts


def site_lists(wikitext: str) -> dict[str, str]:
    """District number -> the bullets under 'Official campaign websites for
    7th district candidates' at the foot of the page."""
    start = wikitext.rfind("External links")
    if start < 0:
        return {}
    found: dict[str, str] = {}
    current = None
    for line in wikitext[start:].splitlines():
        heading = re.search(r"websites for (?:the )?(\d+)(?:st|nd|rd|th)?(?: congressional)? district", line, re.I) \
            or re.search(r"websites for district (\d+)", line, re.I)
        if heading:
            current = heading.group(1)
        elif line.startswith("*") and current:
            found[current] = found.get(current, "") + line + "\n"
        elif line.startswith(("=", "'''", ";")):
            current = None
    return found


def page_url(title: str) -> str:
    return "https://en.wikipedia.org/wiki/" + title.replace(" ", "_")


NOT_REFRESHED: list[str] = []      # pages served from an older copy this run, for the report
GIVE_UP_AFTER = 3                   # busy this many pages in a row: stop asking, use what is saved
_busy_in_a_row = 0


REVISIONS = CACHE / "revisions.json"       # file name -> the revision saved
_checked: set[str] = set()                 # files known to be current, as of this run


def _file(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()) + ".json"


def _query(titles: list[str], sleep=time.sleep, **params) -> dict[str, dict]:
    """title -> page, for up to 50 titles in as few requests as the service will answer in."""
    return _query_with_redirects(titles, sleep, **params)[0]


def _query_with_redirects(titles: list[str], sleep=time.sleep, **params) -> tuple[dict[str, dict], dict[str, str]]:
    """The pages, and which title each one asked for led to."""
    pages, leads, more = {}, {}, {}
    while True:
        for wait in (15, 60, None):
            response = requests.get(API, timeout=120, headers={"User-Agent": "candidate-data-pipeline/0.1"}, params={
                "action": "query", "titles": "|".join(titles), "format": "json", "formatversion": 2, **params, **more})
            if response.status_code != 429 or wait is None:
                break
            sleep(max(wait, min(int(response.headers.get("Retry-After", 0)), 120)))
        response.raise_for_status()
        data = response.json()
        for page in data.get("query", {}).get("pages", []):
            pages.setdefault(page["title"], {}).update(page)
        for step in data.get("query", {}).get("normalized", []) + data.get("query", {}).get("redirects", []):
            leads[step["from"]] = step["to"]
        more = data.get("continue")
        if not more:
            for title in titles:                                   # tidied first, then redirected
                while leads.get(leads.get(title)) and leads[leads[title]] != leads[title]:
                    leads[title] = leads[leads[title]]
            return pages, leads


def refresh_saved(match: str = "", pause: float = 1) -> dict:
    """Bring every saved page whose file name contains `match` up to date. One
    request says which of 50 pages changed since they were saved, and only
    those are downloaded, several at a time. If the service turns us away,
    what is left keeps its older copy and is listed in NOT_REFRESHED by the
    stage that reads it."""
    global _busy_in_a_row
    saved = {}
    for path in CACHE.glob("*.json"):
        if path == REVISIONS or path == LEAD_IMAGES or match not in path.name or path.name in _checked:
            continue
        title = json.loads(path.read_text()).get("parse", {}).get("title")
        if title and _file(title) == path.name:          # a page reached through a redirect is fetched on its own
            saved[title] = path
    revisions = json.loads(REVISIONS.read_text()) if REVISIONS.exists() else {}
    report = {"pages": len(saved), "unchanged": 0, "downloaded": 0, "refused": False}
    titles = sorted(saved, key=lambda title: saved[title].stat().st_mtime)            # the longest unchecked first
    try:
        for start in range(0, len(titles), 50):
            batch = titles[start:start + 50]
            now = {title: page.get("lastrevid") for title, page in _query(batch, prop="info").items()}
            changed = []
            for title in batch:
                name = saved[title].name
                if now.get(title) and revisions.get(name) == now[title]:
                    _checked.add(name)
                    saved[title].touch()
                    report["unchanged"] += 1
                else:
                    changed.append(title)
            time.sleep(pause)
            for some in range(0, len(changed), 10):
                for title, page in _query(changed[some:some + 10], prop="revisions", rvprop="ids|content", rvslots="main").items():
                    if title not in saved or not page.get("revisions"):
                        continue
                    revision = page["revisions"][0]
                    saved[title].write_text(json.dumps({"parse": {"title": title, "wikitext": revision["slots"]["main"]["content"]}}))
                    revisions[saved[title].name] = revision["revid"]
                    _checked.add(saved[title].name)
                    report["downloaded"] += 1
                REVISIONS.write_text(json.dumps(revisions))
                time.sleep(pause)
    except requests.RequestException as problem:
        _busy_in_a_row = GIVE_UP_AFTER
        report["refused"] = str(problem).split(" for url")[0]
    return report


def fetch(title: str, refresh: bool = False) -> str | None:
    """The page's source text, or None if there is no such page. When a fresh
    copy cannot be had and an older one is saved, the older one is used and
    the page is listed in NOT_REFRESHED."""
    global _busy_in_a_row
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / _file(title)
    if path.name in _checked:
        pass
    elif refresh and path.exists() and _busy_in_a_row >= GIVE_UP_AFTER:
        NOT_REFRESHED.append(title)
    elif refresh or not path.exists():
        try:
            # With nothing saved to fall back on, it is worth waiting out a busy spell.
            for attempt in range(1 if _busy_in_a_row >= GIVE_UP_AFTER else 4 if path.exists() else 6):
                response = requests.get(API, timeout=120, headers={"User-Agent": "candidate-data-pipeline/0.1"},
                                        params={"action": "parse", "page": title, "prop": "wikitext",
                                                "redirects": 1, "format": "json", "formatversion": 2})
                if response.status_code != 429:
                    break
                time.sleep(min(int(response.headers.get("Retry-After", 0)) or 20 * (attempt + 1), 60 if path.exists() else 120))
            response.raise_for_status()
            path.write_text(response.text)
            _busy_in_a_row = 0
            time.sleep(6)
        except requests.RequestException:
            if not path.exists():
                raise
            _busy_in_a_row += 1
            NOT_REFRESHED.append(title)
    return json.loads(path.read_text()).get("parse", {}).get("wikitext")


@dataclass
class Line:
    name: str
    party: str
    votes: int
    winner: bool
    article: str | None = None      # the Wikipedia article about the person, when the table links one
    incumbent: bool = False         # the table marks them "(incumbent)"


@dataclass
class Box:
    headings: list[str]             # the section the table sits in, outermost first
    title: str
    cited: str | None               # the first link the table gives as its source
    lines: list[Line] = field(default_factory=list)
    other_votes: int = 0            # write-ins and lines with no name
    stated_total: int | None = None # what the table itself says was cast

    @property
    def total(self) -> int:
        return sum(line.votes for line in self.lines) + self.other_votes


def plain(text: str) -> str:
    """Wiki markup down to the words a reader sees."""
    text = re.sub(r"<ref[^>]*/>|<ref.*?</ref>", "", text, flags=re.S)
    text = re.split(r"<br\s*/?>", text)[0]             # a ticket: keep the name at its head, not the running mate
    text = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"\{\{\s*nowrap\s*\|([^{}]*)\}\}", r"\1", text, flags=re.I)   # {{nowrap|[[Name]]}} is just the name
    text = re.sub(r"\{\{[^{}]*\}\}", "", text)
    text = re.sub(r"\([^)]*\)", "", text)              # (incumbent), (withdrew), (write-in)
    return re.sub(r"\s+", " ", text.replace("'''", "").replace("''", "")).strip(" '†‡*")


def _fields(template: str) -> dict[str, str]:
    """`| key = value` pairs of one template, split only at the top level."""
    depth, parts, current = 0, [], ""
    for token in re.split(r"(\{\{|\}\}|\[\[|\]\]|\|)", template):
        if token in ("{{", "[["):
            depth += 1
        elif token in ("}}", "]]"):
            depth -= 1
        if token == "|" and depth == 0:
            parts.append(current)
            current = ""
        else:
            current += token
    parts.append(current)
    return {k.strip().lower(): v.strip() for k, v in (p.split("=", 1) for p in parts if "=" in p)}


def _templates(text: str):
    """Every top-level `{{Election box ...}}` in order, as (start, name, body)."""
    for match in re.finditer(r"\{\{\s*[Ee]lection box ", text):
        depth, i = 0, match.start()
        while i < len(text):
            if text.startswith("{{", i):
                depth += 1
                i += 2
            elif text.startswith("}}", i):
                depth -= 1
                i += 2
                if depth == 0:
                    break
            else:
                i += 1
        inner = text[match.start() + 2:i - 2]
        name = re.split(r"[|\n]", inner, maxsplit=1)[0].strip().lower()
        yield match.start(), name, inner[len(re.split(r"[|\n]", inner, maxsplit=1)[0]):]


def _number(text: str) -> int | None:
    digits = re.sub(r"[^0-9]", "", plain(text))
    return int(digits) if digits else None


def one_line_each(lines: list[Line]) -> list[Line]:
    """New York and Connecticut let several parties nominate one person, and
    the table then has a row for each party and often one more for the total.
    Give each person one row: their total where it is printed, else the sum."""
    def words(line: Line) -> list[str]:
        return re.sub(r"[^\w ]", "", re.sub(r",? (jr|sr|ii|iii|iv)\.?$", "", line.name.lower())).split() or [line.name]

    def same(a: Line, b: Line) -> bool:
        x, y = words(a), words(b)
        return x == y or (x[0] == y[0] and x[-1] == y[-1])

    groups: list[list[Line]] = []
    for line in lines:
        group = next((g for g in groups if same(g[0], line)), None)
        groups.append([line]) if group is None else group.append(line)
    merged = []
    for group in groups:
        totals = [line for line in group if re.search(r"\btotal\b", line.party, re.I)]
        parts = [line for line in group if line not in totals] or totals
        lead = max(parts, key=lambda line: line.votes)
        merged.append(Line(lead.name, lead.party, totals[-1].votes if totals else sum(line.votes for line in parts),
                           any(line.winner for line in group), next((line.article for line in group if line.article), None),
                           any(line.incumbent for line in group)))
    return merged


def parse_boxes(wikitext: str) -> list[Box]:
    headings = [(m.start(), len(m.group(1)), plain(m.group(2)))
                for m in re.finditer(r"^(==+)\s*(.*?)\s*=+\s*$", wikitext, re.M)]
    boxes, box = [], None
    templates = list(_templates(wikitext))
    rows_in_box: dict[int, int] = {}          # candidate rows per table, to tell a lone winner from a table missing its counts
    owner = None
    for index, (_, name, _) in enumerate(templates):
        if name.startswith("election box begin"):
            owner = index
        elif owner is not None and "candidate" in name:
            rows_in_box[owner] = rows_in_box.get(owner, 0) + 1
    owner = None
    for index, (start, name, body) in enumerate(templates):
        if name.startswith("election box begin"):
            owner = index
        values = _fields(body)
        if name.startswith("election box begin"):
            path: dict[int, str] = {}
            for position, level, text in headings:
                if position > start:
                    break
                path = {k: v for k, v in path.items() if k < level} | {level: text}
            title = values.get("title", "")
            link = re.search(r"https?://[^\s|\]}<]+", title)
            box = Box([path[k] for k in sorted(path)], plain(title), link and link.group(0))
            boxes.append(box)
        elif box is None or name.startswith("election box end"):
            box = None if name.startswith("election box end") else box
        elif name.startswith("election box total"):
            box.stated_total = _number(values.get("votes", ""))
        elif "candidate" in name or "write-in" in name:
            votes = _number(values.get("votes", ""))
            # A table's only row, a "winning candidate" whose votes are left blank (Wisconsin), is an unopposed win.
            unopposed = "unopposed" in name or "unopposed" in values.get("votes", "").lower() \
                or ("winning" in name and not values.get("votes", "").strip() and rows_in_box.get(owner) == 1)
            if votes is None and not unopposed:
                continue
            votes = votes or 0
            # A ticket lists the running mate after the candidate: keep the first name.
            ticket = re.match(r"\{\{\s*(?:ubl|unbulleted list|plainlist|plain list)\s*\|(.*)\}\}\s*$",
                              values.get("candidate", ""), re.I | re.S)
            if ticket:
                first = re.match(r"\s*\*?\s*((?:\[\[[^\]]*\]\]|[^|\[\n])*)", ticket.group(1))
                values["candidate"] = first.group(1) if first else ""
            values["candidate"] = re.sub(r"\{\{\s*nowrap\s*\|([^{}]*)\}\}", r"\1", values.get("candidate", ""), flags=re.I)
            values["candidate"] = re.split(r"<br\s*/?>|\s/\s", values["candidate"])[0]
            person = plain(values.get("candidate", ""))
            if "write-in" in name or not person or person.lower() in ("write-in", "write-ins", "other", "others", "scattering"):
                box.other_votes += votes
            else:
                link = re.search(r"\[\[([^\]|#]+)", values.get("candidate", ""))
                box.lines.append(Line(person, plain(values.get("party", "")), votes, "winning" in name or unopposed,
                                      link and link.group(1).strip(),
                                      bool(re.search(r"\(\s*incumbent\b", values.get("candidate", ""), re.I))))
    for box in boxes:
        box.lines = one_line_each(box.lines)
    return [b for b in boxes if b.lines]


_CELL_ATTRIBUTES = re.compile(r"^\s*(?:(?:style|colspan|rowspan|align|class)\s*=\s*(?:\"[^\"]*\"|[^\s|]+)\s*|\{\{[^{}]*\}\}\s*)+\|(?!\|)")


def table_cells(row: str) -> list[str]:
    """The cells of one wikitable row written one per line, without their attributes."""
    return [_CELL_ATTRIBUTES.sub("", cell).strip() for cell in re.split(r"\n\|", "\n" + row.strip()) if cell.strip()]


def sortname(text: str) -> str:
    """{{sortname|Mark|Johnson|Mark Johnson (Minnesota politician)}} as a link: the name,
    and the article it names, or "First Last (dab)" for `dab=politician`."""
    def link(match: re.Match) -> str:
        args = [a.strip() for a in match.group(1).split("|")]
        positional = [a for a in args if "=" not in a]
        dab = next((a.split("=", 1)[1] for a in args if a.startswith("dab=")), None)
        name = " ".join(positional[:2]).strip()
        article = positional[2] if len(positional) > 2 and positional[2] else (f"{name} ({dab})" if dab else name)
        return f"[[{article}|{name}]]"
    return re.sub(r"\{\{\s*sort ?name\s*\|([^{}]*)\}\}", link, text, flags=re.I)


def results_wikitable(wikitext: str) -> str:
    """Minnesota's Senate page reports every district in one wikitable: the
    district, the incumbent (4 cells), then the candidates, each with party,
    votes and share, and the winning party; further candidates follow on
    rows of their own. Each district is appended as its own "District N"
    section holding an ordinary election box (the winner is in bold)."""
    start = re.search(r"^\{\|[^\n]*\n(?:(?!^\|\}).)*?!\s*rowspan=\"2\"\s*\|\s*District.*?^\|\}", wikitext, re.M | re.S)
    if not start:
        return wikitext
    districts: dict[str, list[str]] = {}
    current = None
    for row in start.group(0).split("\n|-")[1:]:
        cells = table_cells(sortname(row))
        if cells and cells[0].isdigit() and len(cells) >= 8:
            current, cells = cells[0], cells[4:8]
            districts[current] = []
        if current is None or len(cells) < 4 or not _number(cells[2]):
            continue
        name, party, votes = cells[0], cells[1], cells[2]
        winner = "'''" in name                  # bold, even inside the link: [[Name|'''Name''']]
        districts[current].append("{{Election box %scandidate with party link | party=%s | candidate=%s | votes=%s}}"
                                  % ("winning " if winner else "", plain(party), name, votes))
    return wikitext + "".join(
        "\n== District %s ==\n{{Election box begin | title=District %s general election}}\n%s\n{{Election box end}}\n"
        % (number, number, "\n".join(lines)) for number, lines in districts.items() if lines)


def election_tables(wikitext: str) -> str:
    """Nevada writes a contest as `{{Election table|title=...}}` followed by a
    plain wikitable: party colour, party, candidate, votes, share. Each is
    rewritten as the election box the rest of the code reads; the winner is
    the candidate in bold. Rows without a candidate (the total) are dropped."""
    def table(match: re.Match) -> str:
        title = _fields(match.group(1)).get("title", "")
        lines = ["{{Election box begin | title=%s}}" % title]
        for row in match.group(2).split("\n|-"):
            cells = [_CELL_ATTRIBUTES.sub("", cell).strip() for cell in re.split(r"\n\|", "\n" + row.strip()) if cell.strip()]
            if len(cells) < 4 or row.lstrip().startswith("!"):
                continue
            party, candidate, votes = cells[-4], cells[-3], cells[-2]
            winner = "'''" in candidate
            lines.append("{{Election box %scandidate with party link | party=%s | candidate=%s | votes=%s}}"
                         % ("winning " if winner else "", plain(party), candidate, votes))
        return "\n".join(lines) + "\n{{Election box end}}\n"
    return re.sub(r"\{\{\s*Election table\s*(\|.*?)\}\}\s*\n(.*?)\n\|\}", table, wikitext, flags=re.S | re.I)


def classify(box: Box) -> tuple[str, str | None] | None:
    """Which contest a table reports: (stage, party), or None when it is not
    one this project tracks (county tables, conventions, minor-party primaries)."""
    top = box.headings[0].lower() if box.headings else ""
    where = " ".join(box.headings).lower() + " " + box.title.lower()
    if any(word in where for word in ("by county", "by congressional", "by region", "convention", "caucus", "poll")):
        return None
    runoff = "runoff" in " ".join(box.headings[1:]).lower() or "runoff" in box.title.lower()
    if top.startswith("general election"):
        return ("general_runoff" if runoff else "general"), None
    if top in ("runoff", "general runoff", "runoff election"):
        return "general_runoff", None
    for word, code in MAJOR.items():
        if top.startswith(word) and "primary" in top:
            return ("primary_runoff" if runoff else "primary"), code
    if top in ("primary election", "primary", "nonpartisan primary", "blanket primary", "top-four primary",
               "nonpartisan blanket primary"):
        return "primary", None
    return None


def campaign_sites(wikitext: str) -> list[tuple[str, str]]:
    """(name, address) for each campaign website the page lists at its foot."""
    start = wikitext.rfind("External links")
    if start < 0:
        return []
    return [(plain(name), url) for url, name in
            re.findall(r"^\*\s*\[(https?://\S+)\s+([^\]]+)\]", wikitext[start:], re.M)
            if not re.match(r"https?://[^/]*\.gov(/|$)", url)]          # an office's site is not a campaign's


NOT_A_PORTRAIT = re.compile(r"^(3x4|no[ _]image|placeholder|silhouette|replace this image|blank)|\.svg$|flag of|seal of|logo", re.I)


def infobox_photos(wikitext: str) -> list[tuple[str, str, str | None]]:
    """(name, picture file, article) for each person pictured in a page's
    election summary boxes. Empty frames and drawings are left out."""
    found = []
    for match in re.finditer(r"\{\{\s*[Ii]nfobox election", wikitext):
        depth, i = 0, match.start()
        while i < len(wikitext):
            if wikitext.startswith("{{", i):
                depth, i = depth + 1, i + 2
            elif wikitext.startswith("}}", i):
                depth, i = depth - 1, i + 2
                if depth == 0:
                    break
            else:
                i += 1
        fields = _fields(wikitext[match.start() + 2:i - 2])
        for key, value in fields.items():
            number = re.fullmatch(r"image(\d+)", key)
            who = number and (fields.get(f"nominee{number.group(1)}") or fields.get(f"candidate{number.group(1)}"))
            if not who or not value:
                continue
            file = re.search(r"(?:\[\[)?(?:File:|Image:)?\s*([^|\]{}\n]+\.(?:jpe?g|png|webp|tiff?))", value, re.I)
            if not file or NOT_A_PORTRAIT.search(file.group(1).strip()):
                continue
            link = re.search(r"\[\[([^\]|#]+)(?:\|([^\]]+))?\]\]", who)
            name = plain(link.group(2) or link.group(1)) if link else plain(re.sub(r"<[^>]+>|\{\{[^}]*\}\}", " ", who))
            if name:
                found.append((re.sub(r"\s*\([^)]*\)$", "", name), file.group(1).strip().replace("_", " "),
                              link.group(1).strip().replace("_", " ") if link else None))
    return found


def lead_images(articles: list[str], pause: float = 1) -> dict[str, str]:
    """article -> the picture at the top of it, for articles that have one."""
    found = {}
    for start in range(0, len(articles), 50):
        for wait in (10, 40, None):        # the service turns bursts away; a wait usually clears it
            response = requests.get(API, timeout=120, headers={"User-Agent": "candidate-data-pipeline/0.1"}, params={
                "action": "query", "format": "json", "prop": "pageimages", "piprop": "name", "pilicense": "free",
                "redirects": 1, "titles": "|".join(articles[start:start + 50])})
            if response.status_code != 429 or wait is None:
                break
            time.sleep(wait)
        response.raise_for_status()
        data = response.json().get("query", {})
        back = {item["to"]: item["from"] for item in data.get("redirects", []) + data.get("normalized", [])}
        for page in data.get("pages", {}).values():
            if page.get("pageimage") and not NOT_A_PORTRAIT.search(page["pageimage"]):
                title = page["title"]
                while title in back and title not in articles:
                    title = back[title]
                found[title] = page["pageimage"].replace("_", " ")
        time.sleep(pause)
    return found


LEAD_IMAGES = CACHE / "lead_images.json"
ASK_AGAIN_AFTER = 30         # days before asking again about an article that had no picture
ARTICLES_A_RUN = 500         # the service turns long runs away; the rest wait for the next run


def remembered_images(articles: list[str], today: date | None = None) -> dict[str, str]:
    """lead_images, asking only about articles not asked about lately. Each
    batch's answers are saved as they come, so a refusal loses nothing."""
    today = today or date.today()
    asked = json.loads(LEAD_IMAGES.read_text()) if LEAD_IMAGES.exists() else {}
    old = (today - timedelta(days=ASK_AGAIN_AFTER)).isoformat()
    due = [a for a in articles if a not in asked or (not asked[a][0] and asked[a][1] < old)][:ARTICLES_A_RUN]
    if _busy_in_a_row >= GIVE_UP_AFTER:          # already turned away in this run
        due = []
    for start in range(0, len(due), 50):
        batch = due[start:start + 50]
        try:
            found = lead_images(batch)
        except requests.RequestException:
            break
        asked.update({article: [found.get(article), today.isoformat()] for article in batch})
        LEAD_IMAGES.parent.mkdir(parents=True, exist_ok=True)
        LEAD_IMAGES.write_text(json.dumps(asked))
    return {article: asked[article][0] for article in articles if article in asked and asked[article][0]}


def commons_url(file: str) -> str:
    return "https://commons.wikimedia.org/wiki/Special:FilePath/" + quote(file)


def backup_photos(conn: psycopg.Connection) -> int:
    """For people with a Wikipedia article and still no photo: the picture at
    the top of the article."""
    wanted = dict(conn.execute(
        "select x.value, x.person_id from person_external_id x join person p on p.id = x.person_id "
        "where x.scheme = 'wikipedia' and p.photo_url is null").fetchall())
    added = 0
    for article, file in remembered_images(sorted(wanted)).items():
        added += conn.execute("update person set photo_url = %s where id = %s and photo_url is null",
                              (commons_url(file), wanted[article])).rowcount
    return added


def party_code(text: str | None) -> str | None:
    text = (text or "").lower()
    return next((code for word, code in (MAJOR | {"dfl": "DEM"}).items() if word in text), None)


def _initials(name: str) -> set[str]:
    return {word[0].lower() for word in re.sub(r"[^\w ]", " ", name).split() if len(word) == 1}


def _article_key(article: str | None) -> str | None:
    text = " ".join((article or "").replace("_", " ").split())
    return text[:1].upper() + text[1:] if text else None


def match_people(lines: list[Line], people: list[tuple], party: str | None = None) -> dict[str, int]:
    """Table name -> person id. `people` are (id, first name, last name, party)
    for everyone registered in the race. A name is matched when exactly one
    person fits it and that person fits no other name in the table. Someone
    who goes by a name they did not file under ("Buddy Carter", filed as Earl)
    is matched on last name and party when both are the only one in the race."""
    fits: dict[str, list[int]] = {}
    people = [tuple(person) + (None,) * (5 - len(person)) for person in people]
    by_article: dict[str, list[tuple]] = {}
    for person in people:
        for article in person[4] or ():
            by_article.setdefault(_article_key(article), []).append(person)
    for line in lines:
        # The article a table links is the surest sign of who a line is: spelling and nicknames do not matter.
        linked = by_article.get(_article_key(line.article)) if line.article else None
        if linked and len({p[0] for p in linked}) == 1:
            fits[line.name] = [linked[0][0]]
            continue
        found = [p for p in people if same_person(line.name, p[1], p[2])]
        if len(found) > 1 and _initials(line.name):          # "Dan S. Sullivan" is not "Daniel J Sullivan"
            agreeing = [p for p in found if not _initials(p[1]) or _initials(p[1]) & _initials(line.name)]
            found = agreeing or found
        if not found:
            surname = line.name.split()[-1].lower()
            side = party or party_code(line.party)
            same_surname = [p for p in people if p[2].lower() == surname]
            others = [l for l in lines if l is not line and l.name.split()[-1].lower() == surname]
            if len(same_surname) == 1 and not others and side and same_surname[0][3] == side:
                found = same_surname
        fits[line.name] = [p[0] for p in found]
    taken: dict[int, int] = {}
    for ids in fits.values():
        if len(ids) == 1:
            taken[ids[0]] = taken.get(ids[0], 0) + 1
    return {name: ids[0] for name, ids in fits.items() if len(ids) == 1 and taken[ids[0]] == 1}


def withdrawn(wikitext: str) -> list[str]:
    """Names listed under a "Withdrawn" heading anywhere on a race's page.
    Each entry is a bullet that starts with the person's name."""
    names = []
    for section in re.finditer(r"\n=+\s*(?:Withdrawn|Withdrew)\s*=+\n(.*?)(?=\n=+[^=\n]+=+\n|\Z)", wikitext, re.S):
        for bullet in re.findall(r"^\*\s*(.+)$", section.group(1), re.M):
            name = plain(re.split(r",|<ref|\{\{|''|\(", bullet, maxsplit=1)[0]).strip()
            if name and name not in names:
                names.append(name)
    return names


def run(conn: psycopg.Connection, cycle: int = 2026, refresh: bool = False, office: str = "us_senate",
        page_titles: dict | None = None) -> dict:
    """`page_titles` are the pages an election file names for a state's
    legislative chamber, where Wikipedia's title is not the usual one."""
    from . import state_races            # here, not at the top: that module reads this one
    state_office = office in state_races.OFFICES
    sort = state_races.classify if state_office else classify
    now = datetime.now(timezone.utc)
    report = {"races_with_results": 0, "contests_loaded": 0, "pages_missing": [], "tables_not_placed": [],
              "unmatched_with_5_percent": [], "does_not_add_up": [], "candidates_placed": 0, "campaign_sites": 0, "articles_linked": 0,
              "withdrawn": 0, "withdrawn_not_matched": 0, "photos_from_race_page": 0}
    articles: dict[int, str] = {}
    rows = conn.execute(
        "select id, state, is_special, district from race where cycle = %s and office = %s order by state, district",
        (cycle, office)).fetchall()
    members = dict(conn.execute("select id, seats from race").fetchall())      # how many each race elects
    seats: dict[str, int] = {}
    for _, state, _, _ in rows:
        seats[state] = seats.get(state, 0) + 1
    pages: dict[str, dict[str, str]] = {}          # a state's House page, cut up once
    for race_id, state, special, district in rows:
        if district is None:
            title = page_title(state, special, cycle, office)
            text = fetch(title, refresh)
        else:
            title = state_races.page_title(state, office, cycle, page_titles) if state_office \
                else house_page_title(state, seats[state], cycle)
            if title not in pages:
                try:
                    whole = fetch(title, refresh)
                except requests.RequestException:      # one state's page being unreachable does not stop the rest
                    whole = None
                pages[title] = (state_races.sections(whole) if state_office else district_sections(whole)) if whole else {}
                if whole and not state_office and seats[state] > 1 and set(pages[title]) == {"00"}:
                    # A big state's page hands its districts to sub-pages ("... (districts 1–26)").
                    pages[title] = {}
                    for part in re.findall(r"\{\{[Mm]ain\|([^}|]*House of Representatives elections in[^}|]*)", whole):
                        try:
                            pages[title] |= district_sections(fetch(part.strip(), refresh) or "")
                        except requests.RequestException:
                            report["pages_missing"].append(part.strip())
                    pages[title].pop("00", None)
                if not whole:
                    report["pages_missing"].append(title)
            text = pages[title].get(district if seats[state] > 1 or state_office else "00")
            if pages[title] and not text:
                report["tables_not_placed"].append(f"{slug(state, special, district, office, cycle)}: no section on the state's page")
        race_slug = slug(state, special, district, office, cycle)
        if not text:
            if district is None:
                report["pages_missing"].append(title)
            continue
        people = conn.execute(
            "select p.id, coalesce(p.first_name, ''), p.last_name, "
            "case when rc.party_code = 'DFL' then 'DEM' else rc.party_code end, "
            "(select array_agg(x.value) from person_external_id x where x.person_id = p.id and x.scheme = 'wikipedia') "
            "from race_candidate rc "
            "join person p on p.id = rc.person_id where rc.race_id = %s", (race_id,)).fetchall()
        sites = campaign_sites(text)
        site_of = match_people([Line(name, "", 0, False) for name, _ in sites], people)
        for name, url in sites:
            if name in site_of:
                report["campaign_sites"] += conn.execute(
                    "update person set campaign_website = %s where id = %s and campaign_website is null",
                    (url, site_of[name])).rowcount
        # People pictured in the page's summary box: a photo for anyone who has none, and their article.
        pictured = infobox_photos(text)
        shown = match_people([Line(name, "", 0, False, article) for name, _, article in pictured], people)
        for name, file, article in pictured:
            if name in shown:
                report["photos_from_race_page"] += conn.execute(
                    "update person set photo_url = %s where id = %s and photo_url is null",
                    (commons_url(file), shown[name])).rowcount
                if article:
                    articles.setdefault(shown[name], article)
                    conn.execute("insert into person_external_id (person_id, scheme, value) values (%s, 'wikipedia', %s) "
                                 "on conflict (scheme, value) do nothing", (shown[name], article))
        dropped = withdrawn(text)
        dropped_ids = match_people([Line(name, "", 0, False) for name in dropped], people)
        conn.execute("update race_candidate set withdrew = false, withdrew_source = null where race_id = %s", (race_id,))
        for person_id in dropped_ids.values():
            report["withdrawn"] += conn.execute(
                "update race_candidate set withdrew = true, withdrew_source = %s where race_id = %s and person_id = %s",
                (page_url(title), race_id, person_id)).rowcount
        report["withdrawn_not_matched"] += len(dropped) - len(dropped_ids)
        contests = {(stage, party): (contest_id, held) for contest_id, stage, party, held in conn.execute(
            "select id, stage, party, held_on from contest where race_id = %s", (race_id,))}
        best: dict[tuple, Box] = {}
        for box in parse_boxes(text):
            key = sort(box)
            if key is None:
                continue
            if key not in best or box.total > best[key].total:      # a page may repeat a table in a summary
                best[key] = box
        loaded = 0
        for (stage, party), box in best.items():
            if (stage, party) not in contests:
                if stage.endswith("runoff"):
                    base = contests.get((stage.removesuffix("_runoff"), party))
                    if base is None:
                        report["tables_not_placed"].append(f"{race_slug}: {box.title}")
                        continue
                    contest_id = conn.execute(
                        "insert into contest (race_id, stage, party, method, date_source) "
                        "values (%s, %s, %s, 'plurality', 'wikipedia') returning id", (race_id, stage, party)).fetchone()[0]
                    contests[(stage, party)] = (contest_id, None)
                else:
                    report["tables_not_placed"].append(f"{race_slug}: {box.title}")
                    continue
            contest_id = contests[(stage, party)][0]
            matched = match_people(box.lines, people, party)
            votes: dict[int | None, int] = {None: box.other_votes}
            for line in box.lines:
                person_id = matched.get(line.name)
                votes[person_id] = votes.get(person_id, 0) + line.votes
                if person_id is None and box.total and line.votes / box.total >= 0.05:
                    report["unmatched_with_5_percent"].append(f"{race_slug} {stage} {party or ''}: {line.name}")
            if box.stated_total and box.total and abs(box.total - box.stated_total) > 0.01 * box.stated_total:
                report["does_not_add_up"].append(f"{race_slug} {stage} {party or ''}: rows {box.total}, table says {box.stated_total}")
            source = page_url(title)
            latest = dict(conn.execute(
                "select distinct on (person_id) person_id, votes from result_snapshot "
                "where contest_id = %s and source = %s and area = 'state' order by person_id, reported_at desc",
                (contest_id, source)).fetchall())
            current = {k: v for k, v in votes.items() if v or k is not None}
            if latest != current:
                # A finished count carries no history, so a corrected table replaces the earlier copy.
                conn.execute("delete from result_snapshot where contest_id = %s and source = %s", (contest_id, source))
                conn.execute("delete from candidacy where contest_id = %s", (contest_id,))
                for person_id, count in current.items():
                    conn.execute(
                        "insert into result_snapshot (contest_id, reported_at, area, round, person_id, votes, "
                        "expected_share_counted, source) values (%s, %s, 'state', 1, %s, %s, 1, %s)",
                        (contest_id, now, person_id, count, source))
            decided = any(line.winner for line in box.lines)
            if decided:
                conn.execute("update contest set status = 'final' where id = %s", (contest_id,))
            last_stage = stage in ("general", "general_runoff")
            # As many winners as seats: they won. More than that: they went on to a runoff.
            elected = last_stage and 0 < sum(line.winner for line in box.lines) <= members[race_id]
            for line in box.lines:
                person_id = matched.get(line.name)
                if person_id is None:
                    continue
                outcome = ("won" if elected else "advanced") \
                    if line.winner else ("lost" if decided else None)
                conn.execute(
                    "insert into candidacy (contest_id, person_id, party_code, ballot_name, votes, vote_share, outcome) "
                    "values (%s, %s, %s, %s, %s, %s, %s) on conflict (contest_id, person_id) do update set "
                    "ballot_name = excluded.ballot_name, votes = excluded.votes, vote_share = excluded.vote_share, "
                    "outcome = excluded.outcome",
                    (contest_id, person_id, party, line.name, votes[person_id],
                     round(votes[person_id] / box.total, 4) if box.total else None, outcome))
                report["candidates_placed"] += 1
                if line.article:
                    articles[person_id] = line.article.replace("_", " ")
            loaded += 1
        report["contests_loaded"] += loaded
        report["races_with_results"] += bool(loaded)
    # A table that links a person's article: the enrich stage follows it to Wikidata, once it has checked it is them.
    for person_id, title in articles.items():
        report["articles_linked"] += conn.execute(
            "insert into person_external_id (person_id, scheme, value) values (%s, 'wikipedia', %s) "
            "on conflict (scheme, value) do nothing", (person_id, title)).rowcount
    try:
        report["photos_from_articles"] = backup_photos(conn)
    except requests.RequestException as problem:
        report["photos_from_articles_failed"] = str(problem)
    if refresh:
        report["pages_not_refreshed"] = sorted(set(NOT_REFRESHED))
    # The name on the ballot is the name people know a candidate by.
    report["names_taken_from_ballot"] = conn.execute(
        """
        update person p set display_name = b.ballot_name
        from (select distinct on (cd.person_id) cd.person_id, cd.ballot_name
              from candidacy cd join contest c on c.id = cd.contest_id
              order by cd.person_id, array_position(array['general_runoff', 'general', 'primary_runoff', 'primary'], c.stage)) b
        where b.person_id = p.id and p.display_name is null and b.ballot_name is not null
        """).rowcount
    conn.commit()
    return report
