from datetime import date

import pytest

from pipeline.votes import broke_with_party, classify, clean_ids, congress_of, official_url, party_majorities


@pytest.mark.parametrize("day, congress", [
    (date(2025, 1, 3), 119), (date(2025, 1, 2), 118), (date(2026, 12, 11), 119),
    (date(2013, 1, 3), 113), (date(1789, 3, 4), 1),
])
def test_congress_of(day, congress):
    assert congress_of(day) == congress


@pytest.mark.parametrize("question, bill, expected", [
    ("On Passage of the Bill", "S5", "passage"),
    ("On Passage", "HR23", "passage"),
    ("On the Joint Resolution", "SJRES10", "passage"),
    ("On Motion to Suspend the Rules and Pass, as Amended", "HR100", "passage"),
    ("On Motion to Concur in the Senate Amendment", "HR1", "passage"),
    ("On the Amendment", "HR1", "amendment"),
    ("On Agreeing to the Amendment", "HR1", "amendment"),
    ("On the Cloture Motion", "S5", "cloture"),
    ("On Cloture on the Motion to Proceed", "S5", "cloture"),
    ("On the Cloture Motion", "PN11-6", "nomination"),
    ("On the Nomination", "PN11", "nomination"),
    ("On the Motion to Proceed", "S5", "procedural"),
    ("On the Motion to Table", "S5", "procedural"),
    ("On Motion to Recommit", "HR23", "procedural"),
    ("On Ordering the Previous Question", "HRES5", "procedural"),
    ("On Agreeing to the Resolution", "HRES5", "other"),
])
def test_classify(question, bill, expected):
    assert classify(question, bill) == expected


def test_party_split_and_breaking_with_party():
    members = {"1": "DEM", "2": "DEM", "3": "DEM", "4": "REP"}
    cast = [{"rollnumber": "7", "icpsr": i, "cast_code": c}
            for i, c in [("1", "1"), ("2", "1"), ("3", "6"), ("4", "6")]]
    split = party_majorities(cast, members)
    assert split[7]["DEM"] == {"yea": 2, "nay": 1}
    assert broke_with_party("nay", split[7]["DEM"]) is True
    assert broke_with_party("yea", split[7]["DEM"]) is False
    assert broke_with_party("absent", split[7]["DEM"]) is None
    assert broke_with_party("yea", {"yea": 3, "nay": 3}) is None
    assert broke_with_party("yea", None) is None


def test_official_urls():
    assert official_url("us_senate", 119, date(2025, 1, 27), "1", "20").endswith(
        "vote1191/vote_119_1_00020.htm")
    assert official_url("us_house", 119, date(2025, 1, 9), "1", "7") == "https://clerk.house.gov/Votes/20257"
    assert official_url("us_senate", 119, date(2025, 1, 27), "1", "") is None


def test_whole_numbers_written_as_decimals_are_cleaned():
    row = clean_ids({"icpsr": "14009.0", "rollnumber": "1", "cast_code": "6", "prob": "100.0"})
    assert row == {"icpsr": "14009", "rollnumber": "1", "cast_code": "6", "prob": "100.0"}
