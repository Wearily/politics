"""What a yes or no was about, beyond the bill's title.

Two things here need no reader at all:

- A bill's official summary is often written before the text is changed. For
  each vote this compares the section headings of the version the summary
  describes with those of the version voted on, so a part added in between
  ("Requiring voters to provide photo identification") is named.
- The Congressional Record prints the debate before the vote and lists who
  spoke. Those pages are found and linked, and are what the reasons in
  data/judgments/vote_reasons are read from and checked against.

Everything comes from GovInfo. Safe to re-run.
"""

import html
import json
import re
import zipfile
import xml.etree.ElementTree as ET
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import psycopg
import requests

from . import sources

SITE = "https://www.govinfo.gov"
MODS = "{http://www.loc.gov/mods/v3}"
DEBATES_SINCE = 118           # Congresses whose debates are looked up
DEBATE_WITHIN = 30            # days before the vote
AT_ONCE = 6
LONG_LIST = 60                # headings kept for one vote


# ---- the text that was voted on ----

# Sections every bill has some of; one more of these is not news.
ROUTINE = re.compile(r"^(short titles?|table of contents|references?|definitions?|know knows defined|rules? of construction|construction|savings (clause|provision)|severability"
                     r"|construction severability|effective dates?|effective date applicability|applicability|findings|purposes?|sense of congress|explanatory statement"
                     r"|statement of appropriations|availability of funds|exemption|reporting|regulations|authorization of appropriations|conforming amendments?|technical amendments?"
                     r"|budgetary effects|determination of budgetary effects|discretionary surplus funds?|short titles? table of contents|organization of act into divisions table of contents)$")


def normal(heading: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", heading.lower()).strip()


def headings(xml_bytes: bytes) -> list[str]:
    """The headings of a bill's own sections, in order. Text it would insert
    into other laws is left out: that repeats the section that inserts it."""
    found: list[str] = []

    def walk(node: ET.Element) -> None:
        for child in node:
            if child.tag in ("quoted-block", "toc"):
                continue
            if child.tag == "section":
                header = child.find("header")
                text = re.sub(r"\s+", " ", "".join(header.itertext())).strip() if header is not None else ""
                if text:
                    found.append(text)
            walk(child)
    walk(ET.fromstring(xml_bytes))
    return list(dict.fromkeys(found))


def compare(before: list[str], after: list[str]) -> dict | None:
    """What the later version has that the earlier did not, by heading. None if the headings are the same."""
    old, new = {normal(h) for h in before}, {normal(h) for h in after}
    added = [h for h in after if normal(h) not in old and not ROUTINE.match(normal(h))]
    removed = [h for h in before if normal(h) not in new and not ROUTINE.match(normal(h))]
    if not added:
        return None
    return {"added": added[:LONG_LIST], "removed": removed[:LONG_LIST], "added_total": len(added),
            "replaced": bool(removed) and not {h for h in old & new if not ROUTINE.match(h)}}


def versions_of(bill: ET.Element) -> list[dict]:
    found = []
    for item in bill.findall("textVersions/item"):
        url = next((u.text for u in item.iter("url") if u.text and u.text.endswith(".xml")), None)
        if item.findtext("date") and url:
            found.append({"on": date.fromisoformat(item.findtext("date")[:10]), "type": item.findtext("type"), "url": url})
    return sorted(found, key=lambda v: v["on"])


def summary_of(bill: ET.Element) -> dict | None:
    found = bill.findall("summaries/summary") + bill.findall("summaries/billSummaries/item")
    last = max(found, key=lambda s: s.findtext("actionDate") or "", default=None)
    if last is None or not last.findtext("actionDate"):
        return None
    return {"on": date.fromisoformat(last.findtext("actionDate")[:10]), "stage": last.findtext("actionDesc") or ""}


def described(versions: list[dict], summary: dict) -> dict | None:
    """The version the summary was written from."""
    if summary["stage"].startswith("Introduced"):
        return next((v for v in versions if v["type"].startswith("Introduced")), None)
    return next((v for v in reversed(versions) if v["on"] <= summary["on"]), None)


def voted_on(versions: list[dict], held: date, vote_type: str, passed: bool) -> dict | None:
    """The version put to the vote. A chamber prints the text it passed under
    the day of the vote; a bill that failed is never printed as amended, so
    for those we do not know."""
    if vote_type == "passage":
        that_day = [v for v in versions if v["on"] == held and v["type"].startswith("Engrossed")]
        if that_day:
            return that_day[-1]
        if not passed:
            return None
    return next((v for v in reversed(versions) if v["on"] <= held), None)


def _bill_file(archives: dict, congress: str, number: str) -> ET.Element | None:
    kind, digits = re.fullmatch(r"([a-z]+)(\d+)", number).groups()
    if (congress, kind) not in archives:
        path = sources.CACHE / f"BILLSTATUS-{congress}-{kind}.zip"
        archives[(congress, kind)] = zipfile.ZipFile(path) if path.exists() else None
    archive = archives[(congress, kind)]
    try:
        return ET.fromstring(archive.read(f"BILLSTATUS-{congress}{kind}{digits}.xml")).find("bill") if archive else None
    except KeyError:
        return None


def _get(url: str, name: str) -> bytes | None:
    """A file that never changes once printed, kept after the first time. None if it cannot be had."""
    path = sources.CACHE / name
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        response = requests.get(url, timeout=120, headers=sources.HEADERS)
        if response.status_code == 404:
            return None
        response.raise_for_status()
        path.write_bytes(response.content)
    return path.read_bytes()


def _headings_at(url: str) -> list[str] | None:
    raw = _get(url, f"bill_text/{url.rsplit('/', 1)[1]}")
    try:
        return headings(raw) if raw else None
    except ET.ParseError:
        return None


# ---- the debate ----

def debate_days(bill: ET.Element, chamber: str, held: date) -> set[date]:
    """The days this chamber took the bill up, from the bill's own history."""
    days = {held}
    for action in bill.findall("actions/item"):
        text, on = action.findtext("text") or "", action.findtext("actionDate")
        letter = "H" if chamber == "us_house" else "S"
        if on and re.search(rf"CR {letter}\d", text):
            on = date.fromisoformat(on[:10])
            if held - timedelta(days=DEBATE_WITHIN) <= on <= held:
                days.add(on)
    return days


def record_day(day: date) -> list[dict]:
    """Every item in one day's Record that names a bill and has someone speaking."""
    path = sources.CACHE / "crec" / f"{day}.json"
    if path.exists():
        return json.loads(path.read_text())
    response = requests.get(f"{SITE}/metadata/pkg/CREC-{day}/mods.xml", timeout=300, headers=sources.HEADERS)
    if response.status_code == 404 or b"<mods" not in response.content[:2000]:
        return []                                             # no Record that day, or not printed yet
    found = []
    for item in ET.fromstring(response.content).findall(f"{MODS}relatedItem"):
        extension = item.find(f"{MODS}extension")
        if extension is None:
            continue
        named = sorted({f"{b.get('congress')}/{(b.get('type') or '').lower()}{b.get('number')}"
                        for b in extension.findall(f"{MODS}bill") if b.get("context") in ("HEADERLINE", "FIRSTPARAGRAPH")})
        speakers = [{"bioguide": m.get("bioGuideId"),
                     "said_as": next((n.text for n in m.findall(f"{MODS}name") if n.get("type") == "parsed"), None)}
                    for m in extension.findall(f"{MODS}congMember") if m.get("role") == "SPEAKING" and m.get("bioGuideId")]
        if named and speakers:
            found.append({"granule": extension.findtext(f"{MODS}accessId"), "chamber": extension.findtext(f"{MODS}chamber"),
                          "title": item.findtext(f"{MODS}titleInfo/{MODS}title") or "", "bills": named, "speakers": speakers})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(found))
    return found


def page_url(granule: str) -> str:
    return f"{SITE}/content/pkg/{granule[:15]}/html/{granule}.htm"


def page_text(granule: str) -> str:
    """One debate as plain text: page marks and clock marks out, line breaks joined."""
    raw = _get(page_url(granule), f"crec/{granule}.htm")
    text = html.unescape(re.sub(r"<[^>]+>", "", (raw or b"").decode("utf-8", "replace")))
    text = re.sub(r"\[\[Page [^\]]*\]\]|\{time\}\s*\d+", " ", text)
    return re.sub(r"\s+", " ", re.sub(r"(\w)--\n\s*", r"\1--", text)).strip()


# ---- the stage ----

def run(conn: psycopg.Connection, since_congress: int = 113) -> dict:
    votes = conn.execute(
        """
        select rc.id, rc.chamber, rc.session, rc.held_on, rc.vote_type, coalesce(rc.yeas > rc.nays, false), b.number
        from roll_call rc join bill b on b.id = rc.bill_id
        where rc.chamber in ('us_house', 'us_senate') and b.jurisdiction = 'us'
          and rc.vote_type in ('passage', 'cloture') and rc.session::int >= %s
        """, (since_congress,)).fetchall()
    archives: dict = {}
    pairs, days = {}, {}
    for vote_id, chamber, congress, held, vote_type, passed, number in votes:
        bill = _bill_file(archives, congress, number)
        if bill is None:
            continue
        summary, versions = summary_of(bill), versions_of(bill)
        if summary and summary["on"] < held:
            before, after = described(versions, summary), voted_on(versions, held, vote_type, passed)
            if before and after and before["url"] != after["url"]:
                pairs[vote_id] = (before, after)
        if int(congress) >= DEBATES_SINCE:
            days[vote_id] = (f"{congress}/{number}", "HOUSE" if chamber == "us_house" else "SENATE", debate_days(bill, chamber, held))

    with ThreadPoolExecutor(AT_ONCE) as pool:
        wanted = sorted({v["url"] for pair in pairs.values() for v in pair})
        texts = dict(zip(wanted, pool.map(_headings_at, wanted)))
        dates = sorted({day for _, _, some in days.values() for day in some})
        records = dict(zip(dates, pool.map(record_day, dates)))
        # A sitting that runs past midnight is printed under the day it began, so a vote
        # with no debate on its own days is looked for the day before.
        def debated(name, chamber, some):
            return any(name in item["bills"] and item["chamber"] == chamber for day in some for item in records.get(day, []))
        late = {vote_id: held - timedelta(days=1) for vote_id, _, _, held, *_ in votes
                if vote_id in days and not debated(*days[vote_id])}
        more = sorted(set(late.values()) - records.keys())
        records.update(zip(more, pool.map(record_day, more)))
        for vote_id, day in late.items():
            days[vote_id][2].add(day)

    conn.execute("update roll_call set text_change = null where text_change is not null")
    changed = 0
    for vote_id, (before, after) in pairs.items():
        old, new = texts[before["url"]], texts[after["url"]]
        change = compare(old, new) if old and new else None
        if change:
            conn.execute("update roll_call set text_change = %s where id = %s", (json.dumps({
                "summary_of": before["type"], "voted_on": after["type"], "text_url": after["url"], **change}), vote_id))
            changed += 1

    by_bill = defaultdict(list)
    for day, items in records.items():
        for item in items:
            for name in item["bills"]:
                by_bill[(name, item["chamber"])].append((day, item))
    conn.execute("delete from floor_debate")
    with_debate = 0
    for vote_id, (name, chamber, some) in days.items():
        found = [(day, item) for day, item in by_bill.get((name, chamber), []) if day in some]
        found.sort(key=lambda pair: -len(pair[1]["speakers"]))
        for day, item in found[:3]:
            conn.execute("insert into floor_debate values (%s, %s, %s, %s, %s, %s) on conflict do nothing",
                         (vote_id, item["granule"], day, item["title"], page_url(item["granule"]), json.dumps(item["speakers"])))
        with_debate += bool(found)
    conn.commit()
    return {"votes": len(votes), "summary_older_than_text": len(pairs), "changed_before_vote": changed,
            "days_of_record": len(records), "votes_with_debate": with_debate}
