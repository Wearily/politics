"""The official calendar for every office, and the automatic check of each race's written rules."""
import json

import pytest

from pipeline import checks, db, election_calendar, elections
from pipeline.checks import compare_rules

PLURALITY = {"primary_type": "partisan", "primary_method": "plurality",
             "primary_runoff_threshold": None, "general_method": "plurality"}
RUNOFF = {**PLURALITY, "primary_method": "majority_runoff", "primary_runoff_threshold": 0.5}


def event(code, date, state="ZZ", district=None, party=None):
    return {"election_state": state, "election_type_id": code, "election_type_full": code, "election_date": date,
            "election_district": district, "election_party": party, "election_notes": None}


# --- reading the calendar ---

def test_only_regular_events_set_dates():
    events = [event("P", "2026-06-02"), event("R", "2026-06-23", district=" "), event("G", "2026-11-03", district="00"),
              event("SP", "2026-03-10", district="07"),        # a special election in one district
              event("P", "2026-05-01", party="LIB"),           # one party's event
              event("C", "2026-04-11")]                        # a convention
    assert election_calendar.regular_dates(events) == {"P": "2026-06-02", "R": "2026-06-23", "G": "2026-11-03"}


def test_an_event_belongs_to_its_own_district_only():
    events = [event("P", "2026-06-02"), event("SP", "2026-03-10", district="7")]
    assert len(election_calendar.events_for(events, "07", only_seat=False)) == 2
    assert len(election_calendar.events_for(events, "03", only_seat=False)) == 1
    assert len(election_calendar.events_for(events, "00", only_seat=True)) == 2


def test_a_district_that_votes_on_its_own_day_takes_its_own_dates():
    """Alabama in 2026: some districts held their primary in May, the redrawn ones in August."""
    events = [event("P", "2026-05-19", district="05"), event("PR", "2026-06-16", district="05"),
              event("P", "2026-08-11", district="07"), event("R", "2026-06-16"), event("G", "2026-11-03")]
    fifth = election_calendar.regular_dates(election_calendar.events_for(events, "05", only_seat=False))
    seventh = election_calendar.regular_dates(election_calendar.events_for(events, "07", only_seat=False))
    assert fifth == {"P": "2026-05-19", "R": "2026-06-16", "G": "2026-11-03"}
    # The statewide runoff came before the seventh's primary, so it is not the seventh's runoff.
    assert seventh == {"P": "2026-08-11", "G": "2026-11-03"}


class Reply:
    def __init__(self, status, body=None, headers=None):
        self.status_code, self.headers = status, headers or {}
        self.content = json.dumps(body or {}).encode()

    def json(self):
        return json.loads(self.content)

    def raise_for_status(self):
        assert self.status_code == 200


def test_every_page_is_fetched_once_and_then_read_from_the_cache(tmp_path, monkeypatch):
    asked = []

    def request_page(cycle, office, page):
        asked.append(page)
        return Reply(200, {"results": [event("P", f"2026-06-0{page}")], "pagination": {"pages": 3}})

    monkeypatch.setattr(election_calendar.sources, "CACHE", tmp_path)
    monkeypatch.setattr(election_calendar, "_request_page", request_page)
    assert len(election_calendar.fetch_events(2026, office="H")) == 3
    assert len(election_calendar.fetch_events(2026, office="H")) == 3
    assert asked == [1, 2, 3]
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        "fec_election_dates_2026_H.json", "fec_election_dates_2026_H_p2.json", "fec_election_dates_2026_H_p3.json"]


def test_a_refusal_is_waited_out_politely_and_a_long_one_is_not_hammered(tmp_path, monkeypatch):
    replies = [Reply(429, headers={"Retry-After": "20"}), Reply(200, {"results": [], "pagination": {"pages": 1}})]
    waits = []
    monkeypatch.setattr(election_calendar.sources, "CACHE", tmp_path)
    monkeypatch.setattr(election_calendar, "_request_page", lambda *args: replies.pop(0))
    monkeypatch.setattr(election_calendar.time, "sleep", waits.append)
    assert election_calendar.fetch_events(2026, office="H") == []
    assert waits == [election_calendar.RETRY_WAIT_SECONDS]       # never sooner than several minutes

    asked = []
    monkeypatch.setattr(election_calendar, "_request_page",
                        lambda *args: asked.append(1) or Reply(429, headers={"Retry-After": "4000"}))
    with pytest.raises(RuntimeError, match="rate limit"):
        election_calendar.fetch_events(2027, office="H")
    assert asked == [1] and len(waits) == 1                      # asked once, told to wait an hour, stopped


def test_a_refusal_falls_back_on_the_saved_copy(tmp_path, monkeypatch):
    monkeypatch.setattr(election_calendar.sources, "CACHE", tmp_path)
    (tmp_path / "fec_election_dates_2026_S.json").write_text(
        json.dumps({"results": [event("G", "2026-11-03")], "pagination": {"pages": 1}}))
    monkeypatch.setattr(election_calendar, "_request_page", lambda *args: Reply(429, headers={"Retry-After": "60"}))
    assert len(election_calendar.fetch_events(2026, refresh=True)) == 1


def test_the_calendar_is_read_for_the_house_and_given_to_governors():
    assert "calendar" not in elections.OFFICES["us_house"].unsupported
    assert "calendar" not in elections.OFFICES["governor"].unsupported


# --- the rule check ---

def test_rules_that_fit_the_calendar_and_the_count_agree():
    check, basis, note = compare_rules(RUNOFF, {"P", "R", "G"}, [
        {"stage": "primary", "party": "REP", "advanced": [0.41, 0.33]},
        {"stage": "primary_runoff", "party": "REP", "advanced": [0.55]}])
    assert (check, basis) == ("agrees", "calendar and count")
    assert note == ("Agrees: the FEC calendar lists a primary runoff and no general runoff; "
                    "in the count, a runoff followed the REP primary.")


def test_with_no_results_the_check_rests_on_the_calendar_alone():
    assert compare_rules(PLURALITY, {"P", "G"}, [])[:2] == ("agrees", "calendar")
    # A primary won outright says nothing about runoffs, so the count adds nothing.
    assert compare_rules(PLURALITY, {"P", "G"}, [{"stage": "primary", "party": "DEM", "advanced": [0.7]}])[1] == "calendar"


def test_nothing_to_compare_is_not_agreement():
    assert compare_rules(PLURALITY, None, []) == (None, None, None)
    assert compare_rules(RUNOFF, None, [{"stage": "primary", "party": "DEM", "advanced": [0.8]}]) == (None, None, None)


def test_a_runoff_the_rules_do_not_provide_for_differs():
    check, basis, note = compare_rules(PLURALITY, {"P", "G", "GR"}, [
        {"stage": "general", "party": None, "advanced": [0.18, 0.17]},
        {"stage": "general_runoff", "party": None, "advanced": [0.58]}])
    assert (check, basis) == ("differs", "calendar and count")
    assert note.startswith("Differs: the FEC calendar lists a general runoff where the rules say plurality; "
                           "in the count, a general runoff was held, but the rules say plurality.")
    assert compare_rules(PLURALITY, None, [{"stage": "primary_runoff", "party": "DEM", "advanced": [0.6]}])[0] == "differs"


def test_a_runoff_the_calendar_does_not_list_differs():
    check, _, note = compare_rules(RUNOFF, {"P", "G"}, [])
    assert check == "differs" and "no primary runoff where the rules expect one" in note


def test_a_nominee_under_the_threshold_with_no_runoff():
    primary = [{"stage": "primary", "party": "REP", "advanced": [0.43]}]
    # With no calendar to back the rule, the count contradicts it.
    check, basis, note = compare_rules(RUNOFF, None, primary)
    assert (check, basis) == ("differs", "count") and "led with 43%, under the 50%" in note
    # Where the calendar schedules the runoff the rule stands; the missing runoff is noted, not counted.
    check, basis, note = compare_rules(RUNOFF, {"P", "R", "G"}, primary)
    assert (check, basis) == ("agrees", "calendar") and "Not settled: in the count, the REP primary was led with 43%" in note
    # A lower threshold (North Carolina's 30%) is respected.
    assert compare_rules({**RUNOFF, "primary_runoff_threshold": 0.3}, None, primary) == (None, None, None)


def test_a_win_with_under_half_and_no_runoff_supports_plurality():
    check, basis, note = compare_rules(PLURALITY, None, [
        {"stage": "primary", "party": "DEM", "advanced": [0.48]}, {"stage": "general", "party": None, "advanced": [0.49]}])
    assert (check, basis) == ("agrees", "count")
    assert "the DEM primary was won with 48% and no runoff followed" in note and "the general was won with 49%" in note


def test_how_many_went_on_from_a_primary():
    top_two = {**PLURALITY, "primary_type": "top_two"}
    assert compare_rules(top_two, None, [{"stage": "primary", "party": None, "advanced": [0.4, 0.3]}])[0] == "agrees"
    assert compare_rules(top_two, None, [{"stage": "primary", "party": None, "advanced": [0.4, 0.3, 0.2]}])[0] == "differs"
    assert compare_rules(PLURALITY, None, [{"stage": "primary", "party": "DEM", "advanced": [0.4, 0.3]}])[0] == "differs"
    # Fewer than the rule allows proves nothing: a candidate may not be on file.
    assert compare_rules(top_two, None, [{"stage": "primary", "party": None, "advanced": [0.4]}]) == (None, None, None)


def test_ranked_choice_is_said_to_be_unsettled():
    rules = {**PLURALITY, "general_method": "ranked_choice"}
    assert "Not settled: ranked-choice" in compare_rules(rules, {"P", "G"}, [])[2]


# --- against the local database; everything is rolled back ---

@pytest.fixture
def conn():
    try:
        connection = db.connect()
        connection.execute("select rules_check from race limit 1")
    except Exception:
        pytest.skip("no local database")
    yield connection
    connection.rollback()
    connection.close()


def make_race(conn, office, district=None, primary_method="plurality", general_method="plurality"):
    race_id = conn.execute(
        "insert into race (cycle, office, state, district, name, primary_type, primary_method, "
        "primary_runoff_threshold, general_method) values (2030, %s, 'ZZ', %s, %s, 'partisan', %s, %s, %s) returning id",
        (office, district, f"Test {office} {district}", primary_method,
         0.5 if primary_method == "majority_runoff" else None, general_method)).fetchone()[0]
    for stage, party in (("primary", "DEM"), ("primary", "REP"), ("general", None)):
        conn.execute("insert into contest (race_id, stage, party, method) values (%s, %s, %s, 'plurality')",
                     (race_id, stage, party))
    return race_id


def add_result(conn, race_id, stage, party, shares):
    """A finished contest; the first share is the winner's."""
    contest_id = conn.execute(
        "insert into contest (race_id, stage, party, method, status) values (%s, %s, %s, 'plurality', 'final') "
        "on conflict (race_id, stage, party) do update set status = 'final' returning id",
        (race_id, stage, party)).fetchone()[0]
    for place, share in enumerate(shares):
        person_id = conn.execute("insert into person (full_name, last_name) values ('Test', 'Test') returning id").fetchone()[0]
        conn.execute("insert into candidacy (contest_id, person_id, vote_share, outcome) values (%s, %s, %s, %s)",
                     (contest_id, person_id, share, "advanced" if place == 0 else "lost"))


def dates(conn, race_id):
    return {(stage, party): str(held) if held else None for stage, party, held in conn.execute(
        "select stage, party, held_on from contest where race_id = %s", (race_id,))}


def test_the_house_calendar_dates_every_district_and_the_governor_follows(conn):
    first = make_race(conn, "us_house", "01", primary_method="majority_runoff")
    second = make_race(conn, "us_house", "02", primary_method="majority_runoff")
    governor = make_race(conn, "governor", primary_method="majority_runoff")
    add_result(conn, second, "primary_runoff", "REP", [0.6, 0.4])
    add_result(conn, governor, "primary_runoff", "REP", [0.6, 0.4])
    events = [event("P", "2030-06-04"), event("R", "2030-06-25"), event("G", "2030-11-05"),
              event("SG", "2030-02-12", district="02")]
    report = election_calendar.load_office(conn, 2030, elections.OFFICES["us_house"], events)
    election_calendar.copy_to_state_offices(conn, 2030)
    election_calendar.date_runoff_contests(conn, 2030)

    assert report["rule_mismatches"] == {} and report["states_with_dates"] == 1
    assert dates(conn, first) == {("primary", "DEM"): "2030-06-04", ("primary", "REP"): "2030-06-04",
                                  ("general", None): "2030-11-05"}
    assert dates(conn, second)[("primary_runoff", "REP")] == "2030-06-25"
    # The special election is kept as an event of its own district and dates nothing.
    assert conn.execute("select count(*) from election_calendar where race_id = %s", (second,)).fetchone()[0] == 4
    assert conn.execute("select count(*) from election_calendar where race_id = %s", (first,)).fetchone()[0] == 3
    assert dates(conn, governor) == {("primary", "DEM"): "2030-06-04", ("primary", "REP"): "2030-06-04",
                                     ("general", None): None, ("primary_runoff", "REP"): "2030-06-25"}
    source = conn.execute("select distinct date_source from contest where race_id = %s and held_on is not null",
                          (governor,)).fetchall()
    assert source == [(election_calendar.COPIED,)]


def test_the_rule_check_is_recorded_on_the_race_and_never_verifies_it(conn):
    fits = make_race(conn, "us_house", "01", primary_method="majority_runoff")
    wrong = make_race(conn, "us_house", "02")                      # written as plurality
    governor = make_race(conn, "governor", primary_method="majority_runoff")
    for race_id in (fits, wrong):
        add_result(conn, race_id, "primary", "REP", [0.4, 0.35, 0.25])
        add_result(conn, race_id, "primary_runoff", "REP", [0.6, 0.4])
    events = [event("P", "2030-06-04"), event("R", "2030-06-25"), event("G", "2030-11-05")]
    election_calendar.load_office(conn, 2030, elections.OFFICES["us_house"], events)
    election_calendar.copy_to_state_offices(conn, 2030)

    report = checks.check_rules(conn, 2030, "us_house")
    assert report["agrees"] == 1 and list(report["differs"]) == ["Test us_house 02"]
    recorded = dict((row[0], row[1:]) for row in conn.execute(
        "select id, rules_check, rules_check_basis, rules_verified from race where cycle = 2030"))
    assert recorded[fits] == ("agrees", "calendar and count", False)
    assert recorded[wrong] == ("differs", "calendar and count", False)
    assert dates(conn, fits)[("primary_runoff", "REP")] == "2030-06-25"     # dated once the results made the contest

    # A governor is compared with the calendar of the state's races for Congress.
    assert checks.check_rules(conn, 2030, "governor")["agrees"] == 1
    assert conn.execute("select rules_check_basis from race where id = %s", (governor,)).fetchone()[0] == "calendar"


def test_a_district_with_several_seats_nominates_that_many():
    two = {**PLURALITY, "seats": 2}
    assert compare_rules(two, None, [{"stage": "primary", "party": "REP", "advanced": [0.3, 0.29]},
                                     {"stage": "general", "party": None, "advanced": [0.27, 0.26]}]) == (None, None, None)
    assert compare_rules(two, None, [{"stage": "primary", "party": "REP", "advanced": [0.3, 0.29, 0.2]}])[0] == "differs"
