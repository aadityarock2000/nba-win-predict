"""Command line entry point; every stage of the pipeline is one subcommand."""

from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime

from nbawin.data import ingest
from nbawin.data.sources import EASTERN


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(prog="nbawin", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("backfill", help="download every season")
    p.add_argument("--source", choices=["auto", "archive", "nba_api", "espn"], default="auto")
    sub.add_parser("refresh", help="pull recent results and the upcoming schedule")
    sub.add_parser("train", help="full validate / test / refit / publish run")
    p = sub.add_parser("retrain", help="in-season retrain behind the promotion gate")
    p.add_argument("--min-fresh", type=int, default=None, help="fresh games required")
    sub.add_parser("slate", help="log predictions for scheduled games and settle past ones")
    args = parser.parse_args(argv)

    today = datetime.now(EASTERN).date()
    if args.cmd == "backfill":
        print(ingest.backfill(today, source=args.source))
    elif args.cmd == "refresh":
        print(f"{ingest.refresh(today):+d} games")
    elif args.cmd == "train":
        from nbawin.models.train import train

        print(json.dumps(train(), indent=2))
    elif args.cmd == "retrain":
        from nbawin.models.train import MIN_FRESH_GAMES, retrain

        needed = MIN_FRESH_GAMES if args.min_fresh is None else args.min_fresh
        print(json.dumps(retrain(needed), indent=2))
    elif args.cmd == "slate":
        from nbawin.slate import update_log

        print(json.dumps(update_log(today), indent=2))


if __name__ == "__main__":
    main()
