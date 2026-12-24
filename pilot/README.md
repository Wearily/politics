# Michigan pilot of position building

A trial of the two ways this project works out where a candidate stands, on
one race: the 2026 Michigan Senate race. Run on 2026-12-15.

It is a trial, not the production run. No AI key is connected to the
pipeline yet, so the reading was done by AI readers inside a working session,
following the pipeline's own written instructions. Everything the readers
produced is saved here so it can be checked line by line.

## What was done

**From votes** (`data/judgments/bill_readings/`). 96 bills that Mike Rogers or Haley Stevens voted
on at final passage, chosen as the most closely divided votes in each
Congress they sat in for which the pipeline has votes loaded (28 from
2013-14, 18 from 2019-20, 22 from 2021-22, 28 from 2025-26). Each bill was
read twice by separate readers who saw only its title and official summary,
never who sponsored it or how anyone voted. The second reader saw every scale
back to front. Only labels both agreed on are used. Summaries longer than
8,000 characters were cut at that point.

**From campaign sites** (`data/judgments/stated/michigan_campaign_sites.json`, `data/judgments/pages/`). The policy pages
of rogersforsenate.com and haleyformi.com, saved as text. Each scored item is
an exact quote; the loader refuses any quote that is not word for word on the
saved page.

## What came out

- The two readings agreed on 96 axis labels and disagreed on 5. No label was
  placed on opposite sides by the two readers. They disagreed three times on
  whether a bill was a package.
- 81 bills were judged focused, 13 packages (not scored), 2 not policy.
  50 focused bills ended with at least one agreed label.
- Haley Stevens: 17 positions from her record, 1 from her site.
- Mike Rogers: none from his record, 2 from his site.
- Abdul El-Sayed, who won: none.
- Mallory McMorrow: none.

## What the trial showed is wrong or missing

1. **A person who has never voted in Congress gets nothing** unless their
   site can be read. El-Sayed's site answers automated readers with a
   human-check page, which was not worked around. The winner of the race has
   no positions at all. This is the largest gap.
2. **Old votes fade to nothing.** Rogers last voted in 2014. Votes lose half
   their weight every six years, and only 2013-14 is loaded for him, so 28
   bills were not enough to reach the minimum for any axis.
3. **Campaign sites say little that can be placed.** Stevens's agenda page
   gave one usable position; "strengthen commonsense gun safety laws" cannot
   be put on any of the four gun scales.
4. **A page about an opponent is not a position.** Rogers's site has a page
   of claims about El-Sayed. It was read and deliberately not used for
   either man.
5. **One bill was counted several times** when several of its parts bore on
   the same scale. Fixed in `pipeline/score_record.py`.
6. **A no vote was read as the mirror image of the bill.** One vote against a
   far-reaching bill put Stevens at the far opposite end. A no now reaches
   half as far. Fixed in `pipeline/score_record.py`.
7. **One label looks wrong.** The 2021 American Rescue Plan was judged a
   focused bill by both readers and given a label on race-conscious programs
   at the far end, which puts Stevens at the far end of that scale on thin
   evidence. It is better read as a package. Left as the readers gave it, so
   the miss is visible.
8. **Almost no 2023-24 bills** have summaries linked to votes (3 of 401), so
   that Congress is missing from Stevens's record.

## To run it again

Everything the trial readers produced now lives under `data/judgments/`, keyed
by bill number and FEC id rather than by one database's row numbers, and is
replayed by the ordinary run:

    python -m pipeline run

See `docs/5-adding-an-election.md`.

## Second pass, same day

- **More of Rogers's votes.** The other 117 closely divided 2013-14 bills he
  voted on were labelled the same way (90 labels agreed, 4 did not, one of
  them on opposite sides and so not used). He now has 6 positions from his
  record.
- **Everyone who voted on the 213 labelled bills is scored**, not only the
  Michigan candidates: 58 candidates across the 2026 races now have trial
  positions. Every race they are in is marked as a trial run on the site.
- **El-Sayed and McMorrow** have positions taken from the "Political
  positions" section of their Wikipedia articles (`data/judgments/pages/*_wiki.txt`). These
  are sentences about the candidate, not the candidate's own words, so they
  are marked `reported` and count for three quarters as much. Only the
  plainly stated ones are strong enough to give a position: 5 for El-Sayed,
  2 for McMorrow.
- **A match now shows a percentage when three or more issues are in common**,
  with the number of issues beside it. Before, a candidate needed positions on
  a quarter of all 51 scales, which hid everyone but Stevens.
- **The 2023-24 gap is closed.** Summaries in the newer file layout were being
  skipped (point 8 above). Fixed in `pipeline/bills.py`: 400 of 401 House
  bills voted on in that Congress now have a summary. None of them has been
  labelled yet, so Stevens's record still has no 2023-24 votes in it.

## Third pass: senators and the 2023–24 House

177 more contested bills were read the same way (twice each, once with the
scales flipped, never told who sponsored or voted for them): every contested
Senate passage and debate-ending vote from 2021 on, plus the 50 most closely
divided House bills of 2023–24.

- 156 focused, 16 packages (not scored), 5 not policy.
- The two readings agreed on 160 labels and disagreed on 13; one of those was
  an opposite reading. Disagreements are not used.
- Positions across all candidates went from 476 to 1,110; 64 candidates now
  have at least one. Stevens went from 17 record positions to 29.

Candidate pages now show these positions issue by issue ("Where they stand"),
each with the newest votes, bills or quotes it rests on and a link to the source.

## Fourth pass: issues nobody was placed on

180 more contested bills, chosen from the policy areas where no candidate had
a position yet (crime, immigration, defense and foreign affairs, labor,
education, health), most-voted-on by 2026 candidates first.

- 176 focused, 2 packages, 2 not policy.
- The two readings agreed on 145 labels and disagreed on 6, none opposite.
- Positions went from 1,110 to 1,552. Issues with nobody placed fell from 16 to 6.

## Reported positions for candidates without a record

Candidates who have never served in Congress have no votes to read, and most
campaign sites are not yet reachable from the build. For 49 of them with a
Wikipedia article, two independent readers were each shown only the article
and asked for sentences that report the person's own position.

- Reader one found 199 items, reader two 190. Every quote was checked by
  machine against the saved article; none failed.
- 189 items were kept: those where both readers placed the person on the same
  scale within one step. Where they differed by a step the more moderate
  position is used.
- 34 candidates gained 166 positions between them. These show on the site as
  "Reported position", marked as not the candidate's own words, and count for
  less than a quote from the candidate.

Items are in `data/judgments/stated/reported_wikipedia.json`; the article text is in `data/judgments/pages/`.
New people are added with `python -m pipeline articles export` and `articles save`.

## Fifth pass: money, energy and the environment

The 180 contested bills most voted on by 2026 candidates and not yet read,
mostly on the budget, energy, finance and environmental rules. Same method:
two readers each, one with every scale reversed, neither told who voted how.

- 143 focused, 33 packages, 4 not policy. More packages than any earlier pass,
  as expected of budget bills; packages are never scored.
- 138 labels agreed and 8 did not; none were opposite.
- Record positions rose to 1,623 across 64 people; one scale of 51 still has
  nobody placed on it.
- 750 bills have now been read in trials. All of them are marked as trial
  readings, so the production reader will read them again.

