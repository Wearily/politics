"""One command that takes an election from nothing to published files.

    python -m pipeline run [--election us-senate-2026] [--refresh] [--max-age HOURS]
                           [--only stage,stage] [--skip stage,stage] [--from stage] [--label N]
    python -m pipeline status [--election ...]

Stages run in the order below. Every one can be run again safely: it loads
over what is there. Nothing in a plain run calls a model; bills are read by
one only with --label N, and each reading is saved so it is never paid for
twice (pipeline/judgments.py).

A stage marked optional reads a source that is sometimes down or changes its
layout. If one fails, the failure is recorded, the data it loaded last time
stays in place, and the run carries on; if it has never worked for this
election there is nothing to fall back on, and nothing is published. A
failure anywhere else stops the run.
The checks run before publishing; if any fails, nothing is published.
"""

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable

import psycopg

from . import (ballot_roster, bills, checks, committees, congress, corrections, db, election_calendar, elections, enrich, field, governors, issue_readings, judgments, label_bills, money, polls,
               overview, publish, race_issues, reused_bills, roster, same_person, score_record, taxonomy, vote_context, vote_reasons, votes, wikipedia)


@dataclass(frozen=True)
class Stage:
    name: str
    does: str
    run: Callable                 # (conn, election, options) -> dict
    downloads: bool = False       # reads an outside source, so --max-age can skip it
    optional: bool = False        # a failure is recorded and the run carries on


@dataclass(frozen=True)
class Options:
    refresh: bool = False
    since_congress: int = 113
    label: int = 0


STAGES = [
    Stage("load-taxonomy", "load the scales and questions",
          lambda conn, e, o: taxonomy.load_taxonomy(conn)),
    Stage("roster", "races from the election file, candidates from FEC registrations",
          lambda conn, e, o: roster.run(conn, e, refresh=o.refresh), downloads=True),
    Stage("ballot-roster", "candidates from the ballots, for an office with no FEC filers",
          lambda conn, e, o: ballot_roster.run(conn, e, refresh=o.refresh), downloads=True, optional=True),
    Stage("field", "who holds each seat, who has declared and who says they may run, from the pages the election file names",
          lambda conn, e, o: (overview if e.spec.get("overview") else field).run(conn, e, refresh=o.refresh), downloads=True, optional=True),
    Stage("race-issues", "issues that matter in one race only, from data/race_issues",
          lambda conn, e, o: race_issues.run(conn)),
    Stage("identity", "replay reviewers' saved decisions on who is who",
          lambda conn, e, o: judgments.apply_identity(conn)),
    Stage("congress", "everyone sitting in Congress, whether or not their seat is up",
          lambda conn, e, o: congress.run(conn, refresh=o.refresh), downloads=True),
    Stage("calendar", "official primary and runoff dates",
          lambda conn, e, o: election_calendar.run(conn, cycle=e.cycle, refresh=o.refresh),
          downloads=True, optional=True),
    Stage("enrich", "everyday names, photos, birth dates and sites from Wikidata",
          lambda conn, e, o: enrich.run(conn, refresh=o.refresh), downloads=True, optional=True),
    Stage("votes", "roll calls and how each rostered member voted",
          lambda conn, e, o: votes.run(conn, since_congress=o.since_congress, refresh=o.refresh), downloads=True),
    Stage("committees", "the committees each member of Congress sits on",
          lambda conn, e, o: committees.run(conn, refresh=o.refresh), downloads=True, optional=True),
    Stage("bills", "titles, official summaries and sponsors of the bills voted on",
          lambda conn, e, o: bills.run(conn, since_congress=o.since_congress, refresh=o.refresh), downloads=True),
    Stage("vote-context", "bills changed since their summary was written, and the debate before each vote",
          lambda conn, e, o: vote_context.run(conn, since_congress=o.since_congress), downloads=True, optional=True),
    Stage("reused-bills", "votes held when the bill was still another bill",
          lambda conn, e, o: reused_bills.run(conn, since_congress=o.since_congress), optional=True),
    Stage("vote-reasons", "replay saved readings of why members voted as they did",
          lambda conn, e, o: vote_reasons.apply(conn)),
    Stage("readings", "replay saved readings of bills; read new ones only with --label",
          lambda conn, e, o: _readings(conn, o)),
    Stage("governors", "bills each governor signed or vetoed, from the state files on disk",
          lambda conn, e, o: governors.run(conn)),
    Stage("score-record", "votes, sponsorships, signatures and vetoes on read bills -> record positions",
          lambda conn, e, o: score_record.run(conn)),
    Stage("stated", "replay saved quotes -> stated positions",
          lambda conn, e, o: judgments.apply_stated(conn)),
    Stage("wiki-results", "results, withdrawals and campaign sites from each race's Wikipedia page",
          lambda conn, e, o: wikipedia.run(conn, cycle=e.cycle, refresh=o.refresh, office=e.office.code,
                                             page_titles=e.spec.get("pages")), downloads=True, optional=True),
    Stage("enrich-linked", "photos and birth dates for people the race pages just linked to Wikidata",
          lambda conn, e, o: enrich.run(conn, refresh=o.refresh), downloads=True, optional=True),
    Stage("same-person", "join records of one person that came from different lists",
          lambda conn, e, o: same_person.run(conn)),
    Stage("money", "where each campaign's money came from, and outside spending",
          lambda conn, e, o: money.run(conn, e, refresh=o.refresh), downloads=True, optional=True),
    Stage("donors", "where larger donors live and work (a 3 GB download the first time)",
          lambda conn, e, o: money.load_donors(conn, e, refresh=o.refresh), downloads=True, optional=True),
    Stage("polls", "opinion polls from each race's Wikipedia page",
          lambda conn, e, o: polls.run(conn, cycle=e.cycle), downloads=True, optional=True),
    Stage("corrections", "facts and candidates entered by hand, from data/corrections.yaml",
          lambda conn, e, o: corrections.run(conn)),
    Stage("check", "refuse to publish data that looks wrong",
          lambda conn, e, o: checks.run(conn, e)),
    Stage("publish", "write the files the website reads",
          lambda conn, e, o: publish.run(conn)),
]
NAMES = [stage.name for stage in STAGES]


def _readings(conn: psycopg.Connection, options: Options) -> dict:
    result = judgments.apply_readings(conn)
    result["later_issues"] = issue_readings.apply(conn)
    result["plain_summaries"] = judgments.apply_summaries(conn)
    if options.label:
        result["read_now"] = label_bills.run(conn, limit=options.label)
    return result


def _last_ok(conn: psycopg.Connection, election_id: str, stage: str) -> datetime | None:
    return conn.execute(
        "select max(finished_at) from pipeline_run where election = %s and stage = %s and error is null",
        (election_id, stage)).fetchone()[0]


def plan(only: list[str] | None, start: str | None, skip: list[str] | None = None) -> list[Stage]:
    for name in (only or []) + (skip or []) + ([start] if start else []):
        if name not in NAMES:
            raise SystemExit(f"No stage called {name}. Stages: {', '.join(NAMES)}")
    stages = [s for s in STAGES if (not only or s.name in only) and s.name not in (skip or [])]
    return stages[[s.name for s in stages].index(start):] if start else stages


def run_stage(conn: psycopg.Connection, election: elections.Election, stage: Stage,
              options: Options) -> tuple[dict | None, str | None]:
    """One stage, kept whole or undone whole, with a line in pipeline_run either way: (result, error)."""
    run_id = conn.execute(
        "insert into pipeline_run (stage, election) values (%s, %s) returning id",
        (stage.name, election.id)).fetchone()[0]
    conn.commit()
    wikipedia.NOT_REFRESHED.clear()          # each stage answers for the pages it reads itself
    try:
        result, error = stage.run(conn, election, options), None
        if stage.downloads and not options.refresh and isinstance(result, dict):
            result = {**result, "from_saved_copies": True}          # not a fresh look at the source
        elif wikipedia.NOT_REFRESHED and isinstance(result, dict):
            result = {**result, "pages_not_refreshed": sorted(set(wikipedia.NOT_REFRESHED))}
        conn.commit()
    except (Exception, SystemExit) as problem:
        conn.rollback()
        result, error = None, f"{type(problem).__name__}: {problem}"[:2000]
    conn.execute("update pipeline_run set finished_at = now(), summary = %s, error = %s where id = %s",
                 (json.dumps(result, default=str) if result is not None else None, error, run_id))
    conn.commit()
    return result, error


def run(conn: psycopg.Connection, election: elections.Election, options: Options = Options(),
        only: list[str] | None = None, start: str | None = None, max_age_hours: float = 0,
        skip: list[str] | None = None) -> dict:
    report, failed, blocked = {"migrate": {"applied": db.migrate(conn)}}, [], False
    for stage in plan(only, start, skip):
        if stage.name in election.office.unsupported:
            report[stage.name] = {"skipped": f"not built for {election.office.title} races yet"}
            continue
        if stage.name == "publish" and blocked:
            report[stage.name] = {"skipped": "the checks failed, or a stage failed with no earlier data to fall back on"}
            continue
        if stage.downloads and max_age_hours:
            last = _last_ok(conn, election.id, stage.name)
            if last and datetime.now(timezone.utc) - last < timedelta(hours=max_age_hours):
                report[stage.name] = {"skipped": f"ran at {last:%Y-%m-%d %H:%M} UTC"}
                continue
        result, error = run_stage(conn, election, stage, options)
        if stage.name == "check" and result and result["errors"]:
            blocked = True
        report[stage.name] = result if error is None else {"failed": error}
        if error:
            failed.append(stage.name)
            if not stage.optional:
                break
            if _last_ok(conn, election.id, stage.name) is None:
                # Carrying on is safe only when an earlier run's data is still in place.
                blocked = True
                report[stage.name]["failed"] += " (never worked for this election, so nothing is published)"
    optional = {stage.name for stage in STAGES if stage.optional}
    published = not {"skipped", "failed"} & set(report.get("publish") or {"skipped": "not reached"})
    return {"election": election.id, "ok": not blocked and set(failed) <= optional, "failed": failed,
            "published": published, "stages": report}


def status(conn: psycopg.Connection, election: elections.Election) -> dict:
    """When each stage last worked for this election, and what is waiting on a person."""
    stages = {}
    for stage in STAGES:
        if stage.name in election.office.unsupported:
            stages[stage.name] = "not built for this office"
            continue
        row = conn.execute(
            "select finished_at, error from pipeline_run where election = %s and stage = %s "
            "order by started_at desc limit 1", (election.id, stage.name)).fetchone()
        last = _last_ok(conn, election.id, stage.name)
        text = f"ok {last:%Y-%m-%d %H:%M} UTC" if last else "never run"
        if row and row[1]:
            text += f"; LAST RUN FAILED: {row[1][:200]}"
        stages[stage.name] = text
    waiting = dict(conn.execute(
        "select kind, count(*) from review_item where status = 'open' group by kind order by kind").fetchall())
    return {"election": election.id, "stages": stages, "saved_judgments": judgments.status(conn),
            "bills_waiting_to_be_read": len(label_bills.pending(conn, None)),
            "waiting_for_a_reviewer": waiting}
