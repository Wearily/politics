"""Stage A, dates: load the FEC's official election calendar.

The FEC keeps one calendar per office. The Senate's covers the states with a
Senate race that year; the House's covers every state. This stage reads both,
sets the date of each primary, general and runoff contest, records scheduled
runoff dates on the race, keeps every listed event, and reports where the
calendar disagrees with the rules written in the race file. An office with no
FEC calendar (governor) is then given its state's dates: a state holds its
primaries for every office on one day.

The stage always does the whole cycle, whichever election it was started for.
"""

import json
import os
import time

import psycopg
import requests

from . import elections, sources

API = "https://api.open.fec.gov/v1/election-dates/"
SOURCE = "FEC election calendar"
COPIED = "same day as the state's primary for Congress"

# The FEC's codes for the regular events of a two-year cycle. Anything else
# (special elections, conventions) is kept as an event and sets no date.
REGULAR = {"P": "primary", "R": "primary_runoff", "G": "general", "GR": "general_runoff"}
SAME_AS = {"PR": "R"}          # the FEC writes a primary runoff both ways

# When the FEC refuses a request because the shared key is busy and there is
# no saved copy to fall back on, wait and ask again a few times. The total
# wait can be raised for a run that can afford it: FEC_CALENDAR_WAIT_MINUTES.
RETRIES = 3
RETRY_WAIT_SECONDS = 300


def _cache_path(cycle: int, office: str, page: int):
    name = f"fec_election_dates_{cycle}_{office}" + ("" if page == 1 else f"_p{page}")
    return sources.CACHE / f"{name}.json"


def _request_page(cycle: int, office: str, page: int) -> requests.Response:
    """The key goes in a header, not the address, so it never lands in a log."""
    return requests.get(
        API, timeout=120,
        params={"election_year": cycle, "office_sought": office, "per_page": 100, "page": page},
        headers={**sources.HEADERS, "X-Api-Key": os.environ.get("FEC_API_KEY", "DEMO_KEY")})


def _fetch_page(cycle: int, office: str, page: int, refresh: bool) -> dict:
    """One page of the calendar, from .cache/ when it is there.

    Without FEC_API_KEY set this uses the API's public no-signup key, which
    is shared and often busy. When a fresh copy cannot be had, the last good
    one is used, since election dates rarely move. With no saved copy at all,
    a refusal for being over the limit is waited out: a few tries, minutes
    apart, never faster than the FEC asks."""
    path = _cache_path(cycle, office, page)
    if path.exists() and not refresh:
        return json.loads(path.read_text())
    patience = float(os.environ.get("FEC_CALENDAR_WAIT_MINUTES", RETRIES * RETRY_WAIT_SECONDS / 60)) * 60
    for attempt in range(RETRIES + 1):
        try:
            response = _request_page(cycle, office, page)
            if response.status_code == 429:
                asked = int(response.headers.get("Retry-After") or RETRY_WAIT_SECONDS)
                wait = max(asked, RETRY_WAIT_SECONDS)
                if path.exists() or attempt == RETRIES or wait > patience:
                    raise RuntimeError(
                        f"the FEC calendar is over its rate limit; it asks for {asked // 60 + 1} more minutes")
                patience -= wait
                time.sleep(wait)
                continue
            response.raise_for_status()
            data = response.json()
            if "results" not in data:
                raise RuntimeError(f"FEC calendar request failed: {data.get('error')}")
            sources.CACHE.mkdir(exist_ok=True)
            path.write_bytes(response.content)
            return data
        except (requests.RequestException, RuntimeError, ValueError):
            if not path.exists():
                raise
            return json.loads(path.read_text())
    raise RuntimeError("FEC calendar request failed")        # not reached: the last attempt raises or returns


def fetch_events(cycle: int, refresh: bool = False, office: str = "S") -> list[dict]:
    """Every event the FEC lists for one office ("S" Senate, "H" House) in a
    cycle. The House calendar runs to several pages of 100; each is saved."""
    events, page = [], 1
    while True:
        data = _fetch_page(cycle, office, page, refresh)
        events.extend(data["results"])
        if page >= data["pagination"]["pages"]:
            return events
        page += 1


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


def event_district(event: dict) -> str | None:
    """The district an event is for, two digits, or None when it is for the
    whole state. The FEC leaves the field empty, blank or zero for those."""
    district = str(event.get("election_district") or "").strip()
    return district.zfill(2) if district.strip("0") else None


def events_for(events: list[dict], district: str | None, only_seat: bool) -> list[dict]:
    """The events of one state that belong to one race. A statewide event
    belongs to every race in the state. One written for a single district
    belongs to that district alone; `only_seat` says the state has just the
    one seat, where the two mean the same thing."""
    return [event for event in events
            if event_district(event) is None or only_seat or event_district(event) == district]


def regular_dates(events: list[dict]) -> dict[str, str]:
    """The dates of a race's regular events, from the events that belong to
    it (see events_for): {"P": ..., "R": ..., "G": ..., "GR": ...}.

    Special elections and conventions have codes of their own and set no
    date. Nor does an event for one party: it is kept, not applied. A regular
    event the FEC wrote for the race's own district (a state that redrew some
    districts late and votes in them on another day) comes before the
    statewide one. A runoff listed on or before the day of the vote it would
    follow belongs to another district's timetable and is dropped."""
    dates: dict[str, str] = {}
    own_district_first = sorted(events, key=lambda e: (event_district(e) is None, e["election_date"] or ""))
    for event in own_district_first:
        code = SAME_AS.get(event["election_type_id"], event["election_type_id"])
        if code in REGULAR and event["election_party"] is None and event["election_date"]:
            dates.setdefault(code, event["election_date"])
    for runoff, first in (("R", "P"), ("GR", "G")):
        if runoff in dates and first in dates and dates[runoff] <= dates[first]:
            del dates[runoff]
    return dates


def load_office(conn: psycopg.Connection, cycle: int, office: elections.Office, events: list[dict],
                skipped_by_state: dict[str, dict[str, str]] | None = None) -> dict:
    """Apply one office's calendar to its races: keep the events, date the
    contests, record the scheduled runoffs."""
    skipped_by_state = skipped_by_state or {}
    races = [{"id": row[0], "state": row[1], "district": row[2], "primary_method": row[3],
              "general_method": row[4], "special": row[5]}
             for row in conn.execute(
                 "select id, state, district, primary_method, general_method, is_special from race "
                 "where cycle = %s and office = %s order by state, district, is_special", (cycle, office.code))]
    seats_in_state: dict[str, int] = {}
    for race in races:
        seats_in_state[race["state"]] = seats_in_state.get(race["state"], 0) + (not race["special"])

    by_state: dict[str, list[dict]] = {}
    for event in events:
        by_state.setdefault(event["election_state"], []).append(event)

    mismatches, contests_dated, states_dated = {}, 0, set()
    for race in races:
        state = race["state"]
        label = state + (f"-{race['district']}" if race["district"] else "")
        only_seat = not office.by_district or seats_in_state[state] <= 1
        skipped = skipped_by_state.get(state, {})
        for code in skipped:
            conn.execute("delete from election_calendar where race_id = %s and event_type = %s", (race["id"], code))
        listed = [event for event in events_for(by_state.get(state, []), race["district"], only_seat)
                  if event["election_type_id"] not in skipped]
        for event in listed:
            conn.execute(
                "insert into election_calendar (race_id, event_type, event_name, held_on, party, notes, source) "
                "values (%s, %s, %s, %s, %s, %s, %s) on conflict do nothing",
                (race["id"], event["election_type_id"],
                 event["election_type_full"] or event["election_type_id"],
                 event["election_date"], event["election_party"], event["election_notes"], SOURCE))

        dates = regular_dates(listed)
        for code, stage in REGULAR.items():
            # A runoff contest exists only once one was held; the date waits on the race until then.
            if code in dates:
                contests_dated += conn.execute(
                    "update contest set held_on = %s, date_source = %s where race_id = %s and stage = %s",
                    (dates[code], SOURCE, race["id"], stage)).rowcount
        conn.execute("update race set primary_runoff_date = %s, general_runoff_date = %s where id = %s",
                     (dates.get("R"), dates.get("GR"), race["id"]))
        if dates:
            states_dated.add(state)

        problems = rule_mismatches(race, set(dates))
        if problems:
            mismatches[label] = problems

    return {"events": len(events), "races": len(races), "states_with_dates": len(states_dated),
            "contests_dated": contests_dated, "rule_mismatches": _by_state(mismatches, {state: sum(race["state"] == state for race in races)
                                                              for state in states_dated | {m[:2] for m in mismatches}})}


def _by_state(mismatches: dict[str, list[str]], races_in_state: dict[str, int]) -> dict[str, list[str]]:
    """Report a state once when all its races say the same thing, and name the districts otherwise."""
    grouped: dict[tuple, list[str]] = {}
    for label, problems in mismatches.items():
        grouped.setdefault((label[:2], tuple(problems)), []).append(label)
    return {(state if len(labels) == races_in_state[state] else ", ".join(labels)): list(problems)
            for (state, problems), labels in grouped.items()}


def copy_to_state_offices(conn: psycopg.Connection, cycle: int) -> dict:
    """Give an office the FEC keeps no calendar for (governor) its state's
    dates. A state holds its primaries, and any runoffs, for every office on
    one day, so the dates come from the state's regular race for Congress in
    the same year: the Senate race where there is one, since it is statewide
    too, and otherwise the House races when they all agree."""
    state_offices = [code for code, office in elections.OFFICES.items()
                     if office.fec_office is None and "calendar" not in office.unsupported]
    known: dict[str, dict[str, object]] = {}
    for office in ("us_house", "us_senate"):          # the Senate is read second, so it wins
        found: dict[str, dict[str, set]] = {}
        for state, primary, primary_runoff, general_runoff in conn.execute(
                """
                select r.state, (select max(c.held_on) from contest c where c.race_id = r.id and c.stage = 'primary'
                                 and c.date_source = %s having count(distinct c.held_on) = 1),
                       r.primary_runoff_date, r.general_runoff_date
                from race r where r.cycle = %s and r.office = %s and not r.is_special
                """, (SOURCE, cycle, office)):
            seen = found.setdefault(state, {"primary": set(), "primary_runoff": set(), "general_runoff": set()})
            seen["primary"].add(primary)
            seen["primary_runoff"].add(primary_runoff)
            seen["general_runoff"].add(general_runoff)
        for state, seen in found.items():
            # A date is known when every seat of the office in the state gives the same one; "none" counts as an answer.
            if seen["primary"] != {None}:
                known[state] = {stage: next(iter(dates)) if len(dates) == 1 else None for stage, dates in seen.items()}

    report = {"primaries_dated": 0, "runoffs_scheduled": 0, "states_without_a_calendar": []}
    for race_id, state in conn.execute(
            "select id, state from race where cycle = %s and office = any(%s) order by state",
            (cycle, state_offices)).fetchall():
        dates = known.get(state)
        if dates is None:
            report["states_without_a_calendar"].append(state)
            continue
        if dates["primary"]:
            # Only a date nobody has given, or one this rule gave before: another source's date is left alone.
            report["primaries_dated"] += conn.execute(
                "update contest set held_on = %s, date_source = %s where race_id = %s and stage = 'primary' "
                "and (held_on is null or date_source = %s)", (dates["primary"], COPIED, race_id, COPIED)).rowcount
        conn.execute("update race set primary_runoff_date = %s, general_runoff_date = %s where id = %s",
                     (dates["primary_runoff"], dates["general_runoff"], race_id))
        report["runoffs_scheduled"] += bool(dates["primary_runoff"]) + bool(dates["general_runoff"])
    return report


def date_runoff_contests(conn: psycopg.Connection, cycle: int) -> int:
    """Put the scheduled date on each runoff contest that has none. A runoff
    contest is created by the results stage, after this one, when a runoff was
    held; so this also runs with the checks, once results are in."""
    dated = 0
    for stage, column in (("primary_runoff", "primary_runoff_date"), ("general_runoff", "general_runoff_date")):
        dated += conn.execute(
            f"""
            update contest c set held_on = r.{column},
                   date_source = case when r.office in ('us_senate', 'us_house') then %s else %s end
            from race r where r.id = c.race_id and r.cycle = %s and c.stage = %s
              and r.{column} is not null and c.held_on is distinct from r.{column}
              and (c.held_on is null or c.date_source in (%s, %s))
            """, (SOURCE, COPIED, cycle, stage, SOURCE, COPIED)).rowcount
    return dated


def listed_events(conn: psycopg.Connection, cycle: int) -> dict[int, set[str]]:
    """race id -> the regular events the calendar schedules for it ("P", "R",
    "G", "GR"), for every race the calendar covers. Read back from what this
    stage stored, so a check can ask without the FEC being reachable."""
    listed: dict[int, set[str]] = {}
    for race_id, primary, general, primary_runoff, general_runoff in conn.execute(
            """
            select r.id,
                   exists(select 1 from contest c where c.race_id = r.id and c.stage = 'primary' and c.held_on is not null
                          and c.date_source = case when r.office in ('us_senate', 'us_house') then %s else %s end),
                   exists(select 1 from contest c where c.race_id = r.id and c.stage = 'general'
                          and c.held_on is not null and c.date_source = %s),
                   r.primary_runoff_date is not null, r.general_runoff_date is not null
            from race r where r.cycle = %s
            """, (SOURCE, COPIED, SOURCE, cycle)):
        codes = {code for code, present in (("P", primary), ("G", general), ("R", primary_runoff),
                                            ("GR", general_runoff)) if present}
        if codes & {"P", "G"}:            # runoff dates alone are not evidence the calendar covers the race
            listed[race_id] = codes
    return listed


def run(conn: psycopg.Connection, cycle: int = 2026, refresh: bool = False) -> dict:
    report, failed = {}, []
    for office in elections.OFFICES.values():
        if not office.fec_office or "calendar" in office.unsupported:
            continue
        try:
            events = fetch_events(cycle, refresh, office.fec_office)
        except (requests.RequestException, RuntimeError, ValueError) as problem:
            # One office's calendar being out of reach does not hold back the other's.
            failed.append(f"{office.body}: {problem}")
            continue
        report[office.code] = load_office(conn, cycle, office, events,
                                          corrections(cycle) if office.code == "us_senate" else None)
    report["state_offices"] = copy_to_state_offices(conn, cycle)
    report["runoff_contests_dated"] = date_runoff_contests(conn, cycle)
    conn.commit()
    if failed:
        raise RuntimeError("; ".join(failed) + f". Loaded: {', '.join(report) or 'nothing'}")
    return report
