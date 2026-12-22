# Politics

A nonpartisan site for comparing your own beliefs with candidates', topic by
topic. Start with [PLAN.md](PLAN.md); the detailed design is in [docs/](docs/).

## What exists so far

| Path | What it is |
|---|---|
| `data/axes.yaml`, `data/questions.yaml` | The axis list and quiz question bank (draft 1) |
| `data/elections/` | One file per election: the seats and each state's rules. The 2026 Senate and all 435 House seats (rules mostly unverified) |
| `data/judgments/` | Everything a model or a reviewer decided, saved so it is never redone: readings of bills, quotes placed on scales, identity decisions |
| `data/person_numbers.json` | The number each candidate's page address uses, fixed for good |
| `db/migrations/` | Database schema |
| `pipeline/` | Data pipeline: one command (`run`) from an election file to published files, with checks before publishing |
| `engine/` | Scoring core: evidence to positions, quiz estimation, question choice, matching |
| `tools/simulate_quiz.py` | Tests the quiz and matching on made-up voters with known beliefs |
| `tools/check_bank.py` | Checks the axis and question files and rebuilds `docs/4-axes-and-questions.md` |
| `tests/` | Tests |

## Running it

Needs Python 3.11+ and PostgreSQL 16 with a database named `poltics` (or set
`DATABASE_URL`).

```bash
pip install -r requirements.txt
```

One command runs every stage in order, for one election, and is safe to run
again:

```bash
python -m pipeline run
```

```bash
python -m pipeline status
```

It works on an empty database. `--refresh` downloads every source again,
`--election <name>` picks a file in `data/elections/`, and
`python -m pipeline --help` lists the stages if you want one at a time.
How it stays repeatable, how to add an election, and the scheduled job are in
`docs/5-adding-an-election.md`. To bring everything up to date, or to fix one
fact by hand: `docs/7-keeping-data-current.md`.

Nothing in a plain run calls an AI model. Readings of bills already made are
replayed from `data/judgments/`. To have a model read bills not read before:

```bash
python -m pipeline run --label 10
```

That costs money. It uses whichever key is set: `OPENAI_API_KEY` (with
`OPENAI_MODEL` naming the model) or `ANTHROPIC_API_KEY`, prints the tokens
used and, where the price is known, the cost, and saves each reading so it is
never paid for twice. Start small.

```bash
python -m pipeline review list
```

```bash
python -m pytest
```

The data stages download their sources into `.cache/` on first run (about
3 GB in total, most of it one file of individual donations) and are safe to re-run.

## Results and replay

```bash
python tools/simulate_night.py
```

```bash
python -m pipeline results replay --from 2026-11-03T19:00:00-05:00 --to 2026-11-04T00:30:00-05:00 --step-minutes 10 --pause 2
```

```bash
python tools/simulate_night.py --clear && python -m pipeline results publish
```

The first writes a made-up election night (there is no real results source
yet), the second plays it back into the files the site polls, and the third
removes it again.

## The website

The quiz runs in the browser from `web/` (Next.js, built to plain files). The
scoring code in `web/lib/quiz.ts` is a port of `engine/quiz.py`, and its tests
check that both give the same numbers.

```bash
python tools/export_bank.py
```

```bash
cd web && npm install && npm test && npm run build
```

`python -m pipeline publish` writes the race files the site reads into
`web/public/data/`; run it after the roster stages. `export_bank.py` publishes the axis list and question bank to
`web/public/data/bank.json`; run it again after editing the files in `data/`.
