"""Where each campaign's money came from, from the FEC's bulk files.

Three questions, three files:
  how much came from small donors, larger donors, PACs, the party, the
    candidate            candidate_summary_<cycle>.csv (the campaign's own totals)
  which PACs, and what kind of group runs each
                         pas2<yy>.zip joined to the committee list cm<yy>.zip
  who spent on their own to help or hurt the candidate
                         the independent-expenditure lines of pas2<yy>.zip

A campaign's money is everything raised for that election. The FEC files by
two-year period, so a Senate campaign spans three; the earlier ones are added
in from the all-candidates file of each, only where that period's own list
says the candidate was already running in this election. Those earlier
summaries give individual donations as one figure, so the split into small
and larger donors covers the latest period only. Money from a previous
campaign for the same or another office is never counted: it shows on that
race, and what was moved across appears as a transfer.

This reports who gave. It does not say what a giver wanted: a PAC's category
and the name of the group behind it are shown so a reader can judge.

    python -m pipeline money
    python -m pipeline money --donors     also read the itemized donations file (2.7 GB download)
"""

import csv
import io
import subprocess
from collections import defaultdict
from datetime import datetime

import psycopg

from . import elections, sources

# What kind of group is behind a committee, in words a reader knows. The FEC
# records this as the committee's type, its designation and, for PACs tied to
# an organization, the kind of organization.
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
    """Committee id -> name, the organization behind it and its category."""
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


def earlier_summary(row: list[str]) -> dict:
    """One candidate's totals for an earlier period, from the FEC's all-candidates
    file. It has the same sources as the newer summary except that donations
    from individuals come as one figure, not split into small and larger."""
    number = lambda index: _amount(row[index])
    total = number(5)
    parts = {"individual_earlier": number(17), "committees": number(25), "party": number(26),
             "candidate_self": number(11) + number(12), "transfers": number(6)}
    parts["other"] = max(0.0, round(total - sum(parts.values()), 2))
    return {"total_receipts": total, **parts}


def earlier_money(election: elections.Election, people: dict[str, tuple[int, int]], refresh: bool = False):
    """What this election's campaigns raised in the periods before the latest.

    A candidate's id is reused from one run to the next, so an earlier period
    counts only where the FEC's own list for that period says the candidate
    was then running in THIS election (a senator up in 2026 raising in 2022),
    never a previous campaign (someone who also ran in 2024).

    Returns (totals by (race, person), flow lines, committee index, first year)."""
    totals: dict[tuple[int, int], dict] = {}
    lines, committees, first = [], {}, {}
    for period in election.earlier_fec_periods:
        yy, base = str(period)[2:], f"{sources.FEC_BULK}/{period}"
        running = {row[0] for row in sources._zip_lines(sources.fetch(f"{base}/cn{yy}.zip", f"cn{yy}.zip", refresh))
                   if row[3] == str(election.cycle) and row[5] == election.office.fec_office and row[0] in people}
        if not running:
            continue
        best: dict[tuple[int, int], dict] = {}
        for row in sources._zip_lines(sources.fetch(f"{base}/weball{yy}.zip", f"weball{yy}.zip", refresh)):
            if row[0] in running:
                found = earlier_summary(row)
                if found["total_receipts"] > best.get(people[row[0]], {}).get("total_receipts", 0):
                    best[people[row[0]]] = found
        for key, found in best.items():
            first.setdefault(key, period - 1)
            kept = totals.setdefault(key, defaultdict(float))
            for name, value in found.items():
                kept[name] += value
        lines += [row for row in sources._zip_lines(sources.fetch(f"{base}/pas2{yy}.zip", f"pas2{yy}.zip", refresh))
                  if len(row) >= 17 and row[16] in running]
        committees = {**committee_index(sources._zip_lines(sources.fetch(f"{base}/cm{yy}.zip", f"cm{yy}.zip", refresh))),
                      **committees}
    return totals, lines, committees, first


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


# What donors write when they have no employer to name.
NO_EMPLOYER = {"", "RETIRED", "SELF-EMPLOYED", "SELF EMPLOYED", "SELF", "NOT EMPLOYED", "UNEMPLOYED", "NONE", "N/A", "NA",
               "HOMEMAKER", "INFORMATION REQUESTED", "INFORMATION REQUESTED PER BEST EFFORTS", "REQUESTED", "STUDENT",
               "NOT APPLICABLE", "N.A.", "REFUSED", "ENTREPRENEUR", "DISABLED", "SELF EMPLOYED-SELF EMPLOYED"}
EMPLOYERS_KEPT = 15
MIN_DONORS = 3


def donor_lines(lines, committee_owner: dict[str, tuple[int, int, str]]) -> tuple[dict, dict]:
    """Read itemized donations from people (the FEC's indiv file, one list per
    line) and add them up per campaign.

    committee_owner maps a campaign committee to (race, person, state).
    Returns (place, employers): place[(race, person)] = [in-state dollars,
    out-of-state dollars]; employers[(race, person)][employer] = [dollars,
    set of donors]. Memo lines repeat money counted elsewhere and are skipped;
    refunds are negative and net out."""
    place: dict[tuple, list[float]] = defaultdict(lambda: [0.0, 0.0])
    employers: dict[tuple, dict[str, list]] = defaultdict(lambda: defaultdict(lambda: [0.0, set()]))
    for row in lines:
        owner = committee_owner.get(row[0])
        if owner is None or len(row) < 19 or row[18] == "X":
            continue
        kind = row[5]
        if not (kind.startswith("15") or kind == "22Y") or row[6] not in ("IND", ""):
            continue
        amount = _amount(row[14])
        if kind == "22Y":
            amount = -abs(amount)
        race_id, person_id, state = owner
        place[(race_id, person_id)][0 if row[9] == state else 1] += amount
        employer = " ".join(row[11].upper().replace(".", "").replace(",", " ").split())
        if employer not in NO_EMPLOYER:
            entry = employers[(race_id, person_id)][employer]
            entry[0] += amount
            entry[1].add((row[7], row[10][:5]))
    return place, employers


def load_donors(conn: psycopg.Connection, election: elections.Election | None = None,
                refresh: bool = False) -> dict:
    """Where larger donors live and work. Reads the file as it is unzipped, so
    the 10 GB of text is never held on disk or in memory."""
    election = election or elections.load()
    cycle, office, period = election.cycle, election.office, election.fec_period
    yy = str(period)[2:]
    archive = sources.CACHE / f"indiv{yy}.zip"
    if refresh or not archive.exists():
        subprocess.run(["curl", "-sf", "-o", str(archive), f"{sources.FEC_BULK}/{period}/indiv{yy}.zip"], check=True)
    fec_owner = {fec_id: (race_id, person_id, state) for race_id, person_id, state, fec_id in conn.execute(
        """
        select rc.race_id, rc.person_id, r.state, x.value
        from race_candidate rc join race r on r.id = rc.race_id
        join person_external_id x on x.person_id = rc.person_id and x.scheme = 'fec'
        where r.cycle = %s and r.office = %s
        """, (cycle, office.code))}
    committee_owner = {}
    for row in sources._zip_lines(sources.fetch(f"{sources.FEC_BULK}/{period}/ccl{yy}.zip", f"ccl{yy}.zip")):
        if row[0] in fec_owner and row[0].startswith(office.fec_office) and row[5] in ("P", "A"):     # the campaign's own committees
            committee_owner[row[3]] = fec_owner[row[0]]
    stream = subprocess.Popen(["unzip", "-p", str(archive), "itcont.txt"], stdout=subprocess.PIPE)
    text = io.TextIOWrapper(stream.stdout, encoding="latin-1")
    place, employers = donor_lines((line.rstrip("\n").split("|") for line in text), committee_owner)
    stream.wait()
    conn.execute("delete from donor_employer where race_id in (select id from race where cycle = %s and office = %s)",
                 (cycle, office.code))
    for (race_id, person_id), (inside, outside) in place.items():
        conn.execute("update finance_summary set large_in_state = %s, large_out_state = %s "
                     "where race_id = %s and person_id = %s",
                     (round(max(inside, 0), 2), round(max(outside, 0), 2), race_id, person_id))
    for (race_id, person_id), by_employer in employers.items():
        # An employer named by one or two donors says more about those people than about the campaign.
        shared = [item for item in by_employer.items() if len(item[1][1]) >= MIN_DONORS]
        top = sorted(shared, key=lambda item: -item[1][0])[:EMPLOYERS_KEPT]
        for employer, (amount, donors) in top:
            if amount > 0:
                conn.execute("insert into donor_employer values (%s,%s,%s,%s,%s)",
                             (race_id, person_id, employer, round(amount, 2), len(donors)))
    conn.commit()
    return {"campaign_committees": len(committee_owner), "campaigns_with_itemized_donors": len(place)}


def run(conn: psycopg.Connection, election: elections.Election | None = None, refresh: bool = False) -> dict:
    election = election or elections.load()
    cycle, office, period = election.cycle, election.office, election.fec_period
    yy = str(period)[2:]
    base = f"{sources.FEC_BULK}/{period}"
    summary_path = sources.fetch(f"{base}/candidate_summary_{period}.csv", f"candidate_summary_{period}.csv", refresh)
    flows = sources._zip_lines(sources.fetch(f"{base}/pas2{yy}.zip", f"pas2{yy}.zip", refresh))
    committees = committee_index(sources._zip_lines(sources.fetch(f"{base}/cm{yy}.zip", f"cm{yy}.zip", refresh)))

    # Every FEC id a person has used, per race.
    people: dict[str, tuple[int, int]] = {}
    for race_id, person_id, fec_id in conn.execute(
            """
            select rc.race_id, rc.person_id, x.value
            from race_candidate rc join race r on r.id = rc.race_id
            join person_external_id x on x.person_id = rc.person_id and x.scheme = 'fec'
            where r.cycle = %s and r.office = %s
            """, (cycle, office.code)):
        people[fec_id] = (race_id, person_id)

    with open(summary_path, newline="", encoding="latin-1") as handle:
        best: dict[tuple[int, int], dict] = {}
        for row in csv.DictReader(handle):
            key = people.get(row["Cand_Id"])
            if key is None or row["Cand_Office"] != office.fec_office:
                continue
            totals = summary_row(row)
            # Two registrations of one campaign repeat the same totals; keep one.
            if key not in best or totals["total_receipts"] > best[key]["total_receipts"]:
                best[key] = totals

    earlier, earlier_lines, earlier_committees, first_year = earlier_money(election, people, refresh)
    committees = {**earlier_committees, **committees}      # the newest name for a committee wins
    flows = list(flows) + earlier_lines
    for key, before in earlier.items():
        if key in best:
            for name, value in before.items():
                best[key][name] = round(best[key].get(name, 0) + value, 2)
        else:                                               # raised early, nothing reported since
            best[key] = {"individual_small": 0, "individual_large": 0, "as_of": None, **before}

    for table in ("finance_summary", "committee_gift", "outside_spending"):
        conn.execute(f"delete from {table} where race_id in (select id from race where cycle = %s and office = %s)",
                     (cycle, office.code))
    for (race_id, person_id), t in best.items():
        if t["total_receipts"] <= 0:
            continue
        conn.execute(
            "insert into finance_summary (race_id, person_id, as_of, total_receipts, individual_small, individual_large, "
            "committees, party, candidate_self, transfers, other, individual_earlier, since_year) "
            "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (race_id, person_id, t["as_of"], t["total_receipts"], t["individual_small"], t["individual_large"],
             t["committees"], t["party"], t["candidate_self"], t["transfers"], t["other"],
             t.get("individual_earlier", 0), first_year.get((race_id, person_id), election.fec_period - 1)))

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
        "earlier_periods_added": election.earlier_fec_periods,
        "campaigns_with_earlier_money": len(earlier),
        "candidates_with_totals": conn.execute("select count(*) from finance_summary").fetchone()[0],
        "committee_gifts": dict(zip(("rows", "dollars"), count("committee_gift"))),
        "outside_spending": dict(zip(("rows", "dollars"), count("outside_spending"))),
    }
