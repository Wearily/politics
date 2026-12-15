import yaml

from pipeline import roster, sources
from pipeline.sources import FecCandidate

LEGISLATORS = [{
    "id": {"bioguide": "S000001", "fec": ["S4AK00001", "H0AK00002"], "wikidata": "Q1"},
    "name": {"first": "Dan", "last": "Sample"},
    "bio": {"birthday": "1960-01-01"},
    "terms": [{"type": "sen", "start": "2015-01-03", "end": "2027-01-03", "state": "AK", "party": "Republican"}],
}, {
    "id": {"bioguide": "R000002", "fec": ["H0MI00003"]},
    "name": {"first": "Michael", "last": "Former", "nickname": "Mike"},
    "bio": {},
    "terms": [{"type": "rep", "start": "2001-01-03", "end": "2015-01-03", "state": "MI", "district": 8, "party": "Republican"}],
}]


def filing(fec_id, name, state, receipts=None):
    return FecCandidate(fec_id=fec_id, name=name, party="REP", state=state,
                        incumbency="challenger", receipts=receipts, disbursements=0)


def test_filings_for_one_member_merge_and_take_congress_ids():
    entries = roster.build_entries(
        [filing("S4AK00001", "SAMPLE, DAN", "AK", 9000), filing("H0AK00002", "SAMPLE, DANIEL", "AK")],
        LEGISLATORS, {"AK"})
    assert len(entries) == 1
    entry = entries[0]
    assert entry.external_ids["bioguide"] == ["S000001"]
    assert entry.external_ids["fec"] == ["H0AK00002", "S4AK00001"]
    assert entry.lead.fec_id == "S4AK00001" and entry.is_active


def test_states_without_a_race_are_dropped_and_small_filers_are_inactive():
    entries = roster.build_entries(
        [filing("S6CA00001", "ELSEWHERE, ANN", "CA", 1e6), filing("S6AK00009", "SMALL, BO", "AK", 100)],
        LEGISLATORS, {"AK"})
    assert [e.name.full for e in entries] == ["Bo Small"]
    assert not entries[0].is_active


def test_same_name_in_same_race_is_flagged_not_merged():
    entries = roster.build_entries(
        [filing("S6AK00010", "WEIL, JOSHUA", "AK"), filing("S6AK00011", "WEIL, JOSHUA JOSEPH", "AK"),
         filing("S6MI00012", "WEIL, JOSHUA", "MI")],
        LEGISLATORS, {"AK", "MI"})
    assert len(entries) == 3
    groups = roster.possible_duplicates(entries)
    assert len(groups) == 1 and {e.state for e in groups[0]} == {"AK"}


def test_former_member_under_a_new_fec_id_is_suggested_not_matched():
    entries = roster.build_entries(
        [filing("S6MI00099", "FORMER, MIKE J", "MI"), filing("S6AK00098", "FORMER, MIKE", "AK"),
         filing("S6MI00097", "OTHER, PAT", "MI")],
        LEGISLATORS, {"AK", "MI"})
    assert all(e.legislator is None for e in entries)
    matches = roster.member_name_matches(entries, LEGISLATORS)
    assert [(e.state, p["id"]["bioguide"]) for e, p in matches] == [("MI", "R000002")]


def test_race_file_is_complete_and_consistent():
    data = sources.race_file(2026)
    states = [r["state"] for r in data["races"]]
    assert len(states) == len(set(states)) == 35
    assert set(states) == set(roster.STATE_NAMES)
    assert sorted(r["state"] for r in data["races"] if r.get("special")) == ["FL", "OH"]
    for race in data["races"]:
        rules = {**data["defaults"], **race}
        assert (rules["primary_method"] == "majority_runoff") == ("primary_runoff_threshold" in rules)


def test_suggestions_see_through_legal_names_and_short_forms_but_not_ancient_members():
    legislators = LEGISLATORS + [{
        "id": {"bioguide": "H000003", "fec": ["H0IA00004"]},
        "name": {"first": "Ashley", "last": "Hinson"}, "bio": {},
        "terms": [{"type": "rep", "start": "2021-01-03", "end": "2027-01-03", "state": "IA", "party": "Republican"}],
    }, {
        "id": {"bioguide": "K000004"},
        "name": {"first": "John", "last": "King"}, "bio": {},
        "terms": [{"type": "sen", "start": "1819-01-01", "end": "1837-12-31", "state": "GA", "party": "Democrat"}],
    }]
    entries = roster.build_entries(
        [filing("S6IA00050", "ARENHOLZ, ASHLEY HINSON", "IA"), filing("S6MI00051", "FORMER, MICHAEL J", "MI"),
         filing("S6GA00052", "KING, JOHN", "GA")],
        legislators, {"IA", "MI", "GA"})
    matches = roster.member_name_matches(entries, legislators)
    assert sorted((e.state, p["id"]["bioguide"]) for e, p in matches) == [("IA", "H000003"), ("MI", "R000002")]


def test_published_race_ids():
    from pipeline.publish import slug
    assert slug("TX", False) == "tx" and slug("OH", True) == "oh-special"


def test_money_follows_a_campaign_committee_that_became_a_pac():
    from datetime import date
    from pipeline.sources import converted_committee_money
    links = [["S1", "2026", "2026", "C1", "N", "U", "1"],      # the candidate's own, now a PAC
             ["S1", "2026", "2026", "C2", "N", "U", "2"],      # linked, but registered to someone else
             ["S2", "2026", "2024", "C3", "N", "U", "3"]]      # another cycle
    committee = lambda cid, cand: [cid] + [""] * 13 + [cand]
    total = lambda cid, got, spent: [cid, "", "N", "U", "Q", got] + ["0"] * 6 + [spent] + ["0"] * 13 + ["11/23/2026"]
    money = converted_committee_money(
        links, [committee("C1", "S1"), committee("C2", "S9"), committee("C3", "S2")],
        [total("C1", "100.5", "90"), total("C2", "5", "5"), total("C3", "7", "7")], 2026)
    assert money == {"S1": (100.5, 90.0, date(2026, 11, 23))}


def test_two_registrations_sharing_a_campaign_are_one_person():
    from pipeline.roster import build_entries
    from pipeline.sources import FecCandidate
    filings = [
        FecCandidate("S1", "FARIS, MICHAEL", "REP", "KY", "challenger", 61530.0, 60000.0),
        FecCandidate("S2", "FARIS, MICHAEL JAMES", "REP", "KY", "challenger", 61530.0, 60000.0),
        FecCandidate("S3", "FARIS, MICHAEL", "REP", "KY", "challenger", 10.0, 0.0),      # different money
        FecCandidate("S4", "SOLOMON, GAVIN", "REP", "KY", "challenger", 0.0, 0.0),       # no money: no evidence
        FecCandidate("S5", "SOLOMON, GAVIN", "REP", "KY", "challenger", 0.0, 0.0),
    ]
    entries = build_entries(filings, [], {"KY"})
    assert sorted(sorted(f.fec_id for f in e.filings) for e in entries) == [["S1", "S2"], ["S3"], ["S4"], ["S5"]]


def test_vote_context_helpers():
    from pipeline.publish import bill_label, summary_excerpt
    assert bill_label("hr11270") == "H.R. 11270" and bill_label("sjres4") == "S.J.Res. 4"
    assert summary_excerpt(None, "T") is None
    text = summary_excerpt("Farm Act of 2026\nThis bill reauthorizes programs. " + "More words here. " * 40, "Farm Act of 2026")
    assert text.startswith("This bill reauthorizes") and text.endswith("…") and len(text) <= 261


def test_campaign_website_addresses_are_cleaned():
    from pipeline.websites import clean_url
    assert clean_url("WWW.JaneForSenate.com/") == "https://www.janeforsenate.com"
    assert clean_url("http://jane.org/issues") == "https://jane.org/issues"
    assert clean_url("https:/jane.org") == "https://jane.org"
    for junk in (None, "", "none", "N/A", "jane@campaign.com", "coming soon", "janeforsenate"):
        assert clean_url(junk) is None
