# Keeping the data current

## Update everything

```bash
python -m pipeline update --dry
```

```bash
python -m pipeline update
```

The first lists what is due. The second does it: it downloads what is due for
every election, replays everything kept in this repository (readings, quotes,
decisions, corrections), checks every election and publishes once. It is safe
to stop and start again: a finished stage is not due again until its time.

- `--source fec,wikipedia` asks only those sources, `--election us-house-2026`
  only that election, `--force` whether due or not.
- A source that is down does not stop the rest. Its last data stays, the
  report says so, and it is due again next time.
- Nothing is published if a check fails, or if photos, ages, websites,
  positions or anything else in `python -m pipeline coverage` fell by more
  than a tenth for any office. The report names what fell.
- Commit `web/public/data` and `data/person_numbers.json` afterwards.

On GitHub: Actions, "Refresh data", "Run workflow". It loads the newest
backup, does the same, commits, and saves a new backup. It needs the secrets
in [6-backups.md](6-backups.md) once.

## Where data comes from

`data/sources.yaml` lists every source: what it gives, which stages read it,
how often to ask while races are active and once they are settled, and its
limits. To change how often something is checked, change the number there. The
site's "How this works" page shows the same list with the date each was last
checked.

Three are started by hand, because they are slow or need a person: state votes
(about 250 requests a day), campaign sites from FEC filings, and district maps.

**A new source** is an entry in that file, a loader in `pipeline/`, and a
`Stage` in `pipeline/run.py`. A test fails if a download has no source entry.

**A new election** is one file in `data/elections/`: see
[5-adding-an-election.md](5-adding-an-election.md). `update` picks it up by itself.

## What a vote was about

- `python -m pipeline vote-context` finds bills whose text changed after the
  official summary was written, bills whose number was later used for another
  bill, and the debate before each vote. It is part of every update.
- Positions leave out a no on a bill that had gained parts, and any vote or
  sponsorship from when the bill was still another bill.
- The reasons on each side are read from the debate and saved in
  `data/judgments/vote_reasons`. `python -m pipeline reasons worklist` lists
  contested votes with none yet; `reasons brief` and `reasons packet KEY` give
  a reader what they need; `reasons add FILE` saves only records whose quotes
  are word for word in the Record, by a member who voted that way.

## Add or fix one fact

```bash
python -m pipeline correct 5722 birth_date=1963-05-14 --source https://example.org/bio
```

```bash
python -m pipeline correct 5722 withdrew=true --race mi --source https://example.org/news
```

```bash
python -m pipeline add-candidate --race mi-07 --name "Pat Doe" --party DEM --source https://example.org/filing
```

The number is the one in the page's address. Each is checked, applied and
saved in `data/corrections.yaml`, which every update applies last, so a
download never undoes it. A source is required. Fields: `display_name`,
`photo_url`, `website`, `campaign_website`, `birth_date`, `role_note`, and for
one race `withdrew` and `party_code`. Leave the value empty to clear it.
Positions cannot be set this way: they come only from votes, bills and quotes.
