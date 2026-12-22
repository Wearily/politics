"""One person, one page: find people on file twice and join them.

The same person can arrive by several roads: two FEC registrations, a line on
a state ballot, a seat in a legislature. Each pair with the same last name and
a matching first name in one state is put to the same test, `judge`, which
answers "same", "different" or "ask". Only "same" is acted on. "Ask" goes to
the review queue, and a reviewer's answer is kept in
data/judgments/same_person.yaml and replayed on a rebuild.
"""

import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field as attribute
from datetime import date
from itertools import combinations

import psycopg
import yaml

from . import field, roster
from .names import name_tokens
from .sources import ROOT

DECISIONS = ROOT / "data" / "judgments" / "same_person.yaml"
SUFFIX = re.compile(r"[,\s]+(jr|sr|ii|iii|iv|v)\.?$", re.I)
PARTY = {"DFL": "DEM", "DEMOCRAT": "DEM", "DEMOCRATIC": "DEM", "REPUBLICAN": "REP"}
MAJOR = {"DEM", "REP"}
UNKNOWN = {"OTH", "NPA", "NON", "UNK", "NNE"}         # says nothing about whose party it is
TWO_SEATS = "two districts of one chamber in one election"
# How many other people of this name the state should hold by luck alone,
# above which a shared name and party is not proof.
CHANCE = 0.01


@dataclass
class Person:
    id: int
    name: str
    first: str
    last: str
    born: date | None = None
    wikidata: set[str] = attribute(default_factory=set)
    congress: bool = False
    shown: bool = False                                       # on the site, not only on the FEC's list
    states: set[str] = attribute(default_factory=set)
    parties: set[str] = attribute(default_factory=set)
    races: set[int] = attribute(default_factory=set)
    runs: set[tuple] = attribute(default_factory=set)         # (cycle, office, state, district)
    seats: set[tuple] = attribute(default_factory=set)        # (office, state, district) held now
    ballots: set[int] = attribute(default_factory=set)        # contests with a count for them

    @property
    def suffix(self) -> str | None:
        found = SUFFIX.search(self.name)
        return found.group(1).lower() if found else None

    @property
    def middle(self) -> str | None:
        """The first letter of a middle name, when the name gives one."""
        words = re.sub(r"[\"“(].*?[\"”)]", " ", SUFFIX.sub("", self.name)).split()
        return words[1][0].lower() if len(words) == 3 else None


def surname(last: str | None) -> str:
    words = re.findall(r"[a-z]+", SUFFIX.sub("", (last or "").lower()))
    return words[-1] if words else ""


def names_agree(a: Person, b: Person) -> bool:
    given = [name_tokens(p.name.split()[0]) for p in (a, b)]
    others = [name_tokens(" ".join(p.name.split()[:-len(p.last.split()) or None])) or first for p, first in zip((a, b), given)]
    if not (given[0] & others[1] or given[1] & others[0]):    # Tyson Running Wolf, Lona Running Wolf
        return False
    return surname(a.last) == surname(b.last) and (
        field.same_person(a.name, b.first, b.last) or field.same_person(b.name, a.first, a.last))


def judge(a: Person, b: Person, chance: float) -> tuple[str, str]:
    """(same | different | ask, why) for two people whose names agree."""
    if a.ballots & b.ballots:
        return "different", "both on one ballot"
    if a.born and b.born:
        return ("same", "same name and date of birth") if a.born == b.born else ("different", "born on different days")
    if a.wikidata and b.wikidata and not a.wikidata & b.wikidata:
        return "different", "two entries in Wikidata"
    if a.seats and b.seats and not a.seats & b.seats:
        return "different", "both hold a seat now, and not the same one"
    if a.suffix and b.suffix and a.suffix != b.suffix:
        return "different", f"{a.suffix} and {b.suffix}"
    if a.parties & MAJOR and b.parties & MAJOR and not a.parties & b.parties & MAJOR:
        return "different", "one a Democrat, one a Republican"
    if a.congress or b.congress:
        return "ask", "one has served in Congress"            # a wrong join would give one person's votes to another
    if a.middle and b.middle and a.middle != b.middle:
        return "ask", "different middle names"
    if a.races & b.races:
        if a.parties and b.parties and not a.parties & b.parties:
            return "ask", "one race, two parties"
        return "same", "one race, one name"
    if not name_tokens(a.name.split()[0]) & name_tokens(b.name.split()[0]):
        return "ask", "one's first name is the other's middle name"
    if {run[:3] for run in a.runs} & {run[:3] for run in b.runs}:
        return "ask", TWO_SEATS
    if a.seats and {seat for seat in a.seats} & {run[1:] for run in b.runs} or \
            b.seats and {seat for seat in b.seats} & {run[1:] for run in a.runs}:
        return "same", "holds the seat they are running for"
    if bool(a.suffix) != bool(b.suffix):
        return "ask", "only one is a Jr. or the like"
    if not a.parties & b.parties:
        return "ask", "no party in common"
    if chance > CHANCE:
        return "ask", "a common name"
    return "same", "same state and party, and a name too rare for two people"


def load(conn: psycopg.Connection) -> dict[int, Person]:
    people = {row[0]: Person(row[0], row[1], row[2] or "", row[3] or "", row[4]) for row in conn.execute(
        "select id, coalesce(display_name, full_name), first_name, last_name, birth_date from person")}
    for person_id, scheme, value in conn.execute(
            "select person_id, scheme, value from person_external_id where scheme in ('wikidata', 'bioguide')"):
        if scheme == "wikidata":
            people[person_id].wikidata.add(value)
        else:
            people[person_id].congress = True

    def party(code: str | None) -> set[str]:
        return {PARTY.get(code.upper(), code.upper())} - UNKNOWN if code else set()

    def district(value: str | None) -> str:
        return re.sub(r"^0+(?=.)", "", (value or "").lower())

    for person_id, race_id, state, office, seat, cycle, code, active in conn.execute(
            "select rc.person_id, r.id, r.state, r.office, r.district, r.cycle, rc.party_code, "
            "rc.is_active or rc.status is not null or rc.withdrew from race_candidate rc join race r on r.id = rc.race_id"):
        person = people[person_id]
        person.states.add(state)
        person.races.add(race_id)
        person.runs.add((cycle, office, state, district(seat)))
        person.parties |= party(code)
        person.shown |= active
    for person_id, state, office, seat, code, now in conn.execute(
            "select person_id, state, office, district, party, "
            "is_current or coalesce(end_date, 'infinity') > current_date from office_term"):
        person = people[person_id]
        person.states.add(state)
        person.parties |= party(code)
        person.shown |= now
        if now:
            person.seats.add((office, state, district(seat)))
    for contest_id, person_id, code in conn.execute(
            "select distinct s.contest_id, s.person_id, c.party from result_snapshot s "
            "join contest c on c.id = s.contest_id where s.person_id is not null"):
        people[person_id].ballots.add(contest_id)
        people[person_id].parties |= party(code)              # whose primary they ran in
    return people


def pairs(people: dict[int, Person]) -> list[tuple[Person, Person, str, str]]:
    """Every pair whose names agree in one state, or who share a birth date, with the answer."""
    firsts, lasts, in_state = Counter(), Counter(), Counter()
    near = defaultdict(set)
    for person in people.values():
        firsts.update(name_tokens(person.name.split()[0]))
        last = surname(person.last)
        lasts[last] += 1
        in_state.update(person.states)
        for state in person.states:
            near[(last, state)].add(person.id)
        if person.born:
            near[(last, person.born)].add(person.id)

    def chance(a: Person, b: Person) -> float:
        first = max((firsts[word] for word in name_tokens(b.name.split()[0])), default=1)
        return first * lasts[surname(b.last)] * max(in_state[s] for s in a.states | b.states) / len(people) ** 2

    found = {}
    for (last, _), ids in near.items():
        for a, b in combinations(sorted(ids), 2):
            one, two = people[a], people[b]
            if last and (a, b) not in found and names_agree(one, two):
                found[(a, b)] = (one, two, *judge(one, two, chance(one, two)))
    return [found[key] for key in sorted(found)]


# ------------------------------------------------------- reviewers' answers

def key_of(conn: psycopg.Connection, person_id: int) -> str:
    """How a person is named in the decisions file: a number or a line of
    their own that a rebuilt database will hold too."""
    row = conn.execute(
        "select scheme, value from person_external_id where person_id = %s and scheme in "
        "('fec', 'ballot', 'open_states', 'wikipedia') order by "
        "array_position(array['fec', 'ballot', 'open_states', 'wikipedia'], scheme), value limit 1", (person_id,)).fetchone()
    if row is None:
        raise ValueError(f"person {person_id} has nothing to be recognized by")
    return f"{row[0]}:{row[1]}"


def find_key(conn: psycopg.Connection, key: str) -> int | None:
    row = conn.execute("select person_id from person_external_id where scheme = %s and value = %s",
                       tuple(key.split(":", 1))).fetchone()
    return row[0] if row else None


def decisions() -> list[dict]:
    return (yaml.safe_load(DECISIONS.read_text()) or []) if DECISIONS.exists() else []


def record(conn: psycopg.Connection, a: int, b: int, same: bool, note: str | None) -> None:
    names = [conn.execute("select coalesce(display_name, full_name) from person where id = %s", (p,)).fetchone()[0]
             for p in (a, b)]
    people = sorted([key_of(conn, a), key_of(conn, b)])
    kept = [d for d in decisions() if d["people"] != people]
    kept.append({"people": people, "names": names, "same": same, "note": note})
    kept.sort(key=lambda d: d["people"])
    DECISIONS.write_text(
        "# Reviewers' answers to: are these two records one person?\n"
        "# Written by `python -m pipeline review approve|reject`; replayed on a rebuild.\n"
        + yaml.safe_dump(kept, sort_keys=False, allow_unicode=True, width=110))


# ------------------------------------------------------------------- the step

def join(conn: psycopg.Connection, a: int, b: int, numbers: dict[str, int]) -> int:
    """Fold the later record into the earlier one. The old page address is
    remembered so it can lead to the page that stands."""
    keep, drop = min(a, b), max(a, b)
    roster.merge_people(conn, keep, drop)
    roster.renumber(numbers, keep, drop)
    return keep


def run(conn: psycopg.Connection, dry: bool = False) -> dict:
    numbers = roster.load_numbers()
    joined, now_is = [], {}

    def current(person_id: int) -> int:
        while person_id in now_is:
            person_id = now_is[person_id]
        return person_id

    def merge(a: Person, b: Person, why: str) -> None:
        one, two = current(a.id), current(b.id)
        if one == two:
            return
        joined.append(f"{a.name} + {b.name}: {why}")
        if not dry:
            join(conn, one, two, numbers)
        now_is[max(one, two)] = min(one, two)

    people = load(conn)
    apart = set()
    for decision in decisions():
        ids = [find_key(conn, key) for key in decision["people"]]
        if None in ids or ids[0] == ids[1]:
            continue
        if decision["same"]:
            merge(people[ids[0]], people[ids[1]], "a reviewer said so")
        else:
            apart.add(frozenset(ids))

    found = pairs(people)
    apart |= {frozenset((a.id, b.id)) for a, b, answer, _ in found if answer == "different"}
    # One name in two districts at once: whoever else has that name cannot be placed with either.
    unsure = {frozenset((a.id, b.id)) for a, b, _, why in found if why == TWO_SEATS}

    def group(person_id: int) -> set[int]:
        return {p for p in people if current(p) == current(person_id)} if now_is else {person_id}

    def crowded(a: int, b: int) -> bool:
        return any(pair & {a, b} for pair in unsure)

    asked = []
    for a, b, answer, why in found:
        if frozenset((a.id, b.id)) in apart or current(a.id) == current(b.id):
            continue
        # Joining A to B must not join A to someone B is known not to be.
        if answer == "same" and not any(frozenset((x, y)) in apart for x in group(a.id) for y in group(b.id))\
                and not crowded(a.id, b.id):
            merge(a, b, why)
        elif a.shown and b.shown:
            asked.append((a, b, why))

    asked = [(a, b, why) for a, b, why in asked if current(a.id) != current(b.id)]
    if not dry:
        # The queue is written afresh: a pair that has since been settled drops out of it.
        conn.execute("delete from review_item where kind = 'possible_duplicate' and status = 'open'")
        for a, b, why in asked:
            conn.execute("insert into review_item (kind, subject, reason) values ('possible_duplicate', %s, %s) "
                         "on conflict do nothing", (json.dumps({"person_ids": sorted((current(a.id), current(b.id)))}), why))
        roster.save_numbers(conn, numbers)
        conn.commit()
    return {"joined": len(joined), "to_review": len(asked), "kept_apart": len(apart),
            "who": joined if dry else joined[:40],
            "ask": [f"{a.id} {a.name} / {b.id} {b.name}: {why}" for a, b, why in asked]}
