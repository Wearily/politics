# 1. How candidate positions are built

This is the part of the back end that turns votes, bills and campaign text into
the numbers shown on a race page. It runs offline, on a schedule, and writes to
the database. Nothing here runs while a visitor is waiting.

## 1.1 The axis system

Everything else depends on this list, so it is built first and versioned.

**Topic**: `id`, name, icon, display order. About 12-15.

**Axis**: one real disagreement inside a topic. About 50-60 in total.

| Field | Purpose |
|---|---|
| `name` | Short label, e.g. "Border enforcement level" |
| `pole_a`, `pole_b` | Each end described in the words its own supporters use |
| `anchors` | One sentence each for the values -1, -0.5, 0, +0.5, +1. The model scores against these, so two runs give the same number |
| `version` | Bumped whenever wording changes. Positions store the version they were scored under |

Rules for the list:

- **Which pole is positive is random per axis.** Plus never means "left" or
  "right". This stops a hidden left-right scale from forming in the data or in
  the model's head.
- An axis must be answerable by an ordinary person in one question.
- An axis must separate real candidates. After the first scoring run, any axis
  where almost every candidate lands in the same place is dropped, and any two
  axes in a topic that move together almost perfectly are merged.

How it gets written: a first draft generated from party platforms and
long-running public survey question sets (ANES, Pew, CES), then edited by hand,
then reviewed by one reader from each side for loaded wording.

**Emphasis** is tracked separately from position. For each candidate and topic:
the share of their campaign site and press material devoted to it. It is cheap
to compute and powers a "talks about most" row. It does not affect the match in
the first version.

## 1.2 Data model

People and races:

| Table | Holds |
|---|---|
| `person` | One row per human. Name, photo, birth year, external IDs (FEC, Bioguide, Wikidata, Open States) |
| `office_term` | Offices a person has held, with dates. Decides which record sources apply |
| `race` | A seat in a cycle |
| `contest` | One stage of a race, with its date and method (plurality, runoff, ranked choice, top-two, top-four) |
| `candidacy` | A person in a contest: party, status, ballot order, result |

Raw material:

| Table | Holds |
|---|---|
| `source_document` | Anything fetched: URL, fetch date, publication date, content hash, raw text |
| `passage` | A 200-400 word chunk of a document, with its embedding |
| `bill` | Title, official summary, sponsors, subjects |
| `roll_call` | One vote event: chamber, date, bill, question, type, totals |
| `vote_cast` | One person's vote in one roll call |
| `bill_axis_label` | What a yes vote on this bill means for an axis: direction, strength, confidence |

Derived:

| Table | Holds |
|---|---|
| `evidence` | One scored item: person, axis, kind (`record` or `stated`), value, weight inputs, exact quote, source, date, extractor version |
| `position` | Person, axis, kind → value, confidence, spread, evidence count, axis version |
| `review_item` | Anything a human needs to look at, with the reason |

`evidence` is the center of the design. Every number on the site is a function
of evidence rows, and every evidence row points at a source. Positions can be
thrown away and rebuilt from evidence at any time.

## 1.3 Pipeline stages

Each stage is a command that can be re-run safely. It skips work whose inputs
have not changed (by content hash) and records the version of the prompt and
code that produced each row.

### A. Roster

Built (`python -m pipeline roster`):

1. Create each race and its contests from `data/elections/us-senate-2026.yaml`, which also
   holds each state's rules (runoff thresholds, top-four, ranked choice).
2. Load every 2026 Senate filer in those states from the FEC's bulk candidate
   file, with money raised and spent from the FEC's summary file. A filer who
   has raised or spent $5,000, the FEC's own bar for being a candidate, is
   marked active.
3. **Match identities.** Filers whose FEC id appears in the
   congress-legislators data are matched exactly and receive their other
   identifiers and every term they have served. A filer whose name and state
   fit someone who served, but whose FEC id is new, becomes a suggestion in
   the review queue and is never matched automatically. A wrong match here
   attaches one person's votes to another, so this is the one stage where
   review is required rather than sampled.
4. Filers in the same race with the same name are flagged as possible
   duplicates for review.

5. **Dates** (`python -m pipeline calendar`): primary, runoff and general
   dates from the FEC's official calendar, which is also checked against the
   rules in the race file. Where the calendar lists a date that does not apply to the
   Senate race, the race file says so with its source and the date is left
   out (Louisiana's December 12 was the U.S. House general, per the state's
   own calendar). No disagreements remain.
6. **Details** (`python -m pipeline enrich`): everyday names, portraits and
   websites from Wikidata, looked up by FEC id. When Wikidata ties a filer's
   FEC id to the same member of Congress a name match suggested, two
   independent sources agree and the match is applied.
7. **Review** (`python -m pipeline review list`): remaining suggestions wait
   for a person to approve or reject them.

Two corrections the roster makes on its own, both from FEC files:

- A candidate whose campaign committee was later turned into a PAC drops out
  of the FEC's candidate money summary. Their totals are taken from that
  committee instead, when the FEC links it to them and the committee's own
  registration names them.
- Two registrations in one race with the same name, party and non-zero money
  totals share a committee and are merged into one person. Anything short of
  that stays in the review queue.

Not built yet:

- **Who was on a ballot.** Filing with the FEC is not the same as appearing on
  a ballot. Confirming that, and attaching each person to the contests they
  ran in with their results, needs state results data.
- **Details for most challengers.** Wikidata knows the FEC id of only about a
  quarter of active candidates. The rest still show their legal name and have
  no photo or website; they need a second source.
- Second source, built: Wikipedia's page for each race (`pipeline/wikipedia.py`).
  The name on the ballot becomes the display name (208 people), and the
  campaign websites listed at the foot of each page are stored (108 people,
  government sites left out). These are the sites the stated-position stage
  will read.

### B. Collect

- **Federal votes** (built: `python -m pipeline votes`): every House and
  Senate roll call since 2013 from Voteview, for each chamber and Congress in
  which a rostered person served. Stored per roll call: the question, its
  type, totals, the split by party and a link to the official Senate or House
  page. Stored per person: how they voted and whether they broke with their
  party. Voteview's ideology scores are kept alongside as an outside check.
- **Bills** (built: `python -m pipeline bills`): from GovInfo's bill status
  files, the title, official summary and subject areas of every bill that had
  a roll call, plus every bill a rostered person sponsored or cosponsored.
- **Governors' signatures and vetoes** (built, `pipeline/governors.py`): read
  from the last line of each state bill's history, and only where that line
  says so outright. A signature counts for less than a yes vote, because
  governors sign most of what reaches them; a veto counts as a full no vote.
- **Sponsorships** (built, with bills): bills a person sponsored or
  cosponsored. This is a cleaner signal than votes, because nobody cosponsors
  a bill by accident.
- **State votes**: Open States for candidates who were state legislators.
- **Campaign site**: find the URL (Wikidata, FEC filings, search), ask the
  Internet Archive for the snapshot closest before the contest date, crawl
  within the domain two levels deep, strip menus and footers to plain text.
- **Later**: debate transcripts, interviews, press releases. Same downstream
  path, just more documents.

### C. Chunk and embed

Split documents into passages, embed each one, store in pgvector. Embed each
axis description too.

### D. Score stated positions

For each passage:

1. **Route**: find the handful of axes whose descriptions are closest to the
   passage. Below a similarity floor the passage is ignored (biography,
   donation asks).
2. **Redact**: replace the candidate's name, party, state and opponents' names
   with placeholders.
3. **Score**: one model call with the passage and the routed axes' anchors.
   For each axis it returns: applies or not, a value on the anchored scale, the
   exact quote it relied on, how specific the statement is (a concrete
   commitment versus a values statement), and a confidence.
4. **Verify**: the quote must appear word for word in the passage. If not, the
   item is discarded. This is checked by code, not by the model.

### E. Label bills and score record

A vote is not a yes or no on one idea. Bills bundle things together, and people
vote against bills they mostly like. So a vote is read in three layers: what
was in the bill, what kind of vote it was, and why the person says they voted
that way.

**Layer 1: what was in the bill.** Bills are labeled by provision, not as a
whole.

1. Split the bill into its main provisions, using the sections of the official
   summary.
2. For each provision the model returns the axes it bears on, where a yes sits
   on each scale, and its **role**: the bill's main purpose, a major part, or
   a side provision riding along.
3. **Label twice**, with the pole order flipped the second time. If the two
   runs disagree the bill goes to review and is not used until resolved.
4. A vote on the bill counts toward an axis in proportion to that provision's
   role. Main purpose counts fully, a major part counts less, a rider counts
   almost nothing. A package with no main purpose (an omnibus) produces no
   scored evidence, but still appears in the person's vote history.

**Layer 2: what kind of vote it was.** Stored per roll call (`roll_call`
gains these fields):

| Field | Why it matters |
|---|---|
| Type: amendment, final passage, cloture, nomination, procedural | An amendment vote is usually about one thing, so it is the most precise evidence. Procedural votes and nominations are not scored in the first version |
| What the alternative was | A vote for a narrower substitute reads differently from a vote for the only option |
| Must-pass or not | Votes on funding deadlines and similar say little about any provision |
| Split by party, and whether the person broke with their party | A break from party is strong evidence; a party-line vote is ordinary evidence |
| Outcome and margin | Context for the page |

**Layer 3: the person's stated reason.** Floor statements (Congressional
Record) and press releases from around the vote date are searched for an
explanation of that vote. If one is found, with a verified quote, it sets the
**reading** of the vote:

| Reading | Counts toward the axis? |
|---|---|
| Supported it | Yes, on the bill's side |
| Opposed it on substance | Yes, on the opposite side |
| Opposed it as not going far enough | Yes, on the bill's side and beyond |
| Opposed it over an unrelated provision | No. Shown, not scored |
| Opposed it over process or cost | No. Shown, not scored |
| No explanation found | Default reading from layers 1 and 2, at reduced weight for a no |

Each vote or sponsorship then becomes an evidence row:

| Action | Evidence |
|---|---|
| Sponsored | Provision values, full weight |
| Cosponsored | Provision values, high weight |
| Voted yes | Provision values, weighted by role and vote type |
| Voted no | According to the reading above |
| Absent or present | Nothing |

When a no vote with no explanation contradicts the same person's sponsorships
on that axis, it is flagged for review rather than averaged in.

**What the visitor sees.** Every vote in an evidence list opens a context
card: what the bill did (from the official summary), what else was packaged
with it, the type of vote, the party split, and the person's own explanation
if there is one. Votes that were shown but not scored say so and say why.

**Built so far** (`python -m pipeline label-bills --limit N`, then
`python -m pipeline score-record`):

- Layer 1 for bills that had a passage vote and have an official summary. Each
  bill is read twice with the pole order flipped; only labels where both runs
  agree are kept, and disagreements go to the review queue. The command prints
  what the run cost.
- Layer 2 weights: passage 1.0, cloture 0.5, and 1.5 times for a break from
  party. Only bills labeled as focused are scored.
- Evidence rows for sponsorships, cosponsorships, and yes and no votes, then
  record positions through the aggregation in stage F.

Amendments: what each voted amendment was for and who offered it are loaded
from the bill files and linked to the roll call (3,146 of 3,229 amendment
votes). They are shown as vote context but not yet labeled or scored.

Not built yet: layer 3 (the person's stated reason), labeling amendment
votes, and the flag for a no vote that
contradicts the person's own sponsorships. No labeling run has happened yet,
because it needs an AI model key. The model call sits behind one small layer
(`pipeline/model.py`) that works with an OpenAI or an Anthropic key; each label
records which model produced it.

### F. Aggregate into positions

Built in `engine/aggregate.py`, with gap detection (stage G).

For one person, one axis, one kind:

```
weight_i  = confidence_i × type_i × recency_i × specificity_i
value     = Σ weight_i × value_i  /  Σ weight_i
spread    = weighted standard deviation of value_i
confidence = 1 − exp(−Σ weight_i / c)
```

- `recency` halves every 6 years for record and every 2 years for stated, so a
  current platform outweighs an old one.
- The value is **not** pulled toward the middle when evidence is thin. Thin
  evidence lowers confidence instead. Pulling toward zero would make
  little-known candidates look moderate, which is a bias.
- Below a minimum total weight there is no position, and the site says so.
- High spread sets a "mixed record" flag.
- If evidence from the last two years sits far from older evidence, a
  "shifted" flag is set with both dates.

### G. Gap detection

A gap is flagged on an axis when record and stated differ by at least 0.5 and
both have confidence of at least 0.5. The flag stores the strongest evidence
item on each side so the page can show them next to each other.

### H. Plain-language labels

The short text on a candidate page ("Supports expanding legal immigration") is
**looked up from the axis anchors by value**, not written fresh by a model for
each candidate. Two candidates at the same value get the same words. This
keeps the site consistent and free of generated filler.

### I. Quality control

- Quote check (stage D) and double labeling (stage E) run on everything.
- A random sample of evidence goes to `review_item` after every run, weighted
  toward votes.
- Per-party error rates from review are tracked over time.
- Every position change is logged with the evidence that caused it.

## 1.4 Running it

Plain Python commands and a jobs table in Postgres, triggered on a schedule. No
workflow platform is needed at this size. Model calls use batch mode and cached
prompts, since nothing is urgent. A full 2026 Senate run is a few thousand bill
labels and tens of thousands of passages; as a rough estimate that is in the
low hundreds of dollars, to be confirmed on a small sample first.

## 1.5 Requirements

- Every evidence row has a working source link and, for text, a verified quote.
- Rebuilding from raw documents gives the same positions.
- No candidate name or party reaches the scoring model.
- A candidate with no evidence on an axis has no position on it. Never a guess.
- Hand-check accuracy of at least 95%, with no meaningful difference by party.
