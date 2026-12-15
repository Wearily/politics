from pipeline import money
from pipeline.publish import tidy_name


def test_committees_are_named_by_the_kind_of_group_behind_them():
    assert money.category("Q", "B", "C") == "company"
    assert money.category("Q", "B", "L") == "labor"
    assert money.category("N", "D", "") == "leadership"        # a politician's own PAC, whatever else it is
    assert money.category("Y", "U", "") == "party"
    assert money.category("S", "P", "") == "campaign"
    assert money.category("O", "U", "") == "super_pac"
    assert money.category("Q", "U", "") == "issue"


def test_campaign_totals_are_split_by_source_and_add_up():
    row = {"Total_Receipt": "1000", "Individual_Unitemized_Contribution": "300", "Individual_Itemized_Contribution": "400",
           "Other_Committee_Contribution": "100", "Party_Committee_Contribution": "20", "Cand_Contribution": "10",
           "Cand_Loan": "40", "Transfer_From_Other_Auth_Committee": "100", "Coverage_End_Date": "11/23/2026"}
    totals = money.summary_row(row)
    assert totals["individual_small"] == 300 and totals["candidate_self"] == 50 and totals["other"] == 30
    parts = ("individual_small", "individual_large", "committees", "party", "candidate_self", "transfers", "other")
    assert sum(totals[p] for p in parts) == totals["total_receipts"]
    assert totals["as_of"].isoformat() == "2026-11-23"


def _line(committee, kind, amount, candidate):
    row = [""] * 22
    row[0], row[5], row[14], row[16] = committee, kind, amount, candidate
    return row


def test_gifts_and_outside_spending_are_kept_apart():
    lines = [_line("C1", "24K", "5000", "S1"), _line("C1", "24K", "-1000", "S1"),     # a gift, partly refunded
             _line("C2", "24E", "900", "S1"), _line("C2", "24A", "700", "S1"),        # spent for, spent against
             _line("C3", "24C", "300", "S1"),                                         # party, with the campaign
             _line("C1", "24K", "5000", "S9")]                                        # someone not in our races
    gifts, spending = money.committee_flows(lines, {"S1"})
    assert dict(gifts["S1"]) == {"C1": 4000}
    assert dict(spending["S1"]) == {("C2", True, False): 900, ("C2", False, False): 700, ("C3", True, True): 300}
    assert "S9" not in gifts


def test_names_in_capitals_are_made_readable():
    assert tidy_name("TEXANS FOR A CONSERVATIVE MAJORITY") == "Texans for a Conservative Majority"
    assert tidy_name("LONE STAR RISING PAC") == "Lone Star Rising PAC"
    assert tidy_name("DSCC") == "DSCC"


def _donation(committee, kind, state, employer, amount, name="DOE, JANE", memo=""):
    row = [""] * 21
    row[0], row[5], row[6], row[7], row[9], row[10], row[11], row[14], row[18] = \
        committee, kind, "IND", name, state, "78701", employer, amount, memo
    return row


def test_donors_are_counted_by_place_and_employer():
    owner = {"C1": (1, 7, "TX")}
    lines = [_donation("C1", "15", "TX", "Acme, Inc.", "1000"), _donation("C1", "15E", "CA", "ACME INC", "500", "ROE, SAM"),
             _donation("C1", "15", "TX", "RETIRED", "250"), _donation("C1", "22Y", "TX", "ACME INC", "100"),
             _donation("C1", "15", "NY", "ACME INC", "9999", memo="X"), _donation("C9", "15", "TX", "ACME INC", "1")]
    place, employers = money.donor_lines(lines, owner)
    assert place[(1, 7)] == [1150, 500]
    amount, donors = employers[(1, 7)]["ACME INC"]
    assert amount == 1400 and len(donors) == 2 and "RETIRED" not in employers[(1, 7)]
