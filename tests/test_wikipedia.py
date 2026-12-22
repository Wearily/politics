from pipeline import wikipedia

PAGE = """
==Republican primary==
===Polling===
{{Election box begin no change | title = Straw poll}}
{{Election box candidate no change | candidate = Somebody | votes = 5 }}
{{Election box end}}
=== First round ===
==== Results ====
{{Election box begin no change
| title = Republican primary results<ref name="SoS">{{cite web |title=Official Results |url=https://example.gov/results |publisher=[[Secretary of State]]}}</ref>
}}
{{Election box winning candidate with party link no change
| candidate = [[John Cornyn]] (incumbent)
| party = Republican Party (United States)
| votes = 910,382
| percentage = 42.01
}}
{{Election box winning candidate with party link no change
| candidate = [[Ken Paxton|Ken Paxton]]
| party = Republican Party (United States)
| votes = 878,564
}}
{{Election box candidate with party link no change
| candidate = Sara Canady
| party = Republican Party (United States)
| votes = 26,355
}}
{{Election box total no change | votes = 1,815,301 }}
{{Election box end}}
=== Runoff ===
==== Results ====
{{Election box begin no change | title = Republican primary runoff results}}
{{Election box winning candidate with party link no change | candidate = [[Ken Paxton]] | party = Republican Party (United States) | votes = 700,000 }}
{{Election box candidate with party link no change | candidate = [[John Cornyn]] (incumbent) | party = Republican Party (United States) | votes = 600,000 }}
{{Election box end}}
== General election ==
===Results===
{{Election box begin |title = 2026 United States Senate election in Texas}}
{{Election box winning candidate with party link |party = Democratic Party (United States) |candidate = [[James Talarico]] |votes = 5,469,631 }}
{{Election box candidate with party link |party = Republican Party (United States) |candidate = [[Ken Paxton]] |votes = 4,264,317 }}
{{Election box write-in with party link |votes = 5,620 }}
{{Election box total |votes = 9,739,568 }}
{{Election box end}}
====By county====
{{Election box begin |title = Travis County}}
{{Election box candidate |candidate = [[James Talarico]] |votes = 10 }}
{{Election box end}}
"""


def test_tables_are_read_and_placed_in_the_right_contest():
    boxes = wikipedia.parse_boxes(PAGE)
    placed = {wikipedia.classify(box): box for box in boxes if wikipedia.classify(box)}
    assert set(placed) == {("primary", "REP"), ("primary_runoff", "REP"), ("general", None)}
    primary = placed[("primary", "REP")]
    assert primary.cited == "https://example.gov/results"
    assert [(l.name, l.votes, l.winner) for l in primary.lines] == [
        ("John Cornyn", 910382, True), ("Ken Paxton", 878564, True), ("Sara Canady", 26355, False)]
    general = placed[("general", None)]
    assert general.other_votes == 5620 and general.total == 5469631 + 4264317 + 5620


def test_names_are_matched_only_when_unambiguous():
    lines = [wikipedia.Line("Ken Paxton", "", 1, False), wikipedia.Line("John Smith", "", 1, False),
             wikipedia.Line("Sara Canady", "", 1, False)]
    people = [(1, "Warren Kenneth", "Paxton"), (2, "John", "Smith"), (3, "John Q", "Smith")]
    assert wikipedia.match_people(lines, people) == {"Ken Paxton": 1}


def test_ballot_names_that_differ_from_filed_names():
    Line = wikipedia.Line
    people = [(1, "Ashley Hinson", "Arenholz", "REP"), (2, "Earl", "Carter", "REP"), (3, "Dan", "Sullivan", "REP"),
              (4, "Daniel J", "Sullivan", "REP"), (5, "Jimmy", "Carter", "DEM")]
    lines = [Line("Ashley Hinson", "", 1, True), Line("Dan S. Sullivan", "", 1, False)]
    assert wikipedia.match_people(lines, people, "REP") == {"Ashley Hinson": 1, "Dan S. Sullivan": 3}
    # A nickname with nothing in common is matched only when last name and party single one person out.
    assert wikipedia.match_people([Line("Buddy Carter", "", 1, False)], people, "REP") == {}
    assert wikipedia.match_people([Line("Buddy Carter", "", 1, False)], people[:4], "REP") == {"Buddy Carter": 2}
    assert wikipedia.match_people([Line("Buddy Carter", "Democratic Party (United States)", 1, False)], people[:4]) == {}


def test_campaign_sites_listed_at_the_foot_of_the_page():
    page = "== External links ==\n'''Official campaign websites'''\n* [https://www.kenpaxton.com/ Ken Paxton (R)]\n* [https://jamestalarico.com/ James Talarico (D)]\n{{nav}}"
    assert wikipedia.campaign_sites(page) == [("Ken Paxton", "https://www.kenpaxton.com/"), ("James Talarico", "https://jamestalarico.com/")]


def test_a_linked_article_beats_a_spelling_difference():
    people = [(1, "Beth Llewellyn", "McLaughlin", "DEM", {"Beth Llewellyn McLaughlin"}), (2, "Vince", "Perez", "DEM", {"Vince Perez"})]
    lines = [wikipedia.Line("Beth Llwellyn McLaughlin", "", 5, True, "Beth_Llewellyn_McLaughlin"),
             wikipedia.Line("Vincent Perez", "", 4, False, "Vince_Perez")]
    assert wikipedia.match_people(lines, people) == {"Beth Llwellyn McLaughlin": 1, "Vincent Perez": 2}


def test_unopposed_candidates_without_votes_win_and_nowrap_is_unwrapped():
    page = """== General election ==
{{Election box begin no change| title=General election}}
{{Election box candidate unopposed with party link
 |party = Republican Party (US)
 |candidate = {{nowrap|[[Jason Shoaf]] (incumbent)}}
 |votes = 
}}
{{Election box end}}
"""
    (box,) = wikipedia.parse_boxes(page)
    assert [(l.name, l.votes, l.winner, l.article) for l in box.lines] == [("Jason Shoaf", 0, True, "Jason Shoaf")]
    assert wikipedia.plain("{{nowrap|[[Ann Lee]] (incumbent)}}") == "Ann Lee"


def test_an_unopposed_candidate_joins_the_ballot_roster():
    from pipeline import ballot_roster
    page = """== General election ==
{{Election box begin no change| title=General election}}
{{Election box candidate unopposed with party link |party = Democratic Party (US) |candidate = [[Gallop Franklin]] (incumbent) |votes = }}
{{Election box end}}
"""
    assert ballot_roster.candidates(page)["Gallop Franklin"]["article"] == "Gallop Franklin"


def test_a_winning_row_with_blank_votes_is_an_unopposed_win():
    page = """== General election ==
{{Election box begin no change|title=District 27 general election}}
{{Election box winning candidate with party link no change|party=Republican Party (United States)|candidate=[[Lindee Brill]] (incumbent)|votes=|percentage=100.0%}}
{{Election box write-in with party link no change|votes=|percentage=}}
{{Election box end}}
"""
    (box,) = wikipedia.parse_boxes(page)
    assert [(l.name, l.votes, l.winner) for l in box.lines] == [("Lindee Brill", 0, True)]


def test_a_winning_row_with_blank_votes_beside_rivals_is_not_taken_as_unopposed():
    page = """{{Election box begin no change|title=General election}}
{{Election box winning candidate with party link no change|party=Republican Party (United States)|candidate=[[Ann Lee]]|votes=|percentage=}}
{{Election box candidate with party link no change|party=Democratic Party (United States)|candidate=Bo Kim|votes=|percentage=}}
{{Election box end}}
"""
    assert wikipedia.parse_boxes(page) == []


FUSION = """
{{Election box begin | title = 2026 New York's 14th congressional district election}}
{{Election box candidate with party link | party = Democratic Party (United States) | candidate = ''Alexandria Ocasio-Cortez'' | votes = 96,000 }}
{{Election box candidate with party link | party = Working Families Party | candidate = ''Alexandria Ocasio-Cortez'' | votes = 16,318 }}
{{Election box winning candidate | party = Total | candidate = [[Alexandria Ocasio-Cortez]] (incumbent) | votes = 112,318 }}
{{Election box candidate with party link | party = Republican Party (United States) | candidate = Diamant Hysenaj | votes = 30,582 }}
{{Election box total | votes = 142,900 }}
{{Election box end}}
"""


def test_a_total_row_is_not_added_to_the_party_rows():
    (box,) = wikipedia.parse_boxes(FUSION)
    assert [(l.name, l.votes, l.winner, l.incumbent) for l in box.lines] == [
        ("Alexandria Ocasio-Cortez", 112318, True, True), ("Diamant Hysenaj", 30582, False, False)]
    assert box.lines[0].party.startswith("Democratic") and box.lines[0].article == "Alexandria Ocasio-Cortez"
    assert box.total == box.stated_total == 142900


def test_party_rows_without_a_total_are_added_up():
    (box,) = wikipedia.parse_boxes(FUSION.replace("| party = Total |", "| party = Independent Party |").replace("112,318", "1,137"))
    assert box.lines[0].votes == 96000 + 16318 + 1137
