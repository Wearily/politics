"""Where each campaign's money came from, from the FEC's bulk files.

Three questions, three files:
  how much came from small donors, larger donors, PACs, the party, the
    candidate            candidate_summary_<cycle>.csv (the campaign's own totals)
  which PACs, and what kind of group runs each
                         pas2<yy>.zip joined to the committee list cm<yy>.zip
  who spent on their own to help or hurt the candidate
                         the independent-expenditure lines of pas2<yy>.zip

This reports who gave. It does not say what a giver wanted: a PAC's category
and the name of the group behind it are shown so a reader can judge.

    python -m pipeline money
"""

import csv
from collections import defaultdict
from datetime import datetime

import psycopg

from . import sources

# What kind of group is behind a committee, in words a reader knows. The FEC
# records this as the committee's type, its designation and, for PACs tied to
# an organisation, the kind of organisation.
CATEGORIES = {
    "company": "Company PACs",
    "trade": "Industry association PACs",
    "labor": "Labor union PACs",
    "membership": "Membership group PACs",
    "cooperative": "Cooperative PACs",
    "leadership": "Other politicians' PACs",
    "campaign": "Other candidates' campaigns",
    "party": "Party committees",
    "super_pac": "Super PACs",
    "issue": "Issue and ideology PACs",
}
ORGANISATION = {"C": "company", "W": "company", "T": "trade", "L": "labor", "M": "membership", "V": "cooperative"}

GIFTS = {"24K", "24Z"}                    # contribution, in-kind contribution
FOR, AGAINST = {"24E", "24F"}, {"24A", "24N"}   # independent spending and member communications
COORDINATED = {"24C"}                     # a party's spending agreed with the campaign


def category(committee_type: str, designation: str, organisation_type: str) -> str:
    if committee_type in ("X", "Y", "Z"):
        return "party"
    if committee_type in ("H", "S", "P"):
        return "campaign"
    if designation == "D":
        return "leadership"
    if organisation_type in ORGANISATION:
        return ORGANISATION[organisation_type]
    if committee_type in ("O", "U", "I"):
        return "super_pac"
    return "issue"


def committee_index(rows: list[list[str]]) -> dict[str, dict]:
    """Committee id -> name, the organisation behind it and its category."""
    return {row[0]: {"name": row[1].strip(), "org": row[13].strip() or None,
                     "category": category(row[9], row[8], row[12])} for row in rows if len(row) > 13}


def _amount(text: str) -> float:
    try:
        return float(text or 0)
    except ValueError:
        return 0.0


def summary_row(row: dict) -> dict:
    """One candidate's totals, grouped by kind of source."""
    number = lambda key: _amount(row.get(key))
    total = number("Total_Receipt")
    parts = {
        "individual_small": number("Individual_Unitemized_Contribution"),
        "individual_large": number("Individual_Itemized_Contribution"),
        "committees": number("Other_Committee_Contribution"),
        "party": number("Party_Committee_Contribution"),
        "candidate_self": number("Cand_Contribution") + number("Cand_Loan"),
        "transfers": number("Transfer_From_Other_Auth_Committee"),
    }
    # Whatever is left: other loans, refunds the campaign received, interest.
    parts["other"] = max(0.0, round(total - sum(parts.values()), 2))
    as_of = row.get("Coverage_End_Date") or ""
    return {"total_receipts": total, **parts,
            "as_of": datetime.strptime(as_of, "%m/%d/%Y").date() if as_of else None}


def committee_flows(lines: list[list[str]], candidate_ids: set[str]) -> tuple[dict, dict]:
    """Money from committees to candidates, and money spent about them.

    Returns (gifts, spending): gifts[candidate][committee] = dollars given;
    spending[candidate][(committee, supports, coordinated)] = dollars spent. Refunds are
    negative lines and net out."""
    gifts: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    spending: dict[str, dict[tuple[str, bool, bool], float]] = defaultdict(lambda: defaultdict(float))
    for row in lines:
        if len(row) < 17 or row[16] not in candidate_ids:
            continue
        kind, amount = row[5], _amount(row[14])
        if kind in GIFTS:
            gifts[row[16]][row[0]] += amount
        elif kind in FOR:
            spending[row[16]][(row[0], True, False)] += amount
        elif kind in AGAINST:
            spending[row[16]][(row[0], False, False)] += amount
        elif kind in COORDINATED:
            spending[row[16]][(row[0], True, True)] += amount
    return gifts, spending


def run(conn: psycopg.Connection, cycle: int = 2026, refresh: bool = False) -> dict:
    yy = str(cycle)[2:]
    base = f"{sources.FEC_BULK}/{cycle}"
    summary_path = sources.fetch(f"{base}/candidate_summary_{cycle}.csv", f"candidate_summary_{cycle}.csv", refresh)
    flows = sources._zip_lines(sources.fetch(f"{base}/pas2{yy}.zip", f"pas2{yy}.zip", refresh))
    committees = committee_index(sources._zip_lines(sources.fetch(f"{base}/cm{yy}.zip", f"cm{yy}.zip", refresh)))

    # Every FEC id a person has used, per race.
    people: dict[str, tuple[int, int]] = {}
    for race_id, person_id, fec_id in conn.execute(
            """
            select rc.race_id, rc.person_id, x.value
            from race_candidate rc join race r on r.id = rc.race_id
            join person_external_id x on x.person_id = rc.person_id and x.scheme = 'fec'
            where r.cycle = %s and r.office = 'us_senate'
            """, (cycle,)):
        people[fec_id] = (race_id, person_id)

    with open(summary_path, newline="", encoding="latin-1") as handle:
        best: dict[tuple[int, int], dict] = {}
        for row in csv.DictReader(handle):
            key = people.get(row["Cand_Id"])
            if key is None or row["Cand_Office"] != "S":
                continue
            totals = summary_row(row)
            # Two registrations of one campaign repeat the same totals; keep one.
            if key not in best or totals["total_receipts"] > best[key]["total_receipts"]:
                best[key] = totals

    for table in ("finance_summary", "committee_gift", "outside_spending"):
        conn.execute(f"delete from {table} where race_id in (select id from race where cycle = %s)", (cycle,))
    for (race_id, person_id), t in best.items():
        if t["total_receipts"] <= 0:
            continue
        conn.execute(
            "insert into finance_summary (race_id, person_id, as_of, total_receipts, individual_small, individual_large, "
            "committees, party, candidate_self, transfers, other) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (race_id, person_id, t["as_of"], t["total_receipts"], t["individual_small"], t["individual_large"],
             t["committees"], t["party"], t["candidate_self"], t["transfers"], t["other"]))

    gifts, spending = committee_flows(flows, set(people))
    unknown = {"name": "Committee not in the FEC list", "org": None, "category": "issue"}
    gift_rows: dict[tuple, float] = defaultdict(float)
    for fec_id, by_committee in gifts.items():
        for committee_id, amount in by_committee.items():
            gift_rows[people[fec_id] + (committee_id,)] += amount
    for (race_id, person_id, committee_id), amount in gift_rows.items():
        if round(amount, 2) <= 0:
            continue
        info = committees.get(committee_id, unknown)
        conn.execute(
            "insert into committee_gift values (%s,%s,%s,%s,%s,%s,%s)",
            (race_id, person_id, committee_id, info["name"], info["org"], info["category"], round(amount, 2)))
    spend_rows: dict[tuple, float] = defaultdict(float)
    for fec_id, by_spender in spending.items():
        for (committee_id, supports, coordinated), amount in by_spender.items():
            spend_rows[people[fec_id] + (committee_id, supports, coordinated)] += amount
    for (race_id, person_id, committee_id, supports, coordinated), amount in spend_rows.items():
        if round(amount, 2) <= 0:
            continue
        info = committees.get(committee_id, unknown)
        conn.execute(
            "insert into outside_spending values (%s,%s,%s,%s,%s,%s,%s,%s)",
            (race_id, person_id, committee_id, info["name"], info["category"], supports, round(amount, 2), coordinated))
    conn.commit()
    count = lambda table: conn.execute(f"select count(*), coalesce(round(sum(amount)), 0)::bigint from {table}").fetchone()
    return {
        "candidates_with_totals": conn.execute("select count(*) from finance_summary").fetchone()[0],
        "committee_gifts": dict(zip(("rows", "dollars"), count("committee_gift"))),
        "outside_spending": dict(zip(("rows", "dollars"), count("outside_spending"))),
    }
