# Backups

The site is static and never reads the database. The database is the pipeline's
working copy (votes, bills, evidence, people), and it is lost when the machine it
runs on goes away. A copy is kept in Neon: project `politics`, private storage
bucket `backups`, one file per day named `politics-YYYY-MM-DD.dump`.

It is stored as a file, not as a live Neon database. The data takes about 910 MB
loaded, close to the free plan's 1 GB limit. The compressed file is about 45 MB.

## Save

Run this after any large load.

```bash
pg_dump -Fc poltics > politics-$(date +%F).dump
```

Then upload it to the `backups` bucket from the Neon console, or ask Neon for a
short-lived upload link and send the file to it:

```bash
curl -fsS -H 'Content-Type: application/octet-stream' -T politics-$(date +%F).dump "$UPLOAD_LINK"
```

Links carry their own access, so never commit one.

## Restore

Download the newest file, then load it into an empty database:

```bash
createdb poltics
```

```bash
pg_restore -j4 --no-owner -d poltics politics-YYYY-MM-DD.dump
```

```bash
python -m pipeline migrate
```

Downloaded pages (`.cache/`) are not backed up. They are fetched again as needed.
