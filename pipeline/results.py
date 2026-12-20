"""Election results: what the count looked like at any moment, written as the
small files the site polls. See docs/3-features.md, section 3.7.

Snapshots are only ever added. "Now" is the latest snapshot at or before a
clock time, so the live site and a replay are the same code with a different
clock. The site never decides a race: a contest is shown as projected only
when a projection row from a named outlet exists, and as final only when its
status says the state has certified it.

    python -m pipeline results publish [--as-of 2026-11-03T21:00:00-05:00]
    python -m pipeline results replay --from ... --to ... --step-minutes 10 [--pause 2]
    python -m pipeline results project --race tx --outlet "..." --candidate 566 --url ... [--at ...]
"""

import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg

from .publish import OUT, PUBLISHED_OFFICES, slug

RESULTS = OUT / "results"
STAGE_ORDER = ["primary", "primary_runoff", "general", "general_runoff"]


def contest_state(conn: psycopg.Connection, contest_id: int, as_of: datetime) -> dict | None:
    """The count in one contest as it stood at `as_of`, or None if nothing had
    been reported. Uses the statewide rows when a source gives them, otherwise
    adds up the areas."""
    rows = conn.execute(
        """
        select distinct on (area, round, person_id)
               area, round, person_id, votes, expected_share_counted, reported_at, source
        from result_snapshot
        where contest_id = %s and reported_at <= %s
        order by area, round, person_id, reported_at desc
        """, (contest_id, as_of)).fetchall()
    if not rows:
        return None
    statewide = [r for r in rows if r[0] == "state"]
    use = statewide or rows
    rounds: dict[int, dict[int | None, int]] = {}
    for _, round_number, person_id, votes, *_ in use:
        totals = rounds.setdefault(round_number, {})
        totals[person_id] = totals.get(person_id, 0) + int(votes)
    shares = [float(r[4]) for r in statewide if r[4] is not None]
    return {
        "rounds": rounds,
        "expected_share_counted": max(shares) if shares else None,
        "updated": max(r[5] for r in use),
        "sources": sorted({r[6] for r in use}),
    }


def race_results(conn: psycopg.Connection, race_id: int, as_of: datetime) -> dict | None:
    """Every contest of a race that has started reporting, latest stage last."""
    names = dict(conn.execute(
        "select p.id, coalesce(p.display_name, p.full_name) from person p "
        "join race_candidate rc on rc.person_id = p.id where rc.race_id = %s", (race_id,)).fetchall())
    parties = dict(conn.execute(
        "select person_id, party_code from race_candidate where race_id = %s", (race_id,)).fetchall())
    contests = []
    for contest_id, stage, party, method, status in conn.execute(
            "select id, stage, party, method, status from contest where race_id = %s", (race_id,)):
        state = contest_state(conn, contest_id, as_of)
        if state is None:
            continue
        last_round = max(state["rounds"])
        totals = state["rounds"][last_round]
        total_votes = sum(totals.values())
        projections = [
            {"outlet": outlet, "candidate": person_id, "name": names.get(person_id),
             "called_at": called_at.isoformat(), "source": url}
            for outlet, person_id, called_at, url in conn.execute(
                "select outlet, person_id, called_at, source_url from projection "
                "where contest_id = %s and called_at <= %s order by called_at", (contest_id, as_of))]
        outcomes = dict(conn.execute(
            "select person_id, outcome from candidacy where contest_id = %s and outcome is not null", (contest_id,)).fetchall())
        contests.append({
            "stage": stage, "party": party, "method": method,
            # certified by the state / at least one outlet has projected / still counting
            "status": "final" if status == "final" else "projected" if projections else "counting",
            "round": last_round, "rounds": len(state["rounds"]),
            "expected_share_counted": state["expected_share_counted"],
            "updated": state["updated"].isoformat(),
            "total_votes": total_votes,
            "candidates": sorted(
                ({"id": person_id, "name": names.get(person_id, "Other candidates"), "party": parties.get(person_id),
                  "outcome": outcomes.get(person_id),
                  "votes": votes, "share": round(votes / total_votes, 4) if total_votes else 0.0}
                 for person_id, votes in totals.items()),
                key=lambda c: -c["votes"]),
            "projections": projections,
            "simulated": state["sources"] == ["simulation"],
            "sources": [source for source in state["sources"] if source.startswith("http")],
        })
    if not contests:
        return None
    contests.sort(key=lambda c: (STAGE_ORDER.index(c["stage"]), c["party"] or ""))
    return {"contests": contests, "as_of": as_of.isoformat()}


def publish(conn: psycopg.Connection, as_of: datetime | None = None, cycle: int = 2026) -> dict:
    as_of = as_of or datetime.now(timezone.utc)
    RESULTS.mkdir(parents=True, exist_ok=True)
    index = {}
    for race_id, state, special, district, office in conn.execute(
            "select id, state, is_special, district, office from race where cycle = %s and office = any(%s)",
            (cycle, list(PUBLISHED_OFFICES))).fetchall():
        race_slug = slug(state, special, district, office, cycle)
        data = race_results(conn, race_id, as_of)
        path = RESULTS / f"{race_slug}.json"
        if data is None:
            path.unlink(missing_ok=True)
            continue
        _write(path, data)
        index[race_slug] = data["contests"][-1]["status"]       # the latest stage speaks for the race
    _write(RESULTS / "index.json", {"as_of": as_of.isoformat(), "races": index})
    return {"as_of": as_of.isoformat(), "races_reporting": len(index),
            "by_status": {s: list(index.values()).count(s) for s in sorted(set(index.values()))}}


def _write(path: Path, data: dict) -> None:
    """Write then rename, so a page never reads half a file."""
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, separators=(",", ":")))
    temporary.replace(path)


def replay(conn: psycopg.Connection, start: datetime, end: datetime, step: timedelta,
           pause_seconds: float = 0.0) -> dict:
    """Publish the night again from stored snapshots, moving the clock forward
    one step at a time."""
    steps, clock, last = 0, start, None
    while clock <= end:
        last = publish(conn, clock)
        steps += 1
        clock += step
        if pause_seconds:
            time.sleep(pause_seconds)
    return {"steps": steps, "final": last}


def add_projection(conn: psycopg.Connection, race_slug: str, stage: str, outlet: str, person_id: int,
                   source_url: str, called_at: datetime | None = None) -> dict:
    """Record that an outlet has projected a winner. The link to the outlet's
    own call is required: no link, no check mark."""
    if not source_url.startswith(("http://", "https://")):
        raise SystemExit("A projection needs a link to the outlet's own call.")
    state, special = race_slug.split("-")[0].upper(), race_slug.endswith("-special")
    row = conn.execute(
        "select c.id from contest c join race r on r.id = c.race_id "
        "where r.state = %s and r.is_special = %s and c.stage = %s and c.party is null", (state, special, stage)).fetchone()
    if row is None:
        raise SystemExit(f"No {stage} contest found for {race_slug}.")
    conn.execute(
        "insert into projection (contest_id, outlet, person_id, called_at, source_url) values (%s, %s, %s, %s, %s) "
        "on conflict (contest_id, outlet) do update set person_id = excluded.person_id, "
        "called_at = excluded.called_at, source_url = excluded.source_url",
        (row[0], outlet, person_id, called_at or datetime.now(timezone.utc), source_url))
    conn.commit()
    return {"contest_id": row[0], "outlet": outlet, "candidate": person_id}
