"""State legislative elections: one race per district of a state senate or
state house.

Nobody registers for these with the FEC, so the roster and the results both
come from the ballots, as Wikipedia's page for the chamber's election reports
them ("2026 Michigan Senate election"). That page holds every district; this
module cuts it up, says which contest each table reports, and ties a candidate
who already sits in the legislature to the page they already have.

Adding a state is one line in data/elections/state-senate-<year>.yaml and one
in state-house-<year>.yaml. See docs/5-adding-an-election.md.
"""
from __future__ import annotations

import re

import psycopg

from . import field, roster, statehouse, wikipedia
from .elections import district_code
from .names import name_tokens

OFFICES = {"state_senate": "upper", "state_house": "lower"}      # office -> the chamber, as legislatures.yaml has it

_DISTRICT = re.compile(r"(?:(?:State )?(?:Senate|House|Assembly) )?District (\d+[A-D]?)|(\d+)(?:st|nd|rd|th) [Dd]istrict", re.I)


def page_title(state: str, office: str, cycle: int, pages: dict | None = None) -> str:
    """Wikipedia's page for one chamber's election: the title the election
    file gives, or else the year, the chamber's name and 'election'."""
    if pages and pages.get(state):
        return pages[state]
    return f"{cycle} {statehouse.chamber_name(f'{state.lower()}:{OFFICES[office]}')} election"


def district_number(district: str) -> str:
    """'007' -> '7' and '001a' -> '1A', as the legislature and Open States write them."""
    district = re.sub(r"-p\d$", "", district)          # both of a district's positions are its seats
    if district.isdigit():
        return str(int(district))
    split = re.fullmatch(r"0*(\d+)([a-z])", district)
    return split.group(1) + split.group(2).upper() if split else district


def campaign_site_lists(wikitext: str) -> dict[str, str]:
    """District -> the bullets under 'Official campaign websites for 7th
    district candidates' at the foot of the page."""
    start = wikitext.rfind("External links")
    if start < 0:
        return {}
    found: dict[str, str] = {}
    current = None
    for line in wikitext[start:].splitlines():
        heading = re.search(r"websites for (?:the )?(\d+)(?:st|nd|rd|th)? district", line, re.I) \
            or re.search(r"websites for district (\d+)", line, re.I)
        if heading:
            current = district_code(heading.group(1))
        elif line.startswith("*") and current:
            found[current] = found.get(current, "") + line + "\n"
        elif line.startswith(("=", "'''", ";")):
            current = None
    return found


def sections(wikitext: str) -> dict[str, str]:
    """The chamber's page cut into its districts: '007' -> that district's
    part, with its headings raised so it reads like a page about one race.
    A district heading may sit at any depth ("== District 7 ==" or
    "=== District 7 ===" under "Results by district"). A district listed
    under a heading about a special election is another election and is left
    out. Each part ends with the campaign sites the page lists for it."""
    wikitext = split_by_party(open_primaries(wikipedia.results_wikitable(wikipedia.election_tables(wikitext))))
    headings = [(m.start(), m.end(), len(m.group(1)), wikipedia.plain(m.group(2)))
                for m in re.finditer(r"^(==+)\s*(.*?)\s*=+\s*$", wikitext, re.M)]
    parts: dict[str, str] = {}
    path: dict[int, str] = {}
    for index, (start, body, level, text) in enumerate(headings):
        path = {k: v for k, v in path.items() if k < level} | {level: text}
        found = _DISTRICT.fullmatch(text)
        if not found or any("special" in path[k].lower() for k in path if k < level):
            continue
        end = next((later[0] for later in headings[index + 1:] if later[2] <= level), len(wikitext))
        # "=== Democratic primary ===" under "== District 7 ==" becomes "== Democratic primary ==".
        raised = re.sub(r"^(=+)(.*?)(=+)\s*$",
                        lambda m: m.group(1)[level - 1:] + m.group(2) + m.group(3)[level - 1:],
                        wikitext[body:end], flags=re.M)
        code = district_code(found.group(1) or found.group(2))
        # Washington: "=== Position 1 ===" and "=== Position 2 ===" are two elections in one district.
        positions = re.split(r"^==\s*Position (\d)\s*==\s*$", raised, flags=re.M)
        for number, text in zip(positions[1::2], positions[2::2]):
            parts[f"{code}-p{number}"] = re.sub(r"^=(==.*==)=\s*$", r"\1", text, flags=re.M)
        if len(positions) == 1:
            parts[code] = parts.get(code, "") + raised
    for code, table in inline_districts(wikitext, [(start, level, text) for start, _, level, text in headings]).items():
        parts.setdefault(code, table)
    for code, part in parts.items():
        parts[code] = with_summary_count(part)
    for code, bullets in campaign_site_lists(wikitext).items():
        if code in parts:
            parts[code] += "\n== External links ==\n" + bullets
    return parts


def open_primaries(wikitext: str) -> str:
    """California and Washington stack a district's top-two primary and its
    general election in one box: `{{Election box open primary begin}}`, the
    primary's lines, `{{Election box open primary general election}}`, the
    general's. They become two boxes. Where the primary's lines do not mark
    who went on, those named in the general did."""
    def split(match: re.Match) -> str:
        primary, divider, general = re.split(r"(\{\{\s*Election box open primary general election[^{}]*\}\})", match.group(0), maxsplit=1, flags=re.I) \
            if re.search(r"open primary general election", match.group(0), re.I) else (match.group(0), "", "")
        rest = primary
        depth, end = 0, 0
        for token in re.finditer(r"\{\{|\}\}", rest):           # past the opening template, notes and all
            depth += 1 if token.group(0) == "{{" else -1
            if depth == 0:
                end = token.end()
                break
        lines = rest[end:]
        if general and "winning candidate" not in lines.lower():
            went_on = {_who(fields) for _, name, text in wikipedia._templates(general)
                       if "candidate" in name for fields in [wikipedia._fields(text)]} - {""}
            for start, name, text in reversed(list(wikipedia._templates(lines))):
                if name.startswith("election box candidate") and _who(wikipedia._fields(text)) in went_on:
                    lines = lines[:start] + re.sub(r"(?i)election box candidate", "Election box winning candidate", lines[start:], count=1)
        if not general:
            return "{{Election box begin | title=Primary election}}" + lines
        return ("{{Election box begin | title=Primary election}}" + lines
                + "\n{{Election box end}}\n{{Election box begin | title=General election}}" + general)
    return re.sub(r"\{\{\s*Election box open primary begin.*?\{\{\s*Election box end\s*\}\}", split, wikitext, flags=re.S | re.I)


def _who(fields: dict[str, str]) -> str:
    """The name on one line of a table, for telling two lines of one page apart."""
    return " ".join(wikipedia.plain(fields.get("candidate", "")).lower().split())


_PARTY_ROW = re.compile(r"^!\s*colspan[^|\n]*\|(?!\|)(.*primary.*)$", re.I | re.M)


def split_by_party(wikitext: str) -> str:
    """Arizona's House page puts both parties' primaries in one election box,
    each under a full-width row ("Republican Party primary results"). Each
    becomes a box of its own, titled with that row."""
    def split(box: re.Match) -> str:
        return _PARTY_ROW.sub(lambda row: "{{Election box end}}\n{{Election box begin no change | title = "
                                          + wikipedia.plain(row.group(1)) + "}}", box.group(0))
    return re.sub(r"\{\{\s*Election box begin.*?\{\{\s*Election box end\s*\}\}", split, wikitext, flags=re.S | re.I)


def with_summary_count(part: str) -> str:
    """A district with no general election table, but whose summary box gives
    the count (Arizona): `| popular_vote1 = '''73,920'''`, the winners in
    bold. It is added as an ordinary general election table. The summary box
    names only the leading candidates, so what its percentages leave over is
    counted as votes for others."""
    if any((classify(box) or ("",))[0] == "general" for box in wikipedia.parse_boxes(part)):
        return part
    start = re.search(r"\{\{\s*Infobox election\b", part, re.I)
    if not start:
        return part
    depth, end = 0, None
    for token in re.finditer(r"\{\{|\}\}", part[start.start():]):
        depth += 1 if token.group(0) == "{{" else -1
        if depth == 0:
            end = start.start() + token.start()
            break
    if end is None:
        return part
    values = wikipedia._fields(part[start.start() + 2:end])
    if "primary" in values.get("election_name", "").lower():
        return part
    rows, counted, totals = [], 0, []
    for number in range(1, 10):
        name = values.get(f"nominee{number}") or values.get(f"candidate{number}")
        raw = values.get(f"popular_vote{number}", "")
        votes = wikipedia._number(raw)
        if not name or not votes:
            continue
        share = re.search(r"\d+(?:\.\d+)?", wikipedia.plain(values.get(f"percentage{number}", "")))
        if share and float(share.group(0)) > 0:
            totals.append((votes, votes / float(share.group(0)) * 100))
        counted += votes
        rows.append("{{Election box %scandidate with party link | party = %s | candidate = %s | votes = %d}}"
                    % ("winning " if "'''" in raw else "", values.get(f"party{number}", ""), name, votes))
    if not rows or not totals:
        return part
    others = round(max(totals)[1]) - counted          # the largest count gives the least rounding
    if others > counted * 0.001:
        rows.append("{{Election box write-in with party link | votes = %d}}" % others)
    return (part + "\n== General election ==\n{{Election box begin | title=General election}}\n" + "\n".join(rows)
            + "\n{{Election box end}}\n")


def inline_districts(wikitext: str, headings: list[tuple[int, int, str]]) -> dict[str, str]:
    """Districts a page reports in one "district breakdown" list rather than
    under a heading each (Pennsylvania): `{{Election box inline incumbent
    | race = [[...|7]]}}` and the candidates after it. Each becomes that
    district's general election table, written as an ordinary election box;
    the winner is the name in bold. A list under a heading about a primary or
    a special election is not read."""
    found: dict[str, list[str]] = {}
    current = None
    only_one = False                    # the list says this district had one candidate
    for start, name, body in wikipedia._templates(wikitext):
        if not name.startswith("election box inline"):
            current = None
        elif name.startswith("election box inline incumbent"):
            path: dict[int, str] = {}
            for position, level, text in headings:
                if position > start:
                    break
                path = {k: v for k, v in path.items() if k < level} | {level: text}
            number = re.fullmatch(r"(?:District )?(\d+)", wikipedia.plain(wikipedia._fields(body).get("race", "")), re.I)
            skipped = any(word in heading.lower() for heading in path.values() for word in ("primary", "special"))
            current = None if skipped or not number else district_code(number.group(1))
            only_one = wikipedia._fields(body).get("candidates", "").strip() == "1"
            if current in found:                       # listed twice: neither copy is trusted
                found[current] = []
                current = None
            elif current:
                found[current] = []
        elif current and "candidate" in name:
            fields = wikipedia._fields(body)
            bold = fields.get("candidate", "").startswith("'''")
            if not wikipedia.plain(fields.get("votes", "")) and not only_one:
                continue                # no count, and not a lone candidate: nothing is known yet
            found[current].append("{{Election box %scandidate with party link%s}}" % ("winning " if bold else "", body))
    return {code: "\n== General election ==\n{{Election box begin | title=General election}}\n" + "\n".join(lines)
            + "\n{{Election box end}}\n" for code, lines in found.items() if lines}


NONPARTISAN_PRIMARIES = ("primary", "primary election", "nonpartisan primary", "blanket primary",
                         "nonpartisan blanket primary", "top-two primary", "top-four primary")


def classify(box: wikipedia.Box) -> tuple[str, str | None] | None:
    """Which contest a table in a district's part reports. The table's own
    title is believed first ("Republican primary results"), then the heading
    it sits under; a table with neither is the district's general election."""
    title = box.title.lower()
    runoff = "runoff" in title
    if any(word in title for word in ("by county", "convention", "caucus", "poll")):
        return None
    for word, code in (wikipedia.MAJOR | {"dfl": "DEM"}).items():      # Minnesota's Democratic-Farmer-Labor
        if word in title and "primary" in title:
            return ("primary_runoff" if runoff else "primary"), code
    if "general election" in title:
        return ("general_runoff" if runoff else "general"), None
    by_heading = wikipedia.classify(box)
    if by_heading:
        return by_heading
    if re.search(r"election, \d+(?:st|nd|rd|th) district$", title.strip()):
        return ("general_runoff" if runoff else "general"), None       # "2026 ... election, 42nd District", wherever it sits
    if title.replace("results", "").strip() in NONPARTISAN_PRIMARIES:
        return "primary", None
    if "primary" in title:
        return None                                  # a minor party's primary
    if box.headings and box.headings[0].lower() not in ("results", "election results", "candidates"):
        return None                                  # under a heading that names no contest this project tracks
    return ("general_runoff" if runoff else "general"), None


def _article(article: str | None) -> str | None:
    """A link's target as an article title: spaces, and a capital first letter."""
    text = " ".join((article or "").replace("_", " ").split())
    return text[:1].upper() + text[1:] if text else None


def sitting_member(conn: psycopg.Connection, name: str, party: str | None, state: str, office: str,
                   district: str) -> tuple[int, str] | None:
    """A sitting state legislator this ballot line names, and how they were
    told: the holder of this very seat under the same name and party; or else
    the only member of the state's legislature with exactly this name and
    this party (a representative running for the senate). A name alone is
    never enough: with no party on the line, nobody is matched."""
    if party is None or not name.split():
        return None
    first = name.split()[0]
    rows = conn.execute(
        """
        select distinct p.id, t.office, t.district, coalesce(p.first_name, ''), p.last_name,
               coalesce(p.display_name, p.full_name)
        from office_term t join person p on p.id = t.person_id
        where t.source = 'open_states' and t.is_current and t.state = %s and p.last_name is not null
          and (case when t.party = 'DFL' then 'DEM' else t.party end) = %s
        """, (state.upper(), party)).fetchall()
    here = {row[0] for row in rows if row[1] == office and row[2] == district_number(district)
            and field.same_person(name, row[3], row[4]) and name_tokens(first) & name_tokens(row[3], row[5])}
    if len(here) == 1:
        return here.pop(), "seat, name and party"
    elsewhere = {row[0] for row in rows if name_tokens(name) == name_tokens(row[5])}
    if not here and len(elsewhere) == 1:
        return elsewhere.pop(), "the same full name and party in the state's legislature"
    return None


def find_candidate(conn: psycopg.Connection, name: str, party: str | None, article: str | None, state: str,
                   office: str, district: str, ballot_key: str, numbers: dict[str, int], legislators: dict[str, dict],
                   source: str) -> tuple[int, str]:
    """The person's id and how they were found. In order: the Wikipedia
    article the table links (a sitting legislator's article is on file from
    Open States; a member of Congress's from the legislators file), this
    ballot line seen on an earlier run, a sitting legislator by name, party,
    state and seat, and only then someone new."""
    article = _article(article)
    keys = ([("wikipedia", article)] if article else []) + [("ballot", ballot_key)]
    for scheme, value in keys:
        row = conn.execute("select person_id from person_external_id where scheme = %s and value = %s",
                           (scheme, value)).fetchone()
        if row:
            how = "seen before"
            if scheme == "wikipedia" and conn.execute(
                    "select 1 from person_external_id where person_id = %s and scheme = 'open_states'", (row[0],)).fetchone():
                how = "sitting legislator, by Wikipedia article"
            _remember(conn, row[0], keys)
            return row[0], how
    if article and article in legislators:
        listed = field.Listed(article, name, "declared", party, None, source)
        return field.find_person(conn, listed, legislators, 0, numbers, scheme="wikipedia", by_name=False)
    member = sitting_member(conn, name, party, state, office, district)
    if member:
        _remember(conn, member[0], keys)
        return member[0], "sitting legislator, by " + member[1]
    scheme, value = keys[0]
    return field.find_person(conn, field.Listed(value, name, "declared", party, None, source), {}, 0, numbers,
                             scheme=scheme, by_name=False)


def _remember(conn: psycopg.Connection, person_id: int, keys: list[tuple[str, str]]) -> None:
    for scheme, value in keys:
        conn.execute("insert into person_external_id (person_id, scheme, value) values (%s, %s, %s) "
                     "on conflict (scheme, value) do nothing", (person_id, scheme, value))
