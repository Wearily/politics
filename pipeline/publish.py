"""Writes the finished files the website reads: an index of races and one
file per race. See docs/3-features.md, section 3.1.

Only facts with a source go in. Anything not known yet (ballot status,
results, positions) is left out, and the page says it is missing.
"""

import json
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


def last_office(conn: psycopg.Connection, person_id: int) -> dict | None:
    row = conn.execute(
        "select office, state, start_date, end_date from office_term where person_id = %s "
        "order by coalesce(end_date, 'infinity') desc, start_date desc limit 1", (person_id,)).fetchone()
    if not row:
        return None
    first = conn.execute("select min(start_date) from office_term where person_id = %s and office = %s",
                         (person_id, row[0])).fetchone()[0]
    return {"title": OFFICE_NAMES.get(row[0], row[0]), "state": row[1],
            "from": first.year, "to": row[3].year if row[3] else None}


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
    candidates = []
    for person_id, full_name, display_name, photo, website, party, incumbency, receipts in conn.execute(
            """
            select p.id, p.full_name, p.display_name, p.photo_url, p.website, rc.party_code, rc.incumbency, rc.receipts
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
            "office": last_office(conn, person_id),
            "votes_on_record": votes.get(person_id, 0),
        })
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


def run(conn: psycopg.Connection, cycle: int = 2026) -> dict:
    today = conn.execute("select current_date").fetchone()[0]
    races = conn.execute(
        "select id, state, is_special, name, primary_type, primary_method, general_method, "
        "primary_runoff_date, general_runoff_date, rules_verified from race "
        "where cycle = %s and office = 'us_senate' order by state, is_special", (cycle,)).fetchall()
    (OUT / "race").mkdir(parents=True, exist_ok=True)
    index = []
    for race in races:
        data = race_file(conn, race, today)
        (OUT / "race" / f"{data['id']}.json").write_text(json.dumps(data, indent=1) + "\n")
        index.append({"id": data["id"], "state": data["state"], "name": data["name"],
                      "special": data["special"], "general": data["dates"]["general"],
                      "held": data["held"], "has_results": data["results"] is not None,
                      "candidates": len(data["candidates"])})
    (OUT / "races.json").write_text(json.dumps({"cycle": cycle, "races": index}, indent=1) + "\n")
    return {"races": len(index), "candidates": sum(r["candidates"] for r in index)}
