"""Why members voted the way they did, in their own words.

A reading takes the floor debate before one vote (pipeline/vote_context.py
finds it) and sets out the arguments each side made. Readings are kept in
data/judgments/vote_reasons, one file per Congress, and replayed like every
other judgment. A reading is refused unless every quote is

- in the Congressional Record word for word,
- spoken by the member it names, and
- by someone who cast the vote it is filed under.

An argument is reported as one that members made, never as why any one
person voted: only their own words say that.

    python -m pipeline reasons worklist [--limit N]     votes worth reading next
    python -m pipeline reasons packet KEY               one vote and its debate, ready to read
    python -m pipeline reasons add FILE                 check new readings and save them
"""

import functools
import json
import re
from pathlib import Path

import psycopg

from . import judgments, sources, vote_context, votes

FOLDER = judgments.ROOT / "vote_reasons"
VERSION = "vote-reasons-1"
SIDES = {"yes": "yea", "no": "nay"}
SIDE_LIMIT = 24000            # characters of each side's speeches put in a packet
HEADING = re.compile(r"(?:(?:Mr|Mrs|Ms|Miss|Dr)\. [A-Z][A-Za-zÀ-ÿ'’\-]*[A-Z][A-Za-zÀ-ÿ'’\- ]*?(?: of [A-Z][a-z]+(?: [A-Z][a-z]+)?)?"
                     r"|The (?:SPEAKER|Acting CHAIR|CHAIR|PRESIDING OFFICER|VICE PRESIDENT|ACTING PRESIDENT|CLERK)[A-Za-z ]*)\. ")
LOADED = re.compile(r"\b(sham|scam|radical|extremis[mt]|commonsense|common-sense|so-called|woke|poison pill)\b", re.I)


def vote_key(chamber: str, congress: str, session: int, number: int) -> str:
    return f"{chamber}/{congress}/{session}/{number}"


def find_vote(conn: psycopg.Connection, key: str) -> tuple | None:
    chamber, congress, session, number = key.split("/")
    return conn.execute(
        "select id, bill_id, held_on from roll_call where chamber = %s and session = %s and clerk_session = %s and clerk_number = %s",
        (chamber, congress, int(session), int(number))).fetchone()


def plain(text: str) -> str:
    """Straight quotes and single spaces, so a quote matches however it was typed."""
    text = text.replace("``", '"').replace("''", '"').replace("“", '"').replace("”", '"').replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", " ", text).strip()


def speeches(text: str) -> list[tuple[str, str]]:
    """[(who, what they said)] in order, from one page of the Record."""
    marks = list(HEADING.finditer(text))
    return [(mark.group(0)[:-2], text[mark.end(): marks[i + 1].start() if i + 1 < len(marks) else len(text)].strip())
            for i, mark in enumerate(marks)]


def same_name(heading: str, said_as: str | None) -> bool:
    return bool(said_as) and heading.lower() == said_as.lower().rstrip(".")


@functools.lru_cache(maxsize=4)
def whole_roll(chamber: str, congress: str) -> tuple[dict, dict]:
    """Everyone's votes, not only people on file: ({(session, clerk number): {bioguide: vote}},
    {bioguide: {name, party, state}}). From the same Voteview files as votes.py."""
    prefix = votes.CHAMBERS[chamber][0]
    members = {m["icpsr"]: m for m in votes._csv("members", prefix, int(congress), False)}
    numbers = {r["rollnumber"]: (int(r["session"]), int(r["clerk_rollnumber"]))
               for r in votes._csv("rollcalls", prefix, int(congress), False) if r["session"] and r["clerk_rollnumber"]}
    rolls: dict[tuple[int, int], dict[str, str]] = {}
    for row in votes._csv("votes", prefix, int(congress), False):
        if row["rollnumber"] in numbers and row["icpsr"] in members and row["cast_code"] in votes.CAST:
            rolls.setdefault(numbers[row["rollnumber"]], {})[members[row["icpsr"]]["bioguide_id"]] = votes.CAST[row["cast_code"]]
    current = sources.legislators(current_only=True)
    official = {m["id"]["bioguide"]: m["name"].get("official_full") for m in current}
    party = {"100": "D", "200": "R", "328": "I"}
    people = {}
    for m in members.values():
        last, _, first = m["bioname"].partition(", ")
        people[m["bioguide_id"]] = {"name": official.get(m["bioguide_id"]) or f"{first} {last.title()}",
                                    "party": party.get(m["party_code"], ""), "state": m["state_abbrev"]}
    return rolls, people


def voters(key: str) -> dict[str, dict]:
    """bioguide -> name, party, state and vote, for everyone who voted."""
    chamber, congress, session, number = key.split("/")
    rolls, people = whole_roll(chamber, congress)
    return {who: {**people[who], "vote": vote} for who, vote in rolls.get((int(session), int(number)), {}).items()}


def debates(conn: psycopg.Connection, vote_id: int) -> list[tuple[str, list[dict]]]:
    return conn.execute("select granule, speakers from floor_debate where roll_call_id = %s order by held_on, granule",
                        (vote_id,)).fetchall()


def problems(conn: psycopg.Connection, record: dict) -> list[str]:
    vote = find_vote(conn, record["vote"])
    if vote is None:
        return [f"{record['vote']}: no such vote"]
    found = []
    for name, low, high in (("headline", 10, 110), ("about", 40, 420)):
        text = record.get(name) or ""
        if not low <= len(text) <= high:
            found.append(f"{name}: {low} to {high} characters, has {len(text)}")
        if LOADED.search(text):
            found.append(f"{name}: '{LOADED.search(text).group(0)}' is one side's word")
    cast, pages = voters(record["vote"]), dict(debates(conn, vote[0]))
    if not record.get("yes") and not record.get("no"):
        found.append("no reasons at all")
    for side, vote_word in SIDES.items():
        points = record.get(side) or []
        if len(points) > 4:
            found.append(f"{side}: at most four points")
        for point in points:
            label = f"{side}: {point.get('point', '')[:50]!r}"
            if not 15 <= len(point.get("point") or "") <= 200:
                found.append(f"{label}: a point is one sentence of 15 to 200 characters")
            if LOADED.search(point.get("point") or ""):
                found.append(f"{label}: '{LOADED.search(point['point']).group(0)}' is one side's word; put it in neutral terms")
            if not 1 <= len(point.get("quotes") or []) <= 2:
                found.append(f"{label}: one or two quotes")
            for quote in point.get("quotes") or []:
                who, text, granule = quote.get("bioguide"), plain(quote.get("text") or ""), quote.get("granule")
                if not 40 <= len(text) <= 420:
                    found.append(f"{label}: a quote is 40 to 420 characters, has {len(text)}")
                if who not in cast:
                    found.append(f"{label}: {who} has no vote on file here")
                elif cast[who]["vote"] != vote_word:
                    found.append(f"{label}: {cast[who]['name']} voted {cast[who]['vote']}, not {vote_word}")
                if granule not in pages:
                    found.append(f"{label}: {granule} is not a debate on this vote")
                else:
                    said_as = {s["bioguide"]: s["said_as"] for s in pages[granule]}
                    if not any(same_name(name, said_as.get(who)) and text in plain(said)
                               for name, said in speeches(vote_context.page_text(granule))):
                        found.append(f"{label}: not in {who}'s own speech word for word: {text[:60]!r}")
    return found


# ---- saved readings ----

def quotes(record: dict) -> list[dict]:
    return [quote for side in SIDES for point in record.get(side) or [] for quote in point["quotes"]]


def load() -> dict[str, dict]:
    return {record["vote"]: record for path in sorted(FOLDER.glob("*.jsonl"))
            for record in map(json.loads, filter(str.strip, path.read_text().splitlines()))}


def read(path: Path) -> list[dict]:
    text = path.read_text()
    return json.loads(text) if text.lstrip().startswith("[") else [json.loads(line) for line in text.splitlines() if line.strip()]


def check(conn: psycopg.Connection, path: Path) -> dict:
    records = read(path)
    wrong = {record["vote"]: found for record in records if (found := problems(conn, record))}
    return {"records": len(records), "good": len(records) - len(wrong), "problems": wrong}


def add(conn: psycopg.Connection, path: Path) -> dict:
    new = read(path)
    refused, kept = {}, load()
    for record in new:
        record = {**record, "version": VERSION, "reader": record.get("reader", "in-session")}
        wrong = problems(conn, record)
        if wrong:
            refused[record["vote"]] = wrong
        else:
            cast = voters(record["vote"])
            for quote in quotes(record):          # named here, so a replay needs nothing but this file
                quote.update({field: cast[quote["bioguide"]][field] for field in ("name", "party", "state")})
            kept[record["vote"]] = record
    FOLDER.mkdir(parents=True, exist_ok=True)
    by_congress: dict[str, list[dict]] = {}
    for key in sorted(kept):
        by_congress.setdefault(key.split("/")[1], []).append(kept[key])
    for congress, records in by_congress.items():
        (FOLDER / f"us-{congress}.jsonl").write_text(
            "".join(json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n" for record in records))
    return {"saved": len(new) - len(refused), "refused": refused}


def apply(conn: psycopg.Connection) -> dict:
    """Put each saved reading on its vote, with the people quoted named as they are on file."""
    conn.execute("delete from vote_reason")
    counts = {"saved": 0, "applied": 0, "vote_not_on_file": []}
    on_file = dict(conn.execute("select value, person_id from person_external_id where scheme = 'bioguide'"))
    for key, record in load().items():
        counts["saved"] += 1
        vote = find_vote(conn, key)
        if vote is None:
            counts["vote_not_on_file"].append(key)
            continue
        reading = {"headline": record["headline"], "about": record["about"], "see_also": record.get("see_also") or []}
        for side in SIDES:
            reading[side] = [{"point": point["point"], "quotes": [
                {"text": quote["text"], "url": vote_context.page_url(quote["granule"]), "id": on_file.get(quote["bioguide"]),
                 "name": quote["name"], "party": quote["party"], "state": quote["state"]}
                for quote in point["quotes"]]} for point in record.get(side) or []]
        conn.execute("insert into vote_reason values (%s, %s)", (vote[0], json.dumps(reading)))
        counts["applied"] += 1
    conn.commit()
    return counts


# ---- for whoever reads next ----

def worklist(conn: psycopg.Connection, limit: int = 40) -> list[dict]:
    """Contested votes with a debate on file and no reading: the parties on
    opposite sides, changed bills and long debates first, one vote per bill and chamber."""
    done, seen, found = load(), set(), []
    for chamber, congress, session, number, bill, title, held, changed, people, yeas, nays in conn.execute(
            """
            select rc.chamber, rc.session, rc.clerk_session, rc.clerk_number, b.number, coalesce(rc.as_voted->>'title', b.title), rc.held_on, rc.text_change is not null,
                   (select sum(jsonb_array_length(d.speakers)) from floor_debate d where d.roll_call_id = rc.id) people, rc.yeas, rc.nays
            from roll_call rc join bill b on b.id = rc.bill_id
            where rc.vote_type in ('passage', 'cloture') and rc.clerk_number is not null
              and exists (select 1 from floor_debate d where d.roll_call_id = rc.id)
              and ((party_split#>>'{DEM,yea}')::int > (party_split#>>'{DEM,nay}')::int)
                  <> ((party_split#>>'{REP,yea}')::int > (party_split#>>'{REP,nay}')::int)
            order by rc.session::int desc, (rc.text_change is not null)::int * 8 + least(
                (select sum(jsonb_array_length(d.speakers)) from floor_debate d where d.roll_call_id = rc.id), 30) desc, rc.held_on desc
            """):
        key = vote_key(chamber, congress, session, number)
        if key in done or (chamber, congress, bill) in seen:
            continue
        seen.add((chamber, congress, bill))
        found.append({"vote": key, "bill": bill, "title": title, "held": held.isoformat(), "result": f"{yeas}-{nays}",
                      "speakers": people, "changed": changed})
    return found[:limit]


BRIEF = """\
HOW TO READ A VOTE
Write one JSON record per vote:
{"vote": KEY, "headline": ..., "about": ...,
 "yes": [{"point": ..., "quotes": [{"bioguide": ..., "text": ..., "granule": ...}]}], "no": [same shape]}
- headline (10-110 characters): the one thing the title and a yes or no do not tell a reader: what was attached,
  what was left out, or what the argument was really about. No party names, no verdict.
- about (40-420 characters): what this version of the bill did, plainly, including anything attached to it that is
  unrelated to its title, and how it differed from an earlier version if the debate says so.
- yes / no: up to three arguments each, the ones made most often by members who voted that way. A side with nobody
  in the debate gets an empty list. Each point is one plain sentence (15-200 characters) giving the argument as that
  side would state it, in neutral words. Do not say it is true or false. Give both sides the same care and length.
- If a member crossed their party and said why, include that reason.
- quotes: one per point (two at most), 40-420 characters, copied character for character from that member's own
  speech in the packet, a full sentence that carries the argument by itself. Never a quote in which they read out
  someone else's words. Prefer reasons over insults: no attacks on a person or a party.
- Say only what the packet supports. Nothing from memory. American spelling, everyday words.
"""


SPEECH_LIMIT = 6000           # a long speech is cut, so that others on its side are heard
BILL_TEXT = re.compile(r"\b(?:the )?text of the (?:bill|amendment|joint resolution|concurrent resolution|Senate amendment|House amendment)[^.]{0,160}?(?:is|are|reads?) as follows|Be it enacted by the Senate|SECTION 1\. ", re.I)


def packet(conn: psycopg.Connection, key: str) -> str:
    vote_id, bill_id, held = find_vote(conn, key)
    title, summary, question, yeas, nays, split, change = conn.execute(
        "select coalesce(rc.as_voted->>'title', b.title), case when rc.as_voted is null then b.summary else rc.as_voted->>'summary' end, rc.question, rc.yeas, rc.nays, rc.party_split, rc.text_change "
        "from roll_call rc join bill b on b.id = rc.bill_id where rc.id = %s", (vote_id,)).fetchone()
    cast, left = voters(key), dict.fromkeys(SIDES.values(), SIDE_LIMIT)
    lines = [f"VOTE {key}  {held}  {question}  {yeas}-{nays}", f"BILL {title}", f"BY PARTY {json.dumps(split)}",
             f"OFFICIAL SUMMARY {plain(summary or 'none')[:1800]}"]
    if change:
        lines.append(f"CHANGED AFTER THAT SUMMARY ({change['summary_of']} -> {change['voted_on']}); sections added: {change['added'][:15]}")
    for granule, speakers in debates(conn, vote_id):
        for heading, said in speeches(vote_context.page_text(granule)):
            said = BILL_TEXT.split(said)[0][:SPEECH_LIMIT]         # not the bill read into the record
            who = next((s["bioguide"] for s in speakers if same_name(heading, s["said_as"])), None)
            side = cast.get(who, {}).get("vote")
            if side not in left or len(said) < 250 or left[side] <= 0:
                continue
            person = cast[who]
            lines.append(f"\n### {who} | {person['name']} {person['party']}-{person['state']} | voted {side} | {granule}\n{said[:left[side]]}")
            left[side] -= len(said)
    return "\n".join(lines)
