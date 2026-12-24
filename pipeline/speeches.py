"""Positions members of Congress took in their own words on the floor.

The Congressional Record prints what every member said and marks who said it.
For each member this finds their speeches, drops tributes and anything they
only had printed (articles, letters, bill text), and picks the paragraphs that
use the words of one of our issues and take a side. Two readers place each
paragraph without being told who said it, the second with every scale reversed.
A quote counts only when it is word for word in that paragraph and both readers
placed it within a step of each other.

    python -m pipeline speeches export --dir DIR --parts 12 --office us_senate
    python -m pipeline speeches save --dir DIR

People who may run for president come first, then senators, then the House;
anyone already read through the newest issues is left out. Saved readings are
in data/judgments/stated/floor_speeches.json. Pages of the Record never change
once printed, so each is fetched once.
"""

import hashlib
import html
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import psycopg
import requests
import yaml

from engine import bank as bank_module

from . import judgments, sources, vote_context
from .articles import NEXT_CYCLE
from .issue_readings import rounds
from .stated import agreeing, missing_quotes
from .vote_context import MODS, SITE
from .vote_reasons import BILL_TEXT, HEADING, same_name

SAVED = judgments.ROOT / "stated" / "floor_speeches.json"
OFFICES = ("us_senate", "us_house")
SINCE = date(2025, 1, 3)        # the Congress sitting now
PAGES_EACH = 80                 # newest pages of the Record read for one person
PER_AXIS = 2                    # paragraphs on one issue given to the readers
CHARACTERS_EACH = 16_000        # for one person
SHORTEST, LONGEST = 200, 1_400  # characters of one passage
AT_ONCE = 6

# Pages where nobody argues for anything: tributes and housekeeping.
SKIP = re.compile(
    r"\b(honou?ring|recogni[zt]\w+|congratulat\w+|celebrat\w+|remember\w+|tribute|commemorat\w+|in memory|legacy|birthday|retirement of|"
    r"anniversary|welcom\w+|commending|personal explanation|adjournment|orders? (for|of)|cloture|calendar|morning business|"
    r"arms sales notification|vote on|quorum|authority for committees|appointments?|messages? from|leave of absence|"
    r"hour of meeting|removal of name|prayer|pledge of allegiance|swearing in|legislative session|executive session\)?$|"
    r"measures? (read|placed)|petitions|reports? of committees|additional cosponsors|recess|the journal|constitutional authority)\b", re.I)
STANCE = re.compile(
    r"\b(I|we|Congress|the Senate|the House)\b[^.;]{0,60}\b(support|oppose|believe|urge|must|should|need to|cannot|can't|reject|"
    r"introduced|cosponsor\w*|voted|will vote|fight\w*|refuse|call on|demand|want to|proud to)\b", re.I)
# After these words comes something printed, not said.
PRINTED = re.compile(r"ordered to be printed in the Record|the material follows|follows?:\s*$|as follows:", re.I)

CHAIR = re.compile(r"The (?:SPEAKER|Acting CHAIR|CHAIR|PRESIDING OFFICER|VICE PRESIDENT|ACTING PRESIDENT|CLERK)\b")

GUIDE = """\
You read short passages that members of Congress spoke on the floor, for a \
nonpartisan voter guide, and mark where the speaker stands on the issues \
listed below. A wrong or slanted placement misrepresents a real person, so \
accuracy matters more than coverage. Leaving a passage out costs little, and \
most passages will give nothing.

You are not told who is speaking. Do not guess who it is or which party they \
belong to, and do not use anything you may remember. Work only from the words.

A sentence counts when the speaker states their OWN position on what policy \
should be. These do not count:
- criticism of a person, a party or an administration that does not say what policy the speaker wants
- facts, figures and stories without a position
- someone else's view that the speaker is quoting or describing
- irony, or saying what the other side supposedly wants
- one narrow case, when the issue's wording is about the general rule
- a topic in common with an issue without a direction on it

For each, pick the issue and the position (1 to 5) whose wording fits best. \
A modest step is a 2 or a 4; keep 1 and 5 for positions that go as far as that \
wording says. Confidence: high when the sentence states it plainly and maps \
directly onto the issue; medium when it takes one step of inference; leave out \
anything weaker.

The quote must be copied character for character from the passage: one whole \
sentence, or an unbroken part of it that makes sense by itself to someone who \
has not read the rest. It is checked by machine, and a quote that is not in the \
passage is thrown out. One quote for one issue in one passage.

Answer with one JSON object a line, and nothing for a passage that takes no position:
{"id": "<the id above the passage>", "axis_id": "<issue id>", "position": <1-5>, "confidence": "high" or "medium", "quote": "<copied text>"}

The issues. The numbering of positions is arbitrary and means nothing beyond \
this list.
"""


def guide(flipped: bool, start: str = GUIDE) -> str:
    lines = [start]
    for axis in bank_module.load().axes.values():
        lines.append(f"\n{axis.id}: {axis.name}")
        lines.extend(f"  {n}. {text}" for n, text in enumerate(axis.anchors[::-1] if flipped else axis.anchors, start=1))
    return "\n".join(lines) + "\n"


def saved() -> dict:
    return json.loads(SAVED.read_text()) if SAVED.exists() else {
        "note": "What members of Congress said on the floor, from the Congressional Record. Two readings of each passage, speaker not named.",
        "fetched_on": date.today().isoformat(), "items": [], "pages": {}, "read_through": {}}


# ---- finding what someone said ----

def day_index(day: date) -> list[dict]:
    """Every page of one day's Record worth opening, with who spoke on it."""
    path = sources.CACHE / "crec_index" / f"{day}.json"
    if path.exists():
        return json.loads(path.read_text())
    response = requests.get(f"{SITE}/metadata/pkg/CREC-{day}/mods.xml", timeout=300, headers=sources.HEADERS)
    printed = response.status_code == 200 and b"<mods" in response.content[:2000]
    if not printed and response.status_code not in (200, 404):
        response.raise_for_status()
    found = []
    for item in ET.fromstring(response.content).findall(f"{MODS}relatedItem") if printed else []:
        extension = item.find(f"{MODS}extension")
        title = item.findtext(f"{MODS}titleInfo/{MODS}title") or ""
        if extension is None or SKIP.search(title):
            continue
        speakers = {m.get("bioGuideId"): next((n.text for n in m.findall(f"{MODS}name") if n.get("type") == "parsed"), None)
                    for m in extension.findall(f"{MODS}congMember") if m.get("role") == "SPEAKING" and m.get("bioGuideId")}
        if speakers:
            found.append({"granule": extension.findtext(f"{MODS}accessId"), "day": day.isoformat(), "title": title, "speakers": speakers})
    if printed or day < date.today() - timedelta(days=30):          # a recent day may only be late
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(found))
    return found


def paragraphs(page: str) -> list[str]:
    """A page of the Record as paragraphs. Each starts two spaces in; quoted matter and headings sit elsewhere."""
    text = html.unescape(re.sub(r"<[^>]+>", "", page))
    text = re.sub(r"\n*\[\[Page [^\]]*\]\]\n*", "\n", text)
    text = re.sub(r"\{time\}\s*\d+", "", text)
    blocks = re.split(r"\n(?=  \S)|\n\s*\n", text)
    joined = [re.sub(r"\s+", " ", re.sub(r"(\w-?-)\n\s*", r"\1", block)).strip() for block in blocks if block.startswith("  ") and block[2:3].strip()]
    return [re.sub(r"``|''", '"', block) for block in joined]


def said_by(page: str, said_as: str | None) -> list[list[str]]:
    """What one person said on a page: a list of turns, each a list of paragraphs, without what they had printed."""
    turns: list[list[str]] = []
    speaking = printing = False
    for block in paragraphs(page):
        heading = HEADING.match(block)
        if heading:
            speaking, printing = same_name(heading.group(0)[:-2], said_as), False
            block = block[heading.end():]
            if speaking:
                turns.append([])
        elif CHAIR.match(block):
            speaking = False
        if not speaking or printing:
            continue
        if BILL_TEXT.search(block) or PRINTED.search(block):
            printing = True
            continue
        turns[-1].append(block)
    return [turn for turn in turns if turn]


# Words members say for an issue that its search words leave out, and search words too common in a speech to mean anything.
ALSO = {
    "econ_top_tax": ["tax cuts?", "tax breaks?", "millionaires", "the wealthy", "wealthiest"], "econ_spending": ["federal spending", "wasteful spending"],
    "econ_trade": ["tariffs?", "trade war", "trade deal"], "econ_labor": ["unions?", "collective bargaining", "overtime"], "econ_tips": ["no tax on tips"],
    "econ_debt": ["national debt", "balanced budget"], "econ_crypto": ["crypto"], "health_coverage": ["universal health", "health insurance", "single.payer"],
    "health_drug_prices": ["drug prices", "prescription drugs?", "drug companies"], "health_medicaid": ["Medicaid"], "health_aca": ["Affordable Care Act", "enhanced tax credits"],
    "health_vaccines": ["vaccines?", "vaccination"], "health_mental": ["mental health", "substance use"], "health_bills": ["medical debt"],
    "imm_enforcement": ["mass deportations?", "Immigration and Customs Enforcement", "removals?"], "imm_legal_levels": ["legal immigration"],
    "imm_status": ["undocumented", "illegal aliens", "pathway to citizenship", "birthright"], "imm_asylum": ["asylum"], "repro_legality": ["abortions?", "unborn", "reproductive"],
    "repro_access": ["IVF", "contracepti\\w+"], "guns_purchase": ["gun violence", "Second Amendment", "gun owners"], "guns_redflag": ["red flag"], "energy_fossil": ["natural gas", "energy dominance", "LNG"],
    "energy_clean": ["clean energy", "renewable"], "energy_nuclear": ["nuclear (?:power|energy)"], "energy_cars": ["electric vehicles?"], "energy_pollution": ["clean air", "clean water", "pollut\\w+"],
    "edu_choice": ["school choice"], "edu_meals": ["school meals?", "school lunch\\w*"], "foreign_ukraine": ["Ukrain\\w+", "Putin"], "foreign_israel": ["Israel\\w*", "Hamas"], "foreign_iran": ["Iran\\w*"],
    "foreign_china": ["Chinese Communist Party", "CCP"], "foreign_aid": ["foreign aid", "foreign assistance"], "foreign_taiwan": ["Taiwan\\w*"], "foreign_defense": ["defense spending", "national defense"],
    "foreign_war": ["authorize force", "declare war", "declaration of war"], "justice_policing": ["law enforcement", "police"], "justice_drugs": ["marijuana"], "justice_fentanyl": ["fentanyl"],
    "rights_trans": ["transgender", "biological"], "rights_religion": ["religious liberty", "faith"], "rights_workplace": ["equal pay"], "rights_tribes": ["Tribal", "Tribes"],
    "gov_voting": ["voting rights", "right to vote", "SAVE Act", "proof of citizenship", "voter registration"], "gov_money": ["Citizens United"], "gov_executive": ["separation of powers", "power of the purse", "impound\\w*", "Executive orders?"],
    "gov_filibuster": ["filibuster"], "gov_courts": ["Supreme Court"], "gov_stocks": ["stock trading", "trading stocks?", "individual stocks"], "gov_terms": ["term limits"], "gov_workers": ["Federal (?:workers|employees|workforce)"],
    "gov_statehood": ["statehood"], "gov_electoral": ["electoral college"], "tech_ai": ["artificial intelligence"], "tech_privacy": ["privacy", "warrant"], "tech_kids": ["kids online", "children online"],
    "safety_retirement": ["Social Security"], "safety_medicare": ["Medicare"], "safety_family": ["paid family"], "safety_childcare": ["childcare", "child care"], "safety_disability": ["disabilit\\w+"],
    "safety_housing": ["affordable homes?", "housing"], "housing_homeless": ["homeless\\w*"], "housing_investors": ["corporate landlords", "institutional investors"], "infra_transit": ["Amtrak", "infrastructure"],
    "infra_disasters": ["disaster (?:relief|aid|assistance)"], "land_public": ["public lands?"], "land_wildlife": ["endangered species"], "vets_care": ["veterans"], "tech_datacenters": ["data centers?"],
}
COMMON = {"prices", "workers", "states", "war", "ban", "weeks", "history", "race", "pacific", "elections", "treatment", "therapy", "vehicles", "phones", "maps", "jail",
          "release", "crime", "medicine", "insurance", "china", "allies", "border", "wall", "manufacturers", "judges", "liability", "sovereignty", "reservations", "territories",
          "shelters", "seniors", "vision", "hearing", "dental", "regulations", "testing", "parents", "lunch", "breakfast", "rent", "rentals", "bridges", "floods", "wind",
          "national security", "pentagon", "prison", "drought", "teachers", "subsidies", "sanctions", "medicaid", "welfare", "wall street", "farmers", "agriculture"}


def words_of() -> dict[str, re.Pattern]:
    """issue -> its own words, from its search words in data/axes.yaml and ALSO. Capitals (ICE, EV) must be capitals."""
    found = {}
    for topic in yaml.safe_load((bank_module.DATA / "axes.yaml").read_text())["topics"]:
        for axis in topic["axes"]:
            tags = [str(tag) for tag in axis.get("tags") or [] if str(tag).lower() not in COMMON]
            exact = [re.escape(tag) for tag in tags if tag.isupper()]
            loose = [re.escape(tag) for tag in tags if not tag.isupper()] + ALSO.get(axis["id"], [])
            parts = [f"(?i:{'|'.join(loose)})"] * bool(loose) + exact
            if parts:
                found[axis["id"]] = re.compile(rf"\b(?:{'|'.join(parts)})\b")
    return found


def pick(turns: list[tuple[str, str, list[str]]], words: dict[str, re.Pattern]) -> list[dict]:
    """The paragraphs to have read: the plainest few for each issue, spread over issues before any gets a second."""
    by_axis: dict[str, list[tuple]] = defaultdict(list)
    for granule, day, turn in turns:
        for n, block in enumerate(turn):
            if not STANCE.search(block):
                continue
            # a short paragraph leans on the one before it
            text = block if len(block) >= 500 or n == 0 or len(turn[n - 1]) + len(block) > LONGEST else f"{turn[n - 1]} {block}"
            if not SHORTEST <= len(text) <= LONGEST * 2:
                continue
            stances = len(STANCE.findall(block))
            for axis_id, pattern in words.items():
                hits = {hit.lower() for hit in pattern.findall(text)}
                if hits:
                    by_axis[axis_id].append((len(hits) * 2 + min(stances, 3), day, granule, text[:LONGEST].rsplit(". ", 1)[0] + "." if len(text) > LONGEST else text))
    chosen: dict[str, dict] = {}
    room = CHARACTERS_EACH
    for place in range(PER_AXIS):
        for axis_id in sorted(by_axis, key=lambda a: -max(by_axis[a])[0]):
            ranked = sorted(by_axis[axis_id], reverse=True)
            if place >= len(ranked):
                continue
            _, day, granule, text = ranked[place]
            if text in chosen or len(text) > room:
                continue
            chosen[text] = {"granule": granule, "day": day, "text": text}
            room -= len(text)
    return list(chosen.values())


# ---- the worksheets ----

def waiting(conn: psycopg.Connection, office: str | None) -> list[tuple[int, str, str]]:
    """(person, bioguide, name) for sitting members not yet read, possible presidents first."""
    data, newest = saved(), max(rounds().values())
    rows = conn.execute(
        "select p.id, x.value, coalesce(p.display_name, p.full_name) from person p "
        "join person_external_id x on x.person_id = p.id and x.scheme = 'bioguide' "
        "join office_term t on t.person_id = p.id and t.office = any(%s) "
        "  and t.start_date <= current_date and coalesce(t.end_date, 'infinity') > current_date "
        "order by not exists (select 1 from race_candidate rc join race r on r.id = rc.race_id "
        "  where rc.person_id = p.id and r.office = 'us_president' and r.cycle = %s), t.office desc, p.id",
        ([office] if office else list(OFFICES), NEXT_CYCLE)).fetchall()
    return [row for row in dict.fromkeys(rows) if data["read_through"].get(f"bioguide:{row[1]}", 0) < newest]


def export(conn: psycopg.Connection, folder: Path, parts: int, office: str | None = None, limit: int | None = None) -> dict:
    folder.mkdir(parents=True, exist_ok=True)
    people = waiting(conn, office)[:limit]
    conn.rollback()                               # the downloads take a while: do not hold a transaction open
    days = [SINCE + timedelta(days=n) for n in range((date.today() - SINCE).days)]
    with ThreadPoolExecutor(AT_ONCE) as pool:
        index = [entry for found in pool.map(day_index, days) for entry in found]
        spoke = defaultdict(list)
        for entry in reversed(index):                                   # newest first
            for bioguide in entry["speakers"]:
                spoke[bioguide].append(entry)
        opened = {bioguide: spoke[bioguide][:PAGES_EACH] for _, bioguide, _ in people}
        wanted = sorted({entry["granule"] for entries in opened.values() for entry in entries})
        pages = dict(zip(wanted, pool.map(lambda g: (vote_context._get(vote_context.page_url(g), f"crec/{g}.htm") or b"").decode("utf-8", "replace"), wanted)))
    words, passages, silent = words_of(), [], []
    for person_id, bioguide, name in people:
        turns = [(entry["granule"], entry["day"], turn) for entry in opened[bioguide]
                 for turn in said_by(pages[entry["granule"]], entry["speakers"][bioguide])]
        chosen = pick(turns, words)
        if not chosen:
            silent.append(name)
        passages += [{"bioguide": bioguide, "name": name, **passage} for passage in chosen]
    # numbered in an order that says nothing about who is speaking
    passages.sort(key=lambda passage: hashlib.sha256(passage["text"].encode()).hexdigest())
    passages = [{"id": f"s{n:05d}", **passage} for n, passage in enumerate(passages, start=1)]
    size = -(-len(passages) // max(1, parts))
    sheets = [passages[start:start + size] for start in range(0, len(passages), size)] if passages else []
    for n, sheet in enumerate(sheets, start=1):
        (folder / f"passages-{n:02d}.txt").write_text("\n\n".join(f"#### {p['id']}\n{p['text']}" for p in sheet) + "\n")
    (folder / "index.json").write_text(json.dumps({"people": [row[1] for row in people], "passages": passages}))
    for name, flipped in (("plain", False), ("flipped", True)):
        (folder / f"guide-{name}.txt").write_text(guide(flipped))
    return {"people": len(people), "pages_opened": len(wanted), "passages": len(passages), "parts": len(sheets),
            "characters": sum(len(p["text"]) for p in passages), "nothing_to_read": len(silent), "folder": str(folder)}


def _answers(files: list[Path], passages: dict[str, dict], flipped: bool, problems: list[str]) -> list[dict]:
    bank, items = bank_module.load(), {}
    for path in files:
        for number, line in enumerate(path.read_text().splitlines(), start=1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
                passage, position = passages[item["id"]], item["position"]
                assert item["axis_id"] in bank.axes and position in (1, 2, 3, 4, 5)
                assert item["confidence"] in ("high", "medium") and item["quote"].strip()
            except (ValueError, KeyError, TypeError, AssertionError) as error:
                problems.append(f"{path.name}:{number}: {error!r}")
                continue
            # agreement is asked of one passage, so the passage stands in for the person until then
            items.setdefault((passage["id"], item["axis_id"]), {
                "person_id": passage["id"], "url": passage["id"], "axis_id": item["axis_id"],
                "position": 6 - position if flipped else position, "confidence": item["confidence"], "quote": item["quote"].strip()})
    return list(items.values())


def both_readings(folder: Path, passages: dict[str, dict]) -> tuple[list[dict], list[dict], list[str]]:
    """What each of the two readers wrote, and any lines that could not be used."""
    sheets = sorted(folder.glob("passages-*.txt"))
    files = {name: [folder / f"answers-{name}-{sheet.stem.split('-')[1]}.jsonl" for sheet in sheets] for name in ("plain", "flipped")}
    absent = [path.name for paths in files.values() for path in paths if not path.exists()]
    if absent:
        raise SystemExit(f"readings still to come: {absent}")
    problems: list[str] = []
    return _answers(files["plain"], passages, False, problems), _answers(files["flipped"], passages, True, problems), problems


def save(conn: psycopg.Connection, folder: Path) -> dict:
    """Adds the people read to those saved before. Someone read again has their old items replaced."""
    index = json.loads((folder / "index.json").read_text())
    passages = {passage["id"]: passage for passage in index["passages"]}
    first, second, problems = both_readings(folder, passages)
    off_page = missing_quotes(first, {key: passage["text"] for key, passage in passages.items()})
    both = agreeing([item for item in first if item not in off_page], second)
    kept, texts = [], defaultdict(set)
    for item in both:
        passage = passages[item["url"]]
        url = vote_context.page_url(passage["granule"])
        texts[url].add(passage["text"])
        kept.append({"person": f"bioguide:{passage['bioguide']}", "axis_id": item["axis_id"], "position": item["position"],
                     "confidence": item["confidence"], "quote": item["quote"], "url": url, "said_on": passage["day"]})
    data, newest = saved(), max(rounds().values())
    again = {f"bioguide:{bioguide}" for bioguide in index["people"]}
    data["items"] = [item for item in data["items"] if item["person"] not in again] + sorted(
        kept, key=lambda item: (item["person"], item["axis_id"], item["said_on"], item["quote"]))
    used = {item["url"] for item in data["items"]}
    pages = {url: set(body.split("\n\n")) for url, body in data["pages"].items()}
    for url, some in texts.items():
        pages[url] = pages.get(url, set()) | some
    data["pages"] = {url: "\n\n".join(sorted(pages[url])) for url in sorted(used)}
    data["read_through"] = dict(sorted({**data["read_through"], **{key: newest for key in again}}.items()))
    data["fetched_on"] = date.today().isoformat()
    SAVED.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    return {"reader_one": len(first), "reader_two": len(second), "quotes_not_in_passage": len(off_page), "kept": len(kept),
            "people_with_positions": len({item["person"] for item in kept}),
            "issues": len(Counter(item["axis_id"] for item in kept)), "problems": problems[:20], **judgments.apply_stated(conn)}
