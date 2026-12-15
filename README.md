# poltics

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
```

```bash
python -m pipeline label-bills --limit 10
```

```bash
python -m pipeline score-record
```

`label-bills` calls the Claude API and costs money; it needs
`ANTHROPIC_API_KEY` set and prints the cost of each run. Start with a small
`--limit`.

```bash
python -m pipeline review list
```

```bash
python -m pytest
```

The data stages download their sources into `.cache/` on first run (about
450 MB in total, most of it bill files) and are safe to re-run.
