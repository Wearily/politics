"""Download and parse the outside files the roster is built from.

Downloads are cached under .cache/ so re-runs do not refetch.
"""

import io
import zipfile
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import requests
import yaml

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache"

# The FEC publishes its bulk files from this bucket (linked from fec.gov).
FEC_BULK = "https://cg-519a459a-0ea3-42c2-b7bc-fa1143481f74.s3-us-gov-west-1.amazonaws.com/bulk-downloads"
LEGISLATORS = "https://raw.githubusercontent.com/unitedstates/congress-legislators/main"

INCUMBENCY = {"I": "incumbent", "C": "challenger", "O": "open_seat"}


# A generic client name; some of these sites refuse the library default.
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; candidate-data-pipeline/0.1)"}


def fetch(url: str, name: str, refresh: bool = False) -> Path:
    CACHE.mkdir(exist_ok=True)
    path = CACHE / name
    if refresh or not path.exists():
        response = requests.get(url, timeout=300, headers=HEADERS)
        response.raise_for_status()
        path.write_bytes(response.content)
    return path


def _zip_lines(path: Path) -> list[list[str]]:
    with zipfile.ZipFile(path) as archive:
        raw = archive.read(archive.namelist()[0])
    text = io.StringIO(raw.decode("latin-1"))
    return [line.rstrip("\n").split("|") for line in text if line.strip()]


@dataclass
class FecCandidate:
    fec_id: str
    name: str
    party: str
    state: str
    incumbency: str | None
    receipts: float | None = None
    disbursements: float | None = None
    finance_as_of: date | None = None
    committee_id: str | None = None     # the campaign committee, for looking up its website
    district: str | None = None         # two digits for a House seat, None for a statewide office


def converted_committee_money(links: list[list[str]], committees: list[list[str]],
                              committee_totals: list[list[str]], cycle: int) -> dict[str, tuple]:
    """Money totals for candidates whose campaign committee no longer counts as
    one. A candidate who stops running often turns the campaign committee into
    a PAC; the FEC then drops them from the candidate summary even though the
    committee raised money for that campaign. A committee counts here only if
    the FEC links it to the candidate for this cycle and the committee's own
    registration names that candidate.

    Returns candidate id -> (receipts, disbursements, as-of date)."""
    names_candidate = {row[0]: row[14] for row in committees}
    totals = {row[0]: row for row in committee_totals}
    money: dict[str, tuple] = {}
    for fec_id, _, election_year, committee_id, *_ in links:
        row = totals.get(committee_id)
        if election_year != str(cycle) or row is None or names_candidate.get(committee_id) != fec_id:
            continue
        as_of = datetime.strptime(row[26], "%m/%d/%Y").date() if row[26] else None
        receipts, disbursements, latest = money.get(fec_id, (0.0, 0.0, None))
        money[fec_id] = (receipts + float(row[5] or 0), disbursements + float(row[12] or 0),
                         max(filter(None, (latest, as_of)), default=None))
    return money


def fec_candidates(cycle: int, office: str = "S", refresh: bool = False, period: int | None = None) -> list[FecCandidate]:
    """Everyone registered with the FEC for this office ("S" Senate, "H"
    House, "P" president) for an election in `cycle`, with their campaign's
    money totals where the FEC has a summary. `period` is the two-year FEC
    period whose files to read, when that is not the cycle itself."""
    election_year, cycle = cycle, period or cycle
    yy = str(cycle)[-2:]
    master = _zip_lines(fetch(f"{FEC_BULK}/{cycle}/cn{yy}.zip", f"cn{yy}.zip", refresh))
    summary = _zip_lines(fetch(f"{FEC_BULK}/{cycle}/weball{yy}.zip", f"weball{yy}.zip", refresh))

    money = {}
    for row in summary:
        as_of = datetime.strptime(row[27], "%m/%d/%Y").date() if row[27] else None
        money[row[0]] = (float(row[5] or 0), float(row[7] or 0), as_of)

    links = _zip_lines(fetch(f"{FEC_BULK}/{cycle}/ccl{yy}.zip", f"ccl{yy}.zip", refresh))
    committees = _zip_lines(fetch(f"{FEC_BULK}/{cycle}/cm{yy}.zip", f"cm{yy}.zip", refresh))
    converted = converted_committee_money(
        links, committees,
        _zip_lines(fetch(f"{FEC_BULK}/{cycle}/webk{yy}.zip", f"webk{yy}.zip", refresh)), election_year)
    names_candidate = {row[0]: row[14] for row in committees}
    own_committee = {row[0]: row[3] for row in links
                     if row[2] == str(election_year) and names_candidate.get(row[3]) == row[0]}
    for fec_id, totals in converted.items():
        money.setdefault(fec_id, totals)

    candidates = []
    for row in master:
        fec_id, name, party, year, state = row[0], row[1], row[2], row[3], row[4]
        if row[5] != office or year != str(election_year):
            continue
        receipts, disbursements, as_of = money.get(fec_id, (None, None, None))
        candidates.append(FecCandidate(
            fec_id=fec_id, name=name, party=party or None, state=state,
            district=(row[6] or "00").zfill(2) if office == "H" else None,
            incumbency=INCUMBENCY.get(row[7]),
            receipts=receipts, disbursements=disbursements, finance_as_of=as_of,
            committee_id=row[9] or own_committee.get(fec_id),
        ))
    return candidates


def legislators(refresh: bool = False) -> list[dict]:
    """Every current and former member of Congress, from the
    unitedstates/congress-legislators project."""
    loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    people = []
    for name in ("legislators-current.yaml", "legislators-historical.yaml"):
        path = fetch(f"{LEGISLATORS}/{name}", name, refresh)
        people.extend(yaml.load(path.read_text(), Loader=loader))
    return people


def race_file(cycle: int) -> dict:
    """The Senate election file for a cycle. Stages that only read Senate
    races use this; the rest are handed an Election (pipeline/elections.py)."""
    return yaml.safe_load((ROOT / f"data/elections/us-senate-{cycle}.yaml").read_text())
