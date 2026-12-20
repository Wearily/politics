import json
from datetime import date

import pytest

from pipeline import offices_held
from pipeline.offices_held import Held, Term, classify, places, statements, term_for, terms, without_state

TODAY = date(2026, 12, 20)
WD = "http://www.wikidata.org/entity/"
RANK = "http://wikiba.se/ontology#NormalRank"


def cell(value):
    return {"type": "literal", "value": value}


def binding(person, statement, position, label, start=None, end=None, **more):
    row = {"person": cell(WD + person), "st": cell(WD + "statement/" + statement), "rank": cell(RANK),
           "pos": cell(WD + position), "posLabel": cell(label)}
    if start:
        row |= {"start": cell(start + "T00:00:00Z"), "startPrec": cell(more.pop("start_precision", "11"))}
    if end:
        row |= {"end": cell(end + "T00:00:00Z"), "endPrec": cell(more.pop("end_precision", "11"))}
    for name, value in more.items():
        row[name] = cell(WD + value if value.startswith("Q") else value)
    return row


# What query.wikidata.org sends back, cut down: a secretary of state, and a
# former member of Congress and mayor with a party post and a candidacy.
SAMPLE = {"head": {"vars": []}, "results": {"bindings": [
    binding("Q1", "a", "Q100", "Michigan Secretary of State", "2019-01-01", posJur="Q1166"),
    binding("Q1", "b", "Q101", "dean", "2012-01-01", "2016-01-01"),
    binding("Q2", "c", "Q13218630", "member of the United States House of Representatives", "2013-01-03", "2015-01-03",
            district="Q200", districtLabel="Ohio's 3rd congressional district", posJur="Q30"),
    binding("Q2", "d", "Q13218630", "member of the United States House of Representatives", "2015-01-03", "2017-01-03",
            district="Q200", districtLabel="Ohio's 3rd congressional district", posJur="Q30"),
    binding("Q2", "e", "Q102", "Mayor of Columbus", "2020-01-01", "2023-01-01", start_precision="9", end_precision="9",
            posJur="Q16567"),
    # one statement, two rows: the position covers two places
    binding("Q2", "e", "Q102", "Mayor of Columbus", "2020-01-01", "2023-01-01", start_precision="9", end_precision="9",
            posJur="Q9999"),
    binding("Q2", "f", "Q103", "chair of the Ohio Democratic Party", "2005-01-01", "2009-01-01"),
    binding("Q2", "g", "Q104", "Governor of Ohio", None, None),
    {**binding("Q2", "h", "Q105", "Ohio State Treasurer", "2001-01-01", "2003-01-01"),
     "rank": cell("http://wikiba.se/ontology#DeprecatedRank")},
]}}

PLACES = {"results": {"bindings": [
    {"place": cell(WD + "Q1166"), "iso": cell("US-MI"), "country": cell(WD + "Q30")},
    {"place": cell(WD + "Q16567"), "iso": cell("US-OH"), "country": cell(WD + "Q30")},
    {"place": cell(WD + "Q200"), "iso": cell("US-OH"), "country": cell(WD + "Q30")},
    {"place": cell(WD + "Q30"), "country": cell(WD + "Q30")},
    {"place": cell(WD + "Q142"), "country": cell(WD + "Q142")},
    {"place": cell(WD + "Q777"), "iso": cell("US-KS"), "country": cell(WD + "Q30")},
    {"place": cell(WD + "Q777"), "iso": cell("US-MO"), "country": cell(WD + "Q30")},
    {"place": cell(WD + "Q888"), "country": cell(WD + "Q30")},
]}}


@pytest.mark.parametrize("label, expected", [
    ("Governor of Michigan", ("state", "governor")),
    ("Governor of the Federal Reserve", None),
    ("Lieutenant Governor of Michigan", ("state", "other")),
    ("Michigan Secretary of State", ("state", "other")),
    ("Attorney General of Ohio", ("state", "other")),
    ("United States Attorney General", ("federal", "other")),
    ("United States Secretary of Energy", ("federal", "other")),
    ("United States Ambassador to Japan", ("federal", "other")),
    ("United States senator", ("congress", "us_senate")),
    ("United States representative", ("congress", "us_house")),
    ("member of the Michigan House of Representatives", ("state", "state_house")),
    ("member of the Virginia House of Delegates", ("state", "state_house")),
    ("member of the California State Assembly", ("state", "state_house")),
    ("member of the New Jersey General Assembly", ("state", "state_house")),
    ("member of the Michigan Senate", ("state", "state_senate")),
    ("member of the State Senate of Florida", ("state", "state_senate")),
    ("member of the Nebraska Legislature", ("state", "state_senate")),
    ("member of the Connecticut General Assembly", ("state", "other")),
    ("Mayor of Detroit", ("local", "other")),
    ("member of the Detroit City Council", ("local", "other")),
    ("Oakland County Executive", ("local", "other")),
    ("justice of the Michigan Supreme Court", ("judge", "other")),
    ("Texas Railroad Commissioner", ("state", "other")),
    # not offices
    ("candidate for Governor of Michigan", None),
    ("Democratic nominee for Governor", None),
    ("Governor-elect of Michigan", None),
    ("chair of the Michigan Republican Party", None),
    ("delegate to the Republican National Convention", None),
    ("presidential elector", None),
    ("First Lady of Michigan", None),
    ("Senate Majority Leader", None),
    ("chief executive officer", None),
    ("university president", None),
    ("Assistant United States Attorney", None),
    ("White House Press Secretary", None),
    ("United States Attorney", ("federal", "other")),
    ("member of the Council of the District of Columbia", ("local", "other")),
    ("Cook County State's Attorney", ("local", "other")),
    ("member of the European Parliament", None),
    ("", None),
])
def test_classify(label, expected):
    assert classify(label) == expected


def test_congress_is_known_by_its_item_whatever_the_label_says():
    assert classify("Abgeordneter", "Q13218630") == ("congress", "us_house")


@pytest.mark.parametrize("label, title", [
    ("Michigan Secretary of State", "Secretary of State"),
    ("Secretary of State of Michigan", "Secretary of State"),
    ("Attorney General of West Virginia", "Attorney General"),
    ("Washington State Attorney General", "Attorney General"),
    ("lieutenant governor of New York", "Lieutenant Governor"),
    ("Secretary of State of the State of Washington", "Secretary of State"),
    ("justice of the Michigan Supreme Court", "Justice of the Michigan Supreme Court"),
])
def test_without_state(label, title):
    assert without_state(label) == title


def test_state_named_in_text():
    assert offices_held.state_in("Attorney General of West Virginia") == "WV"
    assert offices_held.state_in("Mayor of Washington, D.C.") == "DC"
    assert offices_held.state_in("Washington State Senate") == "WA"
    assert offices_held.state_in("Arkansas House") == "AR"
    assert offices_held.state_in("somewhere else") is None


def test_statements_group_rows_and_drop_deprecated():
    people = statements(offices_held._rows(SAMPLE))
    assert [held.label for held in people["Q1"]] == ["Michigan Secretary of State", "dean"]
    mayor = next(held for held in people["Q2"] if held.label == "Mayor of Columbus")
    assert (mayor.start, mayor.end) == (date(2020, 1, 1), date(2023, 12, 31))      # years alone
    assert mayor.places == ("Q16567", "Q9999")
    assert not any(held.label == "Ohio State Treasurer" for held in people["Q2"])


def test_places():
    found = places(offices_held._rows(PLACES))
    assert found["Q1166"] == "MI" and found["Q30"] == "US" and found["Q142"] == "foreign"
    assert "Q777" not in found          # in two states: no answer
    assert found["Q888"] == "US"        # in the country, state not known


def test_terms_for_the_sample():
    people = statements(offices_held._rows(SAMPLE))
    place_states = places(offices_held._rows(PLACES))
    benson, left = terms(people["Q1"], place_states, "MI", TODAY)
    assert benson == [Term("other", "MI", date(2019, 1, 1), None, "Secretary of State")]
    assert left == [("dean", "not a known public office")]

    found, left = terms(people["Q2"], place_states, "OH", TODAY)
    # two Congresses in a row are one stretch
    assert found == [Term("us_house", "OH", date(2013, 1, 3), date(2017, 1, 3)),
                     Term("other", "OH", date(2020, 1, 1), date(2023, 12, 31), "Mayor of Columbus")]
    assert dict(left) == {"chair of the Ohio Democratic Party": "not a known public office",
                          "Governor of Ohio": "no start date"}


def test_terms_another_source_covers_are_not_added_again():
    people = statements(offices_held._rows(SAMPLE))
    found, left = terms(people["Q2"], places(offices_held._rows(PLACES)), "OH", TODAY, frozenset({"us_house"}))
    assert [term.office for term in found] == ["other"]
    assert sum(reason == "already on file from another source" for _, reason in left) == 2


def test_open_terms_are_believed_only_when_plausible():
    old = Held("Q1", "Mayor of Lansing", date(2001, 1, 1))
    replaced = Held("Q2", "Michigan Attorney General", date(2019, 1, 1), replaced=True)
    current = Held("Q3", "Governor of Michigan", date(2019, 1, 1))
    long_serving = Held("Q4", "South Carolina Attorney General", date(2011, 1, 12), holder=True)
    found, left = terms([old, replaced, current, long_serving], {}, "MI", TODAY)
    assert found == [Term("other", "SC", date(2011, 1, 12), None, "Attorney General"), Term("governor", "MI", date(2019, 1, 1))]
    assert sorted(reason for _, reason in left) == ["ended, but no end date given",
                                                    "no end date, and began more than 12 years ago"]


def test_state_falls_back_to_the_race_only_for_local_and_congress():
    mayor = term_for(Held("Q1", "Mayor of Springfield", date(2015, 1, 1), date(2019, 1, 1)), {}, "IL")
    assert (mayor.state, mayor.state_guessed, mayor.title) == ("IL", True, "Mayor of Springfield")
    named = term_for(Held("Q1", "Mayor of South Bend, Indiana", date(2012, 1, 1), places=("Q9",)), {"Q9": "IN"}, None)
    assert (named.state, named.state_guessed, named.title) == ("IN", False, "Mayor of South Bend")
    assert term_for(Held("Q2", "Commissioner of Baseball", date(2015, 1, 1)), {}, "IL") == "state not known"
    abroad = Held("Q3", "Mayor of Lyon", date(2015, 1, 1), places=("Q456",))
    assert term_for(abroad, {"Q456": "foreign"}, "IL") == "outside the United States"
    federal = term_for(Held("Q4", "United States Secretary of Energy", date(2021, 2, 25), date(2025, 1, 20)), {}, "MI")
    assert (federal.state, federal.title) == ("US", "United States Secretary of Energy")
    senator = term_for(Held("Q4416090", "United States senator", date(2001, 1, 3), date(2007, 1, 3),
                            district_label="Class 1 senate seat for Montana"), {}, "OH")
    assert (senator.office, senator.state, senator.state_guessed) == ("us_senate", "MT", False)


def test_two_other_offices_starting_the_same_day():
    found, left = terms([Held("Q1", "Michigan Attorney General", date(2019, 1, 1), date(2023, 1, 1)),
                         Held("Q2", "Michigan Secretary of State", date(2019, 1, 1), date(2023, 1, 1))], {}, "MI", TODAY)
    assert len(found) == 1 and left[0][1] == "starts the same day as another office of theirs"


def test_article_titles_follow_redirects():
    data = {"query": {"normalized": [{"from": "jocelyn Benson", "to": "Jocelyn Benson"}],
                      "redirects": [{"from": "Jim Smith (politician)", "to": "James Smith (Ohio politician)"}],
                      "pages": [{"title": "Jocelyn Benson", "pageprops": {"wikibase_item": "Q6208244"}},
                                {"title": "James Smith (Ohio politician)", "pageprops": {"wikibase_item": "Q5"}},
                                {"title": "Nobody At All", "missing": True}]}}
    assert offices_held.read_page_ids(data, ["jocelyn Benson", "Jim Smith (politician)", "Nobody At All"]) == {
        "jocelyn Benson": "Q6208244", "Jim Smith (politician)": "Q5"}


class Answer:
    def __init__(self, status, data=None, headers=None):
        self.status_code, self.data, self.headers = status, data, headers or {}

    def json(self):
        return self.data


class Service:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def get(self, url, **how):
        self.calls.append(how)
        return self.answers.pop(0)

    post = get


def test_fetch_waits_when_busy_then_keeps_the_answer(tmp_path, monkeypatch):
    monkeypatch.setattr(offices_held, "CACHE", tmp_path)
    service, waited = Service(Answer(429, headers={"Retry-After": "45"}), Answer(503), Answer(200, {"ok": 1})), []
    assert offices_held.fetch("https://example.org/api", {"a": 1}, session=service, sleep=waited.append) == {"ok": 1}
    assert waited == [45, 120, offices_held.PAUSE]          # asked to wait longer than the first wait
    assert service.calls[0]["headers"]["User-Agent"] == service.calls[2]["headers"]["User-Agent"]
    # the second time, nothing is asked
    assert offices_held.fetch("https://example.org/api", {"a": 1}, session=Service(), sleep=waited.append) == {"ok": 1}
    assert len(list(tmp_path.glob("*.json"))) == 1


def test_fetch_gives_up_politely(tmp_path, monkeypatch):
    monkeypatch.setattr(offices_held, "CACHE", tmp_path)
    service, waited = Service(*[Answer(429)] * 4), []
    with pytest.raises(offices_held.Blocked):
        offices_held.fetch("https://example.org/api", {}, session=service, sleep=waited.append)
    assert waited == list(offices_held.WAITS) and not service.answers


def test_fetch_refresh_falls_back_to_the_saved_answer(tmp_path, monkeypatch):
    monkeypatch.setattr(offices_held, "CACHE", tmp_path)
    offices_held.fetch("https://example.org/api", {}, session=Service(Answer(200, {"v": 1})), sleep=lambda s: None)
    again = offices_held.fetch("https://example.org/api", {}, refresh=True, waits=(1,),
                               session=Service(Answer(429), Answer(429)), sleep=lambda s: None)
    assert again == {"v": 1}


def test_queries_take_only_wikidata_ids():
    assert offices_held._values(["Q1", "Q22", "} DROP", "P39"]) == "wd:Q1 wd:Q22"
    assert json.dumps(SAMPLE)       # the sample is plain JSON, as the service sends it


def test_articles_left_for_later_when_the_service_stays_busy(tmp_path, monkeypatch):
    monkeypatch.setattr(offices_held, "CACHE", tmp_path)
    monkeypatch.setattr(offices_held, "TITLES_PER_CALL", 1)
    page = {"query": {"pages": [{"title": "A", "pageprops": {"wikibase_item": "Q1"}}]}}
    service, left = Service(Answer(200, page), Answer(429), Answer(429)), []
    found = offices_held.wikidata_ids(["A", "B", "C"], left, waits=(1,), session=service, sleep=lambda s: None)
    assert found == {"A": "Q1"} and left == ["B", "C"] and not service.answers     # C was never asked for


def test_a_seat_dated_only_by_its_legislature_and_a_position_filed_under_its_department():
    rows = offices_held._rows({"results": {"bindings": [
        {**binding("Q1", "a", "Q300", "member of the Alaska House of Representatives"),
         "termStart": cell("2015-01-20T00:00:00Z"), "termEnd": cell("2017-01-17T00:00:00Z")},
        {**binding("Q1", "b", "Q300", "member of the Alaska House of Representatives"),
         "termStart": cell("2017-01-17T00:00:00Z"), "termEnd": cell("2019-01-15T00:00:00Z")},
        {**binding("Q2", "c", "Q16147324", "Michigan Department of State", "2019-01-01"), "holder": cell("true")},
    ]}})
    people = statements(rows)
    found, _ = terms(people["Q1"], {}, "AK", TODAY)
    assert found == [Term("state_house", "AK", date(2015, 1, 20), date(2019, 1, 15))]
    found, _ = terms(people["Q2"], {}, "MI", TODAY)
    assert found == [Term("other", "MI", date(2019, 1, 1), None, "Secretary of State")] and people["Q2"][0].holder
