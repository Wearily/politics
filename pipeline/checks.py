"""Checks that run before anything is published.

A download that came back half empty, a source that changed its layout, a
typo in an election file: each of these produces data that loads without
complaint and is wrong. These checks look at what is about to be published
and compare it with what is published now.

    python -m pipeline check [--election ...]

An error blocks publishing. A warning is printed and does not.
"""

import json
from pathlib import Path

import psycopg

from . import elections

PUBLISHED = Path(__file__).resolve().parent.parent / "web" / "public" / "data"
MAX_DROP = 0.25          # losing more than a quarter of anything since the last publish is not believed


def published_counts() -> dict | None:
    """What the site shows now: candidates on race pages and people with positions."""
    try:
        races = json.loads((PUBLISHED / "races.json").read_text())["races"]
        people = json.loads((PUBLISHED / "people.json").read_text())["people"]
    except (FileNotFoundError, KeyError, json.JSONDecodeError):
        return None
    photos = sum(bool(candidate.get("photo")) for path in (PUBLISHED / "race").glob("*.json")
                 for candidate in json.loads(path.read_text())["candidates"])
    donors = sum(bool((json.loads(path.read_text()).get("money") or {}).get("employers"))
                 for path in (PUBLISHED / "candidate").glob("*.json"))
    return {"races": len(races), "candidates": sum(race["candidates"] for race in races),
            "people_on_map": len(people), "candidates_with_a_photo": photos,
            "candidates_with_donor_employers": donors}


def dropped(name: str, before: int, now: int) -> str | None:
    if before and now < before * (1 - MAX_DROP):
        return f"{name} fell from {before} to {now} since the last publish"
    return None


def run(conn: psycopg.Connection, election: elections.Election | None = None) -> dict:
    election = election or elections.load()
    where = (election.cycle, election.office.code)
    errors, warnings = [], []
    one = lambda sql, args=(): conn.execute(sql, args).fetchone()[0]

    # The election file and the database agree on which races exist.
    in_db = {(state, district) for state, district in conn.execute(
        "select state, district from race where cycle = %s and office = %s", where)}
    for state, district in sorted(election.seats - in_db, key=str):
        errors.append(f"{state}{'-' + district if district else ''} is in the election file but was not loaded")

    # Every race has people in it, and a date.
    for name, active in conn.execute(
            "select r.name, count(*) filter (where rc.is_active) from race r "
            "left join race_candidate rc on rc.race_id = r.id where r.cycle = %s and r.office = %s "
            "group by r.id, r.name order by r.name", where):
        if active == 0:
            errors.append(f"{name}: no active candidates")
        elif active == 1:
            warnings.append(f"{name}: only one active candidate")
    for (name,) in conn.execute(
            "select r.name from race r where r.cycle = %s and r.office = %s and not exists "
            "(select 1 from contest c where c.race_id = r.id and c.stage = 'general' and c.held_on is not null)", where):
        errors.append(f"{name}: no date for the general election")

    # Nobody stands in two races of one election, and nobody is on the roster twice.
    for name, count in conn.execute(
            "select coalesce(p.display_name, p.full_name), count(*) from race_candidate rc "
            "join race r on r.id = rc.race_id join person p on p.id = rc.person_id "
            "where r.cycle = %s and r.office = %s and rc.is_active group by p.id having count(*) > 1", where):
        errors.append(f"{name} is an active candidate in {count} races")

    # Positions are on the scale, on scales that exist, and rest on evidence.
    bad = one("select count(*) from position where value < -1 or value > 1 or confidence <= 0 or confidence > 1")
    if bad:
        errors.append(f"{bad} positions are off the scale")
    bad = one("select count(*) from position p where not exists (select 1 from axis a where a.id = p.axis_id)")
    if bad:
        errors.append(f"{bad} positions are on scales that no longer exist")
    bad = one("select count(*) from position p where not exists (select 1 from evidence e "
              "where e.person_id = p.person_id and e.axis_id = p.axis_id and e.kind = p.kind)")
    if bad:
        errors.append(f"{bad} positions have no evidence behind them")
    bad = one("select count(*) from evidence e where e.kind = 'stated' and (e.quote is null or e.passage_id is null)")
    if bad:
        errors.append(f"{bad} stated positions have no quote or no saved page")

    # Compared with what is published now.
    before = published_counts() if election.id == elections.DEFAULT else None
    if before:
        now = {
            "races": len(in_db),
            "candidates": one(
                "select count(*) from race_candidate rc join race r on r.id = rc.race_id "
                "where r.cycle = %s and r.office = %s and (rc.is_active or rc.withdrew)", where),
            "people_on_map": one(
                "select count(*) from (select p.person_id from position p join race_candidate rc "
                "on rc.person_id = p.person_id join race r on r.id = rc.race_id "
                "where r.cycle = %s and r.office = %s and (rc.is_active or rc.withdrew) "
                "group by p.person_id having count(distinct p.axis_id) >= 4) t", where),
            "candidates_with_a_photo": one(
                "select count(*) from race_candidate rc join race r on r.id = rc.race_id "
                "join person p on p.id = rc.person_id where r.cycle = %s and r.office = %s "
                "and (rc.is_active or rc.withdrew) and p.photo_url is not null", where),
            "candidates_with_donor_employers": one(
                "select count(distinct d.person_id) from donor_employer d join race r on r.id = d.race_id "
                "join race_candidate rc on rc.race_id = d.race_id and rc.person_id = d.person_id "
                "where r.cycle = %s and r.office = %s and (rc.is_active or rc.withdrew)", where),
        }
        for name in before:
            problem = dropped(name.replace("_", " "), before[name], now[name])
            if problem:
                errors.append(problem)

    # Things a person should know about, none of which make the data wrong.
    unverified = one("select count(*) from race where cycle = %s and office = %s and not rules_verified", where)
    if unverified:
        warnings.append(f"{unverified} races have election rules nobody has checked against the state")
    waiting = one("select count(*) from review_item where status = 'open' and kind = 'identity_match'")
    if waiting:
        warnings.append(f"{waiting} possible identity matches are waiting for a reviewer")
    trial = one("select count(*) from bill where labelled_with like 'pilot %%'")
    if trial:
        warnings.append(f"{trial} bills were read in a trial, not by the production reader")

    return {"ok": not errors, "errors": errors, "warnings": warnings}
