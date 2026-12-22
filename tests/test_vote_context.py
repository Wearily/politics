from pipeline import reused_bills, vote_context, vote_reasons
from pipeline.score_record import vote_evidence


def test_a_part_added_after_the_summary_is_named():
    change = vote_context.compare(["Short title", "Ban on trading"],
                                  ["Short title", "Ban on trading", "Photo identification for voters", "Effective date"])
    assert change["added"] == ["Photo identification for voters"]        # a routine heading is not news
    assert not change["replaced"]


def test_a_text_with_nothing_kept_is_a_replacement():
    assert vote_context.compare(["Short title", "Trails"], ["Short title", "Voter rolls"])["replaced"]
    assert vote_context.compare(["Short title", "Trails"], ["Short title", "Trails"]) is None


def test_a_no_on_a_changed_bill_says_nothing_about_the_summary():
    added = {"added": ["Photo identification for voters"], "replaced": False}
    assert vote_evidence("nay", 0.8, "main_purpose", "passage", False, added) is None
    assert vote_evidence("yea", 0.8, "main_purpose", "passage", False, added) is not None
    assert vote_evidence("yea", 0.8, "main_purpose", "passage", False, {**added, "replaced": True}) is None
    assert vote_evidence("nay", 0.8, "main_purpose", "passage", False) is not None


def test_a_reused_number_is_another_bill():
    assert reused_bills.another_name(["Protecting Volunteer Firefighters and Emergency Responders Act of 2015"],
                                     "Iran Nuclear Agreement Review Act of 2015")
    assert reused_bills.another_text(["Short title", "Volunteers"], ["Short title", "Congressional review"])


def test_a_bill_that_only_changed_its_name_is_the_same_bill():
    assert not reused_bills.another_name(["Protecting Firefighters from Adverse Substances Act"], "PFAS Act")
    assert not reused_bills.another_name(["Suspending Energy Imports from Russia Act"], "Ending Importation of Russian Oil Act")
    assert not reused_bills.another_text(["Trails", "Fire crews", "Grants"], ["Trails", "Fire crews", "Fees"])


def test_speeches_are_split_by_speaker():
    said = vote_reasons.speeches("Mr. STEIL. Madam Speaker, I rise in support. Ms. LOFGREN. Madam Speaker, I oppose it.")
    assert [heading for heading, _ in said] == ["Mr. STEIL", "Ms. LOFGREN"]


def test_a_bill_read_into_the_record_is_not_a_speech():
    said = "I urge a yes vote. The text of the bill is as follows: SECTION 1. SHORT TITLE. This Act"
    assert vote_reasons.BILL_TEXT.split(said)[0].strip() == "I urge a yes vote."
