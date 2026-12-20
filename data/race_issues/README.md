# Issues for one race

Most of what separates candidates is on the 51 national scales in
`data/axes.yaml`. Sometimes a race turns on something those scales do not
hold: a pipeline, a mine, a base closing, a water compact. This folder is
where such an issue is added, by a reviewer or by the AI reader when it finds
one while reading the candidates' sites.

One file per race, named `<cycle>-<race address>.yaml` (`2026-mi.yaml`,
`2026-tx-07.yaml`, `2028-president-2028.yaml`):

```yaml
issues:
  - id: line5                      # short, lower case; unique within the race
    name: Line 5 oil pipeline
    a: Shut the pipeline down      # the two ends, each in words its own side would use
    b: Keep it running
    anchors:                       # five steps from a to b, as on every scale
      - Supports shutting Line 5 down now
      - Supports shutting it down once a replacement is in place
      - Has not taken a side, or supports further study
      - Supports keeping it running inside the planned tunnel
      - Supports keeping it running as it is
    question:                      # the pair the race quiz shows
      a: Line 5 should be shut down; a spill in the Straits is not worth the risk.
      b: Line 5 should keep running; the region depends on the fuel it carries.
    why: Runs under the Straits of Mackinac; every major candidate has been asked about it.
    sources:                       # at least two, showing it is contested in THIS race
      - https://...
      - https://...
    added_by: ai                   # ai or reviewer
    added_on: 2026-12-20
```

## When to add one

All of these, or it is not added:

1. No national scale already holds it. If it is a local case of a national
   question (a tariff, a drilling lease), score it on that scale instead.
2. At least two candidates in the race have taken a position on it in their
   own words or by their own actions. A rival's description does not count.
3. Both ends are written the way their own supporters would put them, and
   neither is a straw man. No "left", "right", or party names.
4. Two sources show it is a live question in this race.
5. At most three per race. If a fourth seems needed, the least contested goes.

## What happens to it

`python -m pipeline race-issues` checks every file and loads them (the
`race-issues` stage does the same in a run). A file that breaks a rule stops
the run with the reason. Candidates are then placed on the issue exactly as
on any scale: quotes in `data/judgments/stated/` with
`axis_id: race_<cycle>_<address>_<id>` (`race_2026_mi_line5`).

The issue appears on the race page, in the race's match, and in the
"sharpen for this race" quiz once two candidates are placed on it. Until
then it waits and the checks say so. It never enters the general quiz, a
person's national profile or the belief map.
