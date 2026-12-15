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

`evidence` is the centre of the design. Every number on the site is a function
of evidence rows, and every evidence row points at a source. Positions can be
thrown away and rebuilt from evidence at any time.

## 1.3 Pipeline stages

Each stage is a command that can be re-run safely. It skips work whose inputs
have not changed (by content hash) and records the version of the prompt and
code that produced each row.

### A. Roster

1. Pull every 2026 Senate candidate from the FEC API.
2. Keep those who appeared on a ballot, using state results.
3. Build contests per state from the election calendar and each state's rules.
4. **Match identities** across FEC, Bioguide, Wikidata and Open States: exact
   name and state first, then fuzzy name match, then a model tie-break on bio
   facts. Anything below a confidence bar goes to review. A wrong match here
   attaches one person's votes to another, so this is the one stage where
   review is required rather than sampled.

### B. Collect

- **Federal votes**: Senate roll-call XML and House clerk XML for every term
  the person served.
- **Sponsorships**: bills a person sponsored or cosponsored. This is a cleaner
  signal than votes, because nobody cosponsors a bill by accident.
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

For each bill that had a substantive vote or a sponsorship:

1. Classify the roll call: final passage, amendment, cloture, nomination,
   procedural. Procedural votes and nominations are dropped in the first
   version.
2. The model reads the official summary and returns, for each relevant axis,
   where a yes vote sits on the scale and how strongly.
3. **Label twice**, with the pole order flipped the second time. If the two
   runs disagree the bill goes to review and is not used until resolved.
4. Bills that touch many axes at once (omnibus and large spending packages)
   are dropped: a vote on them says little about any one issue.

Then each vote or sponsorship becomes an evidence row:

| Action | Evidence |
|---|---|
| Sponsored | Bill's value, full weight |
| Cosponsored | Bill's value, high weight |
| Voted yes | Bill's value, normal weight |
| Voted no | Opposite side of the bill's value, reduced weight |
| Absent or present | Nothing |

A no vote is weaker evidence because it can mean "this does not go far
enough". When a no vote contradicts the same person's sponsorships on that
axis, it is flagged rather than averaged in.

### F. Aggregate into positions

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

- Quote check (stage D) and double labelling (stage E) run on everything.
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
