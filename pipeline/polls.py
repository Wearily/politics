"""Opinion polls for each contest, read from the polling tables on Wikipedia's
page for the race. Every row there cites the poll itself, and that link is
kept, so each number can be traced to the pollster.

Three things are stored and shown, and kept apart:
  each poll        who asked, when, how many people, which voters, the margin
                   of error, who paid if a party or campaign did, the numbers
  outside averages what named poll trackers said, with a link to each
  this site's own  a plain average worked out by one stated rule (see average())

Nothing here predicts anything. After an election the last average is set
beside the result, so a reader can see how far off the polls were.

    python -m pipeline polls
"""

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

import psycopg

from . import wikipedia

MONTHS = {name: number for number, name in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
     "november", "december"], start=1)}
MONTHS.update({name[:3]: number for name, number in list(MONTHS.items())})
DASHES = {"sdash", "snd", "ndash", "dash", "spaced ndash", "mdash", "en dash", "n/a", "na", "tba"}
WINDOW_DAYS = 21            # polls that finished this close to the day count towards the average


# ---------------------------------------------------------------- wiki tables

def _strip_templates(text: str, notes: list[str]) -> str:
    """Remove templates from the inside out. Footnotes are collected, since a
    footnote is where a table says who paid for a poll."""
    pattern = re.compile(r"\{\{([^{}]*)\}\}")
    while True:
        match = pattern.search(text)
        if match is None:
            return text
        body = match.group(1)
        name, _, rest = body.partition("|")
        name = name.strip().lower()
        if name in DASHES:
            new = "–"
        elif name in ("nbsp", "spaces", "space"):
            new = " "
        elif name in ("nowrap", "nobr", "small", "abbr", "sort", "center"):
            new = rest.split("|")[-1] if name == "sort" else rest.split("|")[0]
        elif name.startswith(("efn", "notetag", "refn")):
            note = re.sub(r"^(name|group)\s*=[^|]*\|?", "", rest).strip()
            if note:
                notes.append(note)
            new = ""
        else:
            new = ""
        text = text[:match.start()] + new + text[match.end():]


def _clean(cell: str) -> str:
    cell = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", cell)
    cell = re.sub(r"\[https?://\S+\s+([^\]]*)\]", r"\1", cell)
    cell = re.sub(r"<br\s*/?>", " ", cell)
    cell = re.sub(r"<[^>]+>", "", cell).replace("'''", "").replace("''", "").replace("&nbsp;", " ")
    return re.sub(r"\s+", " ", cell).strip()


@dataclass
class Cell:
    text: str
    url: str | None = None           # first link cited in the cell
    notes: list[str] = field(default_factory=list)


def _cell(raw: str, header: bool) -> tuple[Cell, int, int]:
    """One cell and how many rows and columns it covers."""
    url = None
    def take(match):
        nonlocal url
        link = re.search(r"https?://[^\s|\]}<\"]+", match.group(0))
        url = url or (link and link.group(0))
        return ""
    raw = re.sub(r"<ref[^>]*/>|<ref.*?</ref>", take, raw, flags=re.S)
    notes: list[str] = []
    raw = _strip_templates(raw, notes)
    attrs, content = "", raw
    bar = re.match(r"^((?:[^|\[\]]|\[\[[^\]]*\]\])*?)\|(?!\|)(.*)$", raw, re.S)
    if bar and ("=" in bar.group(1) or not bar.group(1).strip()):
        attrs, content = bar.group(1), bar.group(2)
    span = lambda key: int((re.search(key + r"\s*=\s*\"?(\d+)", attrs) or [0, 1])[1])
    return Cell(_clean(content), url, [_clean(n) for n in notes]), span("rowspan"), span("colspan")


def tables(wikitext: str) -> list[tuple[int, list[list[Cell]], list[list[Cell]]]]:
    """Every wiki table as (position, header rows, body rows), with cells that
    span rows or columns repeated so each row has one cell per column."""
    found = []
    for match in re.finditer(r"^\{\|.*?^\|\}", wikitext, re.S | re.M):
        rows, carry = [], {}
        for chunk in re.split(r"^\|-.*$", match.group(0)[2:-2], flags=re.M)[0:]:
            lines, current = [], None
            for line in chunk.split("\n"):
                if line.startswith(("!", "|")) and not line.startswith("|+"):
                    marker = line[0]
                    for part in re.split(r"\|\||!!", line[1:]) if "{{" not in line and "[[" not in line else [line[1:]]:
                        current = [marker, part]
                        lines.append(current)
                elif current is not None:
                    current[1] += "\n" + line
            if not lines:
                continue
            row, is_header, column = [], all(marker == "!" for marker, _ in lines), 0
            cells = [_cell(text, marker == "!") for marker, text in lines]
            index = 0
            while index < len(cells) or column in carry:
                if column in carry:
                    cell, left = carry[column]
                    row.append(cell)
                    carry[column] = (cell, left - 1)
                    if left - 1 <= 0:
                        del carry[column]
                    column += 1
                    continue
                cell, rowspan, colspan = cells[index]
                index += 1
                for _ in range(colspan):
                    row.append(cell)
                    if rowspan > 1:
                        carry[column] = (cell, rowspan - 1)
                    column += 1
            rows.append((is_header, row))
        head = [row for is_header, row in rows if is_header]
        body = [row for is_header, row in rows if not is_header]
        if head and body:
            found.append((match.start(), head, body))
    return found


# ---------------------------------------------------------------- one poll

def parse_dates(text: str) -> tuple[date, date] | None:
    """'October 27–30, 2026', 'October 31 – November 2, 2026',
    'December 29, 2025 – January 3, 2026' -> (first day, last day)."""
    text = re.sub(r"^(through|until|up to)\s+", "", text.strip().lower())
    parts = re.split(r"\s*[–—-]\s*", text)
    if not 1 <= len(parts) <= 2:
        return None
    read = lambda part: re.match(r"^(?:([a-z]+)\.?\s+)?(\d{1,2})(?:,?\s+(\d{4}))?$", part.strip())
    last = read(parts[-1])
    if not last or not last.group(3) or (last.group(1) or "") not in MONTHS and len(parts) == 1:
        return None
    first = read(parts[0]) if len(parts) == 2 else last
    if not first:
        return None
    end_month = MONTHS.get(last.group(1) or first.group(1) or "")
    start_month = MONTHS.get(first.group(1) or "") or end_month
    if not end_month or not start_month:
        return None
    end_year = int(last.group(3))
    start_year = int(first.group(3)) if first.group(3) else (end_year - 1 if start_month > end_month else end_year)
    try:
        return date(start_year, start_month, int(first.group(2))), date(end_year, end_month, int(last.group(2)))
    except ValueError:
        return None


def _percent(text: str) -> float | None:
    match = re.match(r"^\s*(\d{1,2}(?:\.\d+)?)\s*%?", text)
    return float(match.group(1)) if match else None


@dataclass
class Poll:
    kind: str                         # 'poll' or 'average' (an outside tracker's average)
    pollster: str
    partisan: str | None              # 'R' or 'D' when the table marks the poll as done for that side
    sponsor: str | None               # who paid, when a footnote says
    start: date | None
    end: date
    sample: int | None
    population: str | None            # LV likely voters, RV registered voters, A adults
    margin_of_error: float | None
    values: dict[str, float]          # column name -> percent
    undecided: float | None
    url: str | None


def _column(headers: list[str], *words: str) -> int | None:
    return next((i for i, h in enumerate(headers) if any(w in h.lower() for w in words)), None)


def read_table(head: list[list[Cell]], body: list[list[Cell]]) -> tuple[list[str], list[Poll]] | None:
    """Polls from one table, with the names of its candidate columns; None if
    it is not a table of polls."""
    headers = [cell.text for cell in head[-1]] if len(head[-1]) >= max(len(r) for r in head) else [c.text for c in head[0]]
    source = _column(headers, "poll source", "source of poll", "pollster")
    dates = _column(headers, "administered", "date")
    if source is None or dates is None:
        return None
    kind = "average" if "aggregat" in headers[source].lower() else "poll"
    sample, error = _column(headers, "sample"), _column(headers, "margin of error", "margin of error".replace(" ", ""))
    error = error if error is not None else next((i for i, h in enumerate(headers) if h.lower().startswith("margin") and "error" in h.lower()), None)
    undecided = _column(headers, "undecided")
    skip = {source, dates, sample, error, undecided, _column(headers, "updated")}
    names = {i: h.strip() for i, h in enumerate(headers)
             if i not in skip and h and not re.match(r"^(other|margin|lead|undecided|spread|result)", h.lower())}
    if len(names) < 2 or any("round" in name.lower() for name in names.values()):     # ranked-choice rounds: not read yet
        return None
    polls = []
    for row in body:
        if len(row) != len(headers):
            continue
        when = parse_dates(row[dates].text)
        values = {name: value for i, name in names.items() if (value := _percent(row[i].text)) is not None}
        if when is None or len(values) < 2:
            continue
        who = row[source].text
        side = re.search(r"\((R|D)\)\s*$", who)
        notes = [n for n in row[source].notes if re.search(r"sponsor|conducted for|commissioned|paid for|on behalf|internal", n, re.I)]
        size = re.match(r"^\s*([\d,]+)\s*(?:\(([A-Za-z]+)\))?", row[sample].text) if sample is not None else None
        polls.append(Poll(
            kind, re.sub(r"\s*\((R|D)\)\s*$", "", who).strip(), side and side.group(1), notes[0] if notes else None,
            when[0], when[1], int(size.group(1).replace(",", "")) if size and size.group(1).replace(",", "") else None,
            size.group(2).upper() if size and size.group(2) else None,
            _percent(re.sub(r"^[^\d]*", "", row[error].text)) if error is not None else None,
            values, _percent(row[undecided].text) if undecided is not None else None, row[source].url))
    return (list(names.values()), polls) if polls else None


INTERNAL = re.compile(r"campaign|committee|\bPAC\b|party|caucus|supports|opposes|republican|democrat|"
                      r"for (u\.?s\.? )?senate|candidate", re.I)


def internal(sponsor: str | None) -> bool:
    """Whether a poll was paid for by a side in the race (a campaign, a party
    or a group backing one), going by the table's own footnote."""
    return bool(sponsor and INTERNAL.search(sponsor))


# ---------------------------------------------------------------- average

def average(polls: list[dict], on: date, window_days: int = WINDOW_DAYS, independent_only: bool = False) -> dict | None:
    """This site's average on a given day, by one fixed rule: take every poll
    that finished in the `window_days` before that day, leave out polls paid
    for by a side in the race, keep only each pollster's latest (likely voters
    over registered voters when both were published), and take the plain mean
    for each candidate. No weighting and no adjustment.

    With independent_only, pollsters that the source marks as tied to a party
    are left out as well.

    `polls` are dicts with pollster, end, partisan, sponsor, population and
    values {person id: percent}."""
    recent = [p for p in polls if on - timedelta(days=window_days) <= p["end"] <= on
              and not internal(p["sponsor"]) and not (independent_only and p["partisan"])]
    rank = {"LV": 0, "RV": 1}
    latest: dict[str, dict] = {}
    for poll in sorted(recent, key=lambda p: (p["end"], -rank.get(p["population"], 2))):
        latest[poll["pollster"]] = poll
    used = list(latest.values())
    if not used:
        return None
    people = set.intersection(*(set(p["values"]) for p in used))
    if len(people) < 2:
        return None
    return {"polls": len(used), "from": min(p["end"] for p in used), "to": max(p["end"] for p in used),
            "values": {person: round(sum(p["values"][person] for p in used) / len(used), 1) for person in people}}


# ---------------------------------------------------------------- load

def run(conn: psycopg.Connection, cycle: int = 2026) -> dict:
    report = {"races_with_polls": 0, "polls": 0, "outside_averages": 0, "tables_skipped_no_ballot_match": 0}
    conn.execute("delete from poll where contest_id in (select c.id from contest c join race r on r.id = c.race_id where r.cycle = %s)", (cycle,))
    # Statewide races with a page of their own. House polls sit on a shared state page and are not read yet.
    for race_id, state, special, office in conn.execute(
            "select id, state, is_special, office from race where cycle = %s and office in ('us_senate', 'governor') "
            "order by office desc, state", (cycle,)).fetchall():
        title = wikipedia.page_title(state, special, cycle, office)
        text = wikipedia.fetch(title)
        if not text:
            continue
        people = conn.execute(
            "select p.id, coalesce(p.first_name, ''), p.last_name, "
            "case when rc.party_code = 'DFL' then 'DEM' else rc.party_code end from race_candidate rc "
            "join person p on p.id = rc.person_id where rc.race_id = %s", (race_id,)).fetchall()
        contests = {(stage, party): contest_id for contest_id, stage, party in conn.execute(
            "select id, stage, party from contest where race_id = %s", (race_id,))}
        on_ballot = {contest_id: {row[0] for row in conn.execute(
            "select person_id from candidacy where contest_id = %s", (contest_id,))} for contest_id in contests.values()}
        leaders = {contest_id: {row[0] for row in conn.execute(
            "select person_id from candidacy where contest_id = %s order by votes desc nulls last limit 2", (contest_id,))}
            for contest_id in contests.values()}
        headings = [(m.start(), len(m.group(1)), wikipedia.plain(m.group(2)))
                    for m in re.finditer(r"^(==+)\s*(.*?)\s*=+\s*$", text, re.M)]
        chosen: dict[tuple[int, str], tuple[list[str], list[Poll], dict[str, int]]] = {}
        for position, head, body in tables(text):
            read = read_table(head, body)
            if read is None:
                continue
            names, polls = read
            path: dict[int, str] = {}
            for start, level, words in headings:
                if start > position:
                    break
                path = {k: v for k, v in path.items() if k < level} | {level: words}
            key = wikipedia.classify(wikipedia.Box([path[k] for k in sorted(path) if "poll" not in path[k].lower()], "", None))
            if key is None or key not in contests:
                continue
            contest_id = contests[key]
            sides = {"R": "Republican", "D": "Democratic"}
            lines = []
            for name in names:
                side = re.search(r"\(([A-Z])\)\s*$", name)
                bare = re.sub(r"\s*\([^)]*\)\s*$", "", name)
                lines.append((name, wikipedia.Line(bare, sides.get(side.group(1), "") if side else "", 0, False)))
            by_bare = wikipedia.match_people([line for _, line in lines], people, key[1])
            matched = {name: by_bare[line.name] for name, line in lines if line.name in by_bare}
            # A table of a match-up that never happened leaves out one of the two who finished
            # first. People who were polled but left the race before the vote are not stored.
            matched = {name: person for name, person in matched.items() if person in on_ballot[contest_id]}
            if len(matched) < 2 or not leaders[contest_id] <= set(matched.values()):
                report["tables_skipped_no_ballot_match"] += 1
                continue
            slot = (contest_id, polls[0].kind)
            if slot not in chosen or len(polls) > len(chosen[slot][1]):
                chosen[slot] = (names, polls, matched)
        for (contest_id, kind), (names, polls, matched) in chosen.items():
            for poll in polls:
                poll_id = conn.execute(
                    "insert into poll (contest_id, kind, pollster, partisan, sponsor, start_date, end_date, sample_size, "
                    "population, margin_of_error, undecided, source_url, source_page) "
                    "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id",
                    (contest_id, kind, poll.pollster, poll.partisan, poll.sponsor, poll.start, poll.end, poll.sample,
                     poll.population, poll.margin_of_error, poll.undecided, poll.url, wikipedia.page_url(title))).fetchone()[0]
                for name, value in poll.values.items():
                    if name not in matched:          # a minor candidate this project does not track
                        continue
                    conn.execute("insert into poll_value (poll_id, person_id, percent) values (%s, %s, %s)",
                                 (poll_id, matched[name], value))
                report["polls" if kind == "poll" else "outside_averages"] += 1
        report["races_with_polls"] += bool(chosen)
    conn.commit()
    return report


# ---------------------------------------------------------------- for the site

TREND_STEP_DAYS = 7
TREND_MIN_POLLS = 3          # with fewer, a line through them would mostly show one pollster


def for_race(conn: psycopg.Connection, race_id: int) -> dict:
    """Everything the site shows about polls in a race, keyed like ballots
    ("general:", "primary:REP")."""
    names = dict(conn.execute(
        "select p.id, coalesce(p.display_name, p.full_name) from person p join race_candidate rc "
        "on rc.person_id = p.id where rc.race_id = %s", (race_id,)).fetchall())
    out = {}
    for contest_id, stage, party, held in conn.execute(
            "select id, stage, party, held_on from contest where race_id = %s "
            "order by array_position(array['primary', 'primary_runoff', 'general', 'general_runoff'], stage), "
            "party nulls first", (race_id,)).fetchall():
        rows = conn.execute(
            """
            select pl.id, pl.kind, pl.pollster, pl.partisan, pl.sponsor, pl.start_date, pl.end_date, pl.sample_size,
                   pl.population, pl.margin_of_error, pl.undecided, pl.source_url,
                   (select json_object_agg(person_id, percent) from poll_value where poll_id = pl.id)
            from poll pl where pl.contest_id = %s order by pl.end_date desc, pl.pollster, pl.id
            """, (contest_id,)).fetchall()
        if not rows:
            continue
        keys = ("id", "kind", "pollster", "partisan", "sponsor", "start", "end", "sample", "population", "moe",
                "undecided", "url", "values")
        every = []
        for row in rows:
            item = dict(zip(keys, row))
            item["values"] = {int(person): float(value) for person, value in (item["values"] or {}).items()}
            for number in ("moe", "undecided"):
                item[number] = float(item[number]) if item[number] is not None else None
            every.append(item)
        surveys = [p for p in every if p["kind"] == "poll"]
        result = {person: float(share) * 100 for person, share in conn.execute(
            "select person_id, vote_share from candidacy where contest_id = %s and vote_share is not null "
            "order by votes desc", (contest_id,))}
        # Whoever was polled most often, in the order they finished.
        counted: dict[int, int] = {}
        for poll in surveys:
            for person in poll["values"]:
                counted[person] = counted.get(person, 0) + 1
        order = sorted(counted, key=lambda person: (-result.get(person, -1), -counted[person]))
        last_day = held or max(p["end"] for p in every)
        final = average(surveys, last_day) if surveys else None
        independent = average(surveys, last_day, independent_only=True) if surveys else None
        trend = []
        if surveys:
            day = last_day
            first = min(p["end"] for p in surveys)
            while day >= first:
                point = average(surveys, day)
                if point and point["polls"] >= TREND_MIN_POLLS:
                    trend.append({"date": day.isoformat(), "values": point["values"], "polls": point["polls"]})
                day -= timedelta(days=TREND_STEP_DAYS)
            trend.reverse()
        miss = None
        if final and len(result) >= 2:
            top, second = list(result)[:2]
            if top in final["values"] and second in final["values"]:
                polled = final["values"][top] - final["values"][second]
                actual = result[top] - result[second]
                miss = {"winner": top, "runner_up": second, "polled_margin": round(polled, 1),
                        "actual_margin": round(actual, 1), "difference": round(actual - polled, 1)}
        show = lambda p: {**{k: p[k] for k in ("pollster", "partisan", "sponsor", "sample", "population", "moe",
                                               "undecided", "url", "values")},
                          "start": p["start"] and p["start"].isoformat(), "end": p["end"].isoformat(),
                          "paid_by_a_side": internal(p["sponsor"])}
        tidy = lambda a: a and {**a, "from": a["from"].isoformat(), "to": a["to"].isoformat()}
        out[f"{stage}:{party or ''}"] = {
            "held": held and held.isoformat(),
            "candidates": [{"id": person, "name": names.get(person, "")} for person in order],
            "polls": [show(p) for p in surveys],
            "trackers": [show(p) for p in every if p["kind"] == "average"],
            "average": tidy(final), "average_independent": tidy(independent),
            "trend": trend,
            "result": {person: round(share, 1) for person, share in result.items() if person in counted},
            "miss": miss,
        }
    return out
