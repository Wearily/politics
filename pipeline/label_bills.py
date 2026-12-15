"""Stage E, layer 1: what was in each bill.

For each bill, a model reads the official summary, splits the bill into its
main provisions, and says which axes a vote for each provision bears on and
where a supporter of it sits. See docs/1-candidate-positions.md, stage E.

Every bill is labelled twice. The second run sees each axis with its two
sides swapped and its positions listed in reverse, so a label that depends on
which side happened to be listed first does not survive. Only labels the two
runs agree on are used; disagreements go to the review queue.

The model never sees who sponsored a bill or how anyone voted.
"""

import json
from dataclasses import dataclass
from typing import Literal

import anthropic
import psycopg
from pydantic import BaseModel

from engine import bank as bank_module
from engine.bank import Bank

MODEL = "claude-opus-5-5"
EXTRACTOR_VERSION = "bill-label-1"
ANCHOR_VALUES = (-1.0, -0.5, 0.0, 0.5, 1.0)
CONFIDENCE = {"low": 0.4, "medium": 0.7, "high": 0.95}
AGREE_WITHIN = 0.5

# Dollars per million tokens, for the cost report only.
PRICE_INPUT, PRICE_OUTPUT, PRICE_CACHE_READ, PRICE_CACHE_WRITE = 4.0, 20.0, 0.4, 5.0

INSTRUCTIONS = """\
You label bills from the United States Congress for a nonpartisan voter guide. \
The guide compares what politicians have done with what voters believe, so a \
wrong or slanted label misrepresents a real person's record. Accuracy and \
even-handedness matter more than coverage: an axis left unlabelled costs \
little, a wrong label costs a lot.

You are given a bill's title and its official summary, written by the \
nonpartisan Congressional Research Service. Work only from that text. You are \
not told who sponsored the bill or who voted for it, and you should not guess: \
label what the bill does, not what its supporters are assumed to believe.

What to produce

1. Split the bill into its main provisions: the distinct things it would do. \
A focused bill usually has one to three. Describe each in one plain sentence \
that stays close to the summary's own wording.

2. Give each provision a role:
   - main_purpose: what the bill exists to do. A bill has at most a few.
   - major_part: a substantial part that is not the reason the bill exists.
   - rider: a side provision travelling with the bill.

3. Say what kind of bill it is:
   - focused: it has a clear main purpose.
   - package: it bundles several unrelated major parts with no single \
purpose, such as an omnibus spending bill or a year-end package. Voting on a \
package says little about any one issue, so getting this right matters.
   - not_policy: naming a building, a commemoration, an internal rule of \
Congress, or anything else that takes no side on a policy question.

4. For each provision, list the axes below that a vote FOR the provision \
clearly bears on. Most provisions bear on one or two axes, and many on none. \
For each, choose the position (1 to 5) that best describes someone who \
supports this provision, judged by what the provision does. A modest step is \
a 2 or a 4, not a 1 or a 5: keep the end positions for provisions that go as \
far as the description of that position says.

5. Give each axis label a confidence:
   - high: the summary states plainly what the provision does and it maps \
directly onto the axis.
   - medium: the mapping is a reasonable reading but takes a step of inference.
   - low: you are unsure. Prefer leaving the axis out over a low label.

Things to watch for

- Some measures exist to block or repeal something, such as a resolution \
disapproving an agency rule. A vote for such a measure is a vote against the \
thing it blocks. Label the position of someone who supports the measure.
- Funding a program at its usual level is not a position on the program. \
Label spending provisions only where they clearly raise, cut or redirect.
- A bill's title is often a slogan. Trust the summary over the title.
- If the summary is too thin to tell what a provision does, label no axes.

The axes

Each axis is one disagreement, with five positions running from one side to \
the other. The numbering is arbitrary and carries no meaning beyond this list.
"""


class AxisLabel(BaseModel):
    axis_id: str
    position: Literal[1, 2, 3, 4, 5]
    confidence: Literal["low", "medium", "high"]


class Provision(BaseModel):
    summary: str
    role: Literal["main_purpose", "major_part", "rider"]
    axes: list[AxisLabel]


class BillLabel(BaseModel):
    kind: Literal["focused", "package", "not_policy"]
    provisions: list[Provision]


def system_prompt(bank: Bank, flipped: bool) -> str:
    """The instructions plus the axis list. With flipped=True every axis is
    shown with its positions in reverse order, so position 1 is side b."""
    lines = [INSTRUCTIONS]
    for topic_id, topic_name in bank.topics.items():
        lines.append(f"\n## {topic_name}")
        for axis_id in bank.axes_in(topic_id):
            axis = bank.axes[axis_id]
            anchors = axis.anchors[::-1] if flipped else axis.anchors
            lines.append(f"\n{axis_id}: {axis.name}")
            lines.extend(f"  {number}. {text}" for number, text in enumerate(anchors, start=1))
    return "\n".join(lines)


def user_prompt(title: str | None, summary: str) -> str:
    return f"Title: {title or '(none)'}\n\nOfficial summary:\n{summary}"


@dataclass(frozen=True)
class Label:
    """One axis label, back on the real -1..+1 scale."""
    provision: int
    axis_id: str
    value: float
    confidence: float


def to_labels(result: BillLabel, bank: Bank, flipped: bool) -> list[Label]:
    """Convert a model answer to real axis values, undoing the flip and
    dropping any axis id the model made up."""
    labels = []
    for index, provision in enumerate(result.provisions):
        for item in provision.axes:
            if item.axis_id not in bank.axes:
                continue
            position = 6 - item.position if flipped else item.position
            labels.append(Label(index, item.axis_id, ANCHOR_VALUES[position - 1],
                                CONFIDENCE[item.confidence]))
    return labels


ROLE_RANK = {"main_purpose": 2, "major_part": 1, "rider": 0}


def strongest_by_axis(result: BillLabel, labels: list[Label]) -> dict[str, Label]:
    """For comparing two runs that may have split the bill differently: each
    axis's label from the most central provision that mentions it."""
    best: dict[str, Label] = {}
    for label in labels:
        current = best.get(label.axis_id)
        rank = ROLE_RANK[result.provisions[label.provision].role]
        if current is None or rank > ROLE_RANK[result.provisions[current.provision].role]:
            best[label.axis_id] = label
    return best


@dataclass(frozen=True)
class Reconciled:
    kind: str
    provisions: list[Provision]              # from the first run
    labels: list[tuple[Label, bool]]         # first-run labels, value averaged where the runs agree
    disagreements: list[str]


def reconcile(first: BillLabel, second: BillLabel, bank: Bank) -> Reconciled:
    """Compare the plain run with the flipped run."""
    first_labels = to_labels(first, bank, flipped=False)
    other = strongest_by_axis(second, to_labels(second, bank, flipped=True))
    problems = []
    if first.kind != second.kind:
        problems.append(f"kind: {first.kind} vs {second.kind}")

    labels = []
    for label in first_labels:
        match = other.get(label.axis_id)
        if match is None:
            problems.append(f"{label.axis_id}: only in the first run")
            labels.append((label, False))
        elif abs(match.value - label.value) > AGREE_WITHIN:
            problems.append(f"{label.axis_id}: {label.value:+.1f} vs {match.value:+.1f}")
            labels.append((label, False))
        else:
            merged = Label(label.provision, label.axis_id, (label.value + match.value) / 2,
                           min(label.confidence, match.confidence))
            labels.append((merged, True))
    for axis_id in sorted(set(other) - {label.axis_id for label in first_labels}):
        problems.append(f"{axis_id}: only in the second run")

    kind = first.kind if first.kind == second.kind else "package"   # when in doubt, do not score
    return Reconciled(kind, first.provisions, labels, problems)


class Usage:
    """Running token totals, for the cost report."""

    def __init__(self) -> None:
        self.input = self.output = self.cache_read = self.cache_write = self.calls = 0

    def add(self, usage) -> None:
        self.calls += 1
        self.input += usage.input_tokens or 0
        self.output += usage.output_tokens or 0
        self.cache_read += usage.cache_read_input_tokens or 0
        self.cache_write += usage.cache_creation_input_tokens or 0

    @property
    def dollars(self) -> float:
        return (self.input * PRICE_INPUT + self.output * PRICE_OUTPUT
                + self.cache_read * PRICE_CACHE_READ + self.cache_write * PRICE_CACHE_WRITE) / 1e6


def ask(client: anthropic.Anthropic, bank: Bank, title: str | None, summary: str,
        flipped: bool, usage: Usage) -> BillLabel | None:
    """One labelling call. Returns None if the model declined or ran out of room."""
    response = client.messages.parse(
        model=MODEL,
        max_tokens=16000,
        # the instructions and axis list are identical for every bill, so cache them
        system=[{"type": "text", "text": system_prompt(bank, flipped),
                 "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": user_prompt(title, summary)}],
        output_format=BillLabel,
    )
    usage.add(response.usage)
    if response.stop_reason in ("refusal", "max_tokens"):
        return None
    return response.parsed_output


def store(conn: psycopg.Connection, bill_id: int, result: Reconciled) -> None:
    conn.execute("delete from bill_provision where bill_id = %s", (bill_id,))
    provision_ids = []
    for position, provision in enumerate(result.provisions):
        provision_ids.append(conn.execute(
            "insert into bill_provision (bill_id, position, summary, role) values (%s, %s, %s, %s) "
            "returning id", (bill_id, position, provision.summary, provision.role)).fetchone()[0])
    for label, agreed in result.labels:
        conn.execute(
            "insert into provision_axis_label (provision_id, axis_id, value, confidence, runs_agree, "
            "extractor_version) values (%s, %s, %s, %s, %s, %s) "
            "on conflict (provision_id, axis_id) do nothing",
            (provision_ids[label.provision], label.axis_id, label.value, label.confidence,
             agreed, EXTRACTOR_VERSION))
    conn.execute(
        "update bill set label_kind = %s, labelled_with = %s where id = %s",
        (result.kind, EXTRACTOR_VERSION, bill_id))
    if result.disagreements:
        conn.execute(
            "insert into review_item (kind, subject, reason) values ('label_disagreement', %s, %s) "
            "on conflict do nothing",
            (json.dumps({"bill_id": bill_id}), "; ".join(result.disagreements)[:1000]))


def pending(conn: psycopg.Connection, limit: int | None) -> list[tuple]:
    """Bills with a summary and a final-passage vote, not yet labelled by this
    version. Most recent first, since recent votes carry the most weight."""
    return conn.execute(
        """
        select b.id, b.session, b.number, b.title, b.summary
        from bill b
        where b.summary is not null and b.labelled_with is distinct from %s
          and exists (select 1 from roll_call rc where rc.bill_id = b.id and rc.vote_type = 'passage')
        order by (select max(rc.held_on) from roll_call rc where rc.bill_id = b.id) desc
        limit %s
        """, (EXTRACTOR_VERSION, limit)).fetchall()


def run(conn: psycopg.Connection, limit: int | None = 10,
        client: anthropic.Anthropic | None = None) -> dict:
    client = client or anthropic.Anthropic()
    bank = bank_module.load()
    usage = Usage()
    done = skipped = disagreed = 0
    kinds: dict[str, int] = {}
    for bill_id, session, number, title, summary in pending(conn, limit):
        first = ask(client, bank, title, summary, flipped=False, usage=usage)
        second = ask(client, bank, title, summary, flipped=True, usage=usage)
        if first is None or second is None:
            skipped += 1
            continue
        result = reconcile(first, second, bank)
        store(conn, bill_id, result)
        conn.commit()
        done += 1
        disagreed += bool(result.disagreements)
        kinds[result.kind] = kinds.get(result.kind, 0) + 1
    remaining = len(pending(conn, None))
    return {
        "bills_labelled": done, "skipped": skipped, "with_disagreements": disagreed, "kinds": kinds,
        "calls": usage.calls, "cost_dollars": round(usage.dollars, 2),
        "cost_per_bill": round(usage.dollars / done, 3) if done else None,
        "tokens": {"input": usage.input, "cache_read": usage.cache_read,
                   "cache_write": usage.cache_write, "output": usage.output},
        "bills_remaining": remaining,
    }
