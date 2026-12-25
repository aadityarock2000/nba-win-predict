"""Command line entry point; every stage of the pipeline is one subcommand."""

from __future__ import annotations

import argparse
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
    args = parser.parse_args(argv)

    today = datetime.now(EASTERN).date()
    if args.cmd == "backfill":
        print(ingest.backfill(today, source=args.source))
    elif args.cmd == "refresh":
        print(f"{ingest.refresh(today):+d} games")


if __name__ == "__main__":
    main()
