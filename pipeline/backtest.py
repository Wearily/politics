"""Back test, part 1: do the record positions agree with an independent measure?

Voteview's NOMINATE score places every member of Congress on a line from their
whole voting record, with no reading of what any bill says. Our positions come
from reading bills. If our reading is sound, members who are far apart on
NOMINATE should also be far apart on our axes.

Two checks, neither of which needs us to call any axis "left" or "right":

- Per axis: how strongly the axis tracks NOMINATE, in either direction. An
  axis near zero is either a real cross-cutting issue (trade, surveillance)
  or a badly labelled one, so those are listed for a person to look at.
- Overall: across pairs of members, do distances in our positions rise with
  distances on NOMINATE?

    python -m pipeline backtest
"""

from itertools import combinations
from statistics import mean

import psycopg

MIN_MEMBERS = 8               # an axis needs this many members to be judged
MIN_CONFIDENCE = 0.5
MIN_SHARED_AXES = 5           # a pair needs this many axes in common


def correlation(xs: list[float], ys: list[float]) -> float | None:
    """Pearson's r, or None when it cannot be computed."""
    if len(xs) < 3:
        return None
    mx, my = mean(xs), mean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx == 0 or syy == 0:
        return None
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sxx * syy) ** 0.5


def axis_agreement(positions: dict[int, dict[str, float]], outside: dict[int, float]) -> dict[str, dict]:
    """axis id -> {"members": n, "r": correlation with the outside score}."""
    by_axis: dict[str, list[tuple[float, float]]] = {}
    for person, axes in positions.items():
        if person in outside:
            for axis_id, value in axes.items():
                by_axis.setdefault(axis_id, []).append((value, outside[person]))
    report = {}
    for axis_id, pairs in sorted(by_axis.items()):
        if len(pairs) >= MIN_MEMBERS:
            r = correlation([a for a, _ in pairs], [b for _, b in pairs])
            report[axis_id] = {"members": len(pairs), "r": None if r is None else round(r, 3)}
    return report


def distance_agreement(positions: dict[int, dict[str, float]], outside: dict[int, float]) -> dict:
    """Correlation, across pairs of members, between how far apart they are on
    our axes (mean absolute difference over shared axes) and on the outside score."""
    ours, theirs = [], []
    for a, b in combinations(sorted(set(positions) & set(outside)), 2):
        shared = set(positions[a]) & set(positions[b])
        if len(shared) >= MIN_SHARED_AXES:
            ours.append(mean(abs(positions[a][x] - positions[b][x]) for x in shared))
            theirs.append(abs(outside[a] - outside[b]))
    r = correlation(ours, theirs)
    return {"pairs": len(ours), "r": None if r is None else round(r, 3)}


def run(conn: psycopg.Connection) -> dict:
    positions: dict[int, dict[str, float]] = {}
    for person_id, axis_id, value in conn.execute(
            "select person_id, axis_id, value from position where kind = 'record' and confidence >= %s",
            (MIN_CONFIDENCE,)):
        positions.setdefault(person_id, {})[axis_id] = float(value)
    # each member's most recent first-dimension score
    outside = {person_id: float(value) for person_id, value in conn.execute(
        "select distinct on (person_id) person_id, value from external_score "
        "where source = 'voteview' and measure = 'nominate_dim1' order by person_id, period desc")}
    if not positions:
        return {"status": "no record positions yet: run label-bills and score-record first",
                "members_with_outside_score": len(outside)}
    axes = axis_agreement(positions, outside)
    judged = [a for a in axes.values() if a["r"] is not None]
    return {
        "members_compared": len(set(positions) & set(outside)),
        "distance_agreement": distance_agreement(positions, outside),
        "axes_judged": len(judged),
        "axes_tracking_strongly": sum(abs(a["r"]) >= 0.7 for a in judged),
        "axes_to_look_at": {axis: a for axis, a in axes.items() if a["r"] is None or abs(a["r"]) < 0.3},
        "by_axis": axes,
    }
