"""Stage A: who filed to run in each race.

Builds races and their contests from the race file, then loads every FEC
Senate filer in those states as a person attached to their race. Members and
former members of Congress are matched by FEC id to the congress-legislators
data, which supplies their other identifiers and the offices they have held.

Safe to re-run: everything is matched on outside identifiers and updated in
place.

Not done here: confirming who actually appeared on a ballot. That needs
results data and fills the candidacy table in a later step.
"""

import json
import re
from collections import defaultdict
from dataclasses import dataclass, field

import psycopg

from . import elections, sources
from .names import ParsedName, match_key, name_tokens, parse_fec_name

# The FEC's own threshold for counting as a candidate is $5,000 raised or spent.
ACTIVE_THRESHOLD = 5000

NON_VOTING = {"DC", "AS", "GU", "MP", "VI", "PR"}
STATE_NAMES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho",
    "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
    "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
    "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas",
    "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia",
    "WI": "Wisconsin", "WY": "Wyoming",
    # not states: each sends a delegate to the House who cannot vote on the floor
    "DC": "District of Columbia", "AS": "American Samoa", "GU": "Guam", "MP": "Northern Mariana Islands",
    "VI": "U.S. Virgin Islands", "PR": "Puerto Rico",
}

LEGISLATOR_ID_SCHEMES = ("bioguide", "wikidata", "govtrack", "icpsr", "lis", "votesmart", "ballotpedia")
TERM_OFFICE = {"sen": "us_senate", "rep": "us_house"}


@dataclass
class RosterEntry:
    """One person in one race, merged from one or more FEC filings."""
    state: str
    district: str | None
    name: ParsedName
    filings: list[sources.FecCandidate]
    legislator: dict | None = None
    external_ids: dict[str, list[str]] = field(default_factory=dict)

    @property
    def seat(self) -> tuple[str, str | None]:
        return (self.state, self.district)

    @property
    def lead(self) -> sources.FecCandidate:
        """The filing with the most money behind it."""
        return max(self.filings, key=lambda f: f.receipts or 0)

    @property
    def is_active(self) -> bool:
        lead = self.lead
        return max(lead.receipts or 0, lead.disbursements or 0) >= ACTIVE_THRESHOLD


def build_entries(fec: list[sources.FecCandidate], legislators: list[dict],
                  seats: set) -> list[RosterEntry]:
    """Group FEC filings into people. Pure function: no database. Seats are
    (state, district) pairs; a bare state means the statewide seat."""
    seats = {seat if isinstance(seat, tuple) else (seat, None) for seat in seats}
    by_fec = {}
    for person in legislators:
        for fec_id in person["id"].get("fec", []):
            by_fec[fec_id] = person

    groups: dict[tuple, list[sources.FecCandidate]] = defaultdict(list)
    for filing in fec:
        if (filing.state, filing.district) not in seats:
            continue
        person = by_fec.get(filing.fec_id)
        seat = (filing.state, filing.district)
        key = (seat, "bioguide", person["id"]["bioguide"]) if person else (seat, "fec", filing.fec_id)
        groups[key].append(filing)

    # Two registrations in one race with the same name, the same party and the
    # same non-zero money totals share a campaign committee: one person who
    # registered twice. Anything short of that is left for review.
    same_campaign: dict[tuple, tuple] = {}
    for key in list(groups):
        filing = groups[key][0]
        if key[1] != "fec" or not filing.receipts:
            continue
        name = parse_fec_name(filing.name)
        signature = (key[0], match_key(name.first, name.last), filing.party,
                     filing.receipts, filing.disbursements)
        if signature in same_campaign:
            groups[same_campaign[signature]].extend(groups.pop(key))
        else:
            same_campaign[signature] = key

    entries = []
    for ((state, district), _, _), filings in groups.items():
        person = by_fec.get(filings[0].fec_id)
        ids = {"fec": sorted({f.fec_id for f in filings})}
        if person:
            name = ParsedName(first=person["name"]["first"], last=person["name"]["last"],
                              suffix=person["name"].get("suffix"))
            # every FEC id the person has ever had, so later filings match too
            ids["fec"] = sorted(set(ids["fec"]) | set(person["id"].get("fec", [])))
            for scheme in LEGISLATOR_ID_SCHEMES:
                if person["id"].get(scheme):
                    ids[scheme] = [str(person["id"][scheme])]
        else:
            name = parse_fec_name(max(filings, key=lambda f: f.receipts or 0).name)
        entries.append(RosterEntry(state=state, district=district, name=name, filings=filings,
                                   legislator=person, external_ids=ids))
    return entries


# Nobody running in the 2020s left Congress before this.
EARLIEST_PLAUSIBLE_SERVICE = "1970-01-01"


def member_name_matches(entries: list[RosterEntry], legislators: list[dict]) -> list[tuple[RosterEntry, dict]]:
    """Filers not matched by FEC id whose name and state fit someone who has
    served in Congress. These are suggestions for a reviewer, never applied
    automatically: a wrong match would attach one person's votes to another.

    A member fits when they served for the same state and both their last name
    and a first name appear among the words of the filer's name. Comparing
    words rather than positions catches filings under a married or legal name
    ("Arenholz, Ashley Hinson") and short forms ("Mike" for "Michael")."""
    by_state = defaultdict(list)
    for person in legislators:
        if max(term["end"] for term in person["terms"]) < EARLIEST_PLAUSIBLE_SERVICE:
            continue
        name = person["name"]
        last = name_tokens(name["last"])
        firsts = [name_tokens(name["first"]), name_tokens(name.get("nickname", ""))]
        for state in {term["state"] for term in person["terms"]}:
            by_state[state].append((last, [f for f in firsts if f], person))

    matches = []
    for entry in entries:
        if entry.legislator is not None:
            continue
        words = name_tokens(entry.name.first, entry.name.last)
        for last, firsts, person in by_state.get(entry.state, []):
            if last <= words and any(first <= words for first in firsts):
                matches.append((entry, person))
    return matches


# ------------------------------------------------------------------ database

def race_name(state: str, district: str | None, body: str, cycle: int, special: bool) -> str:
    """'Michigan Senate 2026', 'Michigan House district 7 2026', 'Wyoming House 2026' (one seat)."""
    if body == "President":
        return f"President {cycle}"
    # a state legislature's district can have a name rather than a number ("1st-suffolk")
    seat = "" if district in (None, "00") else f" district {int(district) if district.isdigit() else district}"
    if position := re.fullmatch(r"(\d+)-p(\d)", district or ""):         # Washington: two elections in one district
        seat = f" district {int(position.group(1))} position {position.group(2)}"
    if state == "NE" and body == "State Senate":                          # one chamber, called the Legislature
        body = "Legislature"
    if state in NON_VOTING and body == "House":
        return f"{STATE_NAMES[state]} delegate {cycle}"
    return f"{STATE_NAMES[state]} {body}{seat} {cycle}" + (" (special)" if special else "")


def upsert_races(conn: psycopg.Connection, race_file: dict, body: str = "Senate") -> dict[tuple, int]:
    """Create or update each race and its known contests. Returns (state, district) -> race id."""
    defaults = race_file["defaults"]
    race_ids = {}
    for spec in race_file["races"]:
        rules = {**defaults, **spec}
        state = rules["state"]
        district = rules.get("district")
        name = race_name(state, district, body, race_file["cycle"], rules["special"])
        race_id = conn.execute(
            """
            insert into race (cycle, office, state, district, seat_class, is_special, name, primary_type,
                              primary_method, primary_runoff_threshold, general_method, rules_verified, seats)
            values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            on conflict (cycle, office, state, district, is_special) do update set
                seat_class = excluded.seat_class, name = excluded.name,
                primary_type = excluded.primary_type, primary_method = excluded.primary_method,
                primary_runoff_threshold = excluded.primary_runoff_threshold,
                general_method = excluded.general_method, rules_verified = excluded.rules_verified,
                seats = excluded.seats
            returning id
            """,
            (race_file["cycle"], race_file["office"], state, district, rules.get("seat_class"), rules["special"],
             name, rules["primary_type"], rules["primary_method"],
             rules.get("primary_runoff_threshold"), rules["general_method"], bool(rules.get("verified")), rules.get("seats", 1)),
        ).fetchone()[0]
        race_ids[(state, district)] = race_id

        primary_parties = ["DEM", "REP"] if rules["primary_type"] == "partisan" else [None]
        contests = [("primary", party, rules["primary_method"], None, None) for party in primary_parties]
        contests.append(("general", None, rules["general_method"], race_file["general_date"], "race file"))
        for stage, party, method, held_on, date_source in contests:
            conn.execute(
                """
                insert into contest (race_id, stage, party, method, held_on, date_source)
                values (%s, %s, %s, %s, %s, %s)
                on conflict (race_id, stage, party) do update set
                    method = excluded.method,
                    held_on = coalesce(excluded.held_on, contest.held_on),
                    date_source = coalesce(excluded.date_source, contest.date_source)
                """,
                (race_id, stage, party, method, held_on, date_source),
            )
    return race_ids


def _find_person(conn: psycopg.Connection, external_ids: dict[str, list[str]]) -> int | None:
    for scheme, values in external_ids.items():
        row = conn.execute(
            "select person_id from person_external_id where scheme = %s and value = any(%s) limit 1",
            (scheme, values),
        ).fetchone()
        if row:
            return row[0]
    return None


def add_terms(conn: psycopg.Connection, person_id: int, terms: list[dict]) -> None:
    for term in terms:
        conn.execute(
            """
            insert into office_term (person_id, office, state, district, party, start_date, end_date, source)
            values (%s, %s, %s, %s, %s, %s, %s, 'congress-legislators')
            on conflict (person_id, office, start_date) do update set
                end_date = excluded.end_date, party = excluded.party
            """,
            (person_id, TERM_OFFICE[term["type"]], term["state"],
             str(term["district"]) if term.get("district") is not None else None,
             term.get("party"), term["start"], term["end"]),
        )


def attach_legislator(conn: psycopg.Connection, person_id: int, legislator: dict) -> None:
    """Give a person the identifiers and terms of a member of Congress."""
    ids = {scheme: [str(legislator["id"][scheme])] for scheme in LEGISLATOR_ID_SCHEMES
           if legislator["id"].get(scheme)}
    ids["fec"] = legislator["id"].get("fec", [])
    for scheme, values in ids.items():
        for value in values:
            conn.execute(
                "insert into person_external_id (person_id, scheme, value) values (%s, %s, %s) "
                "on conflict (scheme, value) do nothing", (person_id, scheme, value))
    birth = legislator.get("bio", {}).get("birthday")
    conn.execute("update person set birth_date = coalesce(birth_date, %s) where id = %s",
                 (birth, person_id))
    add_terms(conn, person_id, legislator["terms"])


# A person's number appears in the site's addresses (/candidate/343), so it
# has to be the same in every database ever built. This file remembers which
# number each FEC id was given; a rebuild hands the same numbers out again and
# only someone new gets a new one.
PERSON_NUMBERS = sources.ROOT / "data" / "person_numbers.json"


def load_numbers() -> dict[str, int]:
    return json.loads(PERSON_NUMBERS.read_text()) if PERSON_NUMBERS.exists() else {}


def save_numbers(conn: psycopg.Connection, numbers: dict[str, int]) -> None:
    """Add everyone now on the roster. Nothing is ever taken out, so a
    candidate who drops off the FEC's list and returns keeps their address."""
    for fec_id, person_id in conn.execute(
            "select fec_candidate_id, person_id from race_candidate where fec_candidate_id is not null "
            "union select value, person_id from person_external_id where scheme = 'fec'"):
        numbers.setdefault(fec_id, person_id)
    PERSON_NUMBERS.write_text(json.dumps(dict(sorted(numbers.items())), indent=0) + "\n")


FINANCE = ("finance_summary", "committee_gift", "outside_spending", "donor_employer")


def merge_people(conn: psycopg.Connection, keep: int, drop: int) -> None:
    """Fold one person's rows into another's: every table that points at a
    person is moved over, row by row. Where both already hold the same row
    (the same position, say), the kept person's stands. In a race both are
    listed in, the registration that raised more is the one that counts, and
    its money comes with it whole."""
    for race_id, kept, dropped in conn.execute(
            "select a.race_id, coalesce(a.receipts, 0), coalesce(b.receipts, 0) from race_candidate a "
            "join race_candidate b on b.race_id = a.race_id where a.person_id = %s and b.person_id = %s",
            (keep, drop)).fetchall():
        loser = keep if dropped > kept else drop
        for table in FINANCE:
            conn.execute(f"delete from {table} where race_id = %s and person_id = %s", (race_id, loser))
        if loser == keep:
            conn.execute(
                "update race_candidate a set party_code = coalesce(b.party_code, a.party_code), "
                "fec_candidate_id = b.fec_candidate_id, receipts = b.receipts, disbursements = b.disbursements, "
                "finance_as_of = b.finance_as_of, committee_id = b.committee_id from race_candidate b "
                "where a.race_id = %s and b.race_id = a.race_id and a.person_id = %s and b.person_id = %s",
                (race_id, keep, drop))
        conn.execute(
            "update race_candidate a set is_active = a.is_active or b.is_active, withdrew = a.withdrew and b.withdrew, "
            "party_code = coalesce(a.party_code, b.party_code), incumbency = coalesce(a.incumbency, b.incumbency), "
            "fec_candidate_id = coalesce(a.fec_candidate_id, b.fec_candidate_id), "
            "withdrew_source = coalesce(a.withdrew_source, b.withdrew_source), "
            "status = coalesce(a.status, b.status), status_source = coalesce(a.status_source, b.status_source) "
            "from race_candidate b where a.race_id = %s and b.race_id = a.race_id and a.person_id = %s and b.person_id = %s",
            (race_id, keep, drop))

    tables = conn.execute(
        "select c.conrelid::regclass::text, a.attname from pg_constraint c join pg_attribute a "
        "on a.attrelid = c.conrelid and a.attnum = any(c.conkey) "
        "where c.confrelid = 'person'::regclass and c.contype = 'f'").fetchall()
    for table, column in tables:
        try:
            with conn.transaction():
                conn.execute(f"update {table} set {column} = %s where {column} = %s", (keep, drop))
        except psycopg.errors.UniqueViolation:                # both hold some of the same rows: one at a time
            for (row,) in conn.execute(f"select ctid from {table} where {column} = %s", (drop,)).fetchall():
                try:
                    with conn.transaction():
                        conn.execute(f"update {table} set {column} = %s where ctid = %s", (keep, row))
                except psycopg.errors.UniqueViolation:
                    conn.execute(f"delete from {table} where ctid = %s", (row,))
    blanks = ("birth_date", "photo_url", "photo_license", "display_name", "website", "campaign_website", "occupations", "role_note", "suffix")
    conn.execute("update person a set " + ", ".join(f"{field} = coalesce(a.{field}, b.{field})" for field in blanks)
                 + " from person b where a.id = %s and b.id = %s", (keep, drop))
    conn.execute("delete from person where id = %s", (drop,))


def renumber(numbers: dict[str, int], keep: int, drop: int) -> None:
    """After a merge: everything that led to the dropped number leads to the
    kept one, and the dropped number is remembered ("merged:123"), so that it
    is never given to anyone else and its old page can point to the new one."""
    for key, person_id in list(numbers.items()):
        if person_id == drop:
            numbers[key] = keep
    numbers[f"merged:{drop}"] = keep


def last_number(numbers: dict[str, int]) -> int:
    """The highest number ever given to anyone, merged or not."""
    return max([*numbers.values(), *(int(key.split(":")[1]) for key in numbers if key.startswith("merged:"))], default=1)


def link_by_committee(conn: psycopg.Connection, numbers: dict[str, int] | None = None,
                      cycle: int | None = None) -> int:
    """One person, one page, whatever they run for. The FEC gives a new
    candidate number for each office, so someone who files for the House and
    then the Senate (or, later, for president) looks like two people. When two
    registrations for different seats share a campaign committee and a last
    name, they are one person: the later-made record is folded into the
    earlier. People who have served in Congress are already joined through
    the list of every number they have held."""
    pairs = conn.execute(
        """
        select distinct a.person_id, b.person_id
        from race_candidate a join race_candidate b
          on a.committee_id = b.committee_id and a.person_id < b.person_id and a.race_id <> b.race_id
        join person pa on pa.id = a.person_id join person pb on pb.id = b.person_id
        join race ra on ra.id = a.race_id
        where lower(pa.last_name) = lower(pb.last_name) and (%s::int is null or ra.cycle = %s) order by 1, 2
        """, (cycle, cycle)).fetchall()
    merged, now_is = 0, {}
    for keep, drop in pairs:
        keep, drop = now_is.get(keep, keep), now_is.get(drop, drop)
        if keep == drop:
            continue
        keep, drop = min(keep, drop), max(keep, drop)
        merge_people(conn, keep, drop)
        now_is[drop] = keep
        if numbers is not None:
            renumber(numbers, keep, drop)
        merged += 1
    return merged


def upsert_person(conn: psycopg.Connection, entry: RosterEntry, numbers: dict[str, int] | None = None) -> int:
    birth = (entry.legislator or {}).get("bio", {}).get("birthday")
    person_id = _find_person(conn, entry.external_ids)
    fields = (entry.name.full, entry.name.first, entry.name.last, entry.name.suffix, birth)
    if person_id is None:
        own = sorted({filing.fec_id for filing in entry.filings})
        known = sorted({numbers[fec_id] for fec_id in own if fec_id in numbers}) if numbers else []
        if known and conn.execute("select 1 from person where id = %s", (known[0],)).fetchone():
            person_id = known[0]          # joined to someone already here on an earlier run
    if person_id is None:
        if known:
            person_id = conn.execute(
                "insert into person (id, full_name, first_name, last_name, suffix, birth_date) "
                "overriding system value values (%s, %s, %s, %s, %s, %s) returning id", (known[0], *fields),
            ).fetchone()[0]
        else:
            if numbers is not None:      # a new person: number them past everyone ever numbered
                conn.execute("select setval(pg_get_serial_sequence('person', 'id'), greatest(%s, "
                             "(select coalesce(max(id), 1) from person)))", (last_number(numbers),))
            person_id = conn.execute(
                "insert into person (full_name, first_name, last_name, suffix, birth_date) "
                "values (%s, %s, %s, %s, %s) returning id", fields,
            ).fetchone()[0]
            if numbers is not None:
                numbers.update({fec_id: person_id for fec_id in own if fec_id not in numbers})
    else:
        conn.execute(
            "update person set full_name = %s, first_name = %s, last_name = %s, suffix = %s, "
            "birth_date = coalesce(%s, birth_date) where id = %s", (*fields, person_id),
        )
    for scheme, values in entry.external_ids.items():
        for value in values:
            conn.execute(
                "insert into person_external_id (person_id, scheme, value) values (%s, %s, %s) "
                "on conflict (scheme, value) do nothing", (person_id, scheme, value),
            )
    add_terms(conn, person_id, (entry.legislator or {}).get("terms", []))
    return person_id


def run(conn: psycopg.Connection, election: elections.Election | None = None, refresh: bool = False) -> dict:
    election = election or elections.load()
    race_file = election.spec
    legislators = sources.legislators(refresh)
    filers = sources.fec_candidates(election.cycle, election.office.fec_office, refresh, election.fec_period) \
        if election.office.fec_office else []          # a state office has no FEC filers
    entries = build_entries(filers, legislators, election.seats)

    run_id = conn.execute(
        "insert into pipeline_run (stage) values ('roster') returning id").fetchone()[0]
    race_ids = upsert_races(conn, race_file, election.office.body)

    person_ids = {}
    numbers = load_numbers()
    numbered_before = len(set(numbers.values()))
    # Where one person has two registrations in a race, the one that raised more is written last and stands.
    for entry in sorted(entries, key=lambda e: e.lead.receipts or 0):
        person_id = upsert_person(conn, entry, numbers)
        person_ids[id(entry)] = person_id
        lead = entry.lead
        conn.execute(
            """
            insert into race_candidate (race_id, person_id, party_code, fec_candidate_id, incumbency,
                                        receipts, disbursements, finance_as_of, is_active, committee_id)
            values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            on conflict (race_id, person_id) do update set
                party_code = excluded.party_code, fec_candidate_id = excluded.fec_candidate_id,
                incumbency = excluded.incumbency, receipts = excluded.receipts,
                disbursements = excluded.disbursements, finance_as_of = excluded.finance_as_of,
                is_active = excluded.is_active or race_candidate.status is not null,
                committee_id = excluded.committee_id
            """,
            (race_ids[entry.seat], person_id, lead.party, lead.fec_id, lead.incumbency,
             lead.receipts, lead.disbursements, lead.finance_as_of, entry.is_active, lead.committee_id),
        )

    # A person merged into another this run no longer stands in the race.
    stale = conn.execute(
        "delete from race_candidate where race_id = any(%s) and not person_id = any(%s) "
        "and status is null and fec_candidate_id is not null returning person_id",
        (list(race_ids.values()), list(person_ids.values()))).fetchall()
    conn.execute(
        "delete from person p where p.id = any(%s) "
        "and not exists (select 1 from race_candidate rc where rc.person_id = p.id) "
        "and not exists (select 1 from office_term t where t.person_id = p.id)",
        ([row[0] for row in stale],))

    name_matches = member_name_matches(entries, legislators)
    for entry, person in name_matches:
        bioguide = person["id"]["bioguide"]
        member_name = person["name"].get("official_full") or f"{person['name']['first']} {person['name']['last']}"
        owner = conn.execute(
            "select person_id from person_external_id where scheme = 'bioguide' and value = %s",
            (bioguide,)).fetchone()
        if owner:
            continue                                  # confirmed as this member, or a question for same_person.py
        served = sorted({TERM_OFFICE[t["type"]] for t in person["terms"]})
        last_end = max(t["end"] for t in person["terms"])
        conn.execute(
            "insert into review_item (kind, subject, reason) "
            "select 'identity_match', %s, %s where not exists "
            "(select 1 from review_item where kind = 'identity_match' and subject = %s)",
            (json.dumps({"person_id": person_ids[id(entry)], "bioguide": bioguide,
                         "race_id": race_ids[entry.seat]}),
             f"Name and state match {member_name}, who served in {' and '.join(served)} until {last_end}",
             json.dumps({"person_id": person_ids[id(entry)], "bioguide": bioguide,
                         "race_id": race_ids[entry.seat]})),
        )

    summary = {
        "races": len(race_ids),
        "filers": len(entries),
        "active": sum(e.is_active for e in entries),
        "matched_to_congress": sum(e.legislator is not None for e in entries),
        "member_name_matches_to_review": len(name_matches),
    }
    conn.execute("update pipeline_run set finished_at = now(), summary = %s where id = %s",
                 (json.dumps(summary), run_id))
    conn.commit()
    summary["people_joined_across_seats"] = link_by_committee(conn, numbers)
    conn.commit()
    save_numbers(conn, numbers)
    summary["people_newly_numbered"] = len(set(numbers.values())) - numbered_before
    return summary
