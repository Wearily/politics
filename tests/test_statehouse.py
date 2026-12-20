from pipeline import statehouse, wikipedia
from pipeline.publish import bill_label

CONFIG = {"mi": {"name": "Michigan Legislature", "upper": "Senate", "lower": "House of Representatives"}}


def test_chamber_names():
    assert statehouse.chamber_name("us_senate", CONFIG) == "Senate"
    assert statehouse.chamber_name("mi:lower", CONFIG) == "Michigan House of Representatives"
    assert statehouse.chamber_name("mi:upper", CONFIG) == "Michigan Senate"
    assert statehouse.chamber_key("ne", "legislature") == "ne:upper"


def test_question_drops_the_tally():
    vote = {"motion_text": "passed; given immediate effect Roll Call #274 Yeas 78 Nays 26", "motion_classification": ["passage"]}
    assert statehouse.question_of(vote) == "Passed; given immediate effect"
    assert statehouse.vote_type(vote) == "passage"
    assert statehouse.vote_type({"motion_text": "Amendment 2 adopted", "motion_classification": []}) == "amendment"
    assert statehouse.vote_type({"motion_text": "Motion to discharge", "motion_classification": []}) == "other"


def test_roll_number_is_steady():
    assert statehouse.roll_number("ocd-vote/abc") == statehouse.roll_number("ocd-vote/abc")
    assert 0 <= statehouse.roll_number("ocd-vote/abc") < 2 ** 31


def test_wikipedia_article_from_links():
    links = "https://ballotpedia.org/A_B;https://en.wikipedia.org/wiki/Alicia_St._Germaine;https://x.example"
    assert statehouse.wikipedia_article(links) == "Alicia St. Germaine"
    assert statehouse.wikipedia_article("https://ballotpedia.org/A_B") is None


def test_state_bill_numbers_are_kept():
    assert bill_label("HB 4128") == "HB 4128"
    assert bill_label("hr123") == "H.R. 123"


def test_infobox_photos_skip_empty_frames():
    text = """{{Infobox election
| image1 = John Moolenaar portrait (118th Congress).jpg
| nominee1 = '''[[John Moolenaar]]'''
| image2 = 3x4.svg
| nominee2 = Benjamin Ambrose
| image3 = [[File:Jane Roe 2025.png|150px]]
| candidate3 = [[Jane Roe (politician)|Jane Roe]]
}}"""
    assert wikipedia.infobox_photos(text) == [
        ("John Moolenaar", "John Moolenaar portrait (118th Congress).jpg", "John Moolenaar"),
        ("Jane Roe", "Jane Roe 2025.png", "Jane Roe (politician)")]


def test_only_official_portraits():
    hosts = ["senatedems.com"]
    assert statehouse.official_photo("https://www.house.mi.gov/a b.jpg", hosts) == "https://www.house.mi.gov/a b.jpg"
    assert statehouse.official_photo("https://senatedems.com/x.jpg", hosts)
    assert statehouse.official_photo("https://www.detroitnews.com/x.jpg", hosts) is None
    assert statehouse.official_photo("", hosts) is None
