# 2. Quiz, onboarding and matching

This is what turns a visitor into a belief vector and compares it with the
candidates. The goal is a useful result in about three minutes, with the option
to go deeper.

## 2.1 Onboarding flow

1. **Landing.** One line of explanation and one button.
2. **Where do you vote?** State only. A Senate race needs nothing more. (House
   races would later need an address to find the district.)
3. **Round 1.** About 12 questions, one per screen.
4. **What matters to you?** Tap the topics you care about most.
5. **Results.** The person's race page with matches filled in. This appears
   straight after step 4. No sign-up wall.
6. **Sharpen it (optional).** More questions, each one updating the match live.
7. **Save (optional).** Email link sign-in. Nothing else is asked for.

A person arriving on a race page first sees it without matches and a "see how
you match" button that drops them into step 3.

## 2.2 Question bank

Each question is tied to one or two axes. Three kinds:

| Kind | Example shape | Use |
|---|---|---|
| Tradeoff pair | "Which is closer to your view?" with two statements | Default. Hardest to word in a leading way, because both sides get a full sentence |
| Scale | A statement with five answers from strongly disagree to strongly agree | Where a tradeoff reads awkwardly |
| Importance | Tap topics that matter most | Once, after round 1 |

Every question also offers **Not sure** (no effect on the vector) and **Don't
care** (sets that axis's weight to zero for this person).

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

Each axis starts as "unknown, probably somewhere in the middle, very
uncertain". Each answer is treated as a noisy reading of the axis:

```
start:        mean = 0, variance = V0   (wide)
each answer:  reading r with noise variance N (from the question)

new variance = 1 / (1/variance + 1/N)
new mean     = new variance × (mean/variance + r/N)

certainty = 1 − variance / V0
```

This is the standard way to combine uncertain measurements. It has three
useful properties: the first answer on an axis moves the estimate a lot and
later ones refine it; a contradictory answer pulls back toward the middle and
keeps certainty low; and it produces a certainty number the matching step can
use.

## 2.4 Choosing the next question

**Round 1** is nearly fixed: the single broadest question for each topic, in
random order. Everyone sees roughly the same set, which keeps results
comparable and makes the bank easy to test.

**Round 2** is adaptive. The next question is the unasked one with the highest
score:

```
score = expected drop in variance on its axes
        × the person's importance for that topic
        × how much the candidates in this race differ on those axes
```

The third term matters most. If every candidate in a person's race agrees on
an axis, asking about it cannot change the ranking, so it is skipped. In a
primary this automatically steers the quiz toward the few issues that separate
same-party candidates.

Round 2 stops when the ranking of candidates has not changed over the last few
questions, or at a cap of about 25 more questions, or when the person stops.

## 2.5 Matching

Inputs: the person's value `u` and certainty `c` per axis, importance `I` per
topic, and each candidate's value `p` and confidence `q` per axis.

Which candidate vector is used: **record where it exists with enough
confidence, otherwise stated.** The page labels which one was used.

```
axis agreement    s = 1 − |u − p| / 2              (0 = opposite, 1 = same)
axis weight       w = q × c                         (0 if "don't care")

topic score       S = Σ w × s / Σ w
topic coverage    = share of the topic's axes the candidate has a position on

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

## 2.6 Where the computation runs

The matching function is small: a few candidates times 60 axes. So candidate
vectors are sent to the browser and **matching runs on the person's device**.
Quiz answers stay in the browser unless the person saves an account or agrees
to share anonymous answers for research.

This means the site can truthfully say "we don't see your answers", it removes
most of the privacy risk of holding political beliefs, and it makes the pages
almost free to serve. The same function also runs in the pipeline for testing.

## 2.7 Accounts

- Email link sign-in only. No password, no profile.
- Stores the answers, the vector and the topic importances.
- One button deletes everything.
- Research sharing is a separate, off-by-default choice.

## 2.8 Refining by chat (later)

After the quiz a person can describe a view in their own words. That text goes
through the **same scorer used for candidates' statements** and comes back as
proposed changes ("this moves you toward X on asylum rules"). The person
accepts or rejects each one. Nothing changes silently, and the chat never
argues a position.

## 2.9 Testing the quiz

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

## 2.10 Requirements

- A first result within about three minutes and 12 questions.
- No account needed to see matches.
- Answers do not leave the device without an explicit choice.
- The same answers always give the same result.
- Every match can be opened to show which answers and which candidate evidence
  produced it.
