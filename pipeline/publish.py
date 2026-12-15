"""Writes the finished files the website reads: an index of races and one
file per race. See docs/3-features.md, section 3.1.

Only facts with a source go in. Anything not known yet (ballot status,
results, positions) is left out, and the page says it is missing.
"""

import json
import shutil
from pathlib import Path

import psycopg

OUT = Path(__file__).resolve().parent.parent / "web" / "public" / "data"

PARTY_NAMES = {
    "DEM": "Democrat", "DFL": "Democrat", "REP": "Republican", "IND": "Independent",
    "LIB": "Libertarian", "GRE": "Green", "CON": "Constitution", "FWD": "Forward",
    "NPA": "No party", "NNE": "No party", "UNK": "Party not listed", "OTH": "Other party",
}
OFFICE_NAMES = {"us_senate": "U.S. Senator", "us_house": "U.S. Representative"}


def slug(state: str, special: bool) -> str:
    return state.lower() + ("-special" if special else "")


def _left(end, today) -> int | None:
    """The year someone left an office; None while they still hold it."""
    return end.year if end and end <= today else None


def last_office(conn: psycopg.Connection, person_id: int, today) -> dict | None:
    row = conn.execute(
        "select office, state, start_date, end_date from office_term where person_id = %s "
        "order by coalesce(end_date, 'infinity') desc, start_date desc limit 1", (person_id,)).fetchone()
    if not row:
        return None
    first = conn.execute("select min(start_date) from office_term where person_id = %s and office = %s",
                         (person_id, row[0])).fetchone()[0]
    return {"title": OFFICE_NAMES.get(row[0], row[0]), "state": row[1],
            "from": first.year, "to": _left(row[3], today)}


def positions(conn: psycopg.Connection, person_id: int) -> dict:
    """axis id -> {"record": [value, confidence], "stated": [...]}, the shape
    the matching code takes. Empty until the scoring stages have run."""
    found: dict[str, dict] = {}
    for axis_id, kind, value, confidence in conn.execute(
            "select axis_id, kind, value, confidence from position where person_id = %s", (person_id,)):
        found.setdefault(axis_id, {})[kind] = [round(float(value), 3), round(float(confidence), 3)]
    return found


def race_file(conn: psycopg.Connection, race: tuple, today) -> dict:
    (race_id, state, special, name, primary_type, primary_method, general_method,
     primary_runoff, general_runoff, verified) = race
    contests = conn.execute(
        "select stage, party, held_on from contest where race_id = %s order by held_on nulls last, party",
        (race_id,)).fetchall()
    primary = next((held for stage, _, held in contests if stage == "primary" and held), None)
    general = next((held for stage, _, held in contests if stage == "general" and held), None)
    votes = dict(conn.execute(
        "select vc.person_id, count(*) from vote_cast vc join race_candidate rc on rc.person_id = vc.person_id "
        "where rc.race_id = %s group by 1", (race_id,)).fetchall())
    # How far each person got: their last contest, in order of the calendar.
    reached: dict[int, dict] = {}
    ballots: dict[int, list[str]] = {}       # every contest the person was on the ballot for
    for person_id, stage, party, ballot_votes, share, outcome in conn.execute(
            """
            select cd.person_id, c.stage, c.party, cd.votes, cd.vote_share, cd.outcome
            from candidacy cd join contest c on c.id = cd.contest_id where c.race_id = %s
            order by array_position(array['primary', 'primary_runoff', 'general', 'general_runoff'], c.stage)
            """, (race_id,)):
        ballots.setdefault(person_id, []).append(f"{stage}:{party or ''}")
        reached[person_id] = {"stage": stage, "party": party, "votes": ballot_votes,
                              "share": float(share) if share is not None else None, "outcome": outcome}
    candidates = []
    for person_id, full_name, display_name, photo, website, party, incumbency, receipts in conn.execute(
            """
            select p.id, p.full_name, p.display_name, p.photo_url, coalesce(p.campaign_website, p.website), rc.party_code, rc.incumbency, rc.receipts
            from race_candidate rc join person p on p.id = rc.person_id
            where rc.race_id = %s and rc.is_active
            order by rc.receipts desc nulls last, p.last_name
            """, (race_id,)):
        candidates.append({
            "id": person_id,
            "name": display_name or full_name,
            "party": party,
            "party_name": PARTY_NAMES.get(party, party or "Party not listed"),
            "incumbent": incumbency == "incumbent",
            "photo": photo,
            "website": website,
            "raised": round(float(receipts)) if receipts is not None else None,
            "office": last_office(conn, person_id, today),
            "votes_on_record": votes.get(person_id, 0),
            "positions": positions(conn, person_id),
            "reached": reached.get(person_id),
            "ballots": ballots.get(person_id, []),
        })
    # Whoever went furthest comes first; people who never reached a ballot keep the money order.
    stage_rank = {"general_runoff": 0, "general": 1, "primary_runoff": 2, "primary": 3}
    candidates.sort(key=lambda c: (stage_rank[c["reached"]["stage"]], -(c["reached"]["votes"] or 0)) if c["reached"] else (9, 0))
    return {
        "id": slug(state, special), "state": state, "name": name, "special": special,
        "dates": {"primary": primary and primary.isoformat(),
                  "primary_runoff": primary_runoff and primary_runoff.isoformat(),
                  "general": general and general.isoformat(),
                  "general_runoff": general_runoff and general_runoff.isoformat()},
        "rules": {"primary_type": primary_type, "primary_method": primary_method,
                  "general_method": general_method, "verified": verified},
        # A race is "held" once its last scheduled date has passed. Results are a separate feed.
        "held": bool(general and (general_runoff or general) < today),
        "results": None,
        "candidates": candidates,
    }


BILL_PREFIX = {"hr": "H.R.", "s": "S.", "hjres": "H.J.Res.", "sjres": "S.J.Res.", "hconres": "H.Con.Res.",
               "sconres": "S.Con.Res.", "hres": "H.Res.", "sres": "S.Res.", "treatydoc": "Treaty Doc."}
VOTE_TYPES = ("passage", "cloture", "amendment")       # votes about a bill's content
VOTES_SHOWN = 20


def bill_label(number: str) -> str:
    kind = number.rstrip("0123456789")
    return f"{BILL_PREFIX.get(kind, kind.upper())} {number[len(kind):]}"


def summary_excerpt(summary: str | None, title: str | None, limit: int = 260) -> str | None:
    """The opening of the official summary, cut at a word. The first line of a
    summary usually repeats the title, so it is skipped."""
    if not summary:
        return None
    lines = [line.strip() for line in summary.splitlines() if line.strip()]
    if len(lines) > 1 and title and lines[0].lower().rstrip(".") == title.lower().rstrip("."):
        lines = lines[1:]
    text = " ".join(" ".join(lines).split())
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def vote_rows(conn: psycopg.Connection, person_id: int, only_breaks: bool) -> list[dict]:
    rows = conn.execute(
        f"""
        select rc.held_on, rc.chamber, rc.question, rc.vote_type, rc.description, rc.result, rc.yeas, rc.nays,
               rc.party_split, rc.source_url, vc.vote, vc.broke_with_party,
               b.number, b.title, b.summary, b.source_url, b.policy_area,
               a.kind, a.number, a.purpose, a.sponsor_name, a.sponsor_person = vc.person_id
        from vote_cast vc join roll_call rc on rc.id = vc.roll_call_id
        left join bill b on b.id = rc.bill_id
        left join amendment a on a.id = rc.amendment_id
        where vc.person_id = %s and vc.vote in ('yea', 'nay') and rc.vote_type = any(%s)
          {"and vc.broke_with_party" if only_breaks else ""}
        order by rc.held_on desc, rc.number desc limit %s
        """, (person_id, list(VOTE_TYPES), VOTES_SHOWN)).fetchall()
    return [{
        "date": held.isoformat(), "chamber": "Senate" if chamber == "us_senate" else "House",
        "question": question, "type": vote_type, "vote": vote, "broke_with_party": bool(broke),
        "result": result, "yeas": yeas, "nays": nays, "split": split,
        "source": source,
        "bill": bill_label(number) if number else None,
        "title": title or description,
        "summary": summary_excerpt(summary, title),
        "bill_source": bill_source, "area": area,
        # For an amendment vote: what the amendment itself was for.
        "amendment": {"label": f"{'S.Amdt.' if a_kind == 'SAMDT' else 'H.Amdt.'} {a_number}",
                      "purpose": a_purpose, "sponsor": a_sponsor, "own": bool(a_own)} if a_number
                     else ({"label": None, "purpose": description, "sponsor": None, "own": False}
                           if vote_type == "amendment" and description and title else None),
    } for (held, chamber, question, vote_type, description, result, yeas, nays, split, source, vote, broke,
           number, title, summary, bill_source, area, a_kind, a_number, a_purpose, a_sponsor, a_own) in rows]


def candidate_file(conn: psycopg.Connection, person: dict, race: dict, today) -> dict:
    person_id = person["id"]
    offices = [{"title": OFFICE_NAMES.get(office, office), "state": state, "from": start.year,
                "to": _left(end, today)}
               for office, state, start, end in conn.execute(
                   "select office, state, min(start_date), nullif(max(coalesce(end_date, 'infinity')), 'infinity') "
                   "from office_term where person_id = %s group by office, state order by 3 desc", (person_id,))]
    total, counted, breaks, absent = conn.execute(
        "select count(*), count(*) filter (where broke_with_party is not null), "
        "count(*) filter (where broke_with_party), count(*) filter (where vote = 'absent') "
        "from vote_cast where person_id = %s", (person_id,)).fetchone()
    first, last = conn.execute(
        "select min(rc.held_on), max(rc.held_on) from vote_cast vc join roll_call rc on rc.id = vc.roll_call_id "
        "where vc.person_id = %s", (person_id,)).fetchone()
    record = None
    if total:
        record = {"votes": total, "from": first.isoformat(), "to": last.isoformat(),
                  "with_party": round(1 - breaks / counted, 3) if counted else None,
                  "missed": round(absent / total, 3),
                  "breaks": vote_rows(conn, person_id, only_breaks=True),
                  "recent": vote_rows(conn, person_id, only_breaks=False)}
    return {**{k: person[k] for k in ("id", "name", "party", "party_name", "incumbent", "photo", "website", "raised", "reached")},
            "race": {"id": race["id"], "state": race["state"], "special": race["special"]},
            "offices": offices, "record": record,
            "positions": person["positions"]}


def run(conn: psycopg.Connection, cycle: int = 2026) -> dict:
    today = conn.execute("select current_date").fetchone()[0]
    races = conn.execute(
        "select id, state, is_special, name, primary_type, primary_method, general_method, "
        "primary_runoff_date, general_runoff_date, rules_verified from race "
        "where cycle = %s and office = 'us_senate' order by state, is_special", (cycle,)).fetchall()
    for folder in ("race", "candidate"):          # start clean so nobody dropped from the roster lingers
        shutil.rmtree(OUT / folder, ignore_errors=True)
        (OUT / folder).mkdir(parents=True)
    index = []
    for race in races:
        data = race_file(conn, race, today)
        (OUT / "race" / f"{data['id']}.json").write_text(json.dumps(data, indent=1) + "\n")
        for person in data["candidates"]:
            (OUT / "candidate" / f"{person['id']}.json").write_text(
                json.dumps(candidate_file(conn, person, data, today), indent=1) + "\n")
        index.append({"id": data["id"], "state": data["state"], "name": data["name"],
                      "special": data["special"], "general": data["dates"]["general"],
                      "held": data["held"], "has_results": data["results"] is not None,
                      "candidates": len(data["candidates"]),
                      "winner": next(({"name": c["name"], "party": c["party"], "party_name": c["party_name"]}
                                      for c in data["candidates"] if (c["reached"] or {}).get("outcome") == "won"), None)})
    (OUT / "races.json").write_text(json.dumps({"cycle": cycle, "races": index}, indent=1) + "\n")
    return {"races": len(index), "candidates": sum(r["candidates"] for r in index)}
