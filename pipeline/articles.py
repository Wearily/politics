"""Positions reported in Wikipedia articles, for people with little or no voting record.

A governor, a mayor or a first-time winner has few or no votes in Congress to read.
Until their own pages and speeches are read, the best free source is the part
of their article that says where they stand. Two readers each see only the
article, the second with every scale reversed, and copy out sentences that
report a position. A sentence counts only when it is word for word on the page
and both readers placed the person within a step of each other. It is shown as
a "reported position" and counts for less than the person's own words.

    python -m pipeline articles export --dir DIR --parts 6    fetches the articles, writes the worksheets
    python -m pipeline articles save --dir DIR                checks both readings, saves and loads them

People come in this order: president, governor, Senate, House; within each,
the next cycle's field and then this cycle's winners. When Wikipedia says to
slow down, the worksheets are written from what has arrived and the next
export carries on. Anyone already read is
left out. Saved readings are in data/judgments/stated/reported_wikipedia.json.
"""

import html
import json
import re
import time
from collections import Counter
from datetime import date
from pathlib import Path

import psycopg
import requests

from engine import bank as bank_module

from . import judgments, wikipedia
from .issue_readings import rounds
from .publish import OUT as PUBLISHED, WON
from .stated import agreeing, missing_quotes

SAVED = judgments.ROOT / "stated" / "reported_wikipedia.json"
NEXT_CYCLE = 2028
THIN = 10                   # record positions; someone with fewer is still worth reading about
HOUSE = 4                   # its place in OFFICES
OFFICES = ("us_president", "governor", "us_senate", "us_house")
PER_AXIS = 2
LONGEST = 60_000            # characters of one article given to a reader
SHORTEST = 1_500
PAUSE = 6
TOGETHER = 10
ABOUT_POSITIONS = re.compile(r"politic(al|s)|position|views|polic(y|ies)|issues|tenure|governor|mayor|secretary|congress|senat|"
                             r"legislat|platform|campaign|career|administration", re.I)
NOT_TEXT = re.compile(r"references|external links|see also|further reading|notes|bibliography|electoral history|"
                      r"awards|works|personal life|early life|filmography", re.I)

GUIDE = """\
You read encyclopedia articles about politicians for a nonpartisan voter \
guide, and copy out the sentences that say where the person stands on the \
issues listed below. A wrong or slanted placement misrepresents a real person, \
so accuracy matters more than coverage. Leaving an issue out costs little.

Work only from the article you are given. Do not use anything you remember \
about the person or their party, and do not guess a position from their party, \
allies, job or background.

A sentence counts when it reports the person's OWN position: something they \
said they support or oppose, signed, vetoed, ordered, proposed, sued over, or \
voted for. These do not count:
- what critics, opponents, allies or outside groups say about them
- what happened during their time in office without saying they did it
- a position they are reported to have dropped; use the latest one
- a topic in common with an issue without a direction on it

For each, pick the issue and the position (1 to 5) whose wording fits best. \
A modest step is a 2 or a 4; keep 1 and 5 for positions that go as far as that \
wording says. Confidence: high when the sentence states it plainly and maps \
directly onto the issue; medium when it takes one step of inference; leave out \
anything weaker.

The quote must be copied character for character from the article: one whole \
sentence, or an unbroken part of it that makes sense by itself. It is checked by \
machine, and a quote that is not on the page is thrown out. No more than two \
quotes for one issue; choose the plainest and most recent.

Answer with one JSON object a line:
{"id": <the id at the top of the article>, "axis_id": "<issue id>", "position": <1-5>, "confidence": "high" or "medium", "quote": "<copied text>"}

The issues. The numbering of positions is arbitrary and means nothing beyond \
this list.
"""


def guide(flipped: bool) -> str:
    bank = bank_module.load()
    lines = [GUIDE]
    for axis in bank.axes.values():
        lines.append(f"\n{axis.id}: {axis.name}")
        lines.extend(f"  {n}. {text}" for n, text in enumerate(axis.anchors[::-1] if flipped else axis.anchors, start=1))
    return "\n".join(lines) + "\n"


def saved() -> dict:
    return json.loads(SAVED.read_text())


def won() -> set[int]:
    """People the published results say won a race this cycle."""
    path = PUBLISHED / "search.json"
    return {row[0] for row in json.loads(path.read_text()) if row[4] & WON} if path.exists() else set()


def waiting(conn: psycopg.Connection) -> list[tuple[int, str, str]]:
    """(person, name, article) for everyone worth reading who has not been, most wanted first."""
    data, newest = saved(), max(rounds().values())
    done = {key for key, through in data.get("read_through", {}).items() if through >= newest}
    winners = won()
    rows = conn.execute(
        "select p.id, coalesce(p.display_name, p.full_name), min(x.value), "
        "min(array_position(%s, r.office)) filter (where r.cycle = %s), min(array_position(%s, r.office)) "
        "from person p join person_external_id x on x.person_id = p.id and x.scheme = 'wikipedia' "
        "join race_candidate rc on rc.person_id = p.id join race r on r.id = rc.race_id "
        "where r.office = any(%s) and not rc.withdrew "
        "and (rc.is_active or rc.status is not null or r.cycle < %s) "
        "and (select count(*) from position q where q.person_id = p.id and q.kind = 'record') < %s "
        # someone in Congress today has votes, whether or not they are loaded yet
        "and not exists (select 1 from office_term t where t.person_id = p.id and t.office in ('us_senate', 'us_house') "
        "  and t.start_date <= current_date and coalesce(t.end_date, 'infinity') > current_date) "
        "group by p.id", (list(OFFICES), NEXT_CYCLE, list(OFFICES), list(OFFICES), NEXT_CYCLE, THIN)).fetchall()
    chosen = [((ahead or 9) if (ahead or 9) < HOUSE else office + 0.5, person_id, name, article) for person_id, name, article, ahead, office in rows
              if (ahead or person_id in winners) and judgments.person_key(conn, person_id) not in done]
    return [row[1:] for row in sorted(chosen)]


def trim(text: str) -> str:
    """The parts of an article that can say where someone stands, whole when it is short."""
    parts = re.split(r"^(?===[^=])", text, flags=re.M)
    kept = [part for n, part in enumerate(parts) if n == 0 or not NOT_TEXT.search(part.split("\n", 1)[0])]
    if sum(map(len, kept)) > LONGEST:
        first = [part for part in kept[1:] if re.search(r"position|views|polic|issues", part.split("\n", 1)[0], re.I)]
        rest = [part for part in kept[1:] if part not in first and ABOUT_POSITIONS.search(part.split("\n", 1)[0])]
        kept = kept[:1] + first + rest
    return "".join(kept)[:LONGEST].rsplit("\n", 1)[0]


def positions_title(article: str) -> str:
    return "Political positions of " + re.sub(r" \(.*\)$", "", article)


def readable(wikitext: str) -> str:
    """An article's source as the text a reader sees: no footnotes, boxes, tables, pictures or link marks."""
    text = re.sub(r"<!--.*?-->", "", wikitext, flags=re.S)
    text = re.sub(r"<ref[^>]*/>|<ref.*?</ref>", "", text, flags=re.S | re.I)
    text = re.sub(r"\{\{(?:'|convert\|([^|{}]*)\|([^|{}]*)[^{}]*)\}\}", lambda m: f"{m[1]} {m[2]}" if m[1] else "'", text)
    while (shorter := re.sub(r"\{\{[^{}]*\}\}", "", text)) != text:                 # innermost first
        text = shorter
    text = re.sub(r"^\{\|.*?^\|\}", "", text, flags=re.S | re.M)
    while (shorter := re.sub(r"\[\[(?:File|Image|Category):(?:[^\[\]]|\[\[[^\[\]]*\]\])*\]\]", "", text, flags=re.I)) != text:
        text = shorter
    text = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"\[https?://\S+ ?([^\]]*)\]", r"\1", text)
    text = re.sub(r"<[^>]+>|'{2,}", "", text)
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t\xa0]+", " ", html.unescape(text))).strip()


def fetch(titles: list[str]) -> dict[str, tuple[str, str]]:
    """asked for -> (the page it led to, its text), several pages to a request. A title with no page is left out."""
    found = {}
    for start in range(0, len(titles), TOGETHER):
        some = titles[start:start + TOGETHER]
        pages, leads = wikipedia._query_with_redirects(some, redirects=1, prop="revisions", rvprop="content", rvslots="main")
        for asked in some:
            page = pages.get(leads.get(asked, asked), {})
            text = readable(page["revisions"][0]["slots"]["main"]["content"]) if page.get("revisions") else ""
            if len(text) >= SHORTEST:
                found[asked] = (page["title"], text)
        time.sleep(PAUSE)
    return found


def export(conn: psycopg.Connection, folder: Path, parts: int, limit: int | None = None) -> dict:
    folder.mkdir(parents=True, exist_ok=True)
    pages_dir = folder / "pages"
    pages_dir.mkdir(exist_ok=True)
    people, index, short = waiting(conn)[:limit], [], []
    held = pages_dir / "pages.json"
    pages = json.loads(held.read_text()) if held.exists() else {}
    wanted = [title for _, _, article in people for title in (article, positions_title(article))]
    for start in range(0, len(wanted), TOGETHER):                            # kept as they come, so a stop loses little
        some = [title for title in wanted[start:start + TOGETHER] if title not in pages]
        if some:
            try:
                pages |= {title: None for title in some} | fetch(some)
            except requests.HTTPError:
                break
            held.write_text(json.dumps(pages))
    here = [row for row in people if row[2] in pages and positions_title(row[2]) in pages]
    for person_id, name, article in here:
        texts = {found[0]: trim(found[1]) for title in (article, positions_title(article)) if (found := pages[title])}
        if not texts:
            short.append(name)
        index += [{"id": f"{person_id}-{n}", "person_id": person_id, "name": name, "title": title, "text": text}
                  for n, (title, text) in enumerate(texts.items())]
    # even loads: the longest article goes to the lightest part
    loads: list[list[dict]] = [[] for _ in range(max(1, min(parts, len(index))))]
    for entry in sorted(index, key=lambda entry: -len(entry["text"])):
        min(loads, key=lambda load: sum(len(e["text"]) for e in load)).append(entry)
    for n, load in enumerate(loads, start=1):
        (folder / f"articles-{n:02d}.txt").write_text("\n\n".join(
            f"######## ARTICLE {entry['id']}: {entry['title']} ########\n{entry['text']}" for entry in load) + "\n")
    (folder / "index.json").write_text(json.dumps(index))
    for name, flipped in (("plain", False), ("flipped", True)):
        (folder / f"guide-{name}.txt").write_text(guide(flipped))
    return {"people": len({entry["person_id"] for entry in index}), "articles": len(index), "parts": len(loads),
            "characters": sum(len(entry["text"]) for entry in index), "article_too_short": short,
            "still_to_fetch": len(people) - len(here), "folder": str(folder)}


def _answers(files: list[Path], index: dict[str, dict], flipped: bool, problems: list[str]) -> list[dict]:
    bank, items = bank_module.load(), []
    for path in files:
        for number, line in enumerate(path.read_text().splitlines(), start=1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
                entry, position = index[str(item["id"])], item["position"]
                assert item["axis_id"] in bank.axes and position in (1, 2, 3, 4, 5)
                assert item["confidence"] in ("high", "medium") and item["quote"].strip()
            except (ValueError, KeyError, TypeError, AssertionError) as error:
                problems.append(f"{path.name}:{number}: {error!r}")
                continue
            items.append({"person_id": entry["person_id"], "axis_id": item["axis_id"],
                          "position": 6 - position if flipped else position, "confidence": item["confidence"],
                          "quote": item["quote"].strip(), "url": wikipedia.page_url(entry["title"]), "reported": True})
    return items


def save(conn: psycopg.Connection, folder: Path) -> dict:
    """Adds the people read to those saved before. A person read again has their old items replaced."""
    entries = json.loads((folder / "index.json").read_text())
    index = {entry["id"]: entry for entry in entries}
    pages = {wikipedia.page_url(entry["title"]): entry["text"] for entry in entries}
    problems: list[str] = []
    sheets = sorted(folder.glob("articles-*.txt"))
    files = {name: [folder / f"answers-{name}-{sheet.stem.split('-')[1]}.jsonl" for sheet in sheets] for name in ("plain", "flipped")}
    absent = [path.name for paths in files.values() for path in paths if not path.exists()]
    if absent:
        raise SystemExit(f"readings still to come: {absent}")
    first, second = _answers(files["plain"], index, False, problems), _answers(files["flipped"], index, True, problems)
    off_page = missing_quotes(first, pages)
    first = [item for item in first if item not in off_page]
    seen: Counter = Counter()
    kept = []
    for item in agreeing(first, second):
        seen[item["person_id"], item["axis_id"]] += 1
        if seen[item["person_id"], item["axis_id"]] <= PER_AXIS:
            kept.append(item)
    keys = {person_id: judgments.person_key(conn, person_id) for person_id in {entry["person_id"] for entry in entries}}
    for url in {item["url"] for item in kept}:
        judgments.save_page(url, "wiki_" + re.sub(r"[^A-Za-z0-9]+", "_", url.rsplit("/", 1)[1]) + ".txt", pages[url])
    data, today, newest = saved(), date.today().isoformat(), max(rounds().values())
    again = set(keys.values())
    data["items"] = [item for item in data["items"] if item["person"] not in again] + [
        {"person": keys[item["person_id"]], "fetched_on": today, **{k: v for k, v in item.items() if k != "person_id"}}
        for item in kept]
    data["read_through"] = {**data.get("read_through", {}), **{key: newest for key in again}}
    SAVED.write_text(json.dumps(data, indent=1) + "\n")
    return {"reader_one": len(first) + len(off_page), "reader_two": len(second), "quotes_not_on_page": len(off_page),
            "kept": len(kept), "people_with_positions": len({item["person_id"] for item in kept}), "problems": problems[:20],
            **judgments.apply_stated(conn)}
