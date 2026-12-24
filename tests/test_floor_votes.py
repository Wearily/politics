"""What a voting record is measured by: floor votes, and absences only where a chamber lists them."""

import pytest

from pipeline import db, publish


@pytest.fixture
def conn():
    try:
        conn = db.connect()
    except Exception:
        pytest.skip("no database")
    publish.typical_missed.cache_clear()
    yield conn
    conn.rollback()
    conn.close()
    publish.typical_missed.cache_clear()


def seated(conn, chamber: str, absences: int, committee: int = 0) -> int:
    """A member with 100 floor votes, some missed, and some votes in committee."""
    person = conn.execute("insert into person (full_name, last_name) values ('Test Member', 'Member') returning id").fetchone()[0]
    for number in range(100 + committee):
        question = "Committee vote (Rules): Report Bill" if number >= 100 else "Final passage"
        roll = conn.execute("insert into roll_call (chamber, session, number, held_on, question, vote_type, yeas, nays) "
                            "values (%s, 'test', %s, '2026-01-02', %s, 'passage', 10, 5) returning id",
                            (chamber, number, question)).fetchone()[0]
        conn.execute("insert into vote_cast (roll_call_id, person_id, vote) values (%s, %s, %s)",
                     (roll, person, "absent" if number < absences or number >= 100 else "yea"))
    return person


def test_votes_in_committee_are_left_out_of_what_was_missed(conn):
    person = seated(conn, "zz:lower", absences=8, committee=30)
    assert publish.missed(conn, person) == {"share": 0.08, "typical": 0.08}


def test_a_chamber_that_never_lists_absences_shows_no_share(conn):
    person = seated(conn, "zz:upper", absences=0)
    assert publish.missed(conn, person) is None
