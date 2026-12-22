"""Bills that became another bill after a vote.

H.R. 1191 passed the House in 2015 as a bill about volunteer firefighters.
The Senate then put the Iran Nuclear Agreement Review Act in its place, and
that is the only title and summary its file leads with. A House vote from
before the swap was not about Iran. For each such vote this keeps the title
the chamber passed and the summary of that time, and says whether the text
was in substance another bill; if so nobody's position is taken from it.

Titles, dates and summaries come from GovInfo's bill files. Safe to re-run.
"""

import json
import re
import xml.etree.ElementTree as ET
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import psycopg

from .bills import strip_html
from .vote_context import AT_ONCE, ROUTINE, _bill_file, _headings_at, normal, versions_of

SHARED = 0.2                  # of today's sections already in the earlier text: below this it is another bill
# Words that say nothing about the subject, so sharing one does not make two titles one bill.
EMPTY_WORDS = {word[:5] for word in (
    "the of act a an and for to in on by with from fiscal year years american america united states national federal department "
    "improvement improving extension further reauthorization authorization protection protecting program development").split()}


def words(title: str) -> set[str]:
    found = re.findall(r"[a-z0-9]+", (title or "").lower())
    return {w[:5] for w in found if w[:5] not in EMPTY_WORDS and not re.fullmatch(r"(19|20)\d\d", w)}


def spells(title: str, short: str) -> bool:
    """Whether the short name is the other's initials: 'PFAS Act' and
    'Protecting Firefighters from Adverse Substances Act'."""
    for initials in re.findall(r"\b[A-Z]{3,}\b", short):
        letters = iter(word[0].upper() for word in re.findall(r"[A-Za-z]+", title))
        if all(letter in letters for letter in initials):
            return True
    return False


def another_name(then: list[str], now: str) -> bool:
    """No word in common between any title it had and the one it has."""
    if "for reconciliation" in now.lower():      # a budget bill loses its name on the way, not its subject
        return True
    return bool(then) and not any(
        title == now or words(title) & words(now) or spells(title, now) or spells(now, title) for title in then)


def another_text(then: list[str] | None, now: list[str] | None) -> bool:
    """Whether little of today's text was in the earlier one, by section
    heading. When either cannot be read, the change of name decides."""
    old = {normal(h) for h in then or [] if not ROUTINE.match(normal(h))}
    new = {normal(h) for h in now or [] if not ROUTINE.match(normal(h))}
    return not old or not new or len(old & new) / len(new) < SHARED


def titles(bill: ET.Element, stage: str) -> list[str]:
    """Its short titles at a stage: 'Passed House', 'Introduced'. The one for the whole bill comes first."""
    found = [item for item in bill.findall("titles/item")
             if re.fullmatch(rf"Short Titles?(\(s\))? as {stage}", item.findtext("titleType") or "")]
    return list(dict.fromkeys(item.findtext("title") for item in found if item.findtext("title")))


def best(names: list[str]) -> str:
    """The full name rather than its initials ('SKILLS Act')."""
    return max(names, key=lambda name: (not re.match(r"[A-Z]{4,}", name), len(name) <= 120, len(name)))


def summary_then(bill: ET.Element, held: date) -> str | None:
    found = [s for s in bill.findall("summaries/summary") + bill.findall("summaries/billSummaries/item")
             if (s.findtext("actionDate") or "9")[:10] <= held.isoformat()]
    last = max(found, key=lambda s: s.findtext("actionDate"), default=None)
    text = strip_html(last.findtext("text") or last.findtext("cdata/text")) if last is not None else None
    return re.sub(r"^\(This measure has not been amended[^)]*\)\s*", "", text) if text else None


def run(conn: psycopg.Connection, since_congress: int = 113, read: Callable = _headings_at) -> dict:
    archives: dict = {}
    found = []                                    # (table, key, the record, url then, url now)
    first = conn.execute(
        """
        select b.id, b.number, b.title, rc.session, rc.chamber, min(rc.held_on)
        from roll_call rc join bill b on b.id = rc.bill_id
        where rc.chamber in ('us_house', 'us_senate') and b.jurisdiction = 'us' and rc.session::int >= %s
          and rc.vote_type = 'passage' and rc.question !~* '(concur|conference|objections)'
        group by 1, 2, 3, 4, 5
        """, (since_congress,)).fetchall()
    for bill_id, number, now, congress, chamber, held in first:
        bill = _bill_file(archives, congress, number)
        names = titles(bill, "Passed House" if chamber == "us_house" else "Passed Senate") if bill is not None else []
        if not names or not another_name(names, now):
            continue
        versions = versions_of(bill)
        before = [v for v in versions if v["on"] <= held]
        found.append(("vote", (bill_id, chamber, held), {"title": best(names), "summary": summary_then(bill, held), "budget": "for reconciliation" in now.lower()},
                      before[-1]["url"] if before else None, versions[-1]["url"] if versions else None))
    for bill_id, number, now, congress in conn.execute(
            "select distinct b.id, b.number, b.title, b.session from bill b join bill_sponsor s on s.bill_id = b.id "
            "where b.jurisdiction = 'us' and b.session::int >= %s "
            "and exists (select 1 from roll_call rc where rc.bill_id = b.id)", (since_congress,)).fetchall():
        bill = _bill_file(archives, congress, number)
        names = titles(bill, "Introduced") if bill is not None else []
        if names and another_name(names, now):
            versions = versions_of(bill)
            found.append(("bill", bill_id, {"title": best(names), "budget": "for reconciliation" in now.lower()},
                          versions[0]["url"] if versions else None, versions[-1]["url"] if versions else None))

    with ThreadPoolExecutor(AT_ONCE) as pool:
        wanted = sorted({url for *_, then, now in found for url in (then, now) if url})
        texts = dict(zip(wanted, pool.map(read, wanted)))
    conn.execute("update roll_call set as_voted = null where as_voted is not null")
    conn.execute("update bill set as_introduced = null where as_introduced is not null")
    counts = {"votes_under_another_title": 0, "of_them_another_bill": 0, "introduced_as_another_bill": 0}
    for table, key, record, then, now in found:
        # The same document twice means the later text is not in the file: the name decides.
        record["different"] = not record.pop("budget") and (then == now or another_text(texts.get(then), texts.get(now)))
        if table == "vote":
            updated = conn.execute("update roll_call set as_voted = %s where bill_id = %s and chamber = %s and held_on <= %s",
                                   (json.dumps(record), *key)).rowcount
            counts["votes_under_another_title"] += updated
            counts["of_them_another_bill"] += updated * record["different"]
        else:
            conn.execute("update bill set as_introduced = %s where id = %s", (json.dumps(record), key))
            counts["introduced_as_another_bill"] += record["different"]
    conn.commit()
    return counts
