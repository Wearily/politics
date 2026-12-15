"""Command line for the pipeline.

    python -m pipeline migrate           apply database migrations
    python -m pipeline load-taxonomy     load data/axes.yaml
    python -m pipeline roster            build races and the candidate roster
"""

import argparse
import json

from . import db, roster, taxonomy


def main() -> None:
    parser = argparse.ArgumentParser(prog="pipeline")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate")
    commands.add_parser("load-taxonomy")
    roster_cmd = commands.add_parser("roster")
    roster_cmd.add_argument("--cycle", type=int, default=2026)
    roster_cmd.add_argument("--refresh", action="store_true", help="download source files again")
    args = parser.parse_args()

    with db.connect() as conn:
        if args.command == "migrate":
            result = {"applied": db.migrate(conn)}
        elif args.command == "load-taxonomy":
            result = taxonomy.load_taxonomy(conn)
        else:
            result = roster.run(conn, cycle=args.cycle, refresh=args.refresh)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
