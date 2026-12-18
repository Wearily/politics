"""Stage A, dates: load the FEC's official election calendar.

Sets the date of each primary and general contest, records scheduled runoff
dates on the race, keeps every listed event, and reports where the calendar
disagrees with the rules written in the race file.
"""

import json
import os

import psycopg
import requests

from . import sources

API = "https://api.open.fec.gov/v1/election-dates/"
SOURCE = "FEC election calendar"


def fetch_events(cycle: int, refresh: bool = False) -> list[dict]:
    """The key goes in a header, not the address, so it never lands in a log.
    Without FEC_API_KEY set this uses the API's public no-signup key, which
    is shared and often busy; when a fresh copy cannot be had, the last good
    one is used, since election dates rarely move."""
    path = sources.CACHE / f"fec_election_dates_{cycle}_S.json"
    if refresh or not path.exists():
        try:
            response = requests.get(
                API, timeout=120, params={"election_year": cycle, "office_sought": "S", "per_page": 100},
                headers={**sources.HEADERS, "X-Api-Key": os.environ.get("FEC_API_KEY", "DEMO_KEY")})
            response.raise_for_status()
            if "results" not in response.json():
                raise RuntimeError(f"FEC calendar request failed: {response.json().get('error')}")
            sources.CACHE.mkdir(exist_ok=True)
            path.write_bytes(response.content)
        except (requests.RequestException, RuntimeError, ValueError):
            if not path.exists():
                raise
    data = json.loads(path.read_text())
    if data["pagination"]["pages"] > 1:
        raise RuntimeError("FEC calendar has more than one page; paging is not handled")
    return data["results"]


def rule_mismatches(race: dict, event_types: set[str]) -> list[str]:
    """Where a race's written rules and the official calendar disagree."""
    problems = []
    has_primary_runoff = race["primary_method"] == "majority_runoff"
    has_general_runoff = race["general_method"] == "majority_runoff"
    if ("R" in event_types) != has_primary_runoff:
        problems.append("calendar lists a primary runoff" if "R" in event_types
                        else "rules expect a primary runoff the calendar does not list")
    if ("GR" in event_types) != has_general_runoff:
        problems.append("calendar lists a general runoff" if "GR" in event_types
                        else "rules expect a general runoff the calendar does not list")
    for needed, label in (("P", "primary"), ("G", "general")):
        if needed not in event_types:
            problems.append(f"calendar has no {label} date")
    return problems


def corrections(cycle: int) -> dict[str, dict[str, str]]:
    """Calendar events the race file says do not apply to the Senate race,
    with the reason: state -> {event code: reason}."""
    return {spec["state"]: {item["event"]: item["reason"] for item in spec["calendar_not_senate"]}
            for spec in sources.race_file(cycle)["races"] if spec.get("calendar_not_senate")}


def run(conn: psycopg.Connection, cycle: int = 2026, refresh: bool = False) -> dict:
    events = fetch_events(cycle, refresh)
    not_senate = corrections(cycle)
    races = {row[1]: {"id": row[0], "primary_method": row[2], "general_method": row[3]}
             for row in conn.execute(
                 "select id, state, primary_method, general_method from race "
                 "where cycle = %s and office = 'us_senate'", (cycle,))}

    by_state: dict[str, list[dict]] = {}
    for event in events:
        by_state.setdefault(event["election_state"], []).append(event)

    mismatches, contests_dated = {}, 0
    for state, race in sorted(races.items()):
        skipped = not_senate.get(state, {})
        for code in skipped:
            conn.execute("delete from election_calendar where race_id = %s and event_type = %s", (race["id"], code))
        listed = [event for event in by_state.get(state, []) if event["election_type_id"] not in skipped]
        for event in listed:
            conn.execute(
                "insert into election_calendar (race_id, event_type, event_name, held_on, party, notes, source) "
                "values (%s, %s, %s, %s, %s, %s, %s) on conflict do nothing",
                (race["id"], event["election_type_id"],
                 event["election_type_full"] or event["election_type_id"],
                 event["election_date"], event["election_party"], event["election_notes"], SOURCE))

        dates = {}
        for event in listed:
            if event["election_party"] is None:      # party-specific events are kept, not applied
                dates.setdefault(event["election_type_id"], event["election_date"])
        for stage, code in (("primary", "P"), ("general", "G")):
            if code in dates:
                contests_dated += conn.execute(
                    "update contest set held_on = %s, date_source = %s where race_id = %s and stage = %s",
                    (dates[code], SOURCE, race["id"], stage)).rowcount
        conn.execute("update race set primary_runoff_date = %s, general_runoff_date = %s where id = %s",
                     (dates.get("R"), dates.get("GR"), race["id"]))

        problems = rule_mismatches(race, set(dates))
        if problems:
            mismatches[state] = problems

    conn.commit()
    return {"events": len(events), "races_with_dates": len(set(by_state) & set(races)),
            "contests_dated": contests_dated, "rule_mismatches": mismatches}
