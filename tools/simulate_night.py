"""Writes a made-up election night into the results tables, to rehearse the
results pages and the replay. Nothing here is real: every row is tagged
'simulation', the pages show a banner when that is all they have, and the
"outlets" are test names.

    python tools/simulate_night.py            write the made-up night
    python tools/simulate_night.py --clear    remove it again
"""

import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline import db  # noqa: E402

SOURCE = "simulation"
OUTLETS = ["Test Desk A", "Test Desk B", "Test Desk C"]
START = datetime(2026, 11, 3, 19, 0, tzinfo=timezone(timedelta(hours=-5)))
STEPS = 28                     # one snapshot every ten minutes
RACES = ["ME", "TX", "GA", "NC", "AK", "MI"]


def clear(conn) -> None:
    conn.execute("delete from result_snapshot where source = %s", (SOURCE,))
    conn.execute("delete from projection where outlet = any(%s)", (OUTLETS,))
    conn.commit()


def simulate(conn, seed: int = 7) -> dict:
    clear(conn)
    rng = random.Random(seed)
    written = 0
    for state in RACES:
        contest_id, method = conn.execute(
            "select c.id, c.method from contest c join race r on r.id = c.race_id "
            "where r.state = %s and c.stage = 'general'", (state,)).fetchone()
        people = [row[0] for row in conn.execute(
            "select rc.person_id from race_candidate rc join race r on r.id = rc.race_id "
            "where r.state = %s and rc.is_active order by rc.receipts desc nulls last limit 3", (state,))]
        turnout = rng.randint(600_000, 6_000_000)
        final = [rng.uniform(0.40, 0.52), 0.0, rng.uniform(0.02, 0.07)][:len(people)]
        if len(people) > 1:
            final[1] = 1 - final[0] - (final[2] if len(people) > 2 else 0) - 0.01      # 1% to "other"
        lean = rng.uniform(-0.08, 0.08)          # early returns favour one side, then even out
        for step in range(1, STEPS + 1):
            counted = min(1.0, (step / STEPS) ** 1.6 * rng.uniform(0.97, 1.03))
            if step == STEPS:
                counted = 1.0
            at = START + timedelta(minutes=10 * step)
            drift = lean * (1 - counted)
            shares = list(final)
            if len(shares) > 1:
                shares[0] += drift
                shares[1] -= drift
            for person_id, share in zip(people, shares):
                conn.execute(
                    "insert into result_snapshot (contest_id, reported_at, area, round, person_id, votes, "
                    "expected_share_counted, source) values (%s, %s, 'state', 1, %s, %s, %s, %s)",
                    (contest_id, at, person_id, int(turnout * counted * share), round(counted, 3), SOURCE))
                written += 1
            conn.execute(
                "insert into result_snapshot (contest_id, reported_at, area, round, person_id, votes, "
                "expected_share_counted, source) values (%s, %s, 'state', 1, null, %s, %s, %s)",
                (contest_id, at, int(turnout * counted * 0.01), round(counted, 3), SOURCE))
            written += 1
        # a ranked-choice contest with no majority gets a second round at the end
        if method == "ranked_choice" and len(people) > 2 and max(final) < 0.5:
            at = START + timedelta(minutes=10 * STEPS + 30)
            moved = turnout * (final[2] + 0.01)
            for person_id, share, gain in zip(people[:2], final[:2], (0.45, 0.40)):
                conn.execute(
                    "insert into result_snapshot (contest_id, reported_at, area, round, person_id, votes, "
                    "expected_share_counted, source) values (%s, %s, 'state', 2, %s, %s, 1, %s)",
                    (contest_id, at, person_id, int(turnout * share + moved * gain), SOURCE))
                written += 1
        leader = people[0] if len(people) < 2 or final[0] >= final[1] else people[1]
        margin = abs(final[0] - final[1]) if len(people) > 1 else 1.0
        for n, outlet in enumerate(OUTLETS):
            if margin < 0.02 and n > 0:
                continue                              # a close race: most desks hold off
            called = START + timedelta(minutes=int(10 * STEPS * max(0.25, 0.9 - margin * 6)) + 17 * n)
            conn.execute(
                "insert into projection (contest_id, outlet, person_id, called_at, source_url) "
                "values (%s, %s, %s, %s, 'https://example.com/test-call')", (contest_id, outlet, leader, called))
    conn.commit()
    return {"snapshots": written, "races": RACES, "from": START.isoformat(),
            "to": (START + timedelta(minutes=10 * STEPS + 30)).isoformat()}


if __name__ == "__main__":
    with db.connect() as connection:
        if "--clear" in sys.argv:
            clear(connection)
            print("cleared")
        else:
            print(simulate(connection))
