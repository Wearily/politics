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


def published_counts(office: str = "senate", cycle: int = 2026) -> dict | None:
    """What the site shows now for one office in one election year: candidates on race pages, photos, donor detail."""
    try:
        races = [race for race in json.loads((PUBLISHED / "races.json").read_text())["races"]
                 if race.get("office", "senate") == office and race.get("cycle", cycle) == cycle]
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
        # A person's page leads with one race; its money is that race's, so it counts for that race only.
        lead = detail.get("race") or {}
        if (lead.get("office", office), lead.get("cycle", cycle)) == (office, cycle):
            donors += bool((detail.get("money") or {}).get("employers"))
    return {"races": len(races), "candidates": sum(race["candidates"] for race in races),
            "people_on_map": sum(len(person["positions"]) >= 4 for person in people.values()),
            "candidates_with_a_photo": sum(bool(c.get("photo")) for file in files for c in file["candidates"]),
            "candidates_with_donor_employers": donors}


def dropped(name: str, before: int, now: int) -> str | None:
    if before and now < before * (1 - MAX_DROP):
        return f"{name} fell from {before} to {now} since the last publish"
    return None


# What a rule lets through a primary: how many candidates may go on from one ballot.
MAY_ADVANCE = {"top_two": 2, "top_four": 4}


def compare_rules(rules: dict, calendar: set[str] | None, contests: list[dict]) -> tuple[str | None, str | None, str | None]:
    """Compare a race's written rules with the official calendar and with the count.

    This is not the check `rules_verified` stands for, which is a person
    reading the state election office's own pages. It can only say that the
    written rules do, or do not, fit two things already loaded:

    `calendar`: the regular events the FEC calendar schedules for the race
    ("P", "R" primary runoff, "G", "GR" general runoff), or None when the
    calendar does not cover it.

    `contests`: each contest with a finished count, as
    {"stage", "party", "advanced": [share of each candidate who went on or won]}.

    `rules`: primary_type, primary_method, primary_runoff_threshold, general_method,
    and seats, the number elected at once (1 when left out). With several seats
    each party may nominate that many, and a share of the vote says nothing
    about a majority, so only the number who went on is compared.

    Returns (check, basis, note): 'agrees' or 'differs', what it rests on
    ('calendar', 'count', 'calendar and count'), and a sentence or two saying
    what was compared. All three are None when there was nothing to compare."""
    differs, agrees, untested = [], [], []
    seats = rules.get("seats") or 1
    calendar = calendar or set()
    primary_runoff = rules["primary_method"] == "majority_runoff"
    general_runoff = rules["general_method"] == "majority_runoff"

    if calendar:
        for expected, code, label, method in ((primary_runoff, "R", "primary", rules["primary_method"]),
                                              (general_runoff, "GR", "general", rules["general_method"])):
            if (code in calendar) == expected:
                agrees.append(("calendar", f"{'a' if expected else 'no'} {label} runoff"))
            elif code in calendar:
                differs.append(("calendar", f"a {label} runoff where the rules say {method.replace('_', ' ')}"))
            else:
                differs.append(("calendar", f"no {label} runoff where the rules expect one"))

    held = {(contest["stage"], contest["party"]) for contest in contests}
    for contest in contests:
        stage, party, advanced = contest["stage"], contest["party"], contest["advanced"]
        name = f"the {party} primary" if party else "the primary"
        if stage == "primary":
            allowed = MAY_ADVANCE.get(rules["primary_type"], seats if seats > 1 else 2 if primary_runoff else 1)
            if len(advanced) > allowed:
                differs.append(("count", f"{len(advanced)} candidates went on from {name}, but the rules allow {allowed}"))
            elif rules["primary_type"] in MAY_ADVANCE and len(advanced) == allowed:
                agrees.append(("count", f"{allowed} candidates went on from {name}"))
            if seats > 1 or rules["primary_type"] != "partisan" or len(advanced) != 1 or ("primary_runoff", party) in held:
                continue
            # One nominee and no runoff: what share was enough?
            share = advanced[0]
            if primary_runoff and share < float(rules["primary_runoff_threshold"]):
                problem = (f"{name} was led with {share:.0%}, under the {float(rules['primary_runoff_threshold']):.0%} "
                           "the rules require, and no runoff is on record")
                # Where the calendar schedules the runoff, the rule stands and it is the count that is short
                # (a runoff called off when a candidate stood down, or one not loaded).
                (untested if "R" in calendar else differs).append(("count", problem))
            elif rules["primary_method"] == "plurality" and share < 0.5:
                agrees.append(("count", f"{name} was won with {share:.0%} and no runoff followed"))
        elif stage == "primary_runoff":
            if primary_runoff:
                agrees.append(("count", f"a runoff followed {name}"))
            else:
                differs.append(("count", f"a runoff followed {name}, but the rules say "
                                         f"{rules['primary_method'].replace('_', ' ')}"))
        elif stage == "general_runoff":
            if general_runoff:
                agrees.append(("count", "a general runoff was held"))
            else:
                differs.append(("count", "a general runoff was held, but the rules say "
                                         f"{rules['general_method'].replace('_', ' ')}"))
        elif stage == "general" and seats == 1 and len(advanced) == 1 and ("general_runoff", None) not in held:
            share = advanced[0]
            if general_runoff and share < 0.5:
                problem = f"the general was led with {share:.0%} and no runoff is on record"
                (untested if "GR" in calendar else differs).append(("count", problem))
            elif rules["general_method"] == "plurality" and share < 0.5:
                agrees.append(("count", f"the general was won with {share:.0%} and no runoff followed"))

    if "ranked_choice" in (rules["primary_method"], rules["general_method"]):
        untested.append(("rules", "ranked-choice counting is not something the calendar or a final count shows"))
    if not differs and not agrees:
        return None, None, None

    def sentence(lead: str, points: list[tuple[str, str]]) -> str:
        said = []
        for source, label, joint in (("calendar", "the FEC calendar lists ", " and "),
                                     ("count", "in the count, ", ", and "), ("rules", "", ", ")):
            texts = list(dict.fromkeys(text for origin, text in points if origin == source))
            if texts:
                said.append(label + joint.join(texts))
        return f"{lead}: " + "; ".join(said) + "." if said else ""

    sources = [source for source in ("calendar", "count") if any(origin == source for origin, _ in differs + agrees)]
    note = " ".join(filter(None, (sentence("Differs", differs), sentence("Agrees", agrees),
                                  sentence("Not settled", untested))))
    return ("differs" if differs else "agrees"), " and ".join(sources), note


def check_rules(conn: psycopg.Connection, cycle: int, office: str) -> dict:
    """Run compare_rules for every race of an office and record the answer on
    the race (rules_check, rules_check_basis, rules_check_note). It never
    touches rules_verified: this is a machine's comparison, not a person's
    reading of the state's own rules."""
    from . import election_calendar
    # Runoff contests appear with the results, after the calendar stage; give them their scheduled date.
    election_calendar.date_runoff_contests(conn, cycle)
    # The FEC schedules federal elections only; it says nothing about a state legislature's.
    calendar = {} if office.startswith("state_") else election_calendar.listed_events(conn, cycle)
    counted: dict[int, list[dict]] = {}
    for race_id, stage, party, advanced in conn.execute(
            """
            select c.race_id, c.stage, c.party,
                   coalesce(array_agg(cd.vote_share order by cd.vote_share desc)
                            filter (where cd.outcome in ('advanced', 'won')), '{}')
            from contest c join race r on r.id = c.race_id join candidacy cd on cd.contest_id = c.id
            where r.cycle = %s and r.office = %s and c.status = 'final' and cd.vote_share is not null
            group by c.id order by c.id
            """, (cycle, office)):
        counted.setdefault(race_id, []).append(
            {"stage": stage, "party": party, "advanced": [float(share) for share in advanced]})
    report = {"agrees": 0, "differs": {}, "nothing_to_compare": 0}
    for race_id, name, primary_type, primary_method, threshold, general_method, seats in conn.execute(
            "select id, name, primary_type, primary_method, primary_runoff_threshold, general_method, seats from race "
            "where cycle = %s and office = %s order by name", (cycle, office)).fetchall():
        rules = {"primary_type": primary_type, "primary_method": primary_method,
                 "primary_runoff_threshold": threshold, "general_method": general_method, "seats": seats}
        check, basis, note = compare_rules(rules, calendar.get(race_id), counted.get(race_id, []))
        conn.execute("update race set rules_check = %s, rules_check_basis = %s, rules_check_note = %s where id = %s",
                     (check, basis, note, race_id))
        if check == "differs":
            report["differs"][name] = note
        elif check == "agrees":
            report["agrees"] += 1
        else:
            report["nothing_to_compare"] += 1
    return report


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
    before = published_counts(election.office.body.lower(), election.cycle)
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

    # The written rules against the official calendar and the count. A machine's
    # comparison: it is recorded on the race, apart from rules_verified.
    rules = check_rules(conn, election.cycle, election.office.code)
    for name, note in rules["differs"].items():
        warnings.append(f"{name}: the written rules do not fit the calendar or the count. {note}")

    # A person's own result and the count shown for the race are two copies of
    # one number. New York's party lines once made them disagree.
    differ = conn.execute(
        """
        with latest as (
          select distinct on (contest_id, person_id) contest_id, person_id, votes
          from result_snapshot where person_id is not null order by contest_id, person_id, reported_at desc)
        select r.name, p.full_name, cd.votes, l.votes
        from candidacy cd join latest l using (contest_id, person_id) join contest c on c.id = cd.contest_id
        join race r on r.id = c.race_id join person p on p.id = cd.person_id
        where r.cycle = %s and r.office = %s and cd.votes is not null and cd.votes <> l.votes
        """, where).fetchall()
    for race, person, own, shown in differ[:10]:
        errors.append(f"{race}: {person} has {own:,} votes on their page and {shown:,} on the race page")

    # Things a person should know about, none of which make the data wrong.
    unverified = one("select count(*) from race where cycle = %s and office = %s and not rules_verified", where)
    if unverified:
        warnings.append(f"{unverified} races have election rules nobody has checked against the state "
                        f"({rules['agrees']} of all races fit the FEC calendar and what has been counted, "
                        f"{len(rules['differs'])} do not, {rules['nothing_to_compare']} had nothing to compare)")
    waiting = one("select count(*) from review_item where status = 'open' and kind = 'identity_match'")
    if waiting:
        warnings.append(f"{waiting} possible identity matches are waiting for a reviewer")
    trial = one("select count(*) from bill where labelled_with like 'pilot %%'")
    if trial:
        warnings.append(f"{trial} bills were read in a trial, not by the production reader")

    return {"ok": not errors, "errors": errors, "warnings": warnings, "rules_check": rules}
