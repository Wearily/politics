"""Command line for the pipeline. Stages, in the order they are run:

    python -m pipeline migrate           apply database migrations
    python -m pipeline load-taxonomy     load data/axes.yaml
    python -m pipeline roster            build races and the candidate roster
    python -m pipeline calendar          load official election dates
    python -m pipeline enrich            names, photos, websites; confirm identities
    python -m pipeline votes             load roll calls and votes for rostered members
    python -m pipeline bills             load bill titles, summaries and sponsors
    python -m pipeline label-bills       AI: what each bill means for each axis (costs money)
    python -m pipeline score-record      labelled votes and sponsorships -> record positions
    python -m pipeline wiki-results      final results and who was on each ballot, from Wikipedia's race pages
    python -m pipeline money             where each campaign's money came from, and outside spending
    python -m pipeline polls             opinion polls and trackers' averages from Wikipedia's race pages
    python -m pipeline websites          campaign websites from FEC committee registrations (slow without a key)
    python -m pipeline results ...       publish the count as of a time, replay a night, record a projection
    python -m pipeline backtest          compare record positions with Voteview's scores
    python -m pipeline publish           write the files the website reads

    python -m pipeline review list [--kind identity_match]
    python -m pipeline review approve ID [--note "why"]
    python -m pipeline review reject ID [--note "why"]
"""

import argparse
import json
from datetime import datetime, timedelta

from . import polls, money, wikipedia, backtest, bills, db, label_bills, publish, results, websites, score_record, election_calendar, enrich, review, roster, taxonomy, votes


def main() -> None:
    parser = argparse.ArgumentParser(prog="pipeline")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate")
    commands.add_parser("load-taxonomy")
    for name in ("roster", "calendar"):
        cmd = commands.add_parser(name)
        cmd.add_argument("--cycle", type=int, default=2026)
        cmd.add_argument("--refresh", action="store_true", help="download source files again")
    cmd = commands.add_parser("enrich")
    cmd.add_argument("--refresh", action="store_true", help="download source files again")
    for name in ("votes", "bills"):
        cmd = commands.add_parser(name)
        cmd.add_argument("--since-congress", type=int, default=113,
                         help="earliest Congress to load (113 began in 2013)")
        cmd.add_argument("--refresh", action="store_true", help="download source files again")
    label_cmd = commands.add_parser("label-bills")
    label_cmd.add_argument("--limit", type=int, default=10,
                           help="how many bills to label this run (each costs two model calls)")
    commands.add_parser("score-record")
    commands.add_parser("backtest")
    results_cmd = commands.add_parser("results")
    results_cmd.add_argument("action", choices=["publish", "replay", "project"])
    results_cmd.add_argument("--as-of")
    results_cmd.add_argument("--from", dest="start")
    results_cmd.add_argument("--to", dest="end")
    results_cmd.add_argument("--step-minutes", type=int, default=10)
    results_cmd.add_argument("--pause", type=float, default=0.0, help="seconds to wait between steps")
    results_cmd.add_argument("--race")
    results_cmd.add_argument("--stage", default="general")
    results_cmd.add_argument("--outlet")
    results_cmd.add_argument("--candidate", type=int)
    results_cmd.add_argument("--url")
    results_cmd.add_argument("--at")
    commands.add_parser("wiki-results").add_argument("--refresh", action="store_true")
    commands.add_parser("money").add_argument("--donors", action="store_true")
    commands.add_parser("polls")
    commands.add_parser("websites").add_argument("--limit", type=int, default=None)
    commands.add_parser("publish").add_argument("--cycle", type=int, default=2026)
    review_cmd = commands.add_parser("review")
    review_cmd.add_argument("action", choices=("list", "approve", "reject"))
    review_cmd.add_argument("id", type=int, nargs="?")
    review_cmd.add_argument("--kind")
    review_cmd.add_argument("--note")
    args = parser.parse_args()

    with db.connect() as conn:
        if args.command == "migrate":
            result = {"applied": db.migrate(conn)}
        elif args.command == "load-taxonomy":
            result = taxonomy.load_taxonomy(conn)
        elif args.command == "roster":
            result = roster.run(conn, cycle=args.cycle, refresh=args.refresh)
        elif args.command == "calendar":
            result = election_calendar.run(conn, cycle=args.cycle, refresh=args.refresh)
        elif args.command == "enrich":
            result = enrich.run(conn, refresh=args.refresh)
        elif args.command == "label-bills":
            result = label_bills.run(conn, limit=args.limit)
        elif args.command == "score-record":
            result = score_record.run(conn)
        elif args.command == "results":
            when = lambda text: datetime.fromisoformat(text) if text else None
            if args.action == "publish":
                result = results.publish(conn, when(args.as_of))
            elif args.action == "replay":
                result = results.replay(conn, when(args.start), when(args.end),
                                        timedelta(minutes=args.step_minutes), args.pause)
            else:
                result = results.add_projection(conn, args.race, args.stage, args.outlet, args.candidate,
                                                args.url, when(args.at))
        elif args.command == "wiki-results":
            result = wikipedia.run(conn, refresh=args.refresh)
        elif args.command == "money":
            result = money.run(conn)
            if args.donors:
                result["donors"] = money.load_donors(conn)
        elif args.command == "polls":
            result = polls.run(conn)
        elif args.command == "websites":
            result = websites.run(conn, limit=args.limit)
        elif args.command == "backtest":
            result = backtest.run(conn)
        elif args.command == "publish":
            result = publish.run(conn, cycle=args.cycle)
        elif args.command == "review":
            if args.action == "list":
                result = review.list_open(conn, args.kind)
            elif args.id is None:
                parser.error("approve and reject need an item id")
            else:
                result = review.decide(conn, args.id, args.action == "approve", args.note)
        elif args.command == "votes":
            result = votes.run(conn, since_congress=args.since_congress, refresh=args.refresh)
        else:
            result = bills.run(conn, since_congress=args.since_congress, refresh=args.refresh)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
