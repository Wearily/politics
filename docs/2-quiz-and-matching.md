# 2. Quiz, onboarding and matching

This is what turns a visitor into a belief vector and compares it with the
candidates. The goal is a useful result in about three minutes, with the option
to go deeper.

## 2.1 Onboarding flow

There are two quizzes with different jobs.

- **The base quiz** builds the person's political profile. It is the same for
  everyone, has nothing to do with any race, and is the center of onboarding.
- **A race quiz** is a short optional follow-up on one race's page. It asks
  only about what separates the candidates in that race.

Both write to the same belief vector, so a race quiz also sharpens the profile.

Flow:

1. **Landing.** One line of explanation and one button.
2. **What matters to you?** Pick an everyday concern (a group such as "raising
   kids" that cuts across topics), a whole topic, or single issues. Skippable,
   and changeable later from the results.
3. **Base quiz, core.** 13 broad questions, one per screen, topics picked
   first. Then up to 12 direct questions on what was picked, including topics
   that have no broad question (housing, infrastructure, farms and public
   lands, veterans).
4. **Your profile.** The person's political profile (section 2.5). No sign-up
   wall.
5. **Go deeper (optional).** The rest of the base quiz, about 25 more
   questions, with the profile updating as they go.
6. **Where do you vote?** State only. A Senate race needs nothing more. (House
   races would later need an address to find the district.)
7. **Race page** with matches filled in, and a "sharpen for this race" button
   that opens the race quiz.
8. **Save (optional).** Email link sign-in. Nothing else is asked for.

A person arriving on a race page first sees it without matches and a "see how
you match" button that starts the base quiz at step 2 and returns them to that
race afterwards.

## 2.2 Question bank

Each question is tied to one or two axes. Three kinds:

| Kind | Example shape | Use |
|---|---|---|
| Tradeoff pair | "Which is closer to your view?" with two statements | Default. Hardest to word in a leading way, because both sides get a full sentence |
| Scale | A statement with five answers from strongly disagree to strongly agree | Where a tradeoff reads awkwardly |
| Importance | Pick topics or single issues that matter most | Once, before the core questions |

Every question also offers **Neither** (both statements turned down: read as
the midpoint between them with extra doubt, so it nudges the estimate toward
the middle without settling it), **Not sure** (no effect on the vector) and
**Don't care** (sets that axis's weight to zero for this person).

Writing rules:

- At most 20 words, one idea, everyday vocabulary.
- No terms from a banned list of loaded words; each side's own label for
  itself is used when a label is unavoidable.
- Scale questions come in matched pairs keyed in opposite directions, so that
  agreeing with everything does not lean one way.
- Which statement of a pair appears first is random per person.

Each question stores: the axes it informs, what value each answer implies on
each axis, and how noisy it is (how much one answer should move the estimate).
A broad question is noisy; a specific one is sharp.

Drafts are generated from the axis anchors, then edited by hand and reviewed
by both-sides readers, the same as the axes.

## 2.3 Estimating a person's position

Built in `engine/quiz.py`.

Every axis starts as "unknown, probably somewhere in the middle, very
uncertain". Each answer is treated as a noisy reading:

- a sharp question is a reading of one axis;
- a broad core question is a reading of the average of the axes it names.

Readings are combined the standard way for uncertain measurements (a Kalman
update). The profile holds a best guess per axis, how uncertain each guess is,
and **how axes move together**. That last part means an answer also nudges
related axes that were not asked about: saying taxes on high earners should
rise shifts the estimate on business regulation the same way, less strongly
and with less certainty. A later direct answer on regulation overrides the
nudge.

Useful properties: the first answer on an axis moves the estimate a lot and
later ones refine it; contradictory answers pull back toward the middle and
keep certainty low; and every axis has a certainty number the matching step
uses.

**Where the links come from.** For now they are an assumption: axes named
together in a topic's core question are taken to go together, at a fixed
moderate strength. Once candidate positions exist, the links will be measured
from how real candidates' positions move together, across topics as well as
within them. That is what should make a short quiz informative.

### What the simulation shows

`tools/simulate_quiz.py` creates made-up voters with known beliefs, has them
answer with realistic inconsistency, and checks what the quiz recovers. Each
voter is compared with four made-up candidates.

| | Questions | Profile vs. truth | Picks the truly closest | Regret |
|---|---|---|---|---|
| Core questions only | 13 | 0.51 | 50% | 24% |
| Core plus deeper | 38 | 0.88 | about 70% | about 10% |

Picking at random would be right 25% of the time. Regret is how much worse the
chosen candidate is than the best one: 0% is the best, 100% the worst.

Reading this honestly: thirteen broad questions cannot describe 115 axes, so
the first profile is a rough sketch and must look like one. The deeper
questions are what make it accurate. These numbers come from voters invented
to be consistent with the question bank, so they show the method works as
designed, not that it works on real people. That takes testers.

## 2.4 Choosing the next question

**Base quiz, core** is nearly fixed: the single broadest question for each
topic, in random order. Everyone sees roughly the same set, which keeps
profiles comparable and makes the bank easy to test.

**Base quiz, deeper** is adaptive but knows nothing about races. The next
question is the unasked one with the highest score:

```
score = Σ over every axis of
        expected drop in that axis's uncertainty
        × the person's importance for the axis: its own if it was picked by
          itself, else its topic's
```

Because axes are linked, a question is credited for what it reveals about
related axes too.

It goes deepest where the person cares most and where their answers so far
leave the most doubt. It stops when every axis in the topics they care about
is reasonably certain, or at about 25 more questions, or when the person stops.

**Race quiz** is separate, short (5-8 questions) and tied to one contest:

```
score = Σ over every axis of
        expected drop in that axis's uncertainty
        × the person's importance for the axis's topic
        × how much the candidates in this contest differ on that axis
```

If every candidate in the contest agrees on an axis, asking about it cannot
change the ranking, so it is skipped. In a primary this steers toward the few
issues that separate same-party candidates. Questions the person already
answered in the base quiz are not repeated. If the bank has no question sharp
enough for a difference between two candidates, that gap is logged so a
question can be written for it. The race quiz stops when the ranking of
candidates has not changed over the last few questions.

## 2.5 The profile

The profile is what the person gets for finishing the base quiz, before any
candidate is involved. It has to be worth doing on its own, the way a
political compass is, but with far more than two dimensions behind it.

- **Topic by topic.** For each topic, where the person sits on each axis, in
  the same anchor wording used for candidates, with how certain the estimate
  is. This is the real result.
- **The map.** One picture: the person as a dot among all sitting senators.
  The 50-60 axes are reduced to the two directions along which senators
  actually differ most, worked out from the data rather than assumed. Each
  direction is labeled by the axes that drive it. The map is a summary for
  orientation; matching never uses it.
- **Closest and furthest.** The few senators nearest to and furthest from the
  person overall, as a first taste of matching.
- **What stands out.** Axes where the person departs from others who are
  otherwise near them. This is what a two-axis compass cannot show.

No label such as "liberal" or "conservative" is ever assigned. The profile
shows positions, not a type.

## 2.6 Matching

Built in `engine/match.py`.

Inputs: the person's value `u` and certainty `c` per axis, importance `I` per
topic, and each candidate's value `p` and confidence `q` per axis.

Which candidate vector is used: **record where it exists with enough
confidence, otherwise stated.** The page labels which one was used.

```
axis agreement    s = 1 − |u − p| / 2              (0 = opposite, 1 = same)
axis weight       w = q × c                         (0 if "don't care")

topic score       S = Σ w × s / Σ w
topic coverage    = share of the topic's axes the person answered on that the candidate has a position on

overall match     = Σ I × S / Σ I     over topics with any coverage
overall coverage  = importance-weighted share of axes covered
```

Decisions inside this:

- **The percentage is shown as computed.** Real scores bunch between roughly 40
  and 80, and it is tempting to stretch them so results look more dramatic.
  That would overstate differences, so the plan is to show honest numbers and
  let the ordering and the per-topic view carry the message. Revisit after
  tester feedback.
- **Low coverage looks uncertain.** Below a coverage bar the percentage is
  shown with a "limited information" label and lighter styling. Below a lower
  bar there is no percentage at all.
- **Deal-breakers (version 1.1).** A person can mark a topic as a
  deal-breaker. A candidate on the far side of it gets a visible warning. The
  score itself is not altered, so the number always means the same thing.
- **Primaries.** Same formula. The page sorts axes by how much the candidates
  differ and leads with those.

## 2.7 Where the computation runs

The matching function is small: a few candidates times 60 axes. So candidate
vectors are sent to the browser and **matching runs on the person's device**.
Quiz answers stay in the browser unless the person saves an account or agrees
to share anonymous answers for research.

This means the site can truthfully say "we don't see your answers", it removes
most of the privacy risk of holding political beliefs, and it makes the pages
almost free to serve. The same function also runs in the pipeline for testing.

## 2.8 Accounts

- Email link sign-in only. No password, no profile.
- Stores the answers, the vector and the topic importances.
- One button deletes everything.
- Research sharing is a separate, off-by-default choice.

## 2.9 Refining by chat (later)

After the quiz a person can describe a view in their own words. That text goes
through the **same scorer used for candidates' statements** and comes back as
proposed changes ("this moves you toward X on asylum rules"). The person
accepts or rejects each one. Nothing changes silently, and the chat never
argues a position.

## 2.10 Testing the quiz

- **Made-up voters**: profiles with known vectors answer the quiz by rule; the
  recovered vector must be close and the top match must be the expected one.
- **Repeatability**: the same tester a week apart should get nearly the same
  vector.
- **Question health**: each question's answers should agree with the other
  questions on its axis. Ones that do not are rewritten or removed.
- **Drop-off by leaning**: if people of one leaning abandon at a particular
  question more than others, its wording is suspect.
- **Face validity**: testers rate whether their top match and their per-topic
  results make sense.

## 2.11 Requirements

- A first profile within about three minutes and 12 questions.
- The base quiz never depends on a race; a race quiz never repeats a base
  question.
- No account needed to see matches.
- Answers do not leave the device without an explicit choice.
- The same answers always give the same result.
- Every match can be opened to show which answers and which candidate evidence
  produced it.
