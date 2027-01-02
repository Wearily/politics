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


def test_the_clerks_words_settle_an_unlabeled_vote():
    def kind(text, *labels):
        return statehouse.vote_type({"motion_text": text, "motion_classification": list(labels)})
    assert kind("3rd Reading & Final Passage as Amended by the House (#7)") == "passage"
    assert kind("MOTION TO RECONSIDER BILL ON FINAL PASSAGE") == "other"
    assert kind("EFFECT FROM PASSAGE", "passage") == "other"
    assert kind("Effective from passage") == "other"
    assert kind("HFA YOUNG 1-14", "passage") == "amendment"
    assert kind("Do pass as amended.") == "other"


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


def test_the_newest_regular_session_with_or_without_a_kind():
    unlabeled = [{"identifier": "2023_24", "name": "2023-2024 Regular Session", "classification": "", "start_date": "2023-01-09"},
                 {"identifier": "2025_26", "name": "2025-2026 Regular Session", "classification": "", "start_date": "2025-01-13"},
                 {"identifier": "2026_ss", "name": "2026 Special Session", "classification": "", "start_date": "2026-06-17"},
                 {"identifier": "2027_28", "name": "2027-2028 Regular Session", "classification": "", "start_date": "2027-01-11"}]
    assert statehouse.newest_regular(unlabeled, "2026-12-24") == "2025_26"
    labeled = [{**item, "classification": "special" if "ss" in item["identifier"] else "primary"} for item in unlabeled]
    assert statehouse.newest_regular(labeled, "2026-12-24") == "2025_26"
    assert statehouse.newest_regular([], "2026-12-24") is None
    # Texas came back with its 2021 session: an undated one goes by the year in its name, and an old one is never used.
    old = {"identifier": "87", "name": "87th Legislature (2021)", "classification": "primary", "start_date": "2021-01-12"}
    undated = {"identifier": "89", "name": "89th Legislature (2025)", "classification": "primary", "start_date": ""}
    assert statehouse.newest_regular([old, undated], "2027-01-01") == "89"
    dated = {**undated, "identifier": "89R", "classification": "regular", "start_date": "2025-01-14"}      # the other word for it
    called = {"identifier": "892", "name": "89th Legislature, 2nd Called Session (2025)", "classification": "special", "start_date": "2025-08-15"}
    assert statehouse.newest_regular([old, dated, called], "2027-01-01") == "89R"
    assert statehouse.newest_regular([old], "2027-01-01") is None
    # A session a month old has hardly voted; the finished one before it is read until it has.
    assert statehouse.newest_regular(labeled, "2027-02-11") == "2025_26"
    assert statehouse.newest_regular(labeled, "2027-06-11") == "2027_28"
    assert statehouse.newest_regular(labeled[-1:], "2027-02-11") == "2027_28"


def test_a_vote_with_only_a_printed_name_finds_its_member():
    def member(key, name, chamber):
        first, last = name.split(" ", 1)
        return {"key": key, "name": name, "first": first, "last": last, "chamber": chamber}
    sitting = [member("1", "Danielle Gallant", "upper"), member("2", "Shelly Crawford", "upper"), member("3", "Cinthia Moore", "lower"),
               member("4", "Amos O'Neal", "lower"), member("5", "Tom Jones", "upper"), member("6", "Mike Jones", "lower"),
               {**member("7", "Beth Helfrich", "lower"), "last": "Gardner Helfrich"}]
    find = lambda printed, chamber: statehouse.by_name(printed, chamber, sitting)
    assert find("Gallant, Danielle", "lower") == "1"                    # has changed chamber since
    assert find('Cruz-Crawford, Michelee "Shelly"', "upper") == "2"
    assert find("Moore, Cinthia Zermeño", "lower") == "3"
    assert find("O’Neal", "lower") == "4"
    assert find("Tom Jones", "lower") == "5"
    assert find("Jones", "lower") == "6" and find("Gallant", "lower") is None
    assert find("Helfrich", "lower") == "7"
    assert find("Stevens", "lower") is None and find("Ann Moore", "lower") is None


def test_a_vote_to_kill_a_bill_is_not_a_vote_for_it():
    def kind(text):                       # Open States calls every one of these "passage"
        return statehouse.vote_type({"motion_text": text, "motion_classification": ["passage"]})
    for text in ("ITL", "Inexpedient to Legislate", "Indefinitely Postpone", "Postpone Indefinitely - Johnson B"):
        assert kind(text) == "against", text
    for text in ("Table", "Laid on Table", "Remove From Table", "Refer to Interim Study", "M11 Not Concur", "Suspend the Rules",
                 "Veto Override M4 Previous Question", "Reconsider", "M6 Reconsider", "Retained on the Calendar",
                 "3rd Reading SB274 Cervantes Motion to Reconsider", "Committee Report - Smaltz", "HB 1002 - Shonkwiler",
                 "Emergency Clause Adopted (H) - AYES: 100 NOES: 20 PRESENT: 1",
                 "Which was agreed to on a Roll Call Passed -- Needed 65 of 130 to Pass -- Yeas = 114, Nays = 16",
                 "Roll Call, requested by Senator Smith, Failed -- Needed 15 of 30 to Pass -- Yeas = 13, Nays = 17"):
        assert kind(text) == "other", text
    for text in ("HB 1002 - Shonkwiler - 2nd Reading", "A - 230053, Adoption, Second Reading", "A1 Chesser Second Reading"):
        assert kind(text) == "amendment", text
    for text in ("OTP", "OTPA", "Ought to Pass w/Amendment", "VETO MESSAGE - Roll Call Required", "PASSED", "M11 Concur", "Second Reading",
                 "HB 1032 - Gaskill - 3rd Reading", "Final Passage on Reconsideration (#7)", "Senate/ passed 2nd reading",
                 "Conference Report Motion 8 To Adopt", "PASSED; GIVEN IMMEDIATE EFFECT", "Third Read and Passed with Amendments (S) - SA 1, adopted",
                 "AB 4 Berman Concurrence in Senate Amendments",
                 "Senate concurred in House amendments and passed bill", "Agree to Senate Substitute"):
        assert kind(text) == "passage", text
    assert statehouse.question_of({"motion_text": "do_pass_as_amended"}) == "Committee vote: do pass as amended"
    for text, kind in {"Do Concur": "passage", "Do Pass As Amended": "passage", "Do Not Pass": "against", "Do Not Concur": "other",
                       "AMD-HB0217.001.001 Fitzpatrick J DO PASS": "amendment", "be_concurred_in": "other"}.items():
        assert statehouse.vote_type({"motion_text": text, "motion_classification": []}) == kind, text
    assert statehouse.question_of({"motion_text": "Do pass"}) == "Do pass"          # Arizona's committees
    assert statehouse.question_of({"motion_text": "ITL"}).startswith("Inexpedient to legislate")
    assert statehouse.question_of({"motion_text": "Third Read and Passed (H) - AYES: 100 NOES: 20 PRESENT: 1"}) == "Third Read and Passed (H)"


def test_a_legislatures_own_summary_is_kept_without_its_trimmings():
    def of(text):
        return statehouse.summary_of({"title": "Food tax", "abstracts": [{"abstract": text}]})
    body = "This act exempts retail sales of food from state sales taxes, starting January 1, 2027."
    assert of(f"SB 1656 - {body}\nJOSH NORBERG") == body
    assert of("Food tax") is None and of("") is None
    assert statehouse.summary_of({"title": "Food tax"}) is None
    title = "AN ACT to amend section 57-39.2, relating to a sales tax exemption for volunteer fire departments and districts"
    again = "Relating to a sales tax exemption for volunteer fire departments and districts."
    assert statehouse.summary_of({"title": title, "abstracts": [{"abstract": again}]}) is None
