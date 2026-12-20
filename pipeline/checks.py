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


def published_counts(office: str = "senate") -> dict | None:
    """What the site shows now for one office: candidates on race pages, photos, donor detail."""
    try:
        races = [race for race in json.loads((PUBLISHED / "races.json").read_text())["races"]
                 if race.get("office", "senate") == office]
        files = [json.loads((PUBLISHED / "race" / f"{race['id']}.json").read_text()) for race in races]
    except (FileNotFoundError, KeyError, json.JSONDecodeError):
        return None
    if not races:
        return None
    people = {candidate["id"]: candidate for file in files for candidate in file["candidates"]}
    donors = 0
    for person_id in people:
        try:
            detail = json.loads((PUBLISHED / "candidate" / f"{person_id}.json").read_text())
        except FileNotFoundError:
            continue
        # A person's page leads with one race; its money is that race's, so it counts for that office only.
        if (detail.get("race") or {}).get("office", office) == office:
            donors += bool((detail.get("money") or {}).get("employers"))
    return {"races": len(races), "candidates": sum(race["candidates"] for race in races),
            "people_on_map": sum(len(person["positions"]) >= 4 for person in people.values()),
            "candidates_with_a_photo": sum(bool(c.get("photo")) for file in files for c in file["candidates"]),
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
            # A House seat can go to someone who raised too little to be listed; a Senate seat cannot.
            (warnings if election.office.by_district else errors).append(f"{name}: no active candidates")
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
        # Moving to another district mid-cycle happens; standing for two Senate seats does not.
        (warnings if election.office.by_district else errors).append(f"{name} is an active candidate in {count} races")

    # Positions are on the scale, on scales that exist, and rest on evidence.
    bad = one("select count(*) from position where value < -1 or value > 1 or confidence <= 0 or confidence > 1")
    if bad:
        errors.append(f"{bad} positions are off the scale")
    bad = one("select count(*) from position p where not exists (select 1 from axis a where a.id = p.axis_id)")
    if bad:
        errors.append(f"{bad} positions are on scales that no longer exist")
    # An issue for one race places only that race's candidates, and waits for two of them.
    bad = one("select count(*) from position p join axis a on a.id = p.axis_id where a.race_id is not null "
              "and not exists (select 1 from race_candidate rc where rc.race_id = a.race_id and rc.person_id = p.person_id)")
    if bad:
        errors.append(f"{bad} positions on a race's own issue belong to people not in that race")
    from . import race_issues
    for key in race_issues.waiting(conn):
        warnings.append(f"race issue {key} is not shown yet: fewer than two candidates are placed on it")
    bad = one("select count(*) from position p where not exists (select 1 from evidence e "
              "where e.person_id = p.person_id and e.axis_id = p.axis_id and e.kind = p.kind)")
    if bad:
        errors.append(f"{bad} positions have no evidence behind them")
    bad = one("select count(*) from evidence e where e.kind = 'stated' and (e.quote is null or e.passage_id is null)")
    if bad:
        errors.append(f"{bad} stated positions have no quote or no saved page")

    # Compared with what is published now.
    before = published_counts(election.office.body.lower())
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
