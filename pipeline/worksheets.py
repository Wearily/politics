"""Bill readings by hand or by an outside reader, without a model key.

`label-bills` calls a model for each bill. When there is no key, the same
reading can be done by any careful reader working from a worksheet:

    python -m pipeline worksheet export --dir DIR --parts 12 --size 60
        writes DIR/instructions-plain.txt and DIR/instructions-flipped.txt (the
        exact instructions the model gets, with the scales in each order) and
        DIR/part-01.jsonl ...: one bill a line, {"bill", "title", "summary"}

    python -m pipeline worksheet check FILE...
        reads answer files, one bill a line: {"bill", "plain", "flipped"}, each
        reading shaped like label_bills.BillLabel. Says what is wrong; saves nothing.

    python -m pipeline worksheet save FILE...
        checks, then saves the good readings under data/judgments/ as trial
        readings and applies them. A trial reading counts on the site and is
        redone when a real run with a key happens.

Bills are handed out newest vote first, and a bill already read is left out.
"""

import json
from pathlib import Path

import psycopg
from pydantic import ValidationError

from engine import bank as bank_module

from . import issue_readings, judgments, label_bills

SUMMARY_LIMIT = 24000      # characters; the few longer summaries are cut here, and the reading says so


def export(conn: psycopg.Connection, folder: Path, parts: int, size: int) -> dict:
    bank = bank_module.load()
    folder.mkdir(parents=True, exist_ok=True)
    for name, flipped in (("plain", False), ("flipped", True)):
        (folder / f"instructions-{name}.txt").write_text(label_bills.system_prompt(bank, flipped) + "\n")
    saved = judgments.load_readings()
    waiting = [row for row in label_bills.pending(conn, None)
               if judgments.bill_key("us", row[1], row[2]) not in saved]
    handed = 0
    for part in range(parts):
        rows = waiting[part * size:(part + 1) * size]
        if not rows:
            break
        with (folder / f"part-{part + 1:02d}.jsonl").open("w") as out:
            for _, session, number, title, summary in rows:
                out.write(json.dumps({"bill": judgments.bill_key("us", session, number), "title": title,
                                      "summary": summary[:SUMMARY_LIMIT],
                                      **({"cut": True} if len(summary) > SUMMARY_LIMIT else {})}) + "\n")
        handed += len(rows)
    return {"waiting": len(waiting), "handed_out": handed, "folder": str(folder)}


def _read(conn: psycopg.Connection, files: list[Path]) -> tuple[list[dict], list[str]]:
    bank = bank_module.load()
    bills = {judgments.bill_key(j, s, n): (title, summary) for j, s, n, title, summary in conn.execute(
        "select jurisdiction, session, number, title, summary from bill where summary is not null")}
    good, problems = [], []
    for path in files:
        for number, line in enumerate(path.read_text().splitlines(), start=1):
            if not line.strip():
                continue
            where = f"{path.name}:{number}"
            try:
                answer = json.loads(line)
                key = answer["bill"]
                plain = label_bills.BillLabel.model_validate(answer["plain"])
                flipped = label_bills.BillLabel.model_validate(answer["flipped"])
            except (ValueError, KeyError, ValidationError) as error:
                problems.append(f"{where}: {str(error).splitlines()[0]}")
                continue
            if key not in bills:
                problems.append(f"{where}: no bill {key}")
                continue
            unknown = {item.axis_id for reading in (plain, flipped) for part in reading.provisions
                       for item in part.axes if item.axis_id not in bank.axes}
            if unknown:
                problems.append(f"{where}: {key} uses axis ids that do not exist: {sorted(unknown)}")
                continue
            if not plain.provisions or not flipped.provisions:
                problems.append(f"{where}: {key} has a reading with no provisions")
                continue
            title, summary = bills[key]
            result = label_bills.reconcile(plain, flipped, bank)
            good.append({"record": judgments.reading(key, title, summary, plain, flipped, "in-session reader", trial=True),
                         "disagreed": bool(result.disagreements), "where": where, "key": key})
    return good, problems


def check(conn: psycopg.Connection, files: list[Path]) -> dict:
    good, problems = _read(conn, files)
    return {"readings_ok": len(good), "problems": problems,
            # the two readings of a bill should land in the same place once the flipped one is turned back
            "two_readings_disagree": [item["key"] for item in good if item["disagreed"]]}


def save(conn: psycopg.Connection, files: list[Path]) -> dict:
    good, problems = _read(conn, files)
    judgments.save_readings([item["record"] for item in good])
    applied = judgments.apply_readings(conn)
    issue_readings.apply(conn)
    conn.commit()
    return {"saved": len(good), "problems": problems,
            "two_readings_disagree": sum(item["disagreed"] for item in good), "applied": applied}
