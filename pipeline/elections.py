"""Which elections the pipeline covers, and what it knows how to do for each office.

An election is one file in data/elections/: an office, a cycle, the date of
the general election and the list of seats with each state's rules. Adding an
election is adding a file; adding a kind of office is adding an entry to
OFFICES below and teaching the stages that are specific to an office (the
Wikipedia race pages, mostly) to read it. See docs/5-adding-an-election.md.
"""

import re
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


STATE_UNSUPPORTED = frozenset({"field", "calendar", "money", "donors", "polls"})

OFFICES = {
    "us_senate": Office("us_senate", "U.S. Senator", "Senate", "S", False, 6, frozenset()),
    # House results come from each state's one Wikipedia page, cut up by
    # district. Polls are still read for the Senate only.
    "us_house": Office("us_house", "U.S. Representative", "House", "H", True, 2,
                       frozenset({"polls"})),
    # One national race. State-by-state primaries, the calendar and results are not built.
    "us_president": Office("us_president", "President", "President", "P", False, 4,
                           frozenset({"calendar", "wiki-results", "polls"})),
    # A state office: candidates come from the ballots, not the FEC. Money is filed with the state.
    # The FEC keeps no calendar for it; the calendar stage gives it the state's dates for Congress.
    "governor": Office("governor", "Governor", "Governor", None, False, 4,
                       frozenset({"money", "donors"})),
    # One district of a state legislature. Candidates and results come from the ballots, as
    # Wikipedia's page for the chamber's election reports them. No FEC registration, so no
    # FEC field, calendar or money; nobody polls a district. The term length differs by state
    # and is used only for FEC money, which these offices do not have.
    "state_senate": Office("state_senate", "State Senator", "State Senate", None, True, 4, STATE_UNSUPPORTED),
    "state_house": Office("state_house", "State Representative", "State House", None, True, 2, STATE_UNSUPPORTED),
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
    problems = expand_states(spec) or check_spec(spec)
    if problems:
        raise SystemExit(f"{path.name}: " + "; ".join(problems))
    return Election(election_id, spec["cycle"], OFFICES[spec["office"]], spec)


def known() -> list[str]:
    return sorted(path.stem for path in FOLDER.glob("*.yaml"))


def district_code(district) -> str:
    """A state legislative district as stored and as it appears in a race's
    address: '7' -> '007', '1st Suffolk' -> '1st-suffolk'."""
    text = str(district).strip()
    if text.isdigit():
        return f"{int(text):03d}"
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def expand_states(spec: dict) -> list[str]:
    """A state legislature's election file names states, not seats:

        states:
          MI: {districts: 38}                      # districts 1 to 38
          XX: {districts: [1, 3, 5], page: "..."}  # only these were up; the Wikipedia page, if not the usual name

    Each state becomes one race per district, and anything else on its line
    (primary_type, verified, ...) is that state's rule for all of them. The
    page titles are kept under `pages`. Where a district elects several members
    at once, `seats` says how many: one number for every district, or a list by
    district, as in {default: 2, "26A": 1}. Returns what is wrong with the block."""
    states = spec.get("states")
    if states is None:
        return []
    if not isinstance(states, dict) or not states:
        return ["states must list at least one state"]
    problems, races, pages = [], list(spec.get("races") or []), dict(spec.get("pages") or {})
    for state, entry in states.items():
        entry = dict(entry or {})
        districts = entry.pop("districts", None)
        if isinstance(districts, int) and not isinstance(districts, bool) and districts > 0:
            districts = range(1, districts + 1)
        if not isinstance(districts, (list, range)) or not districts:
            problems.append(f"{state}: districts must be a count or a list")
            continue
        if entry.get("page"):
            pages[state] = entry.pop("page")
        seats = entry.pop("seats", 1)
        by_district = {str(k): v for k, v in seats.items()} if isinstance(seats, dict) else {"default": seats}
        strangers = set(by_district) - {"default"} - {str(district) for district in districts}
        if strangers:
            problems.append(f"{state}: seats given for districts not listed: {', '.join(sorted(strangers))}")
        positions = entry.pop("positions", None)            # Washington: each district fills this many seats, each its own election
        if positions:
            races += [{"state": state, "district": f"{district_code(district)}-p{number}", **entry}
                      for district in districts for number in range(1, positions + 1)]
            continue
        for district in districts:
            count = by_district.get(str(district), by_district.get("default", 1))
            races.append({"state": state, "district": district_code(district), **({"seats": count} if count != 1 else {}), **entry})
    spec["races"], spec["pages"] = races, pages
    return problems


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
        seats = rules.get("seats", 1)
        if not isinstance(seats, int) or isinstance(seats, bool) or seats < 1:
            problems.append(f"{label}: seats must be a whole number, 1 or more")
        if rules.get("primary_type") not in PRIMARY_TYPES:
            problems.append(f"{label}: primary_type must be one of {sorted(PRIMARY_TYPES)}")
        for field in ("primary_method", "general_method"):
            if rules.get(field) not in METHODS:
                problems.append(f"{label}: {field} must be one of {sorted(METHODS)}")
        if rules.get("primary_method") == "majority_runoff" and not rules.get("primary_runoff_threshold"):
            problems.append(f"{label}: a majority runoff needs primary_runoff_threshold")
    return problems
