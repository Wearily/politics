# poltics

A nonpartisan site for comparing your own beliefs with candidates', topic by
topic. Start with [PLAN.md](PLAN.md); the detailed design is in [docs/](docs/).

## What exists so far

| Path | What it is |
|---|---|
| `data/axes.yaml`, `data/questions.yaml` | The axis list and quiz question bank (draft 1) |
| `data/senate_2026.yaml` | The 35 Senate races of 2026 and each state's election rules (unverified) |
| `db/migrations/` | Database schema |
| `pipeline/` | Data pipeline. So far: migrations, taxonomy load, candidate roster, roll-call votes |
| `tools/check_bank.py` | Checks the axis and question files and rebuilds `docs/4-axes-and-questions.md` |
| `tests/` | Tests |

## Running it

Needs Python 3.11+ and PostgreSQL 16 with a database named `poltics` (or set
`DATABASE_URL`).

```bash
pip install -r requirements.txt
```

```bash
python -m pipeline migrate
```

```bash
python -m pipeline load-taxonomy
```

```bash
python -m pipeline roster
```

```bash
python -m pipeline votes
```

```bash
python -m pytest
```

The roster step downloads the FEC's candidate files and the
congress-legislators data into `.cache/` on first run. The votes step
downloads Voteview's files (about 100 MB) and needs the roster to have run.
