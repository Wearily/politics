"""Positions from candidates' own campaign sites: the pages about issues.

    python -m pipeline campaign-sites hosts --office us_senate     the sites that would be opened
    python -m pipeline campaign-sites export --dir DIR --parts 6    fetches them, writes the worksheets
    python -m pipeline campaign-sites save --dir DIR                checks both readings, saves and loads them

For each candidate in the next cycle with a site of their own on file, this
opens the front page and the pages it links to that are about issues. A site
that says no (robots.txt, a refusal, a check for a human) is left alone and
listed. Reading works as it does for speeches: two readers, the second with
every scale reversed, and a quote has to be word for word on the page. A page
about an opponent is never used for anyone.
"""

import hashlib
import html
import json
import re
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import psycopg
import requests

from . import judgments, speeches
from .issue_readings import rounds
from .sources import HEADERS
from .stated import agreeing, missing_quotes

SAVED = judgments.ROOT / "stated" / "campaign_sites.json"
CACHE = Path(__file__).resolve().parent.parent / ".cache" / "campaign_sites"
NEXT_CYCLE = 2028
PAGES_EACH = 14
PAUSE = 1.0
SHORTEST, LONGEST, CHARACTERS_EACH = 200, 9_000, 45_000
ABOUT_ISSUES = re.compile(r"issue|priorit|platform|polic|\bplan|agenda|where[- ]\w+[- ]stands?|positions?\b|vision|values|on[- ]the[- ]record", re.I)
NOT_ISSUES = re.compile(r"privacy|terms|cookie|donat|contribut|volunteer|\bshop|store|event|press|news|blog|\.pdf|\.jpe?g|\.png|mailto:|tel:|opponent|versus|\bvs\b|/es/", re.I)
OPPONENT = re.compile(r"\b(the truth about|get the facts about|what .{0,40} need to know|media availab|b-?roll|for the media)\b", re.I)
HUMAN_CHECK = re.compile(r"verify you are (?:a )?human|just a moment\.\.\.|enable javascript and cookies|attention required|captcha", re.I)
DROP = re.compile(r"<(script|style|noscript|svg|form|nav|footer|header|iframe)\b.*?</\1\s*>|<!--.*?-->", re.S | re.I)
BLOCK = re.compile(r"</?(?:p|div|li|ul|ol|h[1-6]|br|section|article|tr|td|blockquote)\b[^>]*>", re.I)

GUIDE = speeches.GUIDE
for old, new in (
    ("You read short passages that members of Congress spoke on the floor, for a nonpartisan voter guide, "
     "and mark where the speaker stands on the issues listed below.",
     "You read pages from candidates' own campaign sites, for a nonpartisan voter guide, "
     "and mark where the candidate stands on the issues listed below."),
    ("Leaving a passage out costs little, and most passages will give nothing.",
     "Leaving an issue out costs little."),
    ("You are not told who is speaking. Do not guess who it is or which party they belong to, and do not use anything you may remember. "
     "Work only from the words.",
     "Do not use anything you may remember about the candidate, and do not fill in what someone of their party usually thinks. "
     "Work only from the words on the page."),
    ("when the speaker states their OWN position on what policy should be",
     "when the page states the candidate's OWN position on what policy should be, or a law they say they wrote, backed or fought"),
    ("- someone else's view that the speaker is quoting or describing", "- someone else's view, or anything said about an opponent"),
    ("does not say what policy the speaker wants", "does not say what policy the candidate wants"),
    ("- irony, or saying what the other side supposedly wants", "- a slogan or a goal everyone shares (safe streets, good jobs, lower costs) with no policy in it"),
    ("One quote for one issue in one passage.", "One quote for one issue on one page."),
    ("and nothing for a passage that takes no position", "and nothing for a page that takes no position"),
):
    assert old in GUIDE, old
    GUIDE = GUIDE.replace(old, new)


def saved() -> dict:
    return json.loads(SAVED.read_text()) if SAVED.exists() else {
        "note": "Candidates' own campaign sites. Two readings of each page.", "fetched_on": date.today().isoformat(),
        "items": [], "pages": {}, "read_through": {}}


def waiting(conn: psycopg.Connection, office: str | None) -> list[dict]:
    """Candidates of the next cycle with a site of their own, not yet read."""
    data, newest, found = saved(), max(rounds().values()), {}
    for person_id, name, site in conn.execute(
            "select distinct on (p.id) p.id, coalesce(p.display_name, p.full_name), coalesce(p.campaign_website, p.website) "
            "from person p join race_candidate rc on rc.person_id = p.id join race r on r.id = rc.race_id "
            "where r.cycle = %s and rc.is_active and not rc.withdrew and (%s::text is null or r.office = %s) "
            "and coalesce(p.campaign_website, p.website) ~ '^https?://' and coalesce(p.campaign_website, p.website) !~* '\\.(gov|mil)(/|$)'",
            (NEXT_CYCLE, office, office)):
        key = judgments.person_key(conn, person_id)
        if key and data["read_through"].get(key, 0) < newest:
            found[person_id] = {"person": key, "name": name, "site": site}
    return list(found.values())


def hosts(conn: psycopg.Connection, office: str | None) -> dict:
    names = sorted({urlsplit(row["site"]).hostname for row in waiting(conn, office)})
    return {"sites": len(names), "hosts": names}


# ---- reading a site ----

def readable(page: str) -> str:
    """The words of a page, a paragraph a line."""
    text = re.sub(r"<[^>]+>", " ", BLOCK.sub("\n", DROP.sub(" ", page)))
    lines = [re.sub(r"\s+", " ", html.unescape(line)).strip() for line in text.split("\n")]
    return "\n".join(dict.fromkeys(line for line in lines if line))          # menus repeat themselves


def issue_links(page: str, address: str) -> list[str]:
    """Pages on the same site whose address or link text is about issues, in the order they appear."""
    home, found = (urlsplit(address).hostname or "").removeprefix("www."), {}
    for target, text in re.findall(r"<a\b[^>]*?href=[\"']([^\"'#]+)[^\"']*[\"'][^>]*>(.*?)</a>", page, re.S | re.I):
        url = urljoin(address, html.unescape(target)).split("?")[0]
        words = re.sub(r"<[^>]+>|\s+", " ", text)
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or (parts.hostname or "").removeprefix("www.") != home:
            continue
        if ABOUT_ISSUES.search(f"{parts.path} {words}") and not NOT_ISSUES.search(f"{parts.path} {words}"):
            found.setdefault(url.rstrip("/"), url)
    return list(found.values())


def _open(session: requests.Session, url: str) -> tuple[str, str]:
    """(page, "") or ("", why not). Saved copies are used again."""
    kept = CACHE / f"{hashlib.sha256(url.encode()).hexdigest()[:24]}.html"
    if kept.exists():
        return kept.read_text(), ""
    time.sleep(PAUSE)
    try:
        response = session.get(url, headers=HEADERS, timeout=25)
    except requests.RequestException as error:
        return "", type(error).__name__
    if response.status_code != 200:
        return "", f"answered {response.status_code}"
    if "html" not in response.headers.get("content-type", "html"):
        return "", "not a page"
    if len(response.text) < 40_000 and HUMAN_CHECK.search(response.text):
        return "", "asks for a human"
    CACHE.mkdir(parents=True, exist_ok=True)
    kept.write_text(response.text)
    return response.text, ""


def read_site(site: str) -> tuple[list[dict], str]:
    """The site's pages worth reading, and why it could not be read if it could not."""
    with requests.Session() as session:
        rules = RobotFileParser()
        try:
            answer = session.get(urljoin(site, "/robots.txt"), headers=HEADERS, timeout=20)
            if answer.status_code in (401, 403):
                return [], f"answered {answer.status_code}"
            rules.parse(answer.text.splitlines() if answer.status_code == 200 else [])
        except requests.RequestException as error:
            return [], type(error).__name__
        allowed = lambda url: rules.can_fetch(HEADERS["User-Agent"], url)
        if not allowed(site):
            return [], "robots.txt says no"
        front, why = _open(session, site)
        if why:
            return [], why
        queue, done, pages, room = [site, *issue_links(front, site)], set(), [], CHARACTERS_EACH
        while queue and len(done) < PAGES_EACH and room > SHORTEST:
            url = queue.pop(0)
            if url.rstrip("/") in done or not allowed(url):
                continue
            done.add(url.rstrip("/"))
            page, why = _open(session, url)
            if why:
                continue
            if url != site:                                  # an issues page often links to one page an issue
                queue += [link for link in issue_links(page, url) if link not in queue]
            text = readable(page)
            if OPPONENT.search(text[:600]) or len(text) < SHORTEST:
                continue
            text = text[:min(LONGEST, room)]
            room -= len(text)
            pages.append({"url": url, "text": text})
    # lines on every page (menus, slogans) are read once
    seen: Counter = Counter()
    for page in pages:
        lines = [line for line in page["text"].split("\n") if not seen[line]]
        seen.update(lines)
        page["text"] = "\n".join(lines)
    pages = [page for page in pages if len(page["text"]) >= SHORTEST]
    return pages, "" if pages else "no words on it without running its scripts"


# ---- the worksheets ----

def export(conn: psycopg.Connection, folder: Path, parts: int, office: str | None = None, limit: int | None = None) -> dict:
    folder.mkdir(parents=True, exist_ok=True)
    people = waiting(conn, office)[:limit]
    conn.rollback()
    with ThreadPoolExecutor(8) as pool:                      # eight sites at a time, one page at a time from each
        results = list(pool.map(read_site, [row["site"] for row in people]))
    unread = {row["site"]: why for row, (_, why) in zip(people, results) if why}
    passages = [{"person": row["person"], "name": row["name"], **page} for row, (pages, _) in zip(people, results) for page in pages]
    passages = [{"id": f"c{n:05d}", **page} for n, page in enumerate(passages, start=1)]
    sheets: list[list[dict]] = [[]]
    each = sum(len(page["text"]) for page in passages) / max(1, parts)
    for page in passages:
        if sum(len(p["text"]) for p in sheets[-1]) >= each:
            sheets.append([])
        sheets[-1].append(page)
    for n, sheet in enumerate([s for s in sheets if s], start=1):
        (folder / f"passages-{n:02d}.txt").write_text("\n\n".join(f"#### {p['id']}\n{p['text']}" for p in sheet) + "\n")
    (folder / "index.json").write_text(json.dumps({"people": [row["person"] for row, (pages, _) in zip(people, results) if pages], "passages": passages}))
    for name, flipped in (("plain", False), ("flipped", True)):
        (folder / f"guide-{name}.txt").write_text(speeches.guide(flipped, GUIDE))
    return {"sites": len(people), "pages": len(passages), "characters": sum(len(p["text"]) for p in passages),
            "parts": sum(1 for s in sheets if s), "could_not_read": unread, "folder": str(folder)}


def save(conn: psycopg.Connection, folder: Path) -> dict:
    """Adds the people read to those saved before. Someone read again has their old items replaced."""
    index = json.loads((folder / "index.json").read_text())
    pages = {page["id"]: page for page in index["passages"]}
    first, second, problems = speeches.both_readings(folder, pages)
    off_page = missing_quotes(first, {key: page["text"] for key, page in pages.items()})
    kept, texts = [], defaultdict(set)
    for item in agreeing([item for item in first if item not in off_page], second):
        page = pages[item["url"]]
        texts[page["url"]].add(page["text"])
        kept.append({"person": page["person"], "url": page["url"], "axis_id": item["axis_id"], "position": item["position"],
                     "confidence": item["confidence"], "quote": item["quote"], "fetched_on": date.today().isoformat()})
    data, newest, again = saved(), max(rounds().values()), set(index["people"])
    data["items"] = [item for item in data["items"] if item["person"] not in again] + kept
    data["items"].sort(key=lambda item: (item["person"], item["axis_id"], item["url"], item["quote"]))
    # only the lines the quotes stand in are kept, not whole pages
    lines = {**{url: body.split("\n") for url, body in data["pages"].items()}, **{url: "\n".join(some).split("\n") for url, some in texts.items()}}
    quotes = defaultdict(list)
    for item in data["items"]:
        quotes[item["url"]].append(item["quote"])
    data["pages"] = {url: around(lines[url], quotes[url]) for url in sorted(quotes)}
    data["read_through"] = dict(sorted({**data["read_through"], **{key: newest for key in again}}.items()))
    data["fetched_on"] = date.today().isoformat()
    SAVED.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    return {"reader_one": len(first), "reader_two": len(second), "quotes_not_on_page": len(off_page), "kept": len(kept),
            "people_with_positions": len({item["person"] for item in kept}), "problems": problems[:20], **judgments.apply_stated(conn)}


def around(lines: list[str], quotes: list[str]) -> str:
    """The shortest run of lines holding each quote, in page order."""
    wanted: set[int] = set()
    for quote in quotes:
        runs = (range(start, start + size) for size in range(1, 9) for start in range(len(lines) - size + 1))
        found = next((run for run in runs if not missing_quotes([{"quote": quote, "url": ""}], {"": "\n".join(lines[n] for n in run)})), None)
        if found is None:
            return "\n".join(lines)
        wanted |= set(found)
    return "\n".join(lines[n] for n in sorted(wanted))
