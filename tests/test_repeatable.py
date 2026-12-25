"""The parts that make a run repeatable: election files, saved judgments,
the run plan and the checks before publishing."""

import pytest

from pipeline import checks, elections, judgments, label_bills, roster, run as runner
from pipeline.sources import FecCandidate



def bill(kind="focused", **provisions):
    return label_bills.BillLabel(kind=kind, provisions=[
        label_bills.Provision(summary=name, role=role, axes=[
            label_bills.AxisLabel(axis_id=a, position=p, confidence=c) for a, (p, c) in axes.items()])
        for name, (role, axes) in provisions.items()])


def spec(**race):
    return {"cycle": 2026, "office": race.pop("office", "us_senate"), "general_date": "2026-11-03",
            "defaults": {"special": False, "primary_type": "partisan", "primary_method": "plurality",
                         "general_method": "plurality"},
            "races": [race]}


def test_every_election_file_on_hand_is_well_formed():
    assert elections.DEFAULT in elections.known()
    for name in elections.known():
        election = elections.load(name)
        assert election.seats and election.office.code in elections.OFFICES


def test_a_bad_election_file_is_refused_with_the_reason():
    assert elections.check_spec(spec(state="MI")) == []
    assert "needs a district" in " ".join(elections.check_spec(spec(state="MI", office="us_house")))
    assert "has no districts" in " ".join(elections.check_spec(spec(state="MI", district="07")))
    assert "primary_type" in " ".join(elections.check_spec(spec(state="MI", primary_type="jungle")))
    assert "needs primary_runoff_threshold" in " ".join(
        elections.check_spec(spec(state="GA", primary_method="majority_runoff")))
    assert elections.check_spec({"cycle": 2026}) != []


def test_house_filers_are_grouped_by_district_not_by_state():
    filing = lambda fec_id, name, district: FecCandidate(fec_id, name, "DEM", "MI", "challenger", 5e5, 4e5,
                                                         district=district)
    entries = roster.build_entries(
        [filing("H1", "SMITH, ANN", "07"), filing("H2", "SMITH, ANN", "08"), filing("H3", "JONES, BO", "09")],
        [], {("MI", "07"), ("MI", "08")})
    assert sorted(entry.seat for entry in entries) == [("MI", "07"), ("MI", "08")]    # same name, two people
    assert roster.race_name("MI", "07", "House", 2026, False) == "Michigan House district 7 2026"
    assert roster.race_name("MI", None, "Senate", 2026, True) == "Michigan Senate 2026 (special)"


def test_a_saved_reading_stands_in_only_for_the_same_text_and_instructions():
    label = bill(p=("main_purpose", {"econ_trade": (2, "high")}))
    record = judgments.reading("us/118/hr1", "A bill", "Does a thing.", label, label, "some-model")
    assert judgments.usable(record, "A bill", "Does a thing.")
    assert not judgments.usable(record, "A bill", "Does another thing.")          # the summary was revised
    assert not judgments.usable({**record, "version": "bill-label-0"}, "A bill", "Does a thing.")
    assert not judgments.usable({**record, "trial": True}, "A bill", "Does a thing.")
    assert not judgments.usable(None, "A bill", "Does a thing.")
    assert judgments.stored_as(record) == f"{label_bills.EXTRACTOR_VERSION} some-model"
    assert judgments.stored_as({**record, "trial": True}).startswith("pilot ")    # so a real run redoes it


def test_saved_readings_round_trip_through_their_files(tmp_path, monkeypatch):
    monkeypatch.setattr(judgments, "ROOT", tmp_path)
    label = bill(p=("main_purpose", {"econ_trade": (2, "high")}))
    first = judgments.reading("us/118/hr2", "T", "S", label, label, "m")
    judgments.save_readings([first, judgments.reading("us/117/s9", "T", "S", label, label, "m")])
    judgments.save_readings([judgments.reading("us/118/hr1", "T", "S", label, label, "m")])
    assert sorted(judgments.load_readings()) == ["us/117/s9", "us/118/hr1", "us/118/hr2"]
    lines = (tmp_path / "bill_readings" / "us-118.jsonl").read_text().splitlines()
    assert [line[:30] for line in lines] == sorted(line[:30] for line in lines)   # sorted: clean diffs
    assert label_bills.BillLabel.model_validate(judgments.load_readings()["us/118/hr2"]["plain"]) == label


def test_every_saved_reading_and_quote_in_the_repository_is_valid():
    for record in judgments.load_readings().values():
        for run in ("plain", "flipped"):
            label_bills.BillLabel.model_validate(record[run])
    pages = judgments.load_pages()
    import json
    from pipeline.stated import missing_quotes
    for path in (judgments.ROOT / "stated").glob("*.json"):
        data = json.loads(path.read_text())
        items = data["items"]
        assert all(item["person"] and "person_id" not in item for item in items)   # keyed to outlive a database
        assert missing_quotes(items, {**pages, **data.get("pages", {})}) == []     # some keep their passages beside them


def test_the_plan_runs_stages_in_order_and_rejects_unknown_names():
    names = [stage.name for stage in runner.plan(None, None)]
    assert names.index("roster") < names.index("identity") < names.index("votes") < names.index("readings") \
        < names.index("score-record") < names.index("check") < names.index("publish")
    assert [s.name for s in runner.plan(["publish", "check"], None)] == ["check", "publish"]
    assert [s.name for s in runner.plan(None, "check")] == ["check", "publish"]
    assert "donors" not in [s.name for s in runner.plan(None, None, ["donors"])]
    with pytest.raises(SystemExit):
        runner.plan(["no-such-stage"], None)


def test_a_core_stage_is_never_optional():
    optional = {stage.name for stage in runner.STAGES if stage.optional}
    assert not optional & {"roster", "identity", "votes", "bills", "readings", "score-record", "check", "publish"}


def test_a_sharp_fall_since_the_last_publish_is_not_believed():
    assert checks.dropped("candidates", 339, 338) is None
    assert checks.dropped("candidates", 339, 200) == "candidates fell from 339 to 200 since the last publish"
    assert checks.dropped("candidates", 0, 0) is None


def test_a_busy_wikipedia_falls_back_to_the_saved_page_and_says_so(tmp_path, monkeypatch):
    import json
    import requests
    from pipeline import wikipedia

    class Busy:
        status_code, headers, text = 429, {"Retry-After": "0"}, ""

        def raise_for_status(self):
            raise requests.HTTPError("429 Too Many Requests")

    monkeypatch.setattr(wikipedia, "CACHE", tmp_path)
    monkeypatch.setattr(wikipedia, "NOT_REFRESHED", [])
    monkeypatch.setattr(wikipedia, "_busy_in_a_row", 0)
    monkeypatch.setattr(wikipedia.time, "sleep", lambda seconds: None)
    calls = []
    monkeypatch.setattr(wikipedia.requests, "get", lambda *a, **k: calls.append(1) or Busy())
    for number in range(5):
        (tmp_path / f"page-{number}.json").write_text(json.dumps({"parse": {"wikitext": f"old {number}"}}))
    assert [wikipedia.fetch(f"Page {n}", refresh=True) for n in range(5)] == [f"old {n}" for n in range(5)]
    assert wikipedia.NOT_REFRESHED == [f"Page {n}" for n in range(5)]
    assert len(calls) == 4 * wikipedia.GIVE_UP_AFTER          # after three busy pages it stops asking
    with pytest.raises(requests.HTTPError):                   # nothing saved: there is no fallback
        monkeypatch.setattr(wikipedia, "_busy_in_a_row", 0)
        wikipedia.fetch("Never seen", refresh=True)


def test_house_file_has_every_seat():
    house = elections.load("us-house-2026")
    delegates = {"DC", "AS", "GU", "MP", "VI"}
    assert len([seat for seat in house.seats if seat[0] not in delegates]) == 435
    assert {seat[0] for seat in house.seats if seat[0] in delegates} == delegates
    assert ("WY", "00") in house.seats and ("TX", "38") in house.seats


def test_a_state_house_page_is_cut_into_districts():
    from pipeline import wikipedia
    page = "intro\n== District 1 ==\n=== General election ===\nA\n== District 2 ==\n=== General election ===\nB\n== Notes ==\nend"
    parts = wikipedia.district_sections(page)
    assert sorted(parts) == ["01", "02"]
    assert "== General election ==" in parts["02"] and "B" in parts["02"] and "end" not in parts["02"]
    assert wikipedia.district_sections("== General election ==\nX") == {"00": "== General election ==\nX"}


def test_race_addresses():
    from pipeline.publish import slug
    assert slug("TX", False) == "tx" and slug("TX", False, "07") == "tx-07" and slug("WY", False, "00") == "wy-al"
    assert slug("FL", True) == "fl-special"


@pytest.fixture
def conn():
    from pipeline import db
    try:
        connection = db.connect()
        connection.execute("select 1 from race_candidate limit 1")
    except Exception:
        pytest.skip("no local database")
    yield connection
    connection.rollback()
    connection.close()


def test_one_person_filing_for_two_seats_becomes_one_record(conn):
    def person(name, last):
        return conn.execute("insert into person (full_name, first_name, last_name) values (%s, %s, %s) returning id",
                            (name, name.split()[0], last)).fetchone()[0]

    def race(office, state, district):
        return conn.execute(
            "insert into race (cycle, office, state, district, name, primary_type, primary_method, general_method) "
            "values (2090, %s, %s, %s, %s, 'partisan', 'plurality', 'plurality') returning id",
            (office, state, district, f"{state} {office} {district}")).fetchone()[0]

    first, second, other = person("Pat Example", "Example"), person("Pat Q Example", "Example"), person("Sam Else", "Else")
    senate, house = race("us_senate", "MI", None), race("us_house", "MI", "07")
    for race_id, person_id, fec, committee in ((senate, first, "S0XX1", "C1"), (house, second, "H0XX1", "C1"),
                                               (house, other, "H0XX2", "C1")):
        conn.execute("insert into race_candidate (race_id, person_id, fec_candidate_id, committee_id) "
                     "values (%s, %s, %s, %s)", (race_id, person_id, fec, committee))
    numbers = {"S0XX1": first, "H0XX1": second, "H0XX2": other}
    assert roster.link_by_committee(conn, numbers, cycle=2090) == 1
    assert numbers == {"S0XX1": first, "H0XX1": first, "H0XX2": other, f"merged:{second}": first}      # a different surname is left alone
    assert conn.execute("select count(*) from race_candidate where person_id = %s", (first,)).fetchone()[0] == 2
    assert conn.execute("select count(*) from person where id = %s", (second,)).fetchone()[0] == 0


def test_merging_keeps_rows_only_the_dropped_record_has(conn):
    keep, drop = (conn.execute("insert into person (full_name, last_name, photo_url) values ('Pat Example', 'Example', %s) "
                               "returning id", (photo,)).fetchone()[0] for photo in (None, "https://x.example/p.jpg"))
    race = conn.execute("insert into race (cycle, office, state, district, name, primary_type, primary_method, general_method) "
                        "values (2090, 'us_house', 'MI', '09', 'x', 'partisan', 'plurality', 'plurality') returning id").fetchone()[0]
    for person, fec, raised in ((keep, "H0YY1", 10), (drop, "H0YY2", 500)):
        conn.execute("insert into race_candidate (race_id, person_id, fec_candidate_id, receipts, is_active) "
                     "values (%s, %s, %s, %s, true)", (race, person, fec, raised))
        conn.execute("insert into office_term (person_id, office, state, start_date, source) "
                     "values (%s, 'state_house', 'MI', '2080-01-01', 'test')", (person,))
    conn.execute("insert into office_term (person_id, office, state, start_date, source) "
                 "values (%s, 'state_house', 'MI', '2082-01-01', 'test')", (drop,))
    roster.merge_people(conn, keep, drop)
    assert conn.execute("select count(*) from office_term where person_id = %s", (keep,)).fetchone()[0] == 2
    assert conn.execute("select fec_candidate_id, receipts from race_candidate where person_id = %s",
                        (keep,)).fetchall() == [("H0YY2", 500)]        # the registration that raised more
    assert conn.execute("select photo_url from person where id = %s", (keep,)).fetchone()[0] == "https://x.example/p.jpg"


# ---- the field before the FEC's list, and issues for one race ----

def test_field_lists_read_declared_and_interested_but_not_speculation():
    from pipeline import field
    page = """== Candidates ==
=== Declared ===
*[[Ann Example]], former mayor<ref>x</ref>
=== Expressed interest ===
{{Gallery
|File:Bo Sample 2025.jpg|{{center|Senator<br/>'''[[Bo Sample (politician)|Bo Sample]]'''<br/>from [[Ohio]]}}
<!--|File:Hidden.jpg|{{center|'''[[Hidden Person]]'''}}-->
}}
==== Bo Sample ====
Sample told reporters that '''[[Someone Else]]''' would be a fine pick.
=== Speculated by the media ===
*[[Cy Guess]], governor
== Timeline ==
"""
    parts = field.sections(page)
    assert field.listed_names(parts["Declared"]) == [("Ann Example", "Ann Example", None, "Former mayor")]
    assert field.listed_names(parts["Expressed interest"]) == [("Bo Sample (politician)", "Bo Sample", "Bo Sample 2025.jpg", "Senator from Ohio")]
    assert "Cy Guess" in parts["Speculated by the media"]      # there, and never asked for


def _issue(**changes):
    issue = {"id": "dam", "name": "Removing the river dams", "a": "Remove the dams", "b": "Keep the dams",
             "anchors": ["Remove all four now", "Remove them once power is replaced", "Study it further",
                         "Keep them, with fish passage", "Keep them as they are"],
             "question": {"a": "The dams should come out so the salmon can return.",
                          "b": "The dams should stay; the region needs the power and the barges."},
             "why": "Every candidate has been asked.", "sources": ["https://a.example/1", "https://b.example/2"],
             "added_by": "ai"}
    return {**issue, **changes}


def test_a_race_issue_must_be_complete_sourced_and_evenly_worded():
    from pipeline import race_issues
    assert race_issues.problems(_issue()) == []
    assert race_issues.problems(_issue(sources=["https://a.example/1"]))
    assert race_issues.problems(_issue(anchors=["one", "two"]))
    assert race_issues.problems(_issue(question={"a": "Only one side."}))
    assert race_issues.problems(_issue(b="Keep the dams, as conservatives want"))
    assert race_issues.axis_id(2026, "tx-07", "dam") == "race_2026_tx_07_dam"


def test_too_many_issues_for_one_race_are_refused(tmp_path):
    import yaml
    from pipeline import race_issues
    (tmp_path / "2026-wa.yaml").write_text(yaml.safe_dump(
        {"issues": [_issue(id=f"dam{n}") for n in range(race_issues.MOST_PER_RACE + 1)]}))
    with pytest.raises(race_issues.Invalid):
        race_issues.read_files(tmp_path)


def test_a_race_issue_shows_once_two_candidates_are_placed_on_it(conn, tmp_path):
    import yaml
    from pipeline import race_issues
    race_id = conn.execute(
        "insert into race (cycle, office, state, name, primary_type, primary_method, general_method) "
        "values (2090, 'us_senate', 'WA', 'test', 'partisan', 'plurality', 'plurality') returning id").fetchone()[0]
    people = [conn.execute("insert into person (full_name, last_name) values (%s, %s) returning id",
                           (name, name)).fetchone()[0] for name in ("One", "Two")]
    for person_id in people:
        conn.execute("insert into race_candidate (race_id, person_id) values (%s, %s)", (race_id, person_id))
    (tmp_path / "2090-wa.yaml").write_text(yaml.safe_dump({"issues": [_issue()]}))
    (tmp_path / "2090-zz.yaml").write_text(yaml.safe_dump({"issues": [_issue()]}))

    result = race_issues.run(conn, tmp_path, commit=False)
    assert result["files_for_races_not_loaded"] == ["2090-zz"]
    assert "race_2090_wa_dam" in result["waiting"] and race_issues.for_race(conn, race_id) == []

    for person_id, value in zip(people, (-1, 0.5)):
        conn.execute("insert into position (person_id, axis_id, axis_version, kind, value, confidence, spread, evidence_count) "
                     "values (%s, 'race_2090_wa_dam', 1, 'stated', %s, 0.6, 0, 1)", (person_id, value))
    shown = race_issues.for_race(conn, race_id)
    assert [issue["axis"]["id"] for issue in shown] == ["race_2090_wa_dam"]
    assert shown[0]["question"]["axes"] == {"race_2090_wa_dam": 1} and shown[0]["axis"]["topic"] == "race"


def test_a_plain_summary_puts_the_main_purpose_first_and_riders_apart():
    from pipeline import publish
    assert publish.plain_summary(None, [["rider", "x"]]) is None and publish.plain_summary("focused", None) is None
    plain = publish.plain_summary("focused", [["rider", "Adds a tax break."], ["major_part", "Extends a law."],
                                              ["main_purpose", "Imposes sanctions."]])
    assert plain == {"kind": "focused", "partial": False, "does": ["Imposes sanctions.", "Extends a law."], "also": ["Adds a tax break."]}


def test_a_plain_bill_summary_is_checked_before_it_is_saved():
    from pipeline import judgments
    good = {"kind": "focused", "provisions": [{"role": "main_purpose", "summary": "Requires agencies to publish their rules online."}]}
    assert judgments.summary_problems(good) == []
    assert judgments.summary_problems({**good, "kind": "important"})
    assert judgments.summary_problems({**good, "provisions": []})
    assert judgments.summary_problems({**good, "provisions": [{"role": "headline", "summary": "Requires agencies to publish rules."}]})
