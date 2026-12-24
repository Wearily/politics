"""Command line for the pipeline.

Everyday use, then everything for one election in order, safely repeatable:

    python -m pipeline update [--dry]        bring every election up to date: what is due, and nothing else
    python -m pipeline vote-context          bills changed before their vote, and the debates (GovInfo)
    python -m pipeline reasons ...           why members voted as they did: worklist, packet, add, apply
    python -m pipeline coverage              how much is on file for each office
    python -m pipeline correct ID field=value --source URL [--race mi]          enter a fact by hand
    python -m pipeline add-candidate --race mi-07 --name "..." --source URL     add someone no source lists

    python -m pipeline run [--election us-senate-2026] [--refresh] [--max-age HOURS] [--label N]
    python -m pipeline status            when each stage last worked, and what waits on a person
    python -m pipeline check             would the data be published as it stands?
    python -m pipeline judgments apply|status     replay or count the saved readings and decisions
    python -m pipeline elections         the election files on hand

The stages one at a time, in the order `run` runs them:

    python -m pipeline migrate           apply database migrations
    python -m pipeline load-taxonomy     load data/axes.yaml
    python -m pipeline roster            build races and the candidate roster
    python -m pipeline calendar          load official election dates
    python -m pipeline enrich            names, photos, websites; confirm identities
    python -m pipeline votes             load roll calls and votes for rostered members
    python -m pipeline bills             load bill titles, summaries and sponsors
    python -m pipeline label-bills       AI: what each bill means for each axis (costs money)
    python -m pipeline score-record      labeled votes and sponsorships -> record positions
    python -m pipeline wiki-results      final results and who was on each ballot, from Wikipedia's race pages
    python -m pipeline money             where each campaign's money came from, and outside spending
    python -m pipeline polls             opinion polls and trackers' averages from Wikipedia's race pages
    python -m pipeline offices-held      offices candidates hold or held, from Wikidata (governor races first)
    python -m pipeline websites          campaign websites from FEC committee registrations (slow without a key)
    python -m pipeline results ...       publish the count as of a time, replay a night, record a projection
    python -m pipeline backtest          compare record positions with Voteview's scores
    python -m pipeline race-issues       check and load data/race_issues (issues for one race only)
    python -m pipeline publish           write the files the website reads

    python -m pipeline same-person [--dry]   join records of one person; ask about the rest

    python -m pipeline review list [--kind identity_match]
    python -m pipeline review approve ID [--note "why"]
    python -m pipeline review reject ID [--note "why"]
"""

import argparse
import json
from datetime import datetime, timedelta

from . import checks, elections, judgments, run as runner, polls, money, wikipedia, backtest, bills, db, label_bills, publish, race_issues, results, websites, score_record, election_calendar, enrich, review, roster, taxonomy, votes, same_person, statehouse


def main() -> None:
    parser = argparse.ArgumentParser(prog="pipeline")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate")
    commands.add_parser("load-taxonomy")
    run_cmd = commands.add_parser("run")
    run_cmd.add_argument("--refresh", action="store_true", help="download every source again")
    run_cmd.add_argument("--max-age", type=float, default=0, metavar="HOURS",
                         help="skip a download stage that last worked less than this long ago")
    run_cmd.add_argument("--only", help="comma-separated stages to run")
    run_cmd.add_argument("--skip", help="comma-separated stages to leave out")
    run_cmd.add_argument("--from", dest="start", help="start at this stage")
    run_cmd.add_argument("--label", type=int, default=0, metavar="N",
                         help="have the model read up to N bills not read before (costs money)")
    for name in ("run", "status", "check", "roster", "money"):
        (run_cmd if name == "run" else commands.add_parser(name)).add_argument(
            "--election", default=elections.DEFAULT, help="a file in data/elections, without .yaml")
    update_cmd = commands.add_parser("update")
    update_cmd.add_argument("--dry", action="store_true", help="say what is due and stop")
    update_cmd.add_argument("--source", help="comma-separated sources from data/sources.yaml")
    update_cmd.add_argument("--election", help="comma-separated election files")
    update_cmd.add_argument("--force", action="store_true", help="whether due or not")
    commands.add_parser("coverage")
    commands.add_parser("vote-context")
    reasons_cmd = commands.add_parser("reasons")
    reasons_cmd.add_argument("action", choices=["brief", "worklist", "packet", "check", "add", "apply"])
    reasons_cmd.add_argument("what", nargs="?", help="a vote's key for packet, a file for add")
    reasons_cmd.add_argument("--limit", type=int, default=40)
    correct_cmd = commands.add_parser("correct")
    correct_cmd.add_argument("id", type=int)
    correct_cmd.add_argument("values", nargs="+", metavar="field=value")
    correct_cmd.add_argument("--source", required=True)
    correct_cmd.add_argument("--race")
    correct_cmd.add_argument("--note")
    add_cmd = commands.add_parser("add-candidate")
    for flag in ("--race", "--name", "--source"):
        add_cmd.add_argument(flag, required=True)
    add_cmd.add_argument("--party")
    commands.add_parser("elections")
    commands.add_parser("race-issues")
    judgments_cmd = commands.add_parser("judgments")
    judgments_cmd.add_argument("action", choices=("apply", "status"))
    judgments_cmd.add_argument("--force", action="store_true", help="apply readings even where already in place")
    commands.choices["roster"].add_argument("--refresh", action="store_true", help="download source files again")
    cmd = commands.add_parser("calendar")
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
    commands.choices["money"].add_argument("--donors", action="store_true")
    commands.add_parser("polls")
    offices_cmd = commands.add_parser("offices-held")
    offices_cmd.add_argument("--refresh", action="store_true", help="ask Wikidata again instead of using saved answers")
    offices_cmd.add_argument("--limit", type=int, default=None, help="look up only the first N people")
    same_cmd = commands.add_parser("same-person")
    same_cmd.add_argument("--dry", action="store_true")
    statehouse_cmd = commands.add_parser("statehouse")
    statehouse_cmd.add_argument("--state", required=True, help="two letters, all, or next: the states not fetched yet, until the day's requests run out")
    statehouse_cmd.add_argument("--refresh", action="store_true")
    statehouse_cmd.add_argument("--members-only", action="store_true")
    commands.add_parser("websites").add_argument("--limit", type=int, default=None)
    sheet_cmd = commands.add_parser("worksheet")
    sheet_cmd.add_argument("action", choices=["export", "check", "save"])
    sheet_cmd.add_argument("files", nargs="*")
    sheet_cmd.add_argument("--dir", default="worksheets")
    sheet_cmd.add_argument("--parts", type=int, default=12)
    sheet_cmd.add_argument("--size", type=int, default=60)
    issues_cmd = commands.add_parser("issues", help="read bills for issues added since they were first read")
    issues_cmd.add_argument("action", choices=["export", "save", "apply"])
    issues_cmd.add_argument("--dir", default="worksheets")
    issues_cmd.add_argument("--parts", type=int, default=8)
    issues_cmd.add_argument("--jurisdiction", choices=["us", "states"], default="us")
    speeches_cmd = commands.add_parser("speeches", help="positions members of Congress took on the floor, from the Congressional Record")
    speeches_cmd.add_argument("action", choices=["export", "save"])
    speeches_cmd.add_argument("--dir", default="worksheets")
    speeches_cmd.add_argument("--parts", type=int, default=12)
    speeches_cmd.add_argument("--office", choices=["us_senate", "us_house"])
    speeches_cmd.add_argument("--limit", type=int)
    sites_cmd = commands.add_parser("campaign-sites", help="positions on candidates' own campaign sites")
    sites_cmd.add_argument("action", choices=["hosts", "export", "save"])
    sites_cmd.add_argument("--dir", default="worksheets")
    sites_cmd.add_argument("--parts", type=int, default=6)
    sites_cmd.add_argument("--office", choices=["us_president", "us_senate", "us_house", "governor"])
    sites_cmd.add_argument("--limit", type=int)
    articles_cmd = commands.add_parser("articles", help="positions reported in Wikipedia articles, for people with no record")
    articles_cmd.add_argument("action", choices=["export", "save"])
    articles_cmd.add_argument("--dir", default="worksheets")
    articles_cmd.add_argument("--parts", type=int, default=6)
    articles_cmd.add_argument("--limit", type=int)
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
        elif args.command == "run":
            result = runner.run(conn, elections.load(args.election), runner.Options(refresh=args.refresh, label=args.label),
                                only=args.only.split(",") if args.only else None, start=args.start,
                                max_age_hours=args.max_age, skip=args.skip.split(",") if args.skip else None)
        elif args.command == "update":
            from . import update
            split = lambda text: text.split(",") if text else None
            result = update.run(conn, args.dry, split(args.source), split(args.election), args.force)
        elif args.command == "coverage":
            from . import coverage
            result = coverage.measure(conn)
        elif args.command in ("correct", "add-candidate"):
            from . import corrections
            db.migrate(conn)
            result = corrections.correct(conn, args.id, args.values, args.source, args.race, args.note) \
                if args.command == "correct" else corrections.add_candidate(conn, args.race, args.name, args.party, args.source)
        elif args.command == "vote-context":
            from . import vote_context
            from . import reused_bills
            result = vote_context.run(conn) | reused_bills.run(conn)
        elif args.command == "reasons":
            from pathlib import Path
            from . import vote_reasons
            if args.action in ("brief", "packet"):
                print(vote_reasons.BRIEF if args.action == "brief" else vote_reasons.packet(conn, args.what))
                return
            result = vote_reasons.worklist(conn, args.limit) if args.action == "worklist" else \
                vote_reasons.check(conn, Path(args.what)) if args.action == "check" else \
                vote_reasons.add(conn, Path(args.what)) if args.action == "add" else vote_reasons.apply(conn)
        elif args.command == "status":
            result = runner.status(conn, elections.load(args.election))
        elif args.command == "check":
            result = checks.run(conn, elections.load(args.election))
        elif args.command == "race-issues":
            result = race_issues.run(conn)
        elif args.command == "elections":
            result = {name: {"office": (e := elections.load(name)).office.title, "cycle": e.cycle, "races": len(e.seats),
                             "stages_not_built_for_it": sorted(e.office.unsupported)} for name in elections.known()}
        elif args.command == "judgments":
            result = judgments.apply(conn, args.force) if args.action == "apply" else judgments.status(conn)
        elif args.command == "roster":
            result = roster.run(conn, elections.load(args.election), refresh=args.refresh)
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
            result = money.run(conn, elections.load(args.election))
            if args.donors:
                result["donors"] = money.load_donors(conn, elections.load(args.election))
        elif args.command == "same-person":
            result = same_person.run(conn, dry=args.dry)
        elif args.command == "statehouse":
            db.migrate(conn)
            states = sorted(statehouse.known()) if args.state == "all" else [args.state]
            result = statehouse.run_next(conn) if args.state == "next" else {state: statehouse.run(conn, state, refresh=args.refresh, members_only=args.members_only)
                      for state in states}
            result = result if args.state == "next" else result[args.state] if args.state != "all" else {
                "states": len(result), "members": sum(r["members"] for r in result.values()),
                "already_on_file": {state: r["already_on_file"] for state, r in result.items() if r["already_on_file"]}}
        elif args.command == "offices-held":
            from . import offices_held
            result = offices_held.run(conn, refresh=args.refresh, limit=args.limit)
        elif args.command == "polls":
            result = polls.run(conn)
        elif args.command == "websites":
            result = websites.run(conn, limit=args.limit)
        elif args.command == "backtest":
            result = backtest.run(conn)
        elif args.command == "publish":
            result = publish.run(conn, cycle=args.cycle)
        elif args.command == "worksheet":
            from pathlib import Path
            from . import worksheets
            files = [Path(name) for name in args.files]
            if args.action == "export":
                result = worksheets.export(conn, Path(args.dir), args.parts, args.size)
            elif args.action == "check":
                result = worksheets.check(conn, files)
            else:
                result = worksheets.save(conn, files)
        elif args.command == "issues":
            from pathlib import Path
            from . import issue_readings
            result = (issue_readings.export(conn, Path(args.dir), args.parts, args.jurisdiction) if args.action == "export"
                      else issue_readings.save(conn, Path(args.dir)) if args.action == "save"
                      else issue_readings.apply(conn))
        elif args.command == "speeches":
            from pathlib import Path
            from . import speeches
            result = (speeches.export(conn, Path(args.dir), args.parts, args.office, args.limit) if args.action == "export"
                      else speeches.save(conn, Path(args.dir)))
        elif args.command == "campaign-sites":
            from pathlib import Path
            from . import campaign_sites
            result = (campaign_sites.hosts(conn, args.office) if args.action == "hosts"
                      else campaign_sites.export(conn, Path(args.dir), args.parts, args.office, args.limit) if args.action == "export"
                      else campaign_sites.save(conn, Path(args.dir)))
        elif args.command == "articles":
            from pathlib import Path
            from . import articles
            result = (articles.export(conn, Path(args.dir), args.parts, args.limit) if args.action == "export"
                      else articles.save(conn, Path(args.dir)))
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
    print(json.dumps(result, indent=2, default=str))
    if isinstance(result, dict) and result.get("ok") is False:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
