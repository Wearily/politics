"""State legislative elections: the election file's shorthand, cutting a
chamber's Wikipedia page into districts, telling its tables apart, and tying
a candidate to the legislator they already are. The page is a saved fixture
in the two layouts Michigan's 2026 pages use."""
from pathlib import Path

import pytest

from pipeline import ballot_roster, db, elections, roster, state_races, wikipedia
from pipeline.publish import district_number, slug

PAGE = (Path(__file__).parent / "fixtures" / "state_legislature_page.wiki").read_text()
RULES = {"special": False, "primary_type": "partisan", "primary_method": "plurality", "general_method": "plurality"}


def spec(states, office="state_senate"):
    return {"cycle": 2026, "office": office, "general_date": "2026-11-03", "defaults": dict(RULES), "states": states}


def test_offices_and_the_stages_they_skip():
    for code in ("state_senate", "state_house"):
        office = elections.OFFICES[code]
        assert office.by_district and office.fec_office is None
        assert {"calendar", "money", "donors", "polls", "field"} <= office.unsupported
        assert not {"roster", "ballot-roster", "wiki-results", "check", "publish"} & office.unsupported


def test_a_state_is_one_line_in_the_election_file():
    one = spec({"MI": {"districts": 38}, "XX": {"districts": [1, 5], "page": "2026 Xx State Senate election",
                                                "primary_type": "top_two"}})
    assert elections.expand_states(one) == [] and elections.check_spec(one) == []
    assert len(one["races"]) == 40
    assert one["races"][0] == {"state": "MI", "district": "001"} and one["races"][37]["district"] == "038"
    assert one["races"][-1] == {"state": "XX", "district": "005", "primary_type": "top_two"}
    assert one["pages"] == {"XX": "2026 Xx State Senate election"}
    assert elections.expand_states(spec({"MI": {}})) == ["MI: districts must be a count or a list"]
    assert elections.expand_states(spec({})) == ["states must list at least one state"]
    assert "MI-001: listed twice" in elections.check_spec(
        {**spec({}), "races": [{"state": "MI", "district": "001"}, {"state": "MI", "district": "001"}]})


def test_the_election_files_load():
    senate, house = elections.load("state-senate-2026"), elections.load("state-house-2026")
    assert ("MI", "021") in senate.seats and ("MI", "077") in house.seats
    assert len([seat for seat in senate.seats if seat[0] == "MI"]) == 38
    assert len([seat for seat in house.seats if seat[0] == "MI"]) == 110


def test_addresses_and_names():
    assert slug("MI", False, "021", "state_senate", 2026) == "mi-sd-021"
    assert slug("MI", False, "077", "state_house", 2026) == "mi-hd-077"
    assert slug("MI", True, "035", "state_senate", 2026) == "mi-sd-035-special"
    # the addresses already in use are unchanged
    assert slug("TX", False) == "tx" and slug("TX", False, "07") == "tx-07" and slug("WY", False, "00") == "wy-al"
    assert slug("TX", False, None, "governor") == "tx-gov" and slug("US", False, None, "us_president", 2028) == "president-2028"
    assert elections.district_code("7") == "007" and elections.district_code(110) == "110"
    assert elections.district_code("1st Suffolk") == "1st-suffolk"
    assert district_number("007") == "7" and district_number("1st-suffolk") == "1st-suffolk"
    assert roster.race_name("MI", "021", "State Senate", 2026, False) == "Michigan State Senate district 21 2026"
    assert roster.race_name("MI", "077", "State House", 2026, False) == "Michigan State House district 77 2026"
    assert roster.race_name("WA", "012-p1", "State House", 2026, False) == "Washington State House district 12 position 1 2026"
    assert roster.race_name("NE", "002", "State Senate", 2026, False) == "Nebraska Legislature district 2 2026"
    assert roster.race_name("MI", "07", "House", 2026, False) == "Michigan House district 7 2026"


def test_page_titles():
    assert state_races.page_title("MI", "state_senate", 2026) == "2026 Michigan Senate election"
    assert state_races.page_title("MI", "state_house", 2026) == "2026 Michigan House of Representatives election"
    assert state_races.page_title("MI", "state_house", 2026, {"MI": "Another title"}) == "Another title"


def test_a_chamber_page_is_cut_into_districts():
    parts = state_races.sections(PAGE)
    assert sorted(parts) == ["001", "002", "077"]
    # headings are raised so each part reads like a page about one race
    assert "\n== Democratic primary ==" in parts["001"] and "\n=== Results ===" in parts["001"]
    assert "Lee Rival" in parts["001"] and "Jo Red" not in parts["001"]
    # the special election for district 2 is another election
    assert "Rae Other" not in parts["002"] and "Jo Red" in parts["002"]
    assert "Emily Seated" in parts["077"] and "notelist" not in parts["077"]
    # each district gets the campaign sites the page lists for it
    assert wikipedia.campaign_sites(parts["001"]) == [("Ann Holder", "https://www.annholder.example/"),
                                                      ("Lee Rival", "https://leerival.example/")]
    assert wikipedia.campaign_sites(parts["077"]) == [("Emily Seated", "https://www.voteseated.example/")]
    assert wikipedia.campaign_sites(parts["002"]) == []
    assert state_races.sections("no districts here\n== Results ==\ntext") == {}


def contests(text):
    return {state_races.classify(box): box for box in wikipedia.parse_boxes(text) if state_races.classify(box)}


def test_tables_are_told_apart_by_heading_or_by_title():
    parts = state_races.sections(PAGE)
    by_heading = contests(parts["001"])
    assert set(by_heading) == {("primary", "DEM"), ("primary", "REP"), ("general", None)}
    assert by_heading[("general", None)].total == 70000
    winner = next(line for line in by_heading[("general", None)].lines if line.winner)
    assert (winner.name, winner.article, winner.incumbent, winner.votes) == ("Ann Holder", "Ann Holder", True, 40000)
    assert not by_heading[("primary", "REP")].lines[0].incumbent
    # a table under the wrong heading is believed by its own title
    wrong_heading = contests(parts["002"])
    assert [line.name for line in wrong_heading[("primary", "REP")].lines] == ["Jo Red"]
    assert [line.name for line in wrong_heading[("primary", "DEM")].lines] == ["Sam Special"]
    # with no headings at all, the titles say which is which; a minor party's primary is not tracked
    by_title = contests(parts["077"])
    assert set(by_title) == {("primary", "DEM"), ("primary", "REP"), ("general", None)}
    assert by_title[("general", None)].total == 29355
    assert all(line.name != "Min Or" for box in by_title.values() for line in box.lines)


def test_classify_edges():
    box = lambda headings, title: wikipedia.Box(headings, title, None)
    assert state_races.classify(box([], "")) == ("general", None)
    assert state_races.classify(box([], "2026 Michigan's 3rd Senate district election results")) == ("general", None)
    assert state_races.classify(box(["Results"], "3rd district")) == ("general", None)
    assert state_races.classify(box([], "Primary election results")) == ("primary", None)
    assert state_races.classify(box([], "Green primary results")) is None
    assert state_races.classify(box(["Independents"], "Signatures")) is None
    assert state_races.classify(box([], "Results by county")) is None
    assert state_races.classify(box([], "Republican primary runoff results")) == ("primary_runoff", "REP")


def test_the_roster_is_everyone_with_a_counted_line():
    parts = state_races.sections(PAGE)
    people = ballot_roster.candidates(parts["001"], state_races.classify)
    assert set(people) == {"Ann Holder", "Pat Challenger", "Lee Rival"}          # under 1%: left off
    assert people["Ann Holder"] == {"article": "Ann Holder", "party": "DEM", "share": 0.8, "incumbent": True}
    assert people["Lee Rival"]["party"] == "REP" and not people["Lee Rival"]["incumbent"]
    assert wikipedia.withdrawn(parts["001"]) == ["Will Gone"]


# --- against the local database; everything is rolled back ---

@pytest.fixture
def conn():
    try:
        connection = db.connect()
        connection.execute("select 1 from race where office = 'state_senate' limit 1")
    except Exception:
        pytest.skip("no local database")
    yield connection
    connection.rollback()
    connection.close()


def seat_member(conn, name, party, office, district, article=None, state="ZZ"):
    first, last = name.rsplit(" ", 1)
    person_id = conn.execute("insert into person (full_name, first_name, last_name, display_name) "
                             "values (%s, %s, %s, %s) returning id", (name, first, last, name)).fetchone()[0]
    conn.execute("insert into person_external_id (person_id, scheme, value) values (%s, 'open_states', %s)",
                 (person_id, f"test-ocd-person/{name}/{district}"))
    if article:
        conn.execute("insert into person_external_id (person_id, scheme, value) values (%s, 'wikipedia', %s)",
                     (person_id, article))
    conn.execute("insert into office_term (person_id, office, state, district, party, start_date, source, is_current) "
                 "values (%s, %s, %s, %s, %s, '2025-01-01', 'open_states', true)", (person_id, office, state, district, party))
    return person_id


def find(conn, name, party, article, office, district, numbers):
    return state_races.find_candidate(conn, name, party, article, "ZZ", office, district,
                                      f"2026/zz-test-{district}/{name}", numbers, {}, "https://example.org/page")


def test_a_sitting_legislator_keeps_their_page(conn):
    numbers = roster.load_numbers()
    holder = seat_member(conn, "Ann Testholder", "DEM", "state_senate", "1", article="Ann Testholder (Zz politician)")
    plain = seat_member(conn, "Robert Testplain", "REP", "state_house", "77")
    mover = seat_member(conn, "Jason Testmover", "DEM", "state_house", "18")
    # by the article the table links, whatever the name on the ballot
    assert find(conn, "Annie Testholder", "DEM", "Ann_Testholder (Zz politician)", "state_senate", "001", numbers) \
        == (holder, "sitting legislator, by Wikipedia article")
    # by seat, name and party; a short form of the first name is the same name
    assert find(conn, "Bob Testplain", "REP", None, "state_house", "077", numbers) \
        == (plain, "sitting legislator, by seat, name and party")
    # a representative running for the senate: the same full name and party, and the only one
    assert find(conn, "Jason Testmover", "DEM", None, "state_senate", "007", numbers) \
        == (mover, "sitting legislator, by the same full name and party in the state's legislature")
    # found the same way on the next run, by the ballot line remembered
    assert find(conn, "Bob Testplain", "REP", None, "state_house", "077", numbers) == (plain, "seen before")


def test_a_name_alone_never_merges(conn):
    numbers = roster.load_numbers()
    plain = seat_member(conn, "Robert Testplain", "REP", "state_house", "77")
    seat_member(conn, "Jason Testmover", "DEM", "state_house", "18")
    for name, party, office, district in (
            ("Robert Testplain", "DEM", "state_house", "077"),      # the seat's holder by name, but the other party
            ("Rob Testplain", None, "state_house", "077"),          # no party on the line
            ("Jay Testmover", "DEM", "state_senate", "007"),        # another seat needs the full name to be the same
            ("Dana Testplain", "REP", "state_house", "077")):       # a relative in the same seat's race
        person_id, how = find(conn, name, party, None, office, district, numbers)
        assert how == "new" and person_id != plain, (name, party, district)
    # two sitting members with one name and party: neither is chosen
    seat_member(conn, "Pat Testtwin", "DEM", "state_house", "3")
    seat_member(conn, "Pat Testtwin", "DEM", "state_house", "4")
    assert find(conn, "Pat Testtwin", "DEM", None, "state_senate", "009", numbers)[1] == "new"


BREAKDOWN = """
== Special elections ==
{{Election box inline begin no change}}
{{Election box inline incumbent | race = [[Xx Senate, District 9|9]] | incumbent = None }}
{{Election box inline candidate with party link no change | party = Xx Democratic Party | candidate = '''Sam Special''' | votes = 10 }}
{{Election box inline end}}
== General election ==
=== District breakdown ===
{{Election box inline begin no change | type=District }}
{{Election box inline incumbent
| race       = [[Xx Senate, District 2|2]]<ref>a source</ref>
| incumbent  = [[Ann Holder]]
| status     = Reelected
}}
{{Election box inline candidate with party link no change
| party      = Xx Democratic Party
| candidate  = '''[[Ann Holder]]'''
| votes      =30,000
}}{{Election box inline candidate with party link no change
| party      = Xx Republican Party
| candidate  = Lee Rival
| votes      =10,000
}}{{Election box inline incumbent | race = [[Xx Senate, District 4|4]] | incumbent = [[Old Member]] }}
{{Election box inline candidate with party link no change | party = Xx Republican Party | candidate = '''Jo Red''' | votes = }}
{{Election box inline incumbent | race = [[Xx Senate, District 6|6]] | incumbent = [[Al One]] | candidates = 1 }}
{{Election box inline candidate with party link no change | party = Xx Republican Party | candidate = '''[[Al One]]''' | votes = }}
{{Election box inline end}}
"""


def test_a_district_breakdown_list_is_read_as_general_elections():
    parts = state_races.sections(BREAKDOWN)
    assert sorted(parts) == ["002", "006"]                    # the special election's list is not read
    general = contests(parts["002"])[("general", None)]
    assert [(line.name, line.party, line.votes, line.winner, line.article) for line in general.lines] == [
        ("Ann Holder", "Xx Democratic Party", 30000, True, "Ann Holder"), ("Lee Rival", "Xx Republican Party", 10000, False, None)]
    assert ballot_roster.candidates(parts["002"], state_races.classify)["Lee Rival"]["party"] == "REP"
    # district 4 has a bold name but no count and no word that it was unopposed: nothing is known yet
    (alone,) = contests(parts["006"])[("general", None)].lines          # "candidates = 1": an unopposed win
    assert (alone.name, alone.votes, alone.winner) == ("Al One", 0, True)
    # a district with a heading of its own is read from there, not from the list
    both = state_races.sections("== District 2 ==\n{{Election box begin | title=General election}}\n{{Election box end}}\n" + BREAKDOWN)
    assert "District breakdown" not in both["002"] and "Lee Rival" not in both["002"]


def test_a_general_table_under_a_candidates_heading_is_the_general_election():
    from pipeline import wikipedia
    box = wikipedia.Box(["Candidates"], "2026 Florida House of Representatives election, 2nd District", None)
    assert state_races.classify(box) == ("general", None)


def test_a_table_titled_with_its_district_is_the_general_whatever_its_heading():
    from pipeline import wikipedia
    box = wikipedia.Box(["Endorsements"], "2026 Florida House of Representatives election, 42nd District", None)
    assert state_races.classify(box) == ("general", None)


def test_lettered_districts_are_cut_out_and_dfl_primaries_are_read():
    from pipeline import wikipedia
    page = """=== District 4A ===
==== Primary ====
{{Election box begin no change |title=District 4A DFL primary}}
{{Election box winning candidate with party link no change |party=Minnesota Democratic-Farmer-Labor Party |candidate=Erika Yoney |votes=2,855}}
{{Election box candidate with party link no change |party=Minnesota Democratic-Farmer-Labor Party |candidate=Shelly Carlson |votes=1,491}}
{{Election box end}}
"""
    parts = state_races.sections(page)
    assert list(parts) == ["4a"] and state_races.district_number("4a") == "4A"
    (box,) = wikipedia.parse_boxes(parts["4a"])
    assert state_races.classify(box) == ("primary", "DEM") and wikipedia.party_code(box.lines[0].party) == "DEM"


def test_a_plain_election_table_is_read_as_an_election_box():
    from pipeline import wikipedia
    page = """==District 9==
=== General election ===
{{Election table|title=General election results - Nevada Senate District 9<ref name="x" />}}
|-
! colspan="2" style="text-align:left;" | Party
!Candidate
!Votes
! %
|-
| style="background-color:#3333ff;" |
| style="text-align:left;" | '''Democratic'''
| style="text-align:left;" | '''[[Melanie Scheible]]'''
| '''29,362'''
| '''62.52'''
|-
| style="background-color:#ff3333;" |
| style="text-align:left;" | Republican
| style="text-align:left;" | Maria Thompson
| 17,605
| 37.48
|-
! colspan="2" style="text-align:left;" | Total
!
! 46,967
! style="text-align:center;" colspan="2"| 100
|}
"""
    (box,) = wikipedia.parse_boxes(state_races.sections(page)["009"])
    assert [(l.name, l.party, l.votes, l.winner, l.article) for l in box.lines] == [
        ("Melanie Scheible", "Democratic", 29362, True, "Melanie Scheible"), ("Maria Thompson", "Republican", 17605, False, None)]


def test_a_one_table_district_list_gives_each_district_its_own_general_election():
    from pipeline import wikipedia
    page = """== District results ==
{| class="wikitable"
|-
! rowspan="2" | District
! colspan="3" | Incumbent
! colspan="4" | Candidates
! rowspan="2" | Winner party
|-
| rowspan="2" | 1
| rowspan="2" | {{sortname|Mark|Johnson|Mark Johnson (Minnesota politician)}}
| rowspan="2" {{Party shading/Republican}} | Republican
| rowspan="2" | [[2016 Minnesota Senate election|2016]]
| '''{{sortname|Mark|Johnson|Mark Johnson (Minnesota politician)}}'''
|{{Party shading/Republican}} |'''Republican'''
| '''24,014'''
| '''68.01%'''
| rowspan="2" {{Party shading/Republican}} | Republican
|-
| Bjorn Solberg
|{{Party shading/DFL}} |DFL
| 11,278
| 31.94%
|-
| 26
| {{sortname|Jeremy|Miller|dab=politician}}
|{{Party shading/Republican}} |Republican
| [[2010 Minnesota Senate election|2010]]
| [[Cherie Johnson (politician)|'''Cherie Johnson''']]
|{{Party shading/Republican}} |'''Republican'''
| '''20,629'''
| '''51.36'''
|{{Party shading/Republican}} |Republican
|-
| 61
| {{sortname|Scott|Dibble|dab=politician}}
|{{Party shading/DFL}} |DFL
| [[2002 Minnesota Senate election|2002]]
| '''{{sortname|Scott|Dibble|dab=politician}}'''
|{{Party shading/DFL}} |'''DFL'''
| '''43,594'''
| '''98.90%'''
|{{Party shading/DFL}} |DFL
|-
|colspan="9"|*Races where the margin is under 0.5%.
|}
"""
    from pipeline import wikipedia
    parts = state_races.sections(page)
    assert sorted(parts) == ["001", "026", "061"]
    assert [(l.name, l.winner) for l in wikipedia.parse_boxes(parts["026"])[0].lines] == [("Cherie Johnson", True)]
    (one,) = wikipedia.parse_boxes(parts["001"])
    assert [(l.name, l.party, l.votes, l.winner, l.article) for l in one.lines] == [
        ("Mark Johnson", "Republican", 24014, True, "Mark Johnson (Minnesota politician)"), ("Bjorn Solberg", "DFL", 11278, False, None)]
    (two,) = wikipedia.parse_boxes(parts["061"])
    assert [(l.name, l.article, l.winner) for l in two.lines] == [("Scott Dibble", "Scott Dibble (politician)", True)]
    assert wikipedia.party_code("DFL") == "DEM"


def test_a_district_can_elect_several_members():
    one = spec({"MD": {"districts": ["1A", 2], "seats": {"default": 3, "1A": 1}}, "AZ": {"districts": 1, "seats": 2}}, "state_house")
    assert elections.expand_states(one) == [] and elections.check_spec(one) == []
    assert [race.get("seats", 1) for race in one["races"]] == [1, 3, 2]
    assert elections.expand_states(spec({"MD": {"districts": 2, "seats": {"9": 1}}})) == ["MD: seats given for districts not listed: 9"]
    assert "MD-001: seats must be a whole number, 1 or more" in elections.check_spec(
        {**spec({}), "races": [{"state": "MD", "district": "001", "seats": 0}]})


def test_positions_are_elections_of_their_own():
    one = spec({"WA": {"districts": 2, "positions": 2, "primary_type": "top_two"}}, "state_house")
    assert elections.expand_states(one) == [] and elections.check_spec(one) == []
    assert [race["district"] for race in one["races"]] == ["001-p1", "001-p2", "002-p1", "002-p2"]
    assert district_number("001-p2") == state_races.district_number("001-p2") == "1"


LINE = "{{Election box %scandidate with party link no change|party=%s|candidate=%s|votes=%s}}\n"
OPEN = ("== District 1 ==\n=== Position 1 ===\n==== Results ====\n"
        "{{Election box open primary begin no change|title=Seat one<ref>{{cite web|url=https://x.example}}</ref>}}\n"
        + LINE % ("", "Washington Democratic Party", "[[Ann Holder]] (incumbent)", "50") + LINE % ("", "Washington Republican Party", "Bo Other", "30")
        + LINE % ("", "Washington Republican Party", "Cy Third", "20")
        + "{{Election box open primary general election no change}}\n"
        + LINE % ("winning ", "Washington Democratic Party", "[[Ann Holder]] (incumbent)", "120") + LINE % ("", "Washington Republican Party", "Bo Other", "80")
        + "{{Election box end}}\n=== Position 2 ===\n==== Results ====\n{{Election box open primary begin no change|title=Seat two}}\n"
        + LINE % ("winning ", "Washington Democratic Party", "Di Fourth", "70")
        + "{{Election box open primary general election no change}}\n" + LINE % ("", "Washington Democratic Party", "Di Fourth", "")
        + "{{Election box end}}\n")


def told(part):
    return {state_races.classify(box): [(line.name, line.votes, line.winner) for line in box.lines] for box in wikipedia.parse_boxes(part)}


def test_an_open_primary_box_is_a_primary_and_a_general():
    parts = state_races.sections(OPEN)
    assert sorted(parts) == ["001-p1", "001-p2"]
    # the primary marks nobody, so the two named in the general went on
    assert told(parts["001-p1"]) == {("primary", None): [("Ann Holder", 50, True), ("Bo Other", 30, True), ("Cy Third", 20, False)],
                                     ("general", None): [("Ann Holder", 120, True), ("Bo Other", 80, False)]}
    # a general with no count yet is not a result
    assert told(parts["001-p2"]) == {("primary", None): [("Di Fourth", 70, True)]}


def test_two_parties_in_one_box_are_two_primaries():
    page = ("== District 1 ==\n{{Election box begin no change\n| title = Primary election results\n}}\n|-\n"
            "!colspan=\"5\"|[[Arizona Republican Party|Republican Party]] primary results\n|-\n"
            + LINE % ("winning ", "Arizona Republican Party", "Ann Red", "9") + LINE % ("winning ", "Arizona Republican Party", "Bo Red", "8")
            + "|-\n!colspan=\"5\"|[[Arizona Democratic Party|Democratic Party]] primary results\n|-\n"
            + LINE % ("winning ", "Arizona Democratic Party", "Cy Blue", "7") + "{{Election box end}}\n")
    assert told(state_races.sections(page)["001"]) == {("primary", "REP"): [("Ann Red", 9, True), ("Bo Red", 8, True)],
                                                       ("primary", "DEM"): [("Cy Blue", 7, True)]}


def test_a_summary_box_stands_in_for_a_missing_general_table():
    box = ("{{Infobox election\n| election_name = 2026 1st district Senate election\n| image1 = {{CSS image crop|Image=x.jpg}}\n"
           "| nominee1 = [[Ann Red]]\n| party1 = Arizona Republican Party\n| popular_vote1 = '''600'''\n| percentage1 = '''60.0%'''\n"
           "| nominee2 = Cy Blue\n| party2 = Arizona Democratic Party\n| popular_vote2 = 300\n| percentage2 = 30.0%\n}}\n")
    part = state_races.sections("== District 1 ==\n" + box)["001"]
    assert told(part) == {("general", None): [("Ann Red", 600, True), ("Cy Blue", 300, False)]}
    assert wikipedia.parse_boxes(part)[0].total == 1000          # the tenth the box leaves out went to others
    # a real table wins over the summary
    table = "=== General election ===\n{{Election box begin|title=General election}}\n" + LINE % ("winning ", "R", "Ann Red", "601") + "{{Election box end}}\n"
    assert told(state_races.sections("== District 1 ==\n" + box + table)["001"]) == {("general", None): [("Ann Red", 601, True)]}


def test_a_members_card_links_the_position_they_stood_in():
    from pipeline.publish import race_for_seat
    one, two = ({"id": f"wa-hd-001-p{n}", "cycle": 2026, "special": False, "people": {n}} for n in (1, 2))
    assert race_for_seat([one, two], 2) == "wa-hd-001-p2"
    assert race_for_seat([one, two], 9) is None             # neither: no telling which seat is theirs
    assert race_for_seat([one], 9) == "wa-hd-001-p1" and race_for_seat([], 9) is None


def test_a_seat_someone_holds_is_told_from_another_office():
    from pipeline.publish import holds_seat
    held = [("state_house", "MN", "38B")]
    assert holds_seat(held, {"office": "state-house", "state": "MN", "district": "038b"})
    assert not holds_seat(held, {"office": "state-senate", "state": "MN", "district": "38"})
    assert not holds_seat(held, {"office": "senate", "state": "MN", "district": None})
    assert holds_seat([("us_senate", "MS", None)], {"office": "senate", "state": "MS", "district": None})
    assert not holds_seat([("us_house", "MI", "11")], {"office": "senate", "state": "MI", "district": None})
    assert holds_seat([("us_house", "MI", "7")], {"office": "house", "state": "MI", "district": "07"})
    assert not holds_seat([], {"office": "governor", "state": "MI", "district": None})
