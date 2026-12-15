# Politics

A nonpartisan site for comparing your own beliefs with candidates', topic by
topic. Start with [PLAN.md](PLAN.md); the detailed design is in [docs/](docs/).

## What exists so far

| Path | What it is |
|---|---|
| `data/axes.yaml`, `data/questions.yaml` | The axis list and quiz question bank (draft 1) |
| `data/senate_2026.yaml` | The 35 Senate races of 2026 and each state's election rules (unverified) |
| `db/migrations/` | Database schema |
| `pipeline/` | Data pipeline: roster, election dates, candidate details, roll-call votes, bills, review queue |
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

Each stage is one command, run in this order (`python -m pipeline --help`
lists them):

```bash
python -m pipeline migrate && python -m pipeline load-taxonomy
```

```bash
python -m pipeline roster && python -m pipeline calendar && python -m pipeline enrich
```

```bash
python -m pipeline votes && python -m pipeline bills
python -m pipeline wiki-results      # final results, ballots, campaign sites from Wikipedia
python -m pipeline money --donors    # where campaign money came from; --donors reads a 2.7 GB file
python -m pipeline polls             # opinion polls and tracker averages from Wikipedia
```

```bash
python -m pipeline label-bills --limit 10
```

```bash
python -m pipeline score-record
```

`label-bills` calls an AI model and costs money. It uses whichever key is set:
`OPENAI_API_KEY` (with `OPENAI_MODEL` naming the model) or `ANTHROPIC_API_KEY`.
It prints the tokens used and, where the price is known, the cost. Start with
a small `--limit`.

```bash
python -m pipeline review list
```

```bash
python -m pytest
```

The data stages download their sources into `.cache/` on first run (about
450 MB in total, most of it bill files) and are safe to re-run.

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
