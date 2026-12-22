from datetime import date

from pipeline import roster, statehouse
from pipeline.same_person import TWO_SEATS, Person, judge, names_agree


def person(name, party="DEM", **more):
    words = name.replace(",", "").split()
    if words[-1] in ("Jr.", "III"):
        words.pop()
    return Person(1, name, words[0], more.pop("last", words[-1]), parties={party} if party else set(), **more)


HOUSE, SENATE = (2026, "us_house", "MI", "7"), (2026, "state_senate", "MI", "7")


def test_names():
    assert names_agree(person("Mike Steger"), person("Michael J. Steger"))
    assert not names_agree(person("Tyson Running Wolf", last="Running Wolf"), person("Lona Running Wolf", last="Running Wolf"))


def test_sure_enough_to_join():
    assert judge(person("Pat Rarename", runs={HOUSE}), person("Pat Rarename", runs={SENATE}), 0.0001)[0] == "same"
    assert judge(person("Pat Doe", races={1}), person("Pat Ann Doe", races={1}), 0.5)[0] == "same"
    born = date(1962, 1, 2)
    assert judge(person("Rick Doe", born=born), person("Rick Doe", "REP", born=born), 0.5)[0] == "same"


def test_known_to_be_two_people():
    pat = person("Pat Doe", ballots={5}, races={1})
    assert judge(pat, person("Pat Doe", ballots={5}, races={1}), 0)[0] == "different"
    assert judge(person("Pat Doe", born=date(1962, 1, 2)), person("Pat Doe", born=date(1990, 1, 2)), 0)[0] == "different"
    assert judge(person("Pat Doe"), person("Pat Doe", "REP"), 0)[0] == "different"
    assert judge(person("Pat Doe", seats={HOUSE[1:]}), person("Pat Doe", seats={SENATE[1:]}), 0)[0] == "different"


def test_left_to_a_reviewer():
    assert judge(person("Pat Doe", runs={HOUSE}), person("Pat Doe", runs={SENATE}), 0.5)[0] == "ask"          # a common name
    assert judge(person("Pat Doe", congress=True), person("Pat Doe"), 0)[0] == "ask"
    assert judge(person("Pat Doe III"), person("Pat Doe"), 0)[0] == "ask"
    other = (2026, "us_house", "MI", "8")
    assert judge(person("Pat Doe", runs={HOUSE}), person("Pat Doe", runs={other}), 0) == ("ask", TWO_SEATS)


def test_a_retired_number_is_remembered_and_never_reused():
    numbers = {"A": 3, "B": 9}
    roster.renumber(numbers, 3, 9)
    assert numbers == {"A": 3, "B": 3, "merged:9": 3}
    assert roster.last_number(numbers) == 9
    roster.renumber(numbers, 2, 3)
    assert numbers["merged:9"] == numbers["merged:3"] == numbers["B"] == 2


def test_a_portrait_filed_by_seat_goes_when_the_member_changes_seats():
    ca = "https://webapi.assembly.ca.gov/district-media/assets/members/assembly_member_12.jpg"
    assert statehouse.shows_seat(ca, "lower", "12")
    assert not statehouse.shows_seat(ca, "upper", "2") and not statehouse.shows_seat(ca, "upper", "12")
    ky = "https://legislature.ky.gov/Legislators%20Thumbnail%20Images/senate112.jpg"
    assert statehouse.shows_seat(ky, "upper", "12") and not statehouse.shows_seat(ky, "lower", "12")
    assert statehouse.shows_seat("https://www.legmt.gov/photos/1486-400x500.jpg", "upper", "3")
