"""Reading bills for issues added to the list after the bills were first read.

A bill's first reading (label_bills.py) splits it into provisions and places
it on the issues that existed then. When issues are added, reading every bill
again in full would be wasteful, and would disturb readings that are fine. So
a reader is given only the provisions already written down and only the issues
that are new, and answers with the few that apply.

State bills are read the same way, from their official titles, and from the
legislature's summary in the few states that write one. A title says less than
a summary, so labels from a title alone never count as more than medium confidence, and a reader leaves
out any bill whose title does not say which way it goes.

As with a first reading, each bill is read twice, the second time with every
scale reversed, and only labels both readings give are used. The reader sees
neither the sponsor nor the votes.

    python -m pipeline issues export --dir DIR --parts 8 [--jurisdiction us|states]
    python -m pipeline issues save --dir DIR        checks and saves DIR/answers-*.jsonl
    python -m pipeline issues apply                 replays saved readings into the database
"""

import json
from collections import defaultdict
from hashlib import sha256
from pathlib import Path

import psycopg
import yaml

from engine import bank as bank_module

from . import judgments
from .label_bills import AGREE_WITHIN, ANCHOR_VALUES, CONFIDENCE

FOLDER = judgments.ROOT / "issue_readings"
VERSION = "issue-reading-1"
TITLE_ONLY_MOST = CONFIDENCE["medium"]
SUMMARY_READ = 1800      # characters of a state's own summary a reader is given
CONTESTED = 0.2          # a state bill is read when at least this share voted the other way

GUIDE = """\
You place bills on political issues for a nonpartisan voter guide. A wrong or \
slanted label misrepresents a real person's record, so accuracy and \
even-handedness matter more than coverage. An issue left out costs little; a \
wrong label costs a lot.

Each line of the worksheet is one bill: its id, its title, and its numbered \
provisions (what the bill would do). Work only from that text. Do not use \
anything you remember about who supported the bill, and do not guess.

For each provision, decide whether a vote FOR it clearly bears on any issue \
listed below. Most bear on none: that is the usual answer. When one does, \
choose the position (1 to 5) that best describes someone who supports the \
provision, judged by what it does. A modest step is a 2 or a 4. Keep 1 and 5 \
for provisions that go as far as that position's wording says.

Confidence: high when the text states plainly what is done and it maps \
directly onto the issue; medium when the reading takes one step of inference; \
leave out anything weaker.

Watch for:
- A measure that blocks, repeals or disapproves something: a vote for it is a \
vote against the thing it blocks. Place its supporters accordingly.
- Usual funding, a study, a report, a renaming or a technical fix takes no \
position. Leave it out.
- A title is often a slogan. Trust the provisions over the title. Where a \
bill has only a title, label it only if the title itself says which way the \
bill goes. "Revises provisions relating to elections" says nothing.
- Some summaries are written by the bill's sponsor. Go by what the bill does, and ignore what is said about its benefits or need.
- A topic in common is not enough. The provision must move toward one of the \
five positions.

Answer with one JSON object a line, only for bills with at least one label:
{"bill": "<id>", "labels": [[<provision number>, "<issue id>", <position 1-5>, "high" or "medium"], ...]}

The issues. The numbering of positions is arbitrary and means nothing beyond \
this list.
"""


def rounds() -> dict[str, int]:
    """axis id -> the round it was added in."""
    data = yaml.safe_load((bank_module.DATA / "axes.yaml").read_text())
    return {axis["id"]: axis.get("since", 1) for topic in data["topics"] for axis in topic["axes"]}


def state_issues() -> set[str]:
    data = yaml.safe_load((bank_module.DATA / "axes.yaml").read_text())
    return {axis["id"] for topic in data["topics"] for axis in topic["axes"]
            if set(axis.get("levels", ["federal", "state"])) & {"state", "local"}}


def guide(axis_ids: list[str], flipped: bool) -> str:
    bank = bank_module.load()
    lines = [GUIDE]
    for axis_id in axis_ids:
        axis = bank.axes[axis_id]
        anchors = axis.anchors[::-1] if flipped else axis.anchors
        lines.append(f"\n{axis_id}: {axis.name}")
        lines.extend(f"  {n}. {text}" for n, text in enumerate(anchors, start=1))
    return "\n".join(lines) + "\n"


def _file(key: str) -> Path:
    jurisdiction, session, _ = key.split("/")
    return FOLDER / f"{jurisdiction}-{session}.jsonl"


def load() -> dict[str, dict]:
    found = {}
    for path in sorted(FOLDER.glob("*.jsonl")):
        for line in path.read_text().splitlines():
            if line.strip():
                record = json.loads(line)
                found[record["bill"]] = record
    return found


def _store(records: dict[str, dict]) -> None:
    by_file = defaultdict(list)
    for key in sorted(records):
        by_file[_file(key)].append(json.dumps(records[key], sort_keys=True))
    FOLDER.mkdir(parents=True, exist_ok=True)
    for path, lines in by_file.items():
        path.write_text("\n".join(lines) + "\n")


def mark(texts: list[str]) -> str:
    """Identifies the exact provisions a reading is about."""
    return sha256("\n".join(texts).encode()).hexdigest()[:16]


def federal_bills() -> dict[str, tuple[str, list[str]]]:
    """Bills a first reading found to be about something: key -> (title is filled in later, provisions)."""
    return {key: ("", [p["summary"] for p in record["plain"]["provisions"]])
            for key, record in judgments.load_readings().items() if record["plain"]["kind"] == "focused"}


def state_text(title: str | None, summary: str | None) -> str:
    """What a reader is given for a state bill: the title, then the opening of
    the legislature's summary where it writes one."""
    title, summary = " ".join((title or "").split()), " ".join((summary or "").split())
    if len(summary) > SUMMARY_READ:
        summary = summary[:SUMMARY_READ].rsplit(" ", 1)[0] + " ..."
    return f"{title.rstrip('.')}. {summary}" if summary else title


def state_bills(conn: psycopg.Connection) -> dict[str, tuple[str, list[str]]]:
    """State bills whose passage was contested, and those a governor vetoed. A
    vote nearly everyone cast the same way tells nobody apart."""
    rows = conn.execute(
        "select jurisdiction, session, number, title, summary from bill b where jurisdiction <> 'us' and (exists ("
        "  select 1 from governor_action g where g.bill_id = b.id and g.action = 'vetoed') or exists ("
        "  select 1 from roll_call r where r.bill_id = b.id and r.vote_type in ('passage', 'against') and yeas + nays > 0 and not r.in_committee"
        "  and least(yeas, nays) >= %s * (yeas + nays)))", (CONTESTED,)).fetchall()
    return {judgments.bill_key(j, s, n): ("", [state_text(title, summary)]) for j, s, n, title, summary in rows if title}


def asked_of(key: str) -> int:
    """The last round the bill's first reading covered: none for a state bill."""
    return 1 if key.startswith("us/") else 0


def waiting(conn: psycopg.Connection, jurisdiction: str) -> dict[str, list[str]]:
    saved, newest = load(), max(rounds().values())
    bills = federal_bills() if jurisdiction == "us" else state_bills(conn)
    return {key: texts for key, (_, texts) in bills.items()
            if key not in saved or saved[key]["through"] < newest or saved[key]["on"] != mark(texts)}


def export(conn: psycopg.Connection, folder: Path, parts: int, jurisdiction: str) -> dict:
    folder.mkdir(parents=True, exist_ok=True)
    bills = waiting(conn, jurisdiction)
    first = 1 if jurisdiction == "us" else 0
    allowed = set(rounds()) if jurisdiction == "us" else state_issues()
    issues = [axis for axis, since in rounds().items() if since > first and axis in allowed]
    for name, flipped in (("plain", False), ("flipped", True)):
        (folder / f"guide-{name}.txt").write_text(guide(issues, flipped))
    titles = {judgments.bill_key(j, s, n): t for j, s, n, t in conn.execute(
        "select jurisdiction, session, number, title from bill where title is not null and (jurisdiction = 'us') = %s",
        (jurisdiction == "us",))}
    keys = sorted(bills)
    size = -(-len(keys) // parts) if keys else 0
    for part in range(parts):
        chunk = keys[part * size:(part + 1) * size]
        lines = []
        for key in chunk:
            title = titles.get(key) if jurisdiction == "us" else None
            lines.append(f"{key} | {title or '(title below)'}")
            lines += [f"  {n}. {text}" for n, text in enumerate(bills[key], start=1)]
        (folder / f"bills-{part + 1:02d}.txt").write_text("\n".join(lines) + "\n")
    return {"bills": len(keys), "per_part": size, "issues": len(issues), "folder": str(folder)}


def _answers(path: Path, bills: dict[str, list[str]], problems: list[str]) -> dict[str, list]:
    bank, found = bank_module.load(), {}
    for number, line in enumerate(path.read_text().splitlines(), start=1):
        if not line.strip():
            continue
        where = f"{path.name}:{number}"
        try:
            answer = json.loads(line)
            key, labels = answer["bill"], [list(label) for label in answer["labels"]]
        except (ValueError, KeyError, TypeError) as error:
            problems.append(f"{where}: {error!r}")
            continue
        if key not in bills:
            problems.append(f"{where}: no bill {key} on the worksheet")
            continue
        good = []
        for label in labels:
            if (len(label) == 4 and isinstance(label[0], int) and 1 <= label[0] <= len(bills[key])
                    and label[1] in bank.axes and label[2] in (1, 2, 3, 4, 5) and label[3] in ("high", "medium")):
                good.append(label)
            else:
                problems.append(f"{where}: {key} bad label {label}")
        if good:
            found.setdefault(key, []).extend(good)
    return found


def save(conn: psycopg.Connection, folder: Path, reader: str = "in-session reader") -> dict:
    """Takes a part only when both of its readings are there."""
    newest, records, problems, taken = max(rounds().values()), load(), [], 0
    for sheet in sorted(folder.glob("bills-*.txt")):
        part = sheet.stem.split("-")[1]
        files = {name: folder / f"answers-{name}-{part}.jsonl" for name in ("plain", "flipped")}
        if not all(path.exists() for path in files.values()):
            problems.append(f"part {part}: not both readings are in")
            continue
        bills: dict[str, list[str]] = {}
        for line in sheet.read_text().splitlines():
            if line.startswith("  ") and bills:
                bills[next(reversed(bills))].append(line.strip().partition(". ")[2])
            elif " | " in line:
                bills[line.split(" | ")[0]] = []
        both = {name: _answers(path, bills, problems) for name, path in files.items()}
        for key, texts in bills.items():
            records[key] = {"bill": key, "on": mark(texts), "through": newest, "version": VERSION,
                            "reader": reader, "trial": True,
                            **{name: both[name].get(key, []) for name in both}}
            taken += 1
    _store(records)
    return {"bills": taken, "problems": problems, "applied": apply(conn)}


def agreed(record: dict) -> list[tuple[int, str, float, float, bool]]:
    """(provision, issue, value, confidence, both readings agree) for one bill,
    at most one label an issue: the earliest provision, which is the most central."""
    turned: dict[str, dict[str, tuple[int, float, float]]] = {"plain": {}, "flipped": {}}
    for name, best in turned.items():
        for provision, axis_id, position, confidence in sorted(record[name], key=lambda label: label[0]):
            place = ANCHOR_VALUES[(6 - position if name == "flipped" else position) - 1]
            best.setdefault(axis_id, (provision, place, CONFIDENCE[confidence]))
    result = []
    for axis_id, (provision, value, confidence) in turned["plain"].items():
        other = turned["flipped"].get(axis_id)
        if other and abs(other[1] - value) <= AGREE_WITHIN:
            result.append((provision, axis_id, (value + other[1]) / 2, min(confidence, other[2]), True))
        else:
            result.append((provision, axis_id, value, confidence, False))
    return result


def apply(conn: psycopg.Connection) -> dict:
    """Adds the labels to the bills. Run after the first readings are applied,
    since those rebuild a bill's provisions."""
    counts = {"saved": 0, "labels": 0, "labels_only_one_reading_gave": 0, "bill_not_loaded": 0, "text_changed": 0}
    axes = {row[0] for row in conn.execute("select id from axis")}
    ids = {judgments.bill_key(j, s, n): (bill_id, title, summary) for bill_id, j, s, n, title, summary in conn.execute(
        "select id, jurisdiction, session, number, title, case when jurisdiction <> 'us' then summary end from bill")}
    conn.execute("delete from provision_axis_label where extractor_version like %s", (f"{VERSION}%",))
    for key, record in load().items():
        counts["saved"] += 1
        if key not in ids:
            counts["bill_not_loaded"] += 1
            continue
        labels = [label for label in agreed(record) if label[1] in axes]
        if not labels:
            continue
        bill_id, title, summary = ids[key]
        by_title = not key.startswith("us/") and not summary
        if not key.startswith("us/"):
            text = state_text(title, summary)
            conn.execute("delete from bill_provision where bill_id = %s", (bill_id,))
            conn.execute("insert into bill_provision (bill_id, position, summary, role) "
                         "values (%s, 0, %s, 'main_purpose')", (bill_id, text))
            conn.execute("update bill set label_kind = 'focused', labelled_with = %s where id = %s",
                         (f"{'title only' if by_title else 'state summary'} {VERSION}", bill_id))
        parts = conn.execute("select id, summary from bill_provision where bill_id = %s order by position",
                             (bill_id,)).fetchall()
        if mark([summary for _, summary in parts]) != record["on"]:
            counts["text_changed"] += 1
            continue
        for provision, axis_id, value, confidence, both in labels:
            conn.execute(
                "insert into provision_axis_label (provision_id, axis_id, value, confidence, runs_agree, "
                "extractor_version) values (%s, %s, %s, %s, %s, %s) on conflict (provision_id, axis_id) do nothing",
                (parts[provision - 1][0], axis_id, value, min(confidence, TITLE_ONLY_MOST) if by_title else confidence,
                 both, f"{VERSION} {record['reader']}"))
            counts["labels" if both else "labels_only_one_reading_gave"] += 1
    conn.commit()
    return counts
