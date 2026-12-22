# 3. Features, one by one

For each feature: what it is for, what it needs from the back end, how simple
the screen must be, and when it counts as done.

## 3.1 How data reaches the page

Candidate data changes at most daily. So the pipeline **publishes finished
files** (one per race, one per candidate, one for the axis list, one for the
question bank) and the site serves them from a CDN. Only two things are live:
election results, and the question box.

| Data | Served as | Changes |
|---|---|---|
| Axis list, question bank | Static file | On a new version |
| Race with its candidates and their vectors | Static file per race | After each pipeline run |
| Candidate detail | Static file per candidate | After each pipeline run |
| Evidence for a candidate and axis | Fetched on demand | After each pipeline run |
| Results and projections | Small file refreshed every 30-60 seconds | Election night |
| Saved accounts, shared answers | Database, behind sign-in | On user action |
| Questions to the AI | Live request | Per question |

This keeps the site fast and cheap, and it means a traffic spike on election
night hits the CDN instead of the database.

## 3.2 Rules for every screen

- Phone first. Everything works one-handed.
- No paragraph longer than one sentence on a race or candidate page. Detail
  sits one tap away.
- Any number can be opened to show its evidence within two taps.
- Agreement is never shown in red or blue. Party colors are for party labels
  only; closeness uses a neutral scale plus a shape or icon so it does not
  depend on color.
- All descriptive text comes from the axis anchors or from quotes. No
  generated summaries.
- Missing information is stated ("No voting record", "No position found"), not
  hidden.

## 3.3 Race page

**Goal**: in ten seconds, see who is running and who is closest to you.

Shows, per candidate: photo, name, party, current or last office, overall
match with its coverage, a row of topic icons shaded by closeness, gap markers.
Above the cards: the race, the stage, the date, the method (with a one-line
explainer for ranked choice or top-four).

Tap a topic to compare all candidates on that topic's axes, with the person's
own position marked on the same line.

Needs: race file, matching function, quiz state from the browser.

Done when: a tester who has taken the quiz can name their closest candidate
and one topic where they disagree with them, without scrolling past the first
screen on a phone.

## 3.4 Candidate page

**Goal**: what this person has done and says, per topic, with proof.

Shows: header facts; for each topic, the record position and stated position
as two markers on a line, the anchor label for each, gap or mixed or shifted
flags; "talks about most"; offices held. Tap any marker for the evidence list:
quote or vote, date, link to source.

Needs: candidate file, evidence on demand.

Done when: every marker opens to at least one evidence item with a working
link.

Built: a page per candidate with header facts, offices held, how often they
vote with most of their party, and their latest party breaks and latest votes
on bills. Each vote opens to its context: what kind of vote it was, the
official summary of the bill, the result, the split by party, and links to
the roll call and the bill. Not built yet: positions by topic with record and
stated markers (they need labeled bills and statements), and the member's
own explanation of a vote.

## 3.5 Quiz

**Goal**: a trustworthy result quickly; depth for those who want it.

Two quizzes: the base quiz that builds the profile, and a short race quiz on
each race page. One question per screen, large answer buttons, progress shown,
back and skip always available. The profile screen leads with the map and the
topic-by-topic view. Details in document 2.

Done when: median time to first result is under three minutes and the tests
in document 2 pass.

Built (`web/`): landing, the 13 core questions, "what matters to you", the
topic-by-topic profile, and the go-deeper questions, with answers kept on the
device; the profile opens with the positions held most firmly and those in
the middle, from direct answers only. Not built yet: the map and closest senators (they need senators'
positions), the race quiz, and saving to an account.

## 3.6 Map

**Goal**: see the whole country and jump to a race.

States with a race are tappable and colored by status: upcoming, in progress,
projected, final. A list view carries the same information for small screens
and screen readers.

Needs: a small index file of races with status.

Done when: every 2026 Senate race is reachable in two taps from the home page.

Built (`python -m pipeline publish`, then `web/`): the publish step writes an
index of races and one file per race; the site shows a map of state squares
with a list underneath, and a page per race with its dates, how it is decided,
and each candidate's photo, party, last office, votes on record and money
raised; the page can be narrowed to any one contest of the race (each party's
primary, a runoff, the general), and the results, the match list and the
candidates all follow the choice. Each card says how far the person got. Not built yet: match numbers and topic icons (they need positions),
status colors and results (no results feed yet), ballot status, and the
candidate page.

## 3.7 Election night

**Goal**: live counts and who has called it, without the site ever making a
call itself.

Back end:

- One **adapter** per results source. Each converts its source's format into
  the same snapshot row: contest, time, area (state or county), candidate,
  votes, share of expected vote counted.
- Snapshots are only ever added, never edited. The current state is the latest
  snapshot; the history is the replay.
- **Ranked choice** contests store one set of totals per round.
- **Projections** are rows of outlet, contest, winner, time and source link. A
  check appears next to an outlet's name only when such a row exists. There is
  no free feed for these; in the first version they are entered through a
  small admin form, with the source link required.
- A race is shown as decided only when a listed outlet has projected it or the
  state has certified it.

**Replay** is the same system with the clock replaced: stored snapshots are
released in time order at a chosen speed. This is how the 2026 back test runs
and how the pages are rehearsed before a real election.

Done when: a full replay of 2026 Senate night runs end to end with correct
final totals in every race and the map and race pages updating throughout.

Built (`pipeline/results.py`, `python -m pipeline results ...`): the count as
of any clock time from stored snapshots, including adding up areas and ranked
choice rounds; publishing it as one small file per race plus an index; replay
by stepping the clock; and recording an outlet's projection, which requires a
link to the outlet's own call. The race page shows the count, share of
expected vote in, and each outlet that has projected a winner with a check and
its source, refreshing every 30 seconds; the map marks races as counting or
projected. `tools/simulate_night.py` writes a made-up night, tagged as
simulated and shown with a banner, to rehearse all of this.

Real finished counts (`pipeline/wikipedia.py`, `python -m pipeline wiki-results`):
the primary, primary runoff and general tables from Wikipedia's page for each
of the 35 races, 108 contests in all, each stored with the page it came from.
Names in a table are matched to registered candidates (married names,
nicknames and middle initials handled; anything ambiguous is left in "Other
candidates"), which also records who was on which ballot and how far they got.
A contest is marked final when the table names a winner; that rests on
Wikipedia citing the state's count, not on a check of certification by this
project. Not built yet: counts as they came in on the night (no free source
keeps them, so replay still runs only on the made-up night), the rounds of a
ranked-choice count, and candidates who were on a ballot but never registered
with the FEC above $5,000 (they are counted under "Other candidates").

## 3.8 Ask a question

**Goal**: answer specific questions from the evidence. Not the main feature.

Back end: the question is embedded, the closest evidence and passages for the
candidates in view are retrieved, and the model answers using only those, with
a citation on every claim. If nothing relevant is found the answer is "there
is nothing on record about that". It does not give opinions, predictions or
voting advice, and it treats all candidates under the same rules.

Done when: on a test set of questions, every answer's claims trace to cited
evidence, and questions with no evidence get the "nothing on record" reply.

## 3.9 Review tool (internal)

**Goal**: keep the automated pipeline honest with little effort.

A queue of items to check: uncertain identity matches, bills where the two
labeling runs disagreed, the random evidence sample, flagged no-votes. Each
shows the source next to the model's reading with approve, correct or reject.
Corrections are stored and reused when the pipeline re-runs, and feed the
per-party accuracy numbers.

Done when: a reviewer can clear 100 items in under an hour.

## 3.10 Corrections

A "something wrong?" link on every evidence item, open to anyone including
campaigns. Reports go into the review queue. A public change log lists
corrections made. This is part of being credibly nonpartisan, not an extra.

## 3.11 Goals for the whole system

| Goal | Measure |
|---|---|
| Accurate | At least 95% of sampled evidence correct |
| Even-handed | No meaningful accuracy difference by party; both-sides wording review passed |
| Traceable | Every number opens to its sources in two taps |
| Repeatable | Same inputs give same positions and same matches |
| Private | Answers stay on the device by default |
| Simple | First result in under three minutes; race page readable in ten seconds |
| Automated | Human time is review only, about an hour per pipeline run |
| Cheap | Static pages; model spend only when sources change |

## 3.12 Order of work

Unchanged from the main plan, with one addition at the front:

0. **Axis list and question bank drafts.** Everything depends on them, and
   they need the most human judgment.
1. Schema and roster.
2. Record pipeline, then accuracy test.
3. Stated pipeline and gap detection.
4. Matching function and quiz, then tester round.
5. Race page, candidate page, map.
6. Primaries.
7. Election night and replay.
8. Question box, chat refinement, deal-breakers.

## Money (added after the first plan)

Built (`pipeline/money.py`, `python -m pipeline money`, `web/components/Money.tsx`).
The candidate page has a Money section, all from FEC bulk files:

- **Sources.** The campaign's own totals split into small donors (people who
  gave $200 or less in total), larger donors, PACs, party, the candidate's own
  money, joint fundraising and other. One bar and one row each.
- **PAC money by kind of group.** Each committee that gave is put in a group
  from how it registered with the FEC: company, industry association, labor
  union, membership group, cooperative, another politician's PAC, another
  candidate's campaign, party, issue and ideology. The ten biggest givers are
  listed with the organization behind them.
- **Outside groups.** Independent spending to help and against, party spending
  agreed with the campaign, and the ten biggest spenders with which way.

The page says who gave and what kind of group they are. It does not say what
a giver wanted; nothing in the filings states that, and guessing would not be
neutral. Not built yet: a plain description of each large group taken from
its own words, with a link (needs the AI step); where larger donors live and
work (the itemized donations file, 2.7 GB).

Race cards show age when known (110 of 309) and the share of money from small
donors. The race page shows one panel at a time on a phone (Results, Your
match, Candidates) and columns on a wide screen.

## Polls (added after the first plan)

Built (`pipeline/polls.py`, `python -m pipeline polls`, `web/components/Polls.tsx`).
Source: the polling tables on Wikipedia's page for each race, which cite each
poll's own release; 1,136 polls and 122 tracker averages across 30 races, for
generals, primaries and runoffs. A race page has a Polls panel that follows
the chosen contest:

- **Every poll**, with pollster, dates, sample size, who was asked (likely or
  registered voters), margin of error, undecided share, a link to the release,
  and two flags: the pollster is tied to a party (as the table marks it), or
  the poll was paid for by a side in the race (from the table's footnote).
- **What poll trackers said**: the averages of named trackers, each linked.
- **This site's average**, by one stated rule: each pollster's latest poll
  from the 21 days before the vote, plain mean, no weighting; polls paid for
  by a side are left out. A second figure leaves out party-tied pollsters too.
- **Trend**: that same average week by week, with each poll as a dot.
- **Polls against the result**: the final average's margin beside the real
  margin. Over the 26 generals with both, the average missed the margin by
  5.0 points on average and had the wrong leader in 2.

Tables of match-ups that never happened are skipped (a table must include the
two who finished first). Not built: ranked-choice round polls (Alaska, Maine),
pollster track records, and any forecast, which this site will not make.

## Added after the Michigan pilot

- **Dropped out.** Candidates listed as withdrawn on a race's Wikipedia page
  are marked (`race_candidate.withdrew`), tagged on their card, and can be
  picked out with a "Dropped out" chip. Someone who withdrew too late to come
  off the ballot keeps their result.
- **Match list.** Shows a percentage with three or more issues in common and
  says how many; names the candidates with nothing on file.
- **Race quiz.** An issue only one candidate has a position on now counts a
  little, so there is something to ask when records are thin. If there is
  nothing to ask, the page says so.
- **"How far" questions** (`engine/bank.py`, `how_far_questions`). Four per
  scale, each setting two neighboring positions against each other in the
  positions' own fixed wording. One is asked only once the reader's general
  place on that scale is known and lies near those two positions, so the
  first questions stay broad and later ones narrow. The bank goes from 64 to
  268 questions.
- **Belief map** (`web/lib/map.ts`, `web/components/BeliefMap.tsx`). On the
  profile page: the reader and every candidate with at least four positions,
  placed so that people who agree on more sit closer (classical
  multidimensional scaling on the average gap over shared scales). The five
  closest are named with links. Directions on the map have no meaning and
  the page says so. No party colors.
- **The site name** is a link home on every page, including during the quiz.
- **Where they stand** (`web/components/Stands.tsx`, `stands` in
  `pipeline/publish.py`). On each candidate page: one line per issue in the
  quiz's fixed wording, a filled dot for votes and bills and a hollow one for
  what they say, and behind each the newest four votes, bills or quotes with
  a link to the source. A tag marks issues where record and words are far apart.
- **Issue by issue** (`web/components/RaceIssues.tsx`). A tab on each race
  page: the candidates in the chosen contest lined up on every issue, one
  line each so dots never overlap, issues they differ on most first, and the
  reader's own answer on top once the quiz is done.
- **Home page** shows the map of races under the quiz button and greets a
  returning reader with a link to their profile.
- **Belief map** frames the middle 90% of dots so one outlier cannot squash
  the rest, and its number labels move to a clear side of their dot.
- **You and this candidate** (`web/components/YouAndThem.tsx`). On each
  candidate page once the quiz is done: the agreement number, how many
  issues it rests on, and the three issues where the two are closest and
  furthest apart, in the scale's fixed wording.

## Repeatable runs

- **One command per election** (`python -m pipeline run`, `pipeline/run.py`).
  Elections are files in `data/elections/`; the run works on an empty
  database and changes nothing when run twice. See
  `docs/5-adding-an-election.md`.
- **Saved judgments** (`data/judgments/`, `pipeline/judgments.py`). Readings
  of bills, quotes placed on scales and reviewers' identity decisions are
  files keyed by bill number and FEC id. A model reads a bill once; a rebuild
  replays the file.
- **Checks before publishing** (`pipeline/checks.py`). Nothing is published
  if a race has no candidates or no date, a position is off its scale or has
  no evidence, or anything on the site would shrink by more than a quarter.
- **Fixed page addresses** (`data/person_numbers.json`).
- **The House.** All 435 seats (`data/elections/us-house-2026.yaml`) load
  through the same stages and have pages: `/house`, `/house/<state>` and
  `/race/<state>-<district>`. No polls or primary dates for them yet. A
  person in more than one race has one page listing each.
- **District maps and one search box** (`tools/build_maps.py`,
  `web/components/ShapeMap.tsx`, `web/components/Search.tsx`, `web/lib/find.ts`).
  Maps are drawn when the site is built from the Census Bureau's lines for
  the 120th Congress, cut at the shoreline; each shape is a plain link. A
  state with one district links straight to its race. The search takes a
  state, a district ("MI-7"), a ZIP code, a city, a candidate's name or a
  street address. ZIP codes and cities give the district at their center and
  say so. A street address is the only thing that leaves the device: it goes
  to the Census Bureau's address service for a point, and the district is
  worked out in the browser from the same lines.
- **Search page and list filters** (`web/app/search`, `web/lib/people.ts`,
  `web/components/PeopleFinder.tsx`, `MemberList.tsx`, `PartyChips.tsx`).
  Everyone on the site, by name, state, office, party and status; the filters
  stay in the page's address so a search can be shared. Names match in any
  order and without accents, and a one-letter slip is forgiven when nothing
  else matches. "Michigan House 77" opens that seat on its map. Chamber lists
  can be searched, filtered by party and ordered by how often a member votes
  with their party.
- **Where do you vote?** (`web/components/WhereYouVote.tsx`, `web/lib/where.ts`).
  One form, on My ballot, as the last step of the quiz (it can be skipped) and
  on the results. The boxes carry the names browsers know, so a saved address
  fills in; ZIP codes and cities are offered as they are typed, from the
  site's own list. No street suggestions: those need an outside service that
  sees each keystroke.
- **How this works** (`web/app/how`, `web/components/TryMatch.tsx`,
  `web/lib/method.ts`). Where positions and matches come from, what is missing,
  the sources and what happens to a visitor's data, linked from the foot of
  every page. Its counts are read from the published data; the weights it quotes are
  checked against the scoring code by `lib/method.test.ts`.
- **State legislative district maps** (`web/components/SeatMap.tsx`,
  `web/lib/seats.ts`). Each chamber on `/legislature/<state>` has its map;
  tapping a district shows who holds it and its election. A race for a state
  seat links to its place on the map. Lines are the Census Bureau's for 2026,
  so a member now sitting may have been elected under older ones; the page
  says so. New Hampshire's 39 overlapping House districts and Maine's tribal
  seats are not in the Census file and are listed instead.
- **Scheduled refresh** (`.github/workflows/refresh.yml`), started by hand
  until it has run cleanly once.
- **Issue grid with reasons** (`web/components/RaceIssues.tsx`). The Issues
  panel is a grid of cards across the full page. Each dot is a button: it
  opens the position in words, the votes, bills or quotes it rests on with a
  source link for each, and a link to the candidate's page.

## Speed and accessibility

- Links are ordinary ones (`web/components/Go.tsx`), so a page loads only itself. The copies of page data Next writes for its own links are deleted after a build (`tools/trim_site.mjs`).
- What loads after the page has room kept for it, so nothing jumps. Quiz answers are noticed before the page is drawn (`MARK_QUIZ` in `web/lib/store.ts`).
- While something loads, its outline shows in the same place at the same size (`web/components/Wait.tsx`). The outlines are plain styling: no script, only opacity moves, and nothing shows for the first moment so a fast load has no flash.
- Everything works from the keyboard: a link past the menu, arrow keys on the tabs of a race, and the quiz moves to each new question so a screen reader reads it out. Places on a map are named with the letters or number drawn on them.
