"""Races that are years off: who holds each seat and who has said they are running.

Two years out few people have registered with the FEC and most states have no
race page yet, but Wikipedia keeps one page for the whole country with a row
per seat: the officeholder, whether they have said they are running again, and
anyone who has announced. This reads that page. The election file names it:

    overview: 2028 United States Senate elections

An officeholder who is running is listed as declared. One who has not said is
listed as 'undecided' (their record is still the best guide to the race so
far). One who is retiring or term-limited is kept on the race as its holder,
not as a candidate. "Potential" candidates in the page's text are other
people's guesses and are not read.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field as dataclass_field

import psycopg

from . import elections, field, publish, roster, sources, wikipedia
from .enrich import same_person
from .names import name_tokens

STATE_CODES = {name: code for code, name in roster.STATE_NAMES.items()} | {"Virgin Islands": "VI"}
_LINK = re.compile(r"\[\[([^\]|#]+)(?:\|([^\]]+))?\]\]")
_PLANS = [("term-limited", "term_limited"), ("term limited", "term_limited"), ("retiring", "retiring"),
          ("not running", "retiring"), ("running", "running"), ("unknown", "undecided")]


@dataclass(frozen=True)
class Person:
    name: str
    article: str | None
    party: str | None


@dataclass
class Seat:
    state: str
    district: str | None
    special: bool
    holder: Person | None
    plans: str | None
    candidates: list[Person] = dataclass_field(default_factory=list)


def _clean(text: str) -> str:
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"<ref[^>]*/>|<ref.*?</ref>", "", text, flags=re.S)
    text = re.sub(r"\{\{efn\|[^{}]*\}\}", "", text)
    return wikipedia.sortname(text)


def seat_of(heading: str) -> tuple[str, str | None, bool] | None:
    """(state, district, special) from the first cell of a row, or None for a row about something else."""
    ushr = re.search(r"\{\{\s*ushr\s*\|\s*([^|{}]+?)\s*\|\s*([^|{}]+?)\s*[|}]", heading, re.I)
    if ushr:
        state = STATE_CODES.get(ushr.group(1), ushr.group(1))
        number = ushr.group(2)
        if state not in roster.STATE_NAMES:
            return None
        return state, "00" if number.upper() == "AL" else f"{int(number):02d}", False
    link = re.search(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]", heading)
    if link:
        state = STATE_CODES.get((link.group(2) or link.group(1)).strip(" #"))
        if state:
            return state, None, "special election" in link.group(1)
    return None


def _person(line: str) -> Person | None:
    """'*{{Party stripe|...}}[[Mike Braun]] (Republican)' -> the person."""
    party = wikipedia.party_code(line)
    link = _LINK.search(line)
    if link and not link.group(1).startswith(("File:", "Category:")):
        article = link.group(1).strip().replace("_", " ")
        return Person(re.sub(r"\s*\(.*?\)$", "", (link.group(2) or article)).strip(" '"), article, party)
    name = re.sub(r"\{\{[^{}]*\}\}", "", line)
    name = re.sub(r"\(.*", "", name).strip(" *'\n")
    if len(name.split()) < 2 or "TBD" in name:
        return None
    return Person(name, None, party)


def read(wikitext: str) -> list[Seat]:
    """Every seat the page has a row for. A later row for the same seat (a
    longer table further down) does not replace an earlier one."""
    seats: dict[tuple, Seat] = {}
    for row in re.split(r"\n\|-[^\n]*", _clean(wikitext)):
        row = re.split(r"\n\|\}(?!\})", row)[0].strip()
        if not row.startswith("!"):
            continue
        heading, *rest = re.split(r"\n\|(?!\})", row)
        seat = seat_of(heading)
        said = next((cell for cell in rest if re.search(r"(incumbent|appointee)\W?s? ", cell + " ", re.I)
                     and re.search("running|retiring|unknown|limited", cell, re.I)), None)
        if seat is None or said is None or seat in seats:
            continue
        holder = next((p for cell in rest[:rest.index(said)] if (link := _LINK.search(cell)) and (p := _person(link.group(0)))
                       and not re.match(r"\d{4}", p.article or "")), None)
        if holder:
            place = next(i for i, cell in enumerate(rest) if holder.article in cell)
            holder = Person(holder.name, holder.article,
                            next((code for cell in rest[place + 1:place + 3] if (code := wikipedia.party_code(cell))), None))
        plans = next(plan for word, plan in _PLANS if word in said.lower())
        after = rest[rest.index(said) + 1:]
        listed = [p for cell in after for line in re.findall(r"\*[^\n]+", cell) if (p := _person(line))]
        seats[seat] = Seat(*seat, holder, plans if holder else None, listed)
    return list(seats.values())


def _held_now(conn: psycopg.Connection, seat: Seat, office: str, cycle: int) -> int | None:
    """The person on file who holds the seat: the winner of its last race here,
    or whoever the office rosters give, when the last name agrees."""
    last = roster.name_tokens(seat.holder.name)
    rows = conn.execute(
        """
        select p.id, p.last_name from race r join contest c on c.race_id = r.id join candidacy cd on cd.contest_id = c.id
          join person p on p.id = cd.person_id
        where r.office = %(office)s and r.state = %(state)s and r.district is not distinct from %(district)s
          and r.cycle < %(cycle)s and cd.outcome = 'won' and c.stage like 'general%%'
        union
        select p.id, p.last_name from office_term t join person p on p.id = t.person_id
        where t.office = %(office)s and t.state = %(state)s and coalesce(t.end_date, 'infinity') > current_date
          and (%(district)s::text is null or lpad(coalesce(t.district, '0'), 2, '0') = %(district)s)
        """, {"office": office, "state": seat.state, "district": seat.district, "cycle": cycle}).fetchall()
    same = {person_id for person_id, last_name in rows if name_tokens(last_name) & last}
    return same.pop() if len(same) == 1 else None


def _same_state(conn: psycopg.Connection, person: Person, race_id: int, state: str) -> int | None:
    """Someone with no article: a filer in this race under the same name, else
    the one person of that name and party on another roster in the state."""
    rows = conn.execute(
        "select distinct p.id, p.first_name, p.last_name, rc.race_id = %s, rc.party_code from person p "
        "join race_candidate rc on rc.person_id = p.id join race r on r.id = rc.race_id "
        "where r.state = %s and p.last_name ilike %s", (race_id, state, field._split(person.name)[1])).fetchall()
    same = [row for row in rows if same_person(person.name, row[1] or "", row[2])]
    here = {row[0] for row in same if row[3]}
    anywhere = {row[0] for row in same if row[4] == person.party}
    return next((found.pop() for found in (here, anywhere) if len(found) == 1), None)


def run(conn: psycopg.Connection, election: elections.Election, refresh: bool = False) -> dict:
    title = election.spec["overview"]
    office, source = election.office.code, wikipedia.page_url(title)
    text = wikipedia.fetch(title, refresh)
    seats = read(text or "")
    if len(seats) < 0.9 * len(election.seats):
        raise ValueError(f"{title}: read {len(seats)} seats of {len(election.seats)}; the page's layout may have changed")
    legislators = {member["id"]["wikipedia"]: member for member in sources.legislators() if member["id"].get("wikipedia")}
    race_ids = {(state, district, special): race_id for race_id, state, district, special in conn.execute(
        "select id, state, district, is_special from race where office = %s and cycle = %s", (office, election.cycle))}
    numbers = roster.load_numbers()
    report = {"seats": len(seats), "no_race_for": [], "plans": {}, "announced": 0, "how_found": {}, "new_people": []}

    def place(person: Person, race_id: int, state: str, district, special, known: int | None) -> int:
        address = publish.slug(state, special, district, office, election.cycle)
        key, scheme = (person.article, "wikipedia") if person.article else (f"{election.cycle}/{address}/{person.name}", "ballot")
        if known is not None:
            taken = conn.execute("select person_id from person_external_id where scheme = %s and value = %s", (scheme, key)).fetchone()
            if not taken:
                conn.execute("insert into person_external_id (person_id, scheme, value) values (%s, %s, %s)", (known, scheme, key))
            numbers.setdefault(f"{scheme}:{key}", known)
        listed = field.Listed(key, person.name, "declared", person.party, None, source)
        person_id, how = field.find_person(conn, listed, legislators if person.article else {}, race_id, numbers,
                                           scheme=scheme, by_name=False)
        how = "on file for the seat or the state" if known == person_id else how
        report["how_found"][how] = report["how_found"].get(how, 0) + 1
        if how == "new":
            report["new_people"].append(f"{person.name} ({address})")
        conn.execute("update person set display_name = coalesce(display_name, %s) where id = %s", (person.name, person_id))
        return person_id

    def list_in(race_id: int, person_id: int, person: Person, status: str, incumbent: bool) -> None:
        conn.execute(
            """
            insert into race_candidate (race_id, person_id, party_code, is_active, incumbency, status, status_source)
            values (%s, %s, %s, true, %s, %s, %s)
            on conflict (race_id, person_id) do update set party_code = coalesce(excluded.party_code, race_candidate.party_code),
                is_active = true, incumbency = coalesce(excluded.incumbency, race_candidate.incumbency),
                status = excluded.status, status_source = excluded.status_source
            """, (race_id, person_id, person.party, "incumbent" if incumbent else None, status, source))

    for seat in seats:
        race_id = race_ids.get((seat.state, seat.district, seat.special))
        if race_id is None:
            report["no_race_for"].append("-".join(filter(None, (seat.state, seat.district))))
            continue
        kept, holder_id = [], None
        if seat.holder:
            holder_id = place(seat.holder, race_id, seat.state, seat.district, seat.special,
                              _held_now(conn, seat, office, election.cycle))
            if seat.plans in ("running", "undecided"):
                list_in(race_id, holder_id, seat.holder, "declared" if seat.plans == "running" else "undecided", True)
                kept.append(holder_id)
        report["plans"][seat.plans or "vacant"] = report["plans"].get(seat.plans or "vacant", 0) + 1
        for person in seat.candidates:
            if seat.holder and (person.article == seat.holder.article or person.name == seat.holder.name):
                continue
            person_id = place(person, race_id, seat.state, seat.district, seat.special,
                              None if person.article else _same_state(conn, person, race_id, seat.state))
            if person_id in kept:
                continue
            list_in(race_id, person_id, person, "declared", False)
            kept.append(person_id)
            report["announced"] += 1
        conn.execute("update race set holder_id = %s, holder_plans = %s, holder_source = %s where id = %s",
                     (holder_id, seat.plans, source, race_id))
        # Off the page now: gone from the race, unless they have registered with the FEC.
        conn.execute("delete from race_candidate where race_id = %s and status is not null "
                     "and fec_candidate_id is null and not person_id = any(%s)", (race_id, kept))
        conn.execute("update race_candidate set status = null, status_source = null "
                     "where race_id = %s and status is not null and not person_id = any(%s)", (race_id, kept))
    # A campaign account left open by someone leaving the seat, or who already gave it up
    # for another office, is not a run for it. If they announce one, the page says so.
    report["old_accounts"] = [name for name, in conn.execute(
        """
        update race_candidate rc set is_active = false from race r, person p
        where r.id = rc.race_id and p.id = rc.person_id and r.office = %s and r.cycle = %s and rc.is_active and rc.status is null
          and (r.holder_id = rc.person_id or exists (
            select 1 from office_term t where t.person_id = rc.person_id and t.office = r.office and t.state = r.state
              and (r.office = 'us_senate' or lpad(coalesce(t.district, '0'), 2, '0') = r.district)
              and t.end_date <= current_date and not exists (
                select 1 from office_term u where u.person_id = t.person_id and u.office = t.office
                  and coalesce(u.end_date, 'infinity') > current_date)))
        returning coalesce(p.display_name, p.full_name)
        """, (office, election.cycle))]
    roster.save_numbers(conn, numbers)
    conn.commit()
    report["pages_not_refreshed"] = list(wikipedia.NOT_REFRESHED)
    return report
