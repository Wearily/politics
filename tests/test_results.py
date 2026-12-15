"""The results engine, against the local database. Everything is rolled back."""
from datetime import datetime, timedelta, timezone

import pytest

from pipeline import db, results

T0 = datetime(2030, 11, 5, 20, 0, tzinfo=timezone.utc)


@pytest.fixture
def conn():
    try:
        connection = db.connect()
        connection.execute("select 1 from contest limit 1")
    except Exception:
        pytest.skip("no local database")
    yield connection
    connection.rollback()
    connection.close()


def make_contest(conn):
    race_id = conn.execute(
        "insert into race (cycle, office, state, name, primary_type, primary_method, general_method) "
        "values (2030, 'us_senate', 'ZZ', 'Test', 'partisan', 'plurality', 'plurality') returning id").fetchone()[0]
    contest_id = conn.execute(
        "insert into contest (race_id, stage, method) values (%s, 'general', 'plurality') returning id",
        (race_id,)).fetchone()[0]
    people = [conn.execute("insert into person (full_name, last_name) values (%s, %s) returning id",
                           (name, name)).fetchone()[0] for name in ("Ada", "Bo")]
    for person_id in people:
        conn.execute("insert into race_candidate (race_id, person_id, is_active) values (%s, %s, true)",
                     (race_id, person_id))
    return race_id, contest_id, people


def snapshot(conn, contest_id, minutes, person_id, votes, area="state", share=None, round_number=1):
    conn.execute(
        "insert into result_snapshot (contest_id, reported_at, area, round, person_id, votes, "
        "expected_share_counted, source) values (%s, %s, %s, %s, %s, %s, %s, 'test')",
        (contest_id, T0 + timedelta(minutes=minutes), area, round_number, person_id, votes, share))


def test_the_count_is_the_latest_snapshot_at_the_clock_time(conn):
    race_id, contest_id, (ada, bo) = make_contest(conn)
    snapshot(conn, contest_id, 10, ada, 100, share=0.1)
    snapshot(conn, contest_id, 10, bo, 150, share=0.1)
    snapshot(conn, contest_id, 30, ada, 900, share=0.6)
    snapshot(conn, contest_id, 30, bo, 700, share=0.6)

    assert results.race_results(conn, race_id, T0) is None                    # before anything reported
    early = results.race_results(conn, race_id, T0 + timedelta(minutes=20))["contests"][0]
    assert [c["name"] for c in early["candidates"]] == ["Bo", "Ada"] and early["total_votes"] == 250
    late = results.race_results(conn, race_id, T0 + timedelta(minutes=40))["contests"][0]
    assert [c["votes"] for c in late["candidates"]] == [900, 700]
    assert late["expected_share_counted"] == 0.6 and late["status"] == "counting"
    assert late["candidates"][0]["share"] == 0.5625


def test_areas_are_added_up_when_there_is_no_statewide_row(conn):
    race_id, contest_id, (ada, bo) = make_contest(conn)
    snapshot(conn, contest_id, 10, ada, 40, area="county:1")
    snapshot(conn, contest_id, 10, ada, 60, area="county:2")
    snapshot(conn, contest_id, 20, ada, 75, area="county:2")                    # county 2 updates
    snapshot(conn, contest_id, 10, bo, 30, area="county:1")
    contest = results.race_results(conn, race_id, T0 + timedelta(hours=1))["contests"][0]
    assert {c["name"]: c["votes"] for c in contest["candidates"]} == {"Ada": 115, "Bo": 30}


def test_a_race_is_projected_only_once_an_outlet_has_called_it(conn):
    race_id, contest_id, (ada, bo) = make_contest(conn)
    snapshot(conn, contest_id, 10, ada, 900)
    snapshot(conn, contest_id, 10, bo, 100)                                       # a landslide is still "counting"
    conn.execute("insert into projection (contest_id, outlet, person_id, called_at, source_url) "
                 "values (%s, 'Outlet', %s, %s, 'https://example.com/call')", (contest_id, ada, T0 + timedelta(minutes=50)))
    before = results.race_results(conn, race_id, T0 + timedelta(minutes=40))["contests"][0]
    after = results.race_results(conn, race_id, T0 + timedelta(minutes=60))["contests"][0]
    assert before["status"] == "counting" and before["projections"] == []
    assert after["status"] == "projected" and after["projections"][0]["name"] == "Ada"


def test_ranked_choice_shows_the_latest_round(conn):
    race_id, contest_id, (ada, bo) = make_contest(conn)
    snapshot(conn, contest_id, 10, ada, 45)
    snapshot(conn, contest_id, 10, bo, 40)
    snapshot(conn, contest_id, 60, ada, 49, round_number=2)
    snapshot(conn, contest_id, 60, bo, 51, round_number=2)
    contest = results.race_results(conn, race_id, T0 + timedelta(hours=2))["contests"][0]
    assert (contest["round"], contest["rounds"]) == (2, 2) and contest["candidates"][0]["name"] == "Bo"


def test_a_projection_needs_a_source_link(conn):
    with pytest.raises(SystemExit):
        results.add_projection(conn, "tx", "general", "Outlet", 1, "trust me")
