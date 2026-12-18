"""Merge two independent readings of candidates' Wikipedia articles into
data/judgments/stated/reported_wikipedia.json and load them. See pilot/README.md.

    python -m tools.merge_reported <folder with out_a_N.json / out_b_N.json> <index.json> [<index.json> ...]

Each index lists {person_id, title}; article text is read from
.cache/wikipages/<person_id>.txt.
"""

import collections
import json
import sys
from datetime import date
from pathlib import Path

from engine import bank as bank_module
from pipeline.db import connect
from pipeline import judgments
from pipeline.stated import agreeing, missing_quotes

PER_AXIS = 2
OUT = judgments.ROOT / "stated" / "reported_wikipedia.json"
NOTE = ("Reported positions for candidates with no voting record in Congress. Each item is a sentence copied "
        "word for word from the candidate's Wikipedia article, found by two independent AI readers inside a "
        "working session who were shown only the article; an item is kept only when both placed the person on "
        "the same scale within one step. These are not the candidate's own words and count for less.")


def main(folder: Path, indexes: list[Path]) -> None:
    bank = bank_module.load()
    index = {entry["person_id"]: entry for path in indexes for entry in json.loads(path.read_text())}
    url = lambda person: "https://en.wikipedia.org/wiki/" + index[person]["title"].replace(" ", "_")
    pages = {url(person): Path(f".cache/wikipages/{person}.txt").read_text() for person in index}

    def read(letter: str) -> list[dict]:
        items = [item for path in sorted(folder.glob(f"out_{letter}_*.json")) for item in json.loads(path.read_text())]
        good = [item for item in items
                if item.get("person_id") in index and item.get("axis_id") in bank.axes
                and item.get("position") in (1, 2, 3, 4, 5) and item.get("confidence") in ("low", "medium", "high")
                and item.get("quote")]
        return [{**item, "url": url(item["person_id"]), "reported": True} for item in good]

    first, second = read("a"), read("b")
    off_page = missing_quotes(first, pages)
    first = [item for item in first if item not in off_page]
    seen: collections.Counter = collections.Counter()
    kept = []
    for item in agreeing(first, second):
        seen[(item["person_id"], item["axis_id"])] += 1
        if seen[(item["person_id"], item["axis_id"])] <= PER_AXIS:
            kept.append(item)
    with connect() as conn:
        key = {person: judgments.person_key(conn, person) for person in {item["person_id"] for item in kept}}
        for person in key:           # the page each quote is on, saved beside it
            judgments.save_page(url(person), f"wiki_{key[person]}.txt", pages[url(person)])
        saved = [{"person": key[item["person_id"]], **{k: v for k, v in item.items() if k != "person_id"}}
                 for item in kept]
        OUT.write_text(json.dumps({"note": NOTE, "fetched_on": date.today().isoformat(), "items": saved,
                                   "read_but_not_scored": []}, indent=1) + "\n")
        loaded = judgments.apply_stated(conn)
    print({"reader_one": len(first) + len(off_page), "reader_two": len(second), "quotes_not_on_page": len(off_page),
           "kept": len(kept), **loaded})


if __name__ == "__main__":
    main(Path(sys.argv[1]), [Path(arg) for arg in sys.argv[2:]])
