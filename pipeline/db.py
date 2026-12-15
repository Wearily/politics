"""Database connection and migrations."""

import os
from pathlib import Path

import psycopg

MIGRATIONS = Path(__file__).resolve().parent.parent / "db" / "migrations"


def connect() -> psycopg.Connection:
    return psycopg.connect(os.environ.get("DATABASE_URL", "dbname=poltics"))


def migrate(conn: psycopg.Connection) -> list[str]:
    """Apply any migration files not yet applied, in name order."""
    conn.execute(
        "create table if not exists schema_migration "
        "(name text primary key, applied_at timestamptz not null default now())"
    )
    done = {row[0] for row in conn.execute("select name from schema_migration")}
    applied = []
    for path in sorted(MIGRATIONS.glob("*.sql")):
        if path.name in done:
            continue
        conn.execute(path.read_text())
        conn.execute("insert into schema_migration (name) values (%s)", (path.name,))
        applied.append(path.name)
    conn.commit()
    return applied
