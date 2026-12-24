"""Keep everything current with one command.

    python -m pipeline update [--dry] [--source fec,wikipedia] [--election us-house-2026] [--force]

data/sources.yaml says how often each source is worth asking again. This
works out what is due across every election file, downloads that and nothing
else, replays everything kept in this repository on top (readings, quotes,
reviewers' decisions, corrections), checks every election, and publishes once.

A source that is down does not stop the rest: its earlier data stays in place,
the failure is reported, and it is due again next time. Nothing is published
if a check fails, if something never worked, or if an update lost more than a
tenth of what was known about any office (pipeline/coverage.py).
"""

import json
from datetime import date, datetime, timedelta, timezone

import psycopg
import yaml

from . import checks, coverage, db, elections, publish, results, sources, statehouse, wikipedia
from .run import STAGES, Options, run_stage

FILE = sources.ROOT / "data" / "sources.yaml"
SITE_FILE = publish.OUT / "sources.json"
SETTLED_AFTER = timedelta(days=60)
# These load the same rows whichever election they run for, so one run serves all.
SHARED = {"load-taxonomy", "race-issues", "identity", "enrich", "enrich-linked", "votes", "committees", "bills", "vote-context", "reused-bills", "vote-reasons", "readings",
          "score-record", "stated", "same-person", "corrections"}
BY_CYCLE = {"calendar"}
OUTSIDE = {"statehouse", "offices-held"}         # not part of any one election's run
REPLAYED = [stage.name for stage in STAGES if not stage.downloads and stage.name not in ("check", "publish")]


def register() -> list[dict]:
    return yaml.safe_load(FILE.read_text())


def how_often(spec: list[dict]) -> dict[str, dict[str, float]]:
    """{stage: {"active": days, "settled": days}}. A stage two sources share goes by the shorter wait."""
    waits: dict[str, dict[str, float]] = {}
    for source in spec:
        for stage, days in (source.get("stages") or {}).items():
            days = days if isinstance(days, dict) else {"active": days, "settled": days}
            known = waits.setdefault(stage, dict(days))
            waits[stage] = {when: min(known[when], days[when]) for when in ("active", "settled")}
    return waits


def last_worked(conn: psycopg.Connection) -> dict[tuple[str, str | None], datetime]:
    """(stage, election) -> when it last finished without an error; (stage, None) -> for any election."""
    found: dict[tuple[str, str | None], datetime] = {}
    for stage, election, finished in conn.execute(
            "select stage, election, max(finished_at) from pipeline_run where error is null and finished_at is not null "
            # A run that had to make do with older copies of its pages is not counted: it is due again next time.
            "and coalesce(jsonb_array_length(nullif(summary->'pages_not_refreshed', 'null')), 0) = 0 "
            # Nor is one that was told to use the copies on hand.
            "and not coalesce((summary->>'from_saved_copies')::boolean, false) "
            "group by 1, 2"):
        found[(stage, election)] = finished
        found[(stage, None)] = max(finished, found.get((stage, None), finished))
    return found


def settled(general: date | None, today: date) -> bool:
    return general is not None and today > general + SETTLED_AFTER


def is_due(last: datetime | None, days: float, now: datetime) -> bool:
    # An hour's grace, so a daily run started a minute earlier than yesterday's still counts as a day later.
    return last is None or now - last >= timedelta(days=days) - timedelta(hours=1)


def plan(races: list[elections.Election], generals: dict[str, date | None], waits: dict, last: dict, now: datetime,
         only: set[str] | None = None, force: bool = False) -> list[tuple[str, elections.Election]]:
    """The downloads that are due, in the order the stages run: [(stage, election)]."""
    due = []
    for stage in STAGES:
        if stage.name not in waits or (only is not None and stage.name not in only):
            continue
        served = set()
        for election in races:
            if stage.name in election.office.unsupported or (stage.name == "field" and not (election.spec.get("field") or election.spec.get("overview"))):
                continue
            shares = "all" if stage.name in SHARED else election.cycle if stage.name in BY_CYCLE else election.id
            if shares in served:
                continue
            days = waits[stage.name]["settled" if settled(generals.get(election.id), now.date()) else "active"]
            if stage.name in BY_CYCLE:
                worked = [last[key] for other in races if other.cycle == election.cycle
                          for key in [(stage.name, other.id)] if key in last]
                when = max(worked, default=None)
            else:
                when = last.get((stage.name, None if stage.name in SHARED else election.id))
            if force or is_due(when, days, now):
                due.append((stage.name, election))
                served.add(shares)
    return due


def generals(conn: psycopg.Connection, races: list[elections.Election]) -> dict[str, date | None]:
    return {election.id: conn.execute(
        "select max(c.held_on) from contest c join race r on r.id = c.race_id "
        "where r.cycle = %s and r.office = %s and c.stage = 'general'", (election.cycle, election.office.code)).fetchone()[0]
        for election in races}


def previous_coverage() -> dict:
    return json.loads(SITE_FILE.read_text()).get("coverage", {}) if SITE_FILE.exists() else {}


def site_file(conn: psycopg.Connection) -> dict:
    """What the site shows about its sources: each one, when it was last checked, and what is on file."""
    last = last_worked(conn)
    listed = []
    for source in register():
        stages = list(source.get("stages") or []) or ([source["logged_as"]] if source.get("logged_as") else [])
        times = [last[(stage, None)] for stage in stages if (stage, None) in last]
        listed.append({"id": source["id"], "what": source["what"], "name": source["name"], "url": source["url"],
                       # the stage left longest speaks for the source, so the date never claims too much
                       "checked": min(times).date().isoformat() if times else None})
    return {"sources": listed, "coverage": coverage.measure(conn)}


def write_site_file(conn: psycopg.Connection) -> dict:
    data = site_file(conn)
    SITE_FILE.write_text(json.dumps(data, indent=1) + "\n")
    return data


def run(conn: psycopg.Connection, dry: bool = False, only_sources: list[str] | None = None,
        only_elections: list[str] | None = None, force: bool = False) -> dict:
    spec = register()
    known = {source["id"] for source in spec}
    unknown = set(only_sources or []) - known
    if unknown:
        raise SystemExit(f"No source called {', '.join(sorted(unknown))}. Sources: {', '.join(sorted(known))}")
    now = datetime.now(timezone.utc)
    if not dry:
        db.migrate(conn)
    waits, last = how_often(spec), last_worked(conn)
    every = [elections.load(name) for name in elections.known()]
    wanted = [e for e in every if not only_elections or e.id in only_elections]
    only = {stage for source in spec if source["id"] in only_sources for stage in source.get("stages") or {}} \
        if only_sources else None
    due = plan(wanted, generals(conn, wanted), waits, last, now, only, force)
    outside = [name for name in ("statehouse", "offices-held") if name in waits and (only is None or name in only)]
    states = [state for state in sorted(statehouse.known()) if "statehouse" in outside and not only_elections and
              (force or is_due(last.get(("statehouse", f"legislature-{state}")), waits["statehouse"]["active"], now))]
    offices_due = "offices-held" in outside and not only_elections and (
        force or is_due(last.get(("offices-held", None)), waits["offices-held"]["active"], now))
    by_hand = {source["id"]: source["by_hand"] for source in spec if source.get("by_hand")}
    planned = {"due": [f"{stage} ({'all' if stage in SHARED else election.id})" for stage, election in due]
               + ([f"statehouse members ({len(states)} states)"] if states else [])
               + (["offices-held (all)"] if offices_due else []),
               "started_by_hand": by_hand}
    if dry:
        return planned

    before = coverage.measure(conn)
    conn.commit()                 # nothing is held open while waiting on a website
    failed, never_worked, done = {}, [], {}
    todo: dict[str, list[elections.Election]] = {}
    for stage, election in due:
        todo.setdefault(stage, []).append(election)
    # Polls come from the pages wiki-results reads, so new pages mean reading them for polls too.
    todo["polls"] = [e for e in wanted if e in todo.get("polls", []) + todo.get("wiki-results", [])
                     and "polls" not in e.office.unsupported]
    options = Options(refresh=True)

    if {"ballot-roster", "field", "wiki-results", "polls"} & {stage for stage, races in todo.items() if races}:
        done["wikipedia pages"] = pages = wikipedia.refresh_saved()
        if pages["refused"]:
            failed["wikipedia pages"] = f"{pages['refused']}; what could not be checked keeps its last copy and is due again"

    def note(name: str, error: str | None, worked_before: bool) -> None:
        if error:
            failed[name] = error
            if not worked_before:
                never_worked.append(name)

    for stage in STAGES:
        if stage.name in ("check", "publish"):
            continue
        if stage.name == "same-person":          # after everything that adds people, before anything counts them
            for state in states:
                try:
                    statehouse.run(conn, state, refresh=True, members_only=True)
                    done["statehouse"] = done.get("statehouse", 0) + 1
                except (Exception, SystemExit) as problem:
                    conn.rollback()
                    note(f"statehouse {state}", f"{type(problem).__name__}: {problem}"[:500],
                         ("statehouse", f"legislature-{state}") in last)
        if stage.name in REPLAYED:
            races = every[:1]                    # always: this repository's own files on top of what was downloaded
        else:
            races = todo.get(stage.name, [])
            if stage.name == "enrich-linked" and todo.get("wiki-results"):
                races = every[:1]                # only worth doing when the race pages may have named someone new
        for election in races:
            result, error = run_stage(conn, election, stage, options)
            shared = stage.name in SHARED
            name = stage.name if shared else f"{stage.name} {election.id}"
            note(name, error, stage.downloads and (stage.name, None if shared else election.id) in last)
            if error is None:
                done[name] = result
    if offices_due:
        from . import offices_held
        try:
            found = offices_held.run(conn, refresh=True)
            if found.get("blocked"):
                raise RuntimeError(found["blocked"])
            done["offices-held"] = True
        except (Exception, SystemExit) as problem:
            conn.rollback()
            note("offices-held", f"{type(problem).__name__}: {problem}"[:500], ("offices-held", None) in last)

    errors, warnings = [f"{name} has never worked, or is this repository's own: {failed[name]}" for name in never_worked], {}
    for election in every:
        found = checks.run(conn, election)
        errors += [f"{election.id}: {text}" for text in found["errors"]]
        warnings[election.id] = len(found["warnings"])
    conn.commit()
    after = coverage.measure(conn)
    errors += coverage.losses(previous_coverage() or before, after)
    report = {"ok": not errors, "ran": sorted(done), "failed": failed, "errors": errors, "warnings": warnings,
              "changed": coverage.changes(before, after), "published": False}
    if not errors:
        publish.run(conn)
        results.publish(conn)
        report["published"] = True
    return report
