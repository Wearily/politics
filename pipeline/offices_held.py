"""Offices candidates hold or held, from Wikidata.

Terms in Congress come from the congress-legislators files and sitting state
legislators from Open States, which leaves a secretary of state, a mayor or a
former governor with no office on file. Wikidata lists each person's
"position held" (P39) with start and end dates; this reads those for everyone
in a governor's race, and for any other candidate with no office on file, and
keeps the ones that are public offices.

No model is involved: which positions count, and what each is called, is
decided by the rules in `classify`. A position the rules do not know is left
out and listed in the report, so the rules can be extended by hand.

    python -m pipeline offices-held [--refresh] [--limit N]

Requests are few (one per 50 article titles, one per 100 people, one for the
places), every answer is kept under .cache/wikidata, and a busy service is
waited for rather than worked around.
"""

import calendar
import hashlib
import json
import re
import time
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import psycopg
import requests

from .roster import STATE_NAMES

SPARQL = "https://query.wikidata.org/sparql"
WIKIPEDIA = "https://en.wikipedia.org/w/api.php"
CACHE = Path(".cache/wikidata")
HEADERS = {"User-Agent": "candidate-data-pipeline/0.1"}
WAITS = (30, 120, 300)          # seconds to wait before each further try when the service is busy
LONGEST_WAIT = 600              # a Retry-After beyond this is not waited for
PAUSE = 2                       # seconds between requests that were not served from the cache
TITLES_PER_CALL = 50
PEOPLE_PER_QUERY = 100
PLACES_PER_QUERY = 200
SOURCE = "wikidata"
ENTITY = "http://www.wikidata.org/entity/"
UNITED_STATES = "Q30"
OPEN_TERM_YEARS = 12            # a term with no end date that began longer ago than this is not believed,
                                # unless the position's own entry names them as its holder
JOIN_GAP = timedelta(days=60)   # terms of one office this close together are one stretch in office


class Blocked(Exception):
    """The service kept refusing after every wait."""


# ---------------------------------------------------------------- fetching

def fetch(url: str, params: dict, post: bool = False, refresh: bool = False, waits: tuple = WAITS,
          sleep=time.sleep, session=requests) -> dict:
    """One JSON answer, from .cache/wikidata when it is there. A busy or
    failing service is asked again after each wait in `waits`, for as long as
    it asks to be left alone if that is longer; then Blocked is raised."""
    key = hashlib.sha1(json.dumps([url, params], sort_keys=True).encode()).hexdigest()
    path = CACHE / f"{key}.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text())
    problem = ""
    for wait in (*waits, None):
        asked_to_wait = 0.0
        try:
            if post:
                response = session.post(url, data=params, headers={**HEADERS, "Accept": "application/sparql-results+json"},
                                        timeout=180)
            else:
                response = session.get(url, params=params, headers=HEADERS, timeout=180)
            if response.status_code == 200:
                data = response.json()
                CACHE.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(data))
                sleep(PAUSE)
                return data
            problem = f"HTTP {response.status_code}"
            if response.status_code not in (429, 500, 502, 503, 504):
                raise Blocked(f"{url}: {problem}")
            try:
                asked_to_wait = float(response.headers.get("Retry-After", 0))
            except ValueError:
                asked_to_wait = 0.0
        except (ValueError, requests.RequestException) as error:
            problem = type(error).__name__
        if wait is None or asked_to_wait > LONGEST_WAIT:
            break
        sleep(max(wait, asked_to_wait))
    if path.exists():       # a refresh that could not be had: the older answer still stands
        return json.loads(path.read_text())
    raise Blocked(f"{url}: {problem} after {len(waits) + 1} tries")


def wikidata_ids(articles: list[str], not_asked: list[str] | None = None, **how) -> dict[str, str]:
    """Wikipedia article title -> Wikidata id, following redirects. Once the
    service stays busy the rest are not asked for: they go in `not_asked`
    when a list is given for them, and Blocked is raised when not."""
    found: dict[str, str] = {}
    articles = sorted(set(articles))
    for start in range(0, len(articles), TITLES_PER_CALL):
        batch = articles[start:start + TITLES_PER_CALL]
        try:
            data = fetch(WIKIPEDIA, {"action": "query", "prop": "pageprops", "ppprop": "wikibase_item", "redirects": 1,
                                     "titles": "|".join(batch), "format": "json", "formatversion": 2}, **how)
        except Blocked:
            if not_asked is None:
                raise
            not_asked += articles[start:]
            break
        found.update(read_page_ids(data, batch))
    return found


def read_page_ids(data: dict, asked: list[str]) -> dict[str, str]:
    query = data.get("query", {})
    moved = {step["from"]: step["to"] for step in query.get("normalized", []) + query.get("redirects", [])}
    items = {page["title"]: page["pageprops"]["wikibase_item"] for page in query.get("pages", [])
             if page.get("pageprops", {}).get("wikibase_item")}
    found = {}
    for title in asked:
        final = title
        for _ in range(4):      # normalized, then redirected, at most
            if final not in moved:
                break
            final = moved[final]
        if final in items:
            found[title] = items[final]
    return found


POSITIONS_QUERY = """
SELECT ?person ?st ?rank ?pos ?posLabel ?start ?startPrec ?end ?endPrec ?termStart ?termEnd ?replaced ?holder
       ?district ?districtLabel ?stJur ?posJur WHERE {
  VALUES ?person { %s }
  ?person p:P39 ?st . ?st ps:P39 ?pos ; wikibase:rank ?rank .
  OPTIONAL { ?st pqv:P580 ?sv . ?sv wikibase:timeValue ?start ; wikibase:timePrecision ?startPrec }
  OPTIONAL { ?st pqv:P582 ?ev . ?ev wikibase:timeValue ?end ; wikibase:timePrecision ?endPrec }
  OPTIONAL { ?st pq:P2937 ?term . OPTIONAL { ?term wdt:P580 ?termStart } OPTIONAL { ?term wdt:P582 ?termEnd } }
  OPTIONAL { ?st pq:P1366 ?replaced }
  BIND(EXISTS { ?pos wdt:P1308 ?person } AS ?holder)
  OPTIONAL { ?st pq:P768 ?district . OPTIONAL { ?district rdfs:label ?districtLabel FILTER(LANG(?districtLabel) = "en") } }
  OPTIONAL { ?st pq:P1001 ?stJur }
  OPTIONAL { ?pos wdt:P1001 ?posJur }
  OPTIONAL { ?pos rdfs:label ?posLabel FILTER(LANG(?posLabel) = "en") }
}
"""

PLACES_QUERY = """
SELECT ?place ?iso ?country WHERE {
  VALUES ?place { %s }
  OPTIONAL { ?place wdt:P131* ?up . ?up wdt:P300 ?iso . FILTER(STRSTARTS(?iso, "US-")) }
  OPTIONAL { ?place wdt:P17 ?country }
}
"""


def _values(qids: list[str]) -> str:
    return " ".join(f"wd:{qid}" for qid in qids if re.fullmatch(r"Q\d+", qid))


def _rows(data: dict) -> list[dict]:
    return [{name: cell["value"] for name, cell in row.items()} for row in data.get("results", {}).get("bindings", [])]


def _qid(uri: str | None) -> str | None:
    return uri.removeprefix(ENTITY) if uri and uri.startswith(ENTITY) else None


def position_rows(qids: list[str], **how) -> list[dict]:
    rows = []
    qids = sorted(set(qids))
    for start in range(0, len(qids), PEOPLE_PER_QUERY):
        query = POSITIONS_QUERY % _values(qids[start:start + PEOPLE_PER_QUERY])
        rows += _rows(fetch(SPARQL, {"query": query}, post=True, **how))
    return rows


def place_rows(qids: list[str], **how) -> list[dict]:
    rows = []
    qids = sorted(set(qids))
    for start in range(0, len(qids), PLACES_PER_QUERY):
        query = PLACES_QUERY % _values(qids[start:start + PLACES_PER_QUERY])
        rows += _rows(fetch(SPARQL, {"query": query}, post=True, **how))
    return rows


# ---------------------------------------------------------------- reading

# Positions Wikidata files under something that is not the office's name.
LABEL_FIXES = {
    "Q16147324": "Michigan Secretary of State",     # the entry is the department the secretary runs
}


@dataclass
class Held:
    """One "position held" statement."""
    position: str                   # Wikidata id of the position
    label: str
    start: date | None = None
    end: date | None = None
    replaced: bool = False          # names a successor, so it has ended whether or not an end date is given
    holder: bool = False            # the position's own entry names them as who holds it now
    places: tuple = ()              # what the position, or this statement, says it covers
    districts: tuple = ()           # the seat's district, as Wikidata ids
    district_label: str = ""


def _day(text: str | None, precision: str | None, end: bool = False) -> date | None:
    """A Wikidata time as a date. A year alone is its first day as a start
    and its last as an end; anything vaguer than a year is no date."""
    if not text or int(precision or 11) < 9:
        return None
    try:
        year, month, day = (int(part) for part in text[:10].split("-"))
        if int(precision or 11) == 9:
            return date(year, 12, 31) if end else date(year, 1, 1)
        if int(precision or 11) == 10:
            return date(year, month, calendar.monthrange(year, month)[1] if end else 1)
        return date(year, month, day)
    except ValueError:
        return None


def statements(rows: list[dict]) -> dict[str, list[Held]]:
    """Query rows -> each person's statements. One statement comes back as
    several rows when it has several places or districts."""
    by_statement: dict[str, dict] = {}
    for row in rows:
        if row.get("rank", "").endswith("DeprecatedRank"):
            continue
        entry = by_statement.setdefault(row["st"], {"person": _qid(row["person"]), "position": _qid(row["pos"]),
                                                     "label": row.get("posLabel", ""), "starts": set(), "ends": set(),
                                                     "term_starts": set(), "term_ends": set(),
                                                     "replaced": False, "holder": row.get("holder") == "true", "places": set(), "districts": set(),
                                                     "district_label": ""})
        if start := _day(row.get("start"), row.get("startPrec")):
            entry["starts"].add(start)
        if end := _day(row.get("end"), row.get("endPrec"), end=True):
            entry["ends"].add(end)
        # a seat dated only by the legislature it was held in: "29th Alaska State Legislature"
        if start := _day(row.get("termStart"), None):
            entry["term_starts"].add(start)
        if end := _day(row.get("termEnd"), None, end=True):
            entry["term_ends"].add(end)
        entry["replaced"] |= "replaced" in row
        for name in ("stJur", "posJur"):
            if place := _qid(row.get(name)):
                entry["places"].add(place)
        if district := _qid(row.get("district")):
            entry["districts"].add(district)
            entry["district_label"] = entry["district_label"] or row.get("districtLabel", "")
    people: dict[str, list[Held]] = {}
    for entry in by_statement.values():
        if not entry["person"] or not entry["position"]:
            continue
        people.setdefault(entry["person"], []).append(Held(
            entry["position"], LABEL_FIXES.get(entry["position"], entry["label"]),
            min(entry["starts"] or entry["term_starts"], default=None),
            max(entry["ends"] or entry["term_ends"], default=None),
            entry["replaced"], entry["holder"], tuple(sorted(entry["places"])), tuple(sorted(entry["districts"])),
            entry["district_label"]))
    return people


def places(rows: list[dict]) -> dict[str, str]:
    """Wikidata place -> the state it is in ('MI'), 'US' for the country or
    somewhere in it that no one state contains, 'foreign' for elsewhere."""
    states: dict[str, set] = {}
    countries: dict[str, set] = {}
    for row in rows:
        place = _qid(row["place"])
        if row.get("iso", "").startswith("US-"):
            states.setdefault(place, set()).add(row["iso"][3:])
        if country := _qid(row.get("country")):
            countries.setdefault(place, set()).add(country)
    found = {UNITED_STATES: "US"}
    for place in set(states) | set(countries):
        if place == UNITED_STATES:
            continue
        if len(states.get(place, ())) == 1:
            found[place] = next(iter(states[place]))
        elif not states.get(place) and countries.get(place):
            found[place] = "US" if UNITED_STATES in countries[place] else "foreign"
    return found


# ---------------------------------------------------------------- which positions count

_NAMES = sorted(STATE_NAMES.items(), key=lambda item: -len(item[1]))
_STATE = "|".join(re.escape(name) for _, name in _NAMES) + r"|United States Virgin Islands"
STATE_IN_TEXT = re.compile(rf"\b({_STATE})\b(?!,? D\.?C)", re.I)
CODE_OF = {name.lower(): code for code, name in STATE_NAMES.items()} | {"united states virgin islands": "VI"}
WASHINGTON_DC = re.compile(r"Washington,? D\.?C|District of Columbia", re.I)

# Never an office someone holds for the public, whatever else the name says.
NOT_AN_OFFICE = re.compile(
    r"candidate|nominee|\belect\b|[- ]elect$|designate|\bparty\b|convention|\belectors?\b|electoral college"
    r"|first (lady|gentleman)|second (lady|gentleman)|honorary|national committee|\bcaucus\b|\bwhip\b|leader\b"
    r"|assistant united states attorney|press secretary|spokes|shadow|\bchair(man|woman|person)?\b|\bfellow\b|professor|\bdean\b|chief executive officer|\bboard of (directors|trustees)"
    r"|trustee", re.I)

CONGRESS = {"Q13218630": "us_house", "Q4416090": "us_senate"}
US_HOUSE = re.compile(r"united states (house of representatives|representative)|u\.s\. representative"
                      r"|resident commissioner of puerto rico", re.I)
US_SENATE = re.compile(r"united states senat(e|or)\b|u\.s\. senator", re.I)
GOVERNOR = re.compile(rf"^governor of (?:the )?(?:state of |commonwealth of )?({_STATE})$", re.I)
LOWER_HOUSE = re.compile(r"house of representatives|house of delegates|state assembly|\bassembly$|state representative"
                         r"|assembly ?(member|man|woman)|\bdelegate$", re.I)
UPPER_HOUSE = re.compile(r"\bsenate\b|\bsenator\b", re.I)
WHOLE_LEGISLATURE = re.compile(r"general assembly|legislature|general court|legislative assembly", re.I)
FEDERAL = re.compile(
    r"^(vice )?president of the united states$"
    r"|^united states (deputy |assistant |under )?secretary of|^(deputy |assistant |under )?secretary of the "
    r"(navy|army|air force|treasury|interior)|united states (ambassador|permanent representative|trade representative"
    r"|attorney general|deputy attorney general|solicitor general|attorney\b)|ambassador of the united states"
    r"|^administrator of the |^director of (the )?(central intelligence|national|federal|office of|united states)"
    r"|surgeon general of the united states|treasurer of the united states|white house chief of staff"
    r"|national security advis[eo]r|united states secretary", re.I)
JUDGE = re.compile(r"\b(judge|justice)\b(?! department)", re.I)
LOCAL = re.compile(
    r"\bmayor\b|city council|common council|town council|board of aldermen|\balder(man|woman|person)\b|\bcouncil ?(member|man|woman|or)\b"
    r"|county (executive|commission|judge|supervisor|attorney|clerk|council|board|legislat)|board of supervisors"
    r"|\bsupervisor\b|district attorney|\bstate'?s attorney|commonwealth'?s attorney|prosecut|\bsheriff\b"
    r"|school board|board of education|borough president|public advocate|selectman|freeholder"
    r"|council of the district of columbia", re.I)
STATEWIDE = re.compile(
    r"lieutenant governor|attorney general|secretary of (state|the commonwealth)|treasurer|auditor|comptroller"
    r"|controller|superintendent|commissioner|\bsecretary\b|adjutant general|solicitor general"
    r"|public (service|utilit\w+) commission|corporation commission|railroad commission|board of regents|executive council", re.I)


def state_in(text: str) -> str | None:
    """The one state named in a piece of text, if exactly one is."""
    if WASHINGTON_DC.search(text):
        return "DC"
    named = {CODE_OF[match.lower()] for match in STATE_IN_TEXT.findall(text)}
    return named.pop() if len(named) == 1 else None


USUAL_TITLES = {title.lower(): title for title in (
    "Lieutenant Governor", "Attorney General", "Secretary of State", "Secretary of the Commonwealth",
    "State Treasurer", "State Auditor", "State Comptroller", "State Controller", "Auditor of State",
    "Superintendent of Public Instruction")}


def without_state(label: str) -> str:
    """'Michigan Secretary of State' and 'Secretary of State of Michigan' ->
    'Secretary of State': the page prints the state beside the title."""
    title = re.sub(rf"^(?:the )?(?:{_STATE}) (?:state )?(?=\S)", "", label.strip(), flags=re.I)
    title = re.sub(rf" (?:of|for) (?:the (?:state|commonwealth) of )?(?:{_STATE})$", "", title, flags=re.I)
    title = USUAL_TITLES.get(title.lower(), title)
    return title[:1].upper() + title[1:] if title else label


def classify(label: str, position: str = "") -> tuple[str, str] | None:
    """A position's English name -> (kind of rule, office), or None when it
    is not a public office these rules know. Office is one of office_term's
    kinds; 'other' offices get their title later, once the state is known."""
    text = (label or "").strip()
    if not text or NOT_AN_OFFICE.search(text):
        return None
    if position in CONGRESS:
        return "congress", CONGRESS[position]
    if US_HOUSE.search(text):
        return "congress", "us_house"
    if US_SENATE.search(text):
        return "congress", "us_senate"
    if GOVERNOR.match(text):
        return "state", "governor"
    if FEDERAL.search(text):
        return "federal", "other"
    if re.search(r"lieutenant governor", text, re.I):
        return "state", "other"
    if re.match(r"member of |.*\b(state senator|state representative|assembly ?(member|man|woman))$", text, re.I) \
            and not LOCAL.search(text) and not re.search(r"parliament|congress\b|cabinet|board|commission|committee", text, re.I):
        if WHOLE_LEGISLATURE.search(text) and not (re.search(r"new jersey general assembly", text, re.I)):
            # Nebraska's one chamber is filed as a senate, as its members are senators
            return "state", "state_senate" if re.search(r"nebraska", text, re.I) else "other"
        if UPPER_HOUSE.search(text):
            return "state", "state_senate"
        if LOWER_HOUSE.search(text) or re.search(r"general assembly", text, re.I):
            return "state", "state_house"
        return None
    if LOCAL.search(text):
        return "local", "other"
    if JUDGE.search(text):
        return "judge", "other"
    if STATEWIDE.search(text):
        return "state", "other"
    return None


@dataclass
class Term:
    office: str
    state: str
    start: date
    end: date | None = None
    title: str | None = None
    state_guessed: bool = False     # the state is the one they are running in, for want of a better source


def term_for(held: Held, place_states: dict[str, str], running_in: str | None) -> Term | str:
    """One statement as a term to store, or the reason it is left out."""
    kind = classify(held.label, held.position)
    if kind is None:
        return "not a known public office"
    rule, office = kind
    if held.start is None:
        return "no start date"
    covered = {place_states.get(place) for place in held.places} - {None}
    seats = {place_states.get(place) for place in held.districts} - {None}
    in_states = {code for code in covered if len(code) == 2 and code != "US"}
    guessed = False
    if rule == "congress":
        seat_states = {code for code in seats if code not in ("US", "foreign")}
        state = (seat_states.pop() if len(seat_states) == 1 else None) or state_in(held.district_label) \
            or state_in(held.label)
        if state is None:
            state, guessed = running_in, True
    elif rule == "federal":
        state = "US"
    elif rule == "local":
        if covered == {"foreign"}:
            return "outside the United States"
        state = in_states.pop() if len(in_states) == 1 else None
        if state is None:
            state, guessed = running_in, True
    else:   # a state's own office, or a judge
        if covered == {"foreign"}:
            return "outside the United States"
        state = state_in(held.label) or (in_states.pop() if len(in_states) == 1 else None)
        if state is None and rule == "judge" and re.search(r"united states|u\.s\.|federal", held.label, re.I):
            state = "US"
        if state is None:
            return "state not known"
    if state is None:
        return "state not known"
    title = None
    if office == "other":
        # a city's or the country's office keeps its whole name: "Mayor of Kansas City"
        title = without_state(held.label) if rule in ("state", "judge") else held.label[:1].upper() + held.label[1:]
        if rule == "local":     # "Mayor of South Bend, Indiana": the state is printed beside it
            title = re.sub(rf", (?:{_STATE})$", "", title, flags=re.I)
        if re.match(r"member of the .*(general assembly|legislature|general court|legislative assembly)$", title, re.I):
            title = "State Legislator"
        elif re.fullmatch(r"(auditor|treasurer) general|treasurer|auditor|comptroller|controller", title, re.I):
            title = "State " + title.title()
    return Term(office, state, held.start, held.end, title, guessed)


def terms(held: list[Held], place_states: dict[str, str], running_in: str | None, today: date,
          on_file: frozenset = frozenset()) -> tuple[list[Term], list[tuple[str, str]]]:
    """A person's statements -> the terms to store, and (position name,
    reason) for each statement left out. `on_file` holds the kinds of office
    another source already covers for them: those are not added again."""
    kept: list[tuple[Term, bool, bool]] = []
    left_out: list[tuple[str, str]] = []
    for item in held:
        term = term_for(item, place_states, running_in)
        if isinstance(term, str):
            left_out.append((item.label or item.position, term))
        elif term.office != "other" and term.office in on_file:
            left_out.append((item.label, "already on file from another source"))
        elif term.end is not None and term.end < term.start:
            left_out.append((item.label, "ends before it starts"))
        elif term.start > today:
            left_out.append((item.label, "not begun"))
        else:
            kept.append((term, item.replaced, item.holder))
    # Several statements for one office (a seat in each Congress) are one stretch when they touch.
    joined: list[list] = []
    for term, replaced, holder in sorted(kept, key=lambda item: (item[0].office, item[0].state, item[0].title or "", item[0].start)):
        last = joined[-1] if joined else None
        if last and (last[0].office, last[0].state, last[0].title) == (term.office, term.state, term.title) \
                and (last[0].end is None or term.start <= last[0].end + JOIN_GAP):
            if term.end is None:                    # the later statement says how it stands
                last[0].end, last[1], last[2] = None, replaced, holder
            elif last[0].end is None or term.end > last[0].end:
                last[0].end = term.end
            last[0].state_guessed |= term.state_guessed
        else:
            joined.append([term, replaced, holder])
    out: list[Term] = []
    taken: set[tuple[str, date]] = set()
    for term, replaced, holder in joined:
        label = term.title or term.office
        if term.end is None and replaced:
            left_out.append((label, "ended, but no end date given"))
        elif term.end is None and not holder and term.start < date(today.year - OPEN_TERM_YEARS, today.month, 1):
            left_out.append((label, f"no end date, and began more than {OPEN_TERM_YEARS} years ago"))
        elif (term.office, term.start) in taken:    # the table holds one term per person, office and start date
            left_out.append((label, "starts the same day as another office of theirs"))
        else:
            taken.add((term.office, term.start))
            out.append(term)
    return sorted(out, key=lambda term: term.start), left_out


# ---------------------------------------------------------------- the database

def people(conn: psycopg.Connection) -> list[dict]:
    """Who to look up: everyone in a governor's race, then every other
    candidate no other source has an office for, where an id is on file."""
    return [{"id": row[0], "name": row[1], "wikidata": row[2], "wikipedia": row[3], "state": row[4] or row[5],
             "governor": row[4] is not None, "on_file": frozenset(row[6])}
            for row in conn.execute(
                """
                select p.id, coalesce(p.display_name, p.full_name),
                       (select array_agg(value order by value) from person_external_id e
                         where e.person_id = p.id and e.scheme = 'wikidata'),
                       (select array_agg(value order by value) from person_external_id e
                         where e.person_id = p.id and e.scheme = 'wikipedia'),
                       (select min(r.state) from race_candidate rc join race r on r.id = rc.race_id
                         where rc.person_id = p.id and r.office = 'governor'),
                       (select min(r.state) from race_candidate rc join race r on r.id = rc.race_id
                         where rc.person_id = p.id and r.office <> 'us_president'),
                       array(select distinct t.office from office_term t where t.person_id = p.id and t.source <> %s)
                from person p
                where exists (select 1 from race_candidate rc where rc.person_id = p.id)
                  and exists (select 1 from person_external_id e where e.person_id = p.id
                              and e.scheme = 'wikidata')
                  and (exists (select 1 from race_candidate rc join race r on r.id = rc.race_id
                               where rc.person_id = p.id and r.office = 'governor')
                       or not exists (select 1 from office_term t where t.person_id = p.id and t.source <> %s))
                order by 5 is null, p.id
                """, (SOURCE, SOURCE))]


def save(conn: psycopg.Connection, person_id: int, found: list[Term]) -> int:
    """Replace what Wikidata said about this person before with what it says now."""
    conn.execute("delete from office_term where person_id = %s and source = %s", (person_id, SOURCE))
    added = 0
    for term in found:
        added += conn.execute(
            "insert into office_term (person_id, office, state, title, start_date, end_date, source) "
            "values (%s, %s, %s, %s, %s, %s, %s) on conflict (person_id, office, start_date) do nothing",
            (person_id, term.office, term.state, term.title, term.start, term.end, SOURCE)).rowcount
    return added


def run(conn: psycopg.Connection, refresh: bool = False, limit: int | None = None, today: date | None = None) -> dict:
    today = today or date.today()
    wanted = people(conn)[:limit]
    not_asked: list[str] = []
    try:
        titles = [person["wikipedia"][0] for person in wanted if not person["wikidata"] and person["wikipedia"]]
        from_article = wikidata_ids(titles, not_asked, refresh=refresh)
        # whoever could not be looked up is left as they were, for the next run
        wanted = [person for person in wanted if person["wikidata"] or person["wikipedia"][0] not in not_asked]
        item = {person["id"]: person["wikidata"][0] if person["wikidata"] else from_article.get(person["wikipedia"][0])
                for person in wanted}
        held = statements(position_rows([qid for qid in item.values() if qid], refresh=refresh))
        spots = {place for items in held.values() for one in items for place in (*one.places, *one.districts)}
        place_states = places(place_rows(sorted(spots), refresh=refresh))
    except Blocked as problem:
        return {"ok": False, "blocked": str(problem), "people_to_look_up": len(wanted),
                "note": "nothing was changed; answers already fetched are kept in .cache/wikidata for the next run"}
    gained, added, guessed, undated = [], 0, [], []
    kinds: Counter = Counter()
    unknown: Counter = Counter()
    reasons: Counter = Counter()
    for person in wanted:
        qid = item[person["id"]]
        if not qid:
            continue
        found, left_out = terms(held.get(qid, []), place_states, person["state"], today, person["on_file"])
        count = save(conn, person["id"], found)
        added += count
        if count:
            gained.append(person)
        for term in found:
            kinds[term.title if term.office == "other" else term.office] += 1
            if term.state_guessed:
                guessed.append(f"{person['name']}: {term.title or term.office}, {term.state}")
        for label, reason in left_out:
            reasons[reason] += 1
            if reason == "no start date" or reason.startswith(("no end date", "ended, but")):
                undated.append(f"{person['name']}: {label}")
            if reason == "not a known public office":
                unknown[label] += 1
    conn.execute("insert into pipeline_run (stage, finished_at) values ('offices-held', now())")
    conn.commit()
    blocked = {} if not not_asked else {
        "ok": False,
        "blocked": f"Wikipedia's API stayed busy: {len(not_asked)} people known only by their article were not "
                   "looked up and are unchanged. Run again later; answers already fetched are kept."}
    return {
        **blocked,
        "people_looked_up": len(wanted),
        "in_governor_races": sum(person["governor"] for person in wanted),
        "without_a_wikidata_item": sum(1 for qid in item.values() if not qid),
        "with_any_position_on_wikidata": sum(1 for qid in item.values() if qid in held),
        "people_with_offices": len(gained),
        "governor_candidates_with_offices": sum(person["governor"] for person in gained),
        "terms_stored": added,
        "offices": dict(kinds.most_common()),
        "left_out": dict(reasons.most_common()),
        "positions_not_known_to_the_rules": dict(unknown.most_common(60)),
        "state_taken_from_their_race": guessed,
        "left_out_for_want_of_a_date": sorted(set(undated)),
    }
