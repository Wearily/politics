"""Stage B, votes: load roll calls and how each rostered person voted.

Source is Voteview, which publishes every House and Senate roll call with
members identified by Bioguide id. For each chamber and Congress in which a
rostered person served, this loads every roll call (so party splits are
complete) and the votes of rostered people only.

Reading what a vote means for an axis is a later stage. This one records what
happened: the question, its type, the totals, the party split and whether each
person broke with their party.

Safe to re-run.
"""

import csv
import io
import json
from collections import defaultdict
from datetime import date

import psycopg

from . import sources

VOTEVIEW = "https://voteview.com/static/data/out"
CHAMBERS = {"us_senate": ("S", "Senate"), "us_house": ("H", "House")}
PARTIES = {"100": "DEM", "200": "REP", "328": "IND"}
CAST = {"1": "yea", "2": "yea", "3": "yea", "4": "nay", "5": "nay", "6": "nay",
        "7": "present", "8": "present", "9": "absent"}

PROCEDURAL_WORDS = ("table", "proceed", "recommit", "commit", "discharge", "adjourn", "reconsider",
                    "previous question", "point of order", "decision of the chair", "refer",
                    "instruct", "consideration", "appeal")
PASSAGE_WORDS = ("on passage", "passage,", "on the joint resolution", "on the concurrent resolution",
                 "on the resolution", "suspend the rules and pass", "suspend the rules and agree",
                 "suspend the rules and concur", "conference report", "motion to concur",
                 "overriding the veto", "on the bill")


def congress_of(day: date) -> int:
    """The Congress sitting on a date. Each starts on 3 January of an odd year."""
    year = day.year - 1 if (day.month, day.day) < (1, 3) else day.year
    return (year - 1789) // 2 + 1


def classify(question: str, bill_number: str) -> str:
    """Sort a roll call into the vote types of roll_call.vote_type."""
    q = question.lower()
    if bill_number.upper().startswith("PN") or "nomination" in q:
        return "nomination"
    if "cloture" in q:
        return "cloture"
    if any(word in q for word in PROCEDURAL_WORDS):
        return "procedural"
    if "amendment" in q and "concur" not in q:
        return "amendment"
    if any(word in q for word in PASSAGE_WORDS):
        return "passage"
    # e.g. House "On Agreeing to the Resolution", which is sometimes a rule for
    # debate and sometimes a real measure; not safe to guess from the text.
    return "other"


def official_url(chamber: str, congress: int, held_on: date, session: str, clerk_number: str) -> str | None:
    if not clerk_number:
        return None
    if chamber == "us_senate":
        return (f"https://www.senate.gov/legislative/LIS/roll_call_votes/"
                f"vote{congress}{session}/vote_{congress}_{session}_{int(clerk_number):05d}.htm")
    return f"https://clerk.house.gov/Votes/{held_on.year}{clerk_number}"


def party_majorities(cast_rows: list[dict], member_party: dict[str, str]) -> dict[int, dict]:
    """rollnumber -> {party: {"yea": n, "nay": n}} over every member."""
    split = defaultdict(lambda: defaultdict(lambda: {"yea": 0, "nay": 0}))
    for row in cast_rows:
        vote = CAST.get(row["cast_code"])
        party = member_party.get(row["icpsr"])
        if vote in ("yea", "nay") and party:
            split[int(row["rollnumber"])][party][vote] += 1
    return split


def broke_with_party(vote: str, party_counts: dict | None) -> bool | None:
    """True when a yea/nay went against the majority of the voter's own party.
    None when it cannot be said: no vote, no party, or the party split evenly."""
    if vote not in ("yea", "nay") or not party_counts:
        return None
    if party_counts["yea"] == party_counts["nay"]:
        return None
    majority = "yea" if party_counts["yea"] > party_counts["nay"] else "nay"
    return vote != majority


ID_COLUMNS = ("icpsr", "rollnumber", "cast_code", "party_code", "session", "clerk_rollnumber")


def clean_ids(row: dict) -> dict:
    """Some Voteview files write whole numbers as "14009.0". Ids are compared
    as text across files, so strip that everywhere."""
    for column in ID_COLUMNS:
        value = row.get(column)
        if value and value.endswith(".0"):
            row[column] = value[:-2]
    return row


def _csv(kind: str, prefix: str, congress: int, refresh: bool) -> list[dict]:
    name = f"{prefix}{congress:03d}_{kind}.csv"
    path = sources.fetch(f"{VOTEVIEW}/{kind}/{name}", f"voteview_{name}", refresh)
    return [clean_ids(row) for row in csv.DictReader(io.StringIO(path.read_text()))]


def served(conn: psycopg.Connection, since_congress: int) -> dict[tuple[str, int], set[int]]:
    """(office, congress) -> ids of rostered people who served then."""
    today = date.today()
    result = defaultdict(set)
    rows = conn.execute(
        "select person_id, office, start_date, coalesce(end_date, current_date) "
        "from office_term where office in ('us_senate', 'us_house')")
    for person_id, office, start, end in rows:
        last = congress_of(min(end, today))
        # a term ending on 3 January belongs to the Congress before
        if (end.month, end.day) == (1, 3) and end <= today:
            last = congress_of(end) - 1
        for congress in range(max(congress_of(start), since_congress), last + 1):
            result[(office, congress)].add(person_id)
    return result


def load_congress(conn: psycopg.Connection, office: str, congress: int,
                  people: dict[str, int], refresh: bool) -> dict:
    """Load one chamber for one Congress. people maps bioguide -> person id."""
    prefix, _ = CHAMBERS[office]
    members = _csv("members", prefix, congress, refresh)
    rollcalls = _csv("rollcalls", prefix, congress, refresh)
    cast_rows = _csv("votes", prefix, congress, refresh)

    member_party = {m["icpsr"]: PARTIES.get(m["party_code"], m["party_code"]) for m in members}
    ours = {m["icpsr"]: people[m["bioguide_id"]] for m in members if m["bioguide_id"] in people}
    split = party_majorities(cast_rows, member_party)

    for m in members:
        if m["icpsr"] in ours:
            for measure in ("nominate_dim1", "nominate_dim2"):
                if m[measure]:
                    conn.execute(
                        "insert into external_score (person_id, source, measure, period, value) "
                        "values (%s, 'voteview', %s, %s, %s) on conflict "
                        "(person_id, source, measure, period) do update set value = excluded.value",
                        (ours[m["icpsr"]], measure, str(congress), m[measure]))

    roll_ids = {}
    for rc in rollcalls:
        held_on = date.fromisoformat(rc["date"])
        number = rc["bill_number"].strip()
        bill_id = None
        if number and not number.upper().startswith("PN"):
            bill_id = conn.execute(
                "insert into bill (jurisdiction, session, number) values ('us', %s, %s) "
                "on conflict (jurisdiction, session, number) do update set number = excluded.number "
                "returning id", (str(congress), number.lower())).fetchone()[0]
        roll_ids[rc["rollnumber"]] = conn.execute(
            """
            insert into roll_call (chamber, session, number, held_on, bill_id, question, vote_type,
                                   yeas, nays, party_split, result, source_url, description,
                                   majority_requirement, clerk_session, clerk_number)
            values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            on conflict (chamber, session, number) do update set
                held_on = excluded.held_on, bill_id = excluded.bill_id, question = excluded.question,
                vote_type = excluded.vote_type, yeas = excluded.yeas, nays = excluded.nays,
                party_split = excluded.party_split, result = excluded.result,
                source_url = excluded.source_url, description = excluded.description,
                majority_requirement = excluded.majority_requirement,
                clerk_session = excluded.clerk_session, clerk_number = excluded.clerk_number
            returning id
            """,
            (office, str(congress), int(rc["rollnumber"]), held_on, bill_id,
             rc["vote_question"] or "(not recorded)", classify(rc["vote_question"], number),
             int(rc["yea_count"] or 0), int(rc["nay_count"] or 0),
             json.dumps(split.get(int(rc["rollnumber"]), {})), rc["vote_result"] or None,
             official_url(office, congress, held_on, rc["session"], rc["clerk_rollnumber"]),
             (rc["dtl_desc"] or rc["vote_desc"]) or None, rc["majority_requirement"] or None,
             int(rc["session"]) if rc["session"] else None,
             int(rc["clerk_rollnumber"]) if rc["clerk_rollnumber"] else None),
        ).fetchone()[0]

    votes = []
    for row in cast_rows:
        vote = CAST.get(row["cast_code"])
        if row["icpsr"] in ours and vote and row["rollnumber"] in roll_ids:
            party = member_party.get(row["icpsr"])
            counts = split.get(int(row["rollnumber"]), {}).get(party)
            votes.append((roll_ids[row["rollnumber"]], ours[row["icpsr"]], vote,
                          broke_with_party(vote, counts)))
    with conn.cursor() as cur:
        cur.executemany(
            "insert into vote_cast (roll_call_id, person_id, vote, broke_with_party) "
            "values (%s, %s, %s, %s) on conflict (roll_call_id, person_id) do update set "
            "vote = excluded.vote, broke_with_party = excluded.broke_with_party", votes)
    if ours and rollcalls and not votes:
        raise RuntimeError(f"{office} {congress}: {len(ours)} rostered members but no votes matched; "
                           "the source file format has probably changed")
    return {"roll_calls": len(rollcalls), "votes": len(votes), "people": len(set(ours.values()))}


def run(conn: psycopg.Connection, since_congress: int = 113, refresh: bool = False) -> dict:
    people = dict(conn.execute(
        "select value, person_id from person_external_id where scheme = 'bioguide'").fetchall())
    run_id = conn.execute(
        "insert into pipeline_run (stage) values ('votes') returning id").fetchone()[0]

    totals = {"chamber_congresses": 0, "roll_calls": 0, "votes": 0}
    sittings = sorted(served(conn, since_congress).items())
    latest = max((congress for (_, congress), _ in sittings), default=0)
    for (office, congress), _ in sittings:
        # A finished Congress's files no longer change; only recent ones are fetched again.
        result = load_congress(conn, office, congress, people, refresh and congress >= latest - 1)
        conn.commit()
        totals["chamber_congresses"] += 1
        totals["roll_calls"] += result["roll_calls"]
        totals["votes"] += result["votes"]

    totals["people_with_votes"] = conn.execute(
        "select count(distinct person_id) from vote_cast").fetchone()[0]
    conn.execute("update pipeline_run set finished_at = now(), summary = %s where id = %s",
                 (json.dumps(totals), run_id))
    conn.commit()
    return totals
