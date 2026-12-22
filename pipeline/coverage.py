"""How much is on file for each office, and whether an update lost any of it.

    python -m pipeline coverage

The counts are written beside the site's data on every publish, so the next
update has something to compare with and the site can say what is missing.
"""

import psycopg

MAX_LOSS = 0.10          # an update that loses more than a tenth of any one fact is not believed
WORTH_COUNTING = 30      # below this many, one correction can look like a collapse

FACTS = {
    "photo": "p.photo_url is not null",
    "age": "p.birth_date is not null",
    "website": "coalesce(p.campaign_website, p.website) is not null",
    "campaign_website": "p.campaign_website is not null",
    "work": "p.occupations is not null",
    "past_offices": "exists (select 1 from office_term t where t.person_id = p.id)",
    "positions": "exists (select 1 from position s where s.person_id = p.id)",
    "money": "exists (select 1 from finance_summary f where f.person_id = p.id)",
}


def measure(conn: psycopg.Connection) -> dict[str, dict[str, int]]:
    """{group: {"people": n, fact: how many of them have it}} for candidates
    still running, by office, and for sitting state legislators."""
    counts = ", ".join(f"count(*) filter (where {test})" for test in FACTS.values())
    groups = {
        "running": "select r.office, p.id from race_candidate rc join race r on r.id = rc.race_id "
                   "join person p on p.id = rc.person_id where rc.is_active group by 1, 2",
        "sitting": "select 'sitting_' || t.office, t.person_id from office_term t "
                   "where t.is_current and t.source = 'open_states' group by 1, 2"}
    found = {}
    for sql in groups.values():
        for group, people, *have in conn.execute(
                f"select g.name, count(*), {counts} from ({sql}) g(name, id) join person p on p.id = g.id group by 1 order by 1"):
            found[group] = {"people": people, **dict(zip(FACTS, have))}
    return found


def changes(before: dict, now: dict) -> dict[str, str]:
    """What an update changed: {"us_house photo": "729 -> 801"}."""
    return {f"{group} {fact}": f"{before.get(group, {}).get(fact, 0)} -> {count}"
            for group, facts in now.items() for fact, count in facts.items()
            if before.get(group, {}).get(fact, 0) != count}


def losses(before: dict, now: dict) -> list[str]:
    return [f"{group}: {fact.replace('_', ' ')} fell from {count} to {now.get(group, {}).get(fact, 0)}"
            for group, facts in before.items() for fact, count in facts.items()
            if count >= WORTH_COUNTING and now.get(group, {}).get(fact, 0) < count * (1 - MAX_LOSS)]
