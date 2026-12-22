"""Who is in a race before the FEC's list says so.

A presidential field forms long before most candidates register. Wikipedia's
page for each party's primaries keeps lists under plain headings: people who
have declared, formed an exploratory committee, or said in public that they
are interested. Those are the person's own actions and statements, so they are
read here. "Speculated by the media" is other people talking, and is not.

The election file says which pages and headings to read:

    field:
      pages:
        - {party: DEM, page: 2028 Democratic Party presidential primaries}
      headings: {Declared: declared, Expressed interest: interested}
      leave_out: [{article: Some Person, why: not eligible}]

Each name is tied to the person the database already has where there is one:
a member of Congress by the article named in the legislators file, anyone
else by a name on this cycle's rosters. So a senator who runs for president
keeps one page, with the votes already on it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import quote

import psycopg

from . import elections, roster, sources, wikipedia
from .enrich import same_person

STATUSES = ("declared", "exploring", "interested")
_LINK = r"\[\[([^\]|#]+)(?:\|([^\]]+))?\]\]"
_IMAGE = re.compile(r"(?:File:|\|)\s*([^|\[\]{}<>\n]+?\.(?:jpe?g|png))", re.I)


@dataclass(frozen=True)
class Listed:
    article: str              # the Wikipedia article, which is how the person is known
    name: str                 # as the page prints it
    status: str
    party: str | None
    photo: str | None         # file name on Wikimedia Commons
    source: str               # the page it was read from
    role: str | None = None   # how the list describes them: "Governor of Kentucky (2019–present)"


def sections(wikitext: str, level: int = 3) -> dict[str, str]:
    """The text under each heading of one level, up to the next heading of any kind."""
    marks = "=" * level
    found = {}
    for match in re.finditer(rf"^{marks}\s*([^=].*?)\s*{marks}\s*$", wikitext, re.M):
        rest = wikitext[match.end():]
        end = re.search(r"^==", rest, re.M)
        found[match.group(1)] = rest[:end.start()] if end else rest
    return found


def role_of(line: str, match: re.Match) -> str | None:
    """What the list says the person is or was, from the words around their
    name: a bullet's "television writer", a caption's "Governor of Kentucky (2019-present)"."""
    # A gallery caption (title, name, place, years); a line can hold more than one.
    centered = next((c for c in re.findall(r"\{\{center\|(.*?)\}\}(?=\s*(?:\||$))", line) if match.group(0) in c), None)
    if centered:
        words = centered.replace(match.group(0), " ")
    elif line.lstrip().startswith("*"):            # a bullet: the name, a comma, then the description
        words = line[match.end():]
    else:
        return None
    words = re.sub(r"<ref[^>]*/>|<ref.*?</ref>|<ref.*$", "", words, flags=re.S)
    words = re.sub(r"<br\s*/?>", " ", words)
    words = re.sub(r"\s+", " ", wikipedia.plain(words)).strip(" ,")
    words = re.sub(r"^(Former )?(\w+) (from|of) ", r"\1\2 \3 ", words)
    return (words[0].upper() + words[1:])[:140] if len(words) > 3 else None


def listed_names(text: str) -> list[tuple[str, str, str | None, str | None]]:
    """(article, printed name, photo file, role) for each person a list names: a
    bullet that opens with a link, or a bold link in a table or gallery."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    people, seen = [], set()
    for line in text.splitlines():
        match = re.match(r"\*+\s*" + _LINK, line) or re.search("'''" + _LINK + "'''", line)
        if not match or match.group(1).startswith(("File:", "Category:")):
            continue
        article = match.group(1).strip().replace("_", " ")
        if article in seen:
            continue
        seen.add(article)
        images = _IMAGE.findall(line[:match.start()])
        photo = re.sub(r"^File:\s*", "", images[-1].strip()).replace("_", " ") if images else None
        name = re.sub(r"\s*\(.*?\)$", "", (match.group(2) or article).strip())
        people.append((article, name, photo, role_of(line, match)))
    return people


def read(spec: dict, refresh: bool = False) -> list[Listed]:
    left_out = {entry["article"] for entry in spec.get("leave_out", [])}
    people: dict[str, Listed] = {}
    for page in spec["pages"]:
        wikitext = wikipedia.fetch(page["page"], refresh)
        if not wikitext:
            continue
        by_heading = sections(wikitext)
        # The firmest status first, so someone in two lists keeps the firmer one.
        for heading, status in sorted(spec["headings"].items(), key=lambda item: STATUSES.index(item[1])):
            for article, name, photo, role in listed_names(by_heading.get(heading, "")):
                if article not in left_out:
                    people.setdefault(article, Listed(article, name, status, page.get("party"), photo,
                                                      wikipedia.page_url(page["page"]), role))
    return list(people.values())


def _split(name: str) -> tuple[str, str, str | None]:
    words = name.split()
    suffix = words.pop() if len(words) > 2 and words[-1].rstrip(".") in ("Jr", "Sr", "II", "III", "IV") else None
    return " ".join(words[:-1]), words[-1], suffix


def find_person(conn: psycopg.Connection, listed: Listed, legislators: dict[str, dict],
                race_id: int, numbers: dict[str, int], scheme: str = "wikipedia",
                by_name: bool = True) -> tuple[int, str]:
    """The person's id and how they were found. `scheme` is the kind of key
    `listed.article` is: a Wikipedia article, or a ballot line for someone
    with no article. `by_name` allows a match on name alone to someone
    already on a roster, which suits a small national field and nothing wider."""
    known = conn.execute("select person_id from person_external_id where scheme = %s and value = %s",
                         (scheme, listed.article)).fetchone()
    if known:
        return known[0], "seen before"
    legislator = legislators.get(listed.article)
    how = "new"
    person_id = None
    if legislator:
        person_id = roster._find_person(conn, {"bioguide": [legislator["id"]["bioguide"]]})
        how = "member of Congress"
    if person_id is None and by_name:
        # Someone on a roster under the same name: this race's own filers first.
        rows = conn.execute(
            "select distinct p.id, p.first_name, p.last_name, rc.race_id = %s from person p "
            "join race_candidate rc on rc.person_id = p.id where p.last_name ilike %s",
            (race_id, _split(listed.name)[1])).fetchall()
        same = [row for row in rows if same_person(listed.name, row[1] or "", row[2])]
        here = {row[0] for row in same if row[3]}
        anywhere = {row[0] for row in same}
        if len(here) == 1 or len(anywhere) == 1:
            person_id = (here if len(here) == 1 else anywhere).pop()
            how = how if legislator else "same name on a roster"
    if person_id is None:
        first, last, suffix = _split(listed.name)
        key = f"{scheme}:{listed.article}"
        number = numbers.get(key)
        if number and conn.execute("select 1 from person where id = %s", (number,)).fetchone():
            person_id = number            # joined to someone already here on an earlier run
        elif number:
            person_id = conn.execute(
                "insert into person (id, full_name, first_name, last_name, suffix) overriding system value "
                "values (%s, %s, %s, %s, %s) returning id", (number, listed.name, first, last, suffix)).fetchone()[0]
        else:
            conn.execute("select setval(pg_get_serial_sequence('person', 'id'), greatest(%s, "
                         "(select coalesce(max(id), 1) from person)))", (roster.last_number(numbers),))
            person_id = conn.execute(
                "insert into person (full_name, first_name, last_name, suffix) values (%s, %s, %s, %s) returning id",
                (listed.name, first, last, suffix)).fetchone()[0]
        numbers[key] = person_id
    if legislator:
        roster.attach_legislator(conn, person_id, legislator)
    conn.execute("insert into person_external_id (person_id, scheme, value) values (%s, %s, %s) "
                 "on conflict (scheme, value) do nothing", (person_id, scheme, listed.article))
    return person_id, how


def run(conn: psycopg.Connection, election: elections.Election, refresh: bool = False) -> dict:
    spec = election.spec.get("field")
    if not spec:
        return {"skipped": "the election file names no pages to read a field from"}
    people = read(spec, refresh)
    legislators = {member["id"]["wikipedia"]: member for member in sources.legislators()
                   if member["id"].get("wikipedia")}
    race_ids = [row[0] for row in conn.execute(
        "select id from race where office = %s and cycle = %s", (election.office.code, election.cycle))]
    if len(race_ids) != 1:
        raise ValueError("a field is read for an election with exactly one race")
    race_id = race_ids[0]

    numbers = roster.load_numbers()
    found: dict[str, list[str]] = {}
    kept = []
    for listed in people:
        person_id, how = find_person(conn, listed, legislators, race_id, numbers)
        found.setdefault(how, []).append(listed.name)
        kept.append(person_id)
        photo = ("https://commons.wikimedia.org/wiki/Special:FilePath/" + quote(listed.photo)) if listed.photo else None
        conn.execute("update person set display_name = coalesce(display_name, %s), photo_url = coalesce(photo_url, %s), "
                     "role_note = coalesce(%s, role_note) where id = %s", (listed.name, photo, listed.role, person_id))
        conn.execute(
            """
            insert into race_candidate (race_id, person_id, party_code, is_active, status, status_source)
            values (%s, %s, %s, true, %s, %s)
            on conflict (race_id, person_id) do update set
                party_code = coalesce(race_candidate.party_code, excluded.party_code), is_active = true,
                status = excluded.status, status_source = excluded.status_source
            """, (race_id, person_id, listed.party, listed.status, listed.source))
    # Their Wikidata entry, so the enrich stage can fill in birth dates and occupations.
    try:
        for article, qid in wikipedia.wikidata_ids([p.article for p in people], waits=(5,)).items():
            conn.execute("insert into person_external_id (person_id, scheme, value) select person_id, 'wikidata', %s "
                         "from person_external_id where scheme = 'wikipedia' and value = %s "
                         "on conflict (scheme, value) do nothing", (qid, article))
    except wikipedia.LookupFailed:
        pass                                       # busy today; the next run asks again
    # Off the lists now: gone from the race, unless they have registered with the FEC.
    conn.execute("delete from race_candidate where race_id = %s and status is not null "
                 "and fec_candidate_id is null and not person_id = any(%s)", (race_id, kept))
    conn.execute("update race_candidate set status = null, status_source = null "
                 "where race_id = %s and status is not null and not person_id = any(%s)", (race_id, kept))
    roster.save_numbers(conn, numbers)
    conn.commit()
    return {"listed": len(people),
            "by_status": {status: sum(p.status == status for p in people) for status in STATUSES},
            "how_found": found, "pages_not_refreshed": list(wikipedia.NOT_REFRESHED)}
