"""Which elections the pipeline covers, and what it knows how to do for each office.

An election is one file in data/elections/: an office, a cycle, the date of
the general election and the list of seats with each state's rules. Adding an
election is adding a file; adding a kind of office is adding an entry to
OFFICES below and teaching the stages that are specific to an office (the
Wikipedia race pages, mostly) to read it. See docs/5-adding-an-election.md.
"""

from dataclasses import dataclass
from pathlib import Path

import yaml

FOLDER = Path(__file__).resolve().parent.parent / "data" / "elections"
DEFAULT = "us-senate-2026"


@dataclass(frozen=True)
class Office:
    code: str                 # as stored on race.office
    title: str                # what the holder is called
    body: str                 # "Senate", "House": used in race names
    fec_office: str | None    # the FEC's letter for the office; None for a state office, which has no FEC filers
    by_district: bool         # one seat per district rather than per state
    term_years: int           # how long a campaign for it can raise money: the length of the term
    unsupported: frozenset    # stages that cannot yet read this office, with the reason in the docs


OFFICES = {
    "us_senate": Office("us_senate", "U.S. Senator", "Senate", "S", False, 6, frozenset()),
    # House results come from each state's one Wikipedia page, cut up by
    # district. Polls and the official calendar are still read for the Senate only.
    "us_house": Office("us_house", "U.S. Representative", "House", "H", True, 2,
                       frozenset({"calendar", "polls"})),
    # One national race. State-by-state primaries, the calendar and results are not built.
    "us_president": Office("us_president", "President", "President", "P", False, 4,
                           frozenset({"calendar", "wiki-results", "polls"})),
    # A state office: candidates come from the ballots, not the FEC. Money is filed with the state.
    "governor": Office("governor", "Governor", "Governor", None, False, 4,
                       frozenset({"calendar", "money", "donors"})),
}


@dataclass(frozen=True)
class Election:
    id: str
    cycle: int
    office: Office
    spec: dict                # the file as written: defaults, races, general_date

    @property
    def fec_period(self) -> int:
        """The FEC two-year period whose files hold this election's filers:
        the cycle itself, unless the file says the FEC has not opened it yet."""
        return self.spec.get("fec_period", self.cycle)

    @property
    def earlier_fec_periods(self) -> list[int]:
        """The two-year periods before the latest one in which this election's
        campaigns were already raising money: for a Senate seat in 2026, 2022 and 2024."""
        return list(range(self.cycle - self.office.term_years + 2, self.fec_period, 2))

    @property
    def seats(self) -> set[tuple[str, str | None]]:
        defaults = self.spec["defaults"]
        return {(race.get("state", defaults.get("state")), race.get("district")) for race in self.spec["races"]}


def load(election_id: str = DEFAULT) -> Election:
    path = FOLDER / f"{election_id}.yaml"
    if not path.exists():
        raise SystemExit(f"No election file {path}. Known: {', '.join(known())}")
    spec = yaml.safe_load(path.read_text())
    problems = check_spec(spec)
    if problems:
        raise SystemExit(f"{path.name}: " + "; ".join(problems))
    return Election(election_id, spec["cycle"], OFFICES[spec["office"]], spec)


def known() -> list[str]:
    return sorted(path.stem for path in FOLDER.glob("*.yaml"))


PRIMARY_TYPES = {"partisan", "top_two", "top_four"}
METHODS = {"plurality", "majority_runoff", "ranked_choice", "electoral_college"}


def check_spec(spec: dict) -> list[str]:
    """Mistakes in an election file that would otherwise surface halfway
    through a run as a database error."""
    problems = []
    for field in ("cycle", "office", "general_date", "defaults", "races"):
        if field not in spec:
            problems.append(f"missing {field}")
    if problems:
        return problems
    office = OFFICES.get(spec["office"])
    if office is None:
        return [f"unknown office {spec['office']}: known offices are {', '.join(OFFICES)}"]
    seen = set()
    for race in spec["races"]:
        rules = {**spec["defaults"], **race}
        seat = (rules.get("state"), rules.get("district"), bool(rules.get("special")))
        label = "-".join(str(part) for part in seat[:2] if part)
        if not rules.get("state"):
            problems.append("a race has no state")
        if office.by_district and not rules.get("district"):
            problems.append(f"{label}: needs a district")
        if not office.by_district and rules.get("district"):
            problems.append(f"{label}: this office has no districts")
        if seat in seen:
            problems.append(f"{label}: listed twice")
        seen.add(seat)
        if rules.get("primary_type") not in PRIMARY_TYPES:
            problems.append(f"{label}: primary_type must be one of {sorted(PRIMARY_TYPES)}")
        for field in ("primary_method", "general_method"):
            if rules.get(field) not in METHODS:
                problems.append(f"{label}: {field} must be one of {sorted(METHODS)}")
        if rules.get("primary_method") == "majority_runoff" and not rules.get("primary_runoff_threshold"):
            problems.append(f"{label}: a majority runoff needs primary_runoff_threshold")
    return problems
