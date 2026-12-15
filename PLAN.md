# Plan: candidate-matching site, proven on the 2026 Senate races

## What it is

A nonpartisan site where a person takes a short adaptive quiz, then sees how
closely each candidate in a race matches their own beliefs, topic by topic.
Candidate positions come from what they have done (votes, actions in office)
and what they say (campaign site, interviews), shown separately, with a flag
where the two disagree. Pages are numbers, icons and photos, not walls of text.
Every position links to the evidence behind it.

## Decisions made so far

| Question | Decision |
|---|---|
| First scope | Back test and proof of concept on all 2026 US Senate races (33 regular seats plus the Ohio and Florida specials), including primaries |
| Votes vs. stated positions | Show both per topic and flag the gap. Matching uses the record where one exists |
| Quiz | A general base quiz that builds a political profile, plus a short separate quiz per race. Adaptive: deeper only on the issues the person cares about |
| Match display | One overall match % per candidate, weighted by the person's priorities, with a per-topic breakdown |
| Funding | Free, public data sources only for now. Paid live feeds wait |
| Stack | Next.js front end, Python pipeline, Postgres with pgvector, Claude API for extraction |

## The core idea: belief vectors

The obvious approach, embedding everything a candidate has said and comparing
it to an embedding of the user, does not work: text embeddings measure what a
passage is *about*, not which *side* it takes. Two opposite statements on
immigration sit close together.

So the vector is built from defined axes instead:

- **Topics** (about 12-15): economy and taxes, healthcare, immigration,
  abortion, guns, climate and energy, education, foreign policy, criminal
  justice, civil liberties, tech and AI, democracy and elections, and so on.
- **Axes** (3-6 per topic, about 50-60 in total). Each axis is one real
  disagreement with two poles, each described in the words its own supporters
  would use. Example for immigration: enforcement level, legal immigration
  volume, status for people already here, asylum rules.
- **A position** on an axis is a number from -1 to +1, plus a confidence and
  the list of evidence items that produced it.

A candidate has two vectors over these axes: **record** and **stated**. A user
has one vector from the quiz plus an importance weight per topic. Text
embeddings are still used, but only to find and sort evidence onto the right
axis, not to score agreement.

**Match score.** Per topic: one minus the confidence-weighted distance between
user and candidate across that topic's axes. Overall: the average of topic
scores weighted by the user's stated importance. Axes where the candidate has
no evidence are left out rather than guessed, and the page says how much of the
match is covered ("based on 9 of 12 topics").

**Say-do gap.** Where record and stated positions on an axis differ by more
than a threshold, and both have reasonable confidence, the topic gets a gap
marker that opens to the two pieces of evidence side by side.

## Candidate data pipeline

Everything below is free. The pipeline is automated; people only spot-check.

| Need | Source |
|---|---|
| Who ran, in which race and stage | FEC API candidate filings, state election offices, Wikidata |
| Identity, bio, prior offices | `unitedstates/congress-legislators`, Wikidata |
| Photos | `unitedstates/images` for members, Wikimedia Commons for others (license checked per image) |
| Senate and House votes | Senate.gov roll-call XML, Congress.gov API, Voteview |
| Bills (text, summaries, sponsors) | Congress.gov API |
| State-legislature records for challengers | Open States API, LegiScan free tier |
| Stated positions | Campaign websites, crawled. For the back test, Internet Archive snapshots dated before each election |
| Interviews and debates | Press releases, debate transcripts, video captions (later phase) |
| Results | State election offices, MIT Election Lab, OpenElections |
| Outside checks | Voteview ideology scores, interest-group scorecards from both sides |

Steps:

1. **Collect** raw documents and votes into storage, each with source URL and
   date.
2. **Sort** each passage or vote onto the axes it bears on (embeddings narrow
   the candidates, the model confirms).
3. **Extract** a stance for each evidence item: axis, direction, strength, a
   direct quote, and a confidence. For votes, the model labels what a yes vote
   on that bill means for each axis; procedural votes and giant omnibus bills
   are down-weighted or dropped.
4. **Aggregate** into record and stated vectors, weighting recent and
   high-confidence evidence more.
5. **Publish** with evidence attached. Anything without a citable source is not
   shown.

Candidates who have never held office get no record vector. Their page says
"No voting record" plainly instead of filling the space with guesses, and
their match is labelled as based on stated positions only.

**Bias controls.** Extraction runs with the candidate's name and party removed
from the text. Axis poles are written by both-sides review. Error rates are
measured per party in the back test and must be similar before launch.

## Quiz

- An item bank where each question is a concrete tradeoff tied to one or more
  axes. Questions are worded in both directions so agreeing with everything
  does not lean one way.
- **Base quiz**: the same for everyone and independent of any race. About 12
  core questions, one per topic, then the person picks the topics that matter
  most and sees their political profile. An optional deeper part goes further
  on those topics.
- **Race quiz**: a short optional follow-up on a race page that asks only
  about what separates that race's candidates.
- Answers are a five-point scale plus "not sure" and "don't care".
- No account is needed to take the quiz and see matches. An account is only
  for saving results. Political beliefs are sensitive, so the default is to
  store as little as possible and never sell or share it.

## Races, stages and election styles

The data model separates the seat from the votes held to fill it:

- **Race**: a seat in a cycle (for example, Texas Senate 2026).
- **Contest**: one stage of a race: party primary, primary runoff, top-two or
  top-four primary, general, general runoff, special.
- **Method** per contest: plurality, majority with runoff, ranked choice.
- **Candidacy**: a person in a contest, with party, status and result.

This covers closed and open party primaries, runoff states (Texas, Georgia,
Louisiana), Alaska's top-four primary with a ranked-choice general, Maine's
ranked choice, and the two specials. In a primary the candidates share a
party, so the page leans on the axes where they actually differ and hides the
ones where they are identical.

## Pages

- **Race page**: candidate cards side by side with photo, party, overall match
  %, a row of topic icons coloured by closeness, gap markers, and current
  office. Tapping a topic opens the comparison for that topic with evidence.
- **Candidate page**: short facts, record and stated positions per topic,
  evidence list, offices held.
- **Map**: the country by state, coloured by status or result, each state
  linking to its race.
- **Election night**: vote counts, percent reporting, and a list of outlets
  with a check next to each one that has projected the race.
- **Ask**: a question box that answers only from the stored evidence, with
  citations. Secondary to everything above.

## The back test

All four parts run on 2026 Senate data. Positions are built only from material
dated before each election.

1. **Positions are accurate.** Record vectors for sitting senators are compared
   against Voteview scores and group scorecards. A sample of about 200 evidence
   items is checked by hand: is the quote real, is the source right, is the
   direction right. Target: at least 95% correct, with no party doing worse
   than the other.
2. **Matching feels right.** A set of made-up voter profiles with known
   expected results, then 20-50 real testers from across the spectrum who rate
   whether their top matches make sense and say which topics felt wrong.
3. **Election night replay.** A recorded timeline of results and projection
   times is played back through the live pages and map. See the risk below
   about where that timeline comes from.
4. **Primaries work.** A handful of contested primaries chosen to cover each
   election style: a runoff state, Alaska's top-four, a ranked-choice race, and
   a crowded same-party field. The test is whether the site can tell
   same-party candidates apart in a way testers find useful.

## Build order

1. **Foundations**: repo setup, database schema (races, contests, candidates,
   axes, evidence, positions), the axis list with pole wording.
2. **Record pipeline**: votes and bills into record vectors for the roughly 25
   sitting senators who ran. Run back test part 1.
3. **Stated pipeline**: archived campaign sites into stated vectors for every
   general-election candidate. Gap detection.
4. **Quiz and matching**: item bank, adaptive logic, match scores. Run back
   test part 2.
5. **Pages**: race page, candidate page, map, with real data.
6. **Primaries**: extend the candidate list and stated pipeline to primary
   fields. Run back test part 4.
7. **Election night**: results model, live pages, replay. Run back test part 3.
8. **Ask** box and interviews as an evidence source.

Steps 2-4 are the proof of concept. If positions are not accurate or matches do
not feel right, the rest does not matter.

## Risks and open questions

- **Live results cost money.** Real-time national results and race calls come
  from paid feeds (AP, Decision Desk HQ). Free state feeds exist but vary by
  state. For the replay, a minute-by-minute 2026 timeline may not be available
  for free; the fallback is a simulated timeline built from final county
  results plus publicly reported call times. Good enough to prove the pages,
  not proof that live ingestion works.
- **Model bias.** The largest threat to the nonpartisan claim. Handled by the
  blind extraction, per-party error checks and published method above, but it
  needs continuing measurement, not a one-time test.
- **Votes are noisy evidence.** A no vote can mean "not far enough". Bill
  labelling needs care and the hand-check sample should over-sample votes.
- **Thin evidence for challengers.** Some candidates publish almost nothing on
  several topics. Coverage must be shown honestly, and a low-coverage match %
  should look visibly less certain.
- **Source terms.** Some useful sources (Ballotpedia, Vote Smart, C-SPAN)
  restrict reuse. Check terms before depending on any of them.
- **Photo rights** for candidates who are not in Congress.
- **Still undecided**: the name, how it is funded, and whether accounts exist
  at launch.

## Detailed design

- [1. How candidate positions are built](docs/1-candidate-positions.md): axis
  system, data model, pipeline stages, scoring and aggregation.
- [2. Quiz, onboarding and matching](docs/2-quiz-and-matching.md): onboarding
  flow, question bank, adaptive logic, match formula, privacy.
- [3. Features, one by one](docs/3-features.md): each page and back-end
  feature with its requirements and finish line.
- [4. Axis list and question bank, draft 1](docs/4-axes-and-questions.md):
  every topic, axis, position label and quiz question. Generated from
  `data/axes.yaml` and `data/questions.yaml`.
