"""Incremental ingest: keep one tidy CSV per season under ``data/raw``.

CSV rather than parquet is deliberate. The files are small (about 1,300 rows a season) and the
nightly job commits them, so each day's new results are a readable git diff.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from nbawin.config import FIRST_SEASON, RAW_DIR, SCHEDULE_PATH, season_of
from nbawin.data.sources import COLUMNS, SourceError, fetch_espn, fetch_nba_api

log = logging.getLogger(__name__)
KEY = ["date", "home", "away"]


class DataQualityError(ValueError):
    """Ingested data violates an invariant. Fail the run instead of training on it."""


def validate(games: pd.DataFrame) -> None:
    """Invariants for completed games."""
    problems = []
    if games.duplicated(KEY).any():
        problems.append("duplicate games")
    if (games["home"] == games["away"]).any():
        problems.append("team playing itself")
    if games[["home_pts", "away_pts"]].isna().any().any():
        problems.append("missing scores")
    elif (games["home_pts"] == games["away_pts"]).any():
        problems.append("tied final score")
    elif not games[["home_pts", "away_pts"]].stack().between(50, 200).all():
        problems.append("implausible score")
    per_day = pd.concat([games[["date", "home"]].set_axis(["date", "t"], axis=1),
                         games[["date", "away"]].set_axis(["date", "t"], axis=1)])  # fmt: skip
    if per_day.duplicated().any():
        problems.append("team playing twice in a day")
    if problems:
        raise DataQualityError("; ".join(problems))


def season_window(season: int) -> tuple[date, date]:
    if season == 2019:  # suspended in March 2020, finished in the bubble
        return date(2019, 10, 1), date(2020, 10, 31)
    if season == 2020:
        return date(2020, 12, 1), date(2021, 7, 31)
    return date(season, 10, 1), date(season + 1, 7, 15)


def fetch_season(season: int, today: date, source: str = "auto") -> pd.DataFrame:
    """Completed and upcoming games for one season, trying the league's feed first."""
    if source in {"auto", "nba_api"}:
        try:
            return fetch_nba_api(season)
        except SourceError as exc:
            if source == "nba_api":
                raise
            log.warning("nba_api unavailable, falling back to ESPN: %s", exc)
    start, end = season_window(season)
    return fetch_espn(start, min(end, today))


def write_season(season: int, games: pd.DataFrame, raw_dir: Path = RAW_DIR) -> int:
    """Merge into the season file (new rows win) and return the change in row count."""
    path = raw_dir / f"games_{season}.csv"
    done = games.dropna(subset=["home_pts", "away_pts"])
    old = pd.read_csv(path) if path.exists() else pd.DataFrame(columns=COLUMNS)
    merged = done if old.empty else pd.concat([old, done], ignore_index=True)
    if merged.empty:
        return 0
    merged = merged.drop_duplicates(KEY, keep="last").sort_values(KEY).reset_index(drop=True)
    merged = merged.astype({"home_pts": int, "away_pts": int, "season": int, "neutral": int})
    validate(merged)
    raw_dir.mkdir(parents=True, exist_ok=True)
    merged[COLUMNS].to_csv(path, index=False)
    return len(merged) - len(old)


def backfill(today: date, first: int = FIRST_SEASON, source: str = "auto") -> dict[int, int]:
    """Fetch every season from scratch."""
    added = {}
    for season in range(first, season_of(today) + 1):
        added[season] = write_season(season, fetch_season(season, today, source))
        log.info("season %s: %+d games", season, added[season])
        if source == "auto":  # one failed probe is enough; do not pay the timeout per season
            sources = set(pd.read_csv(RAW_DIR / f"games_{season}.csv")["source"])
            source = "espn" if "espn" in sources else "auto"
    return added


def refresh(today: date, lookback: int = 10, lookahead: int = 7) -> int:
    """Nightly update: re-read recent days (late corrections included) and the next week."""
    window = fetch_espn(today - timedelta(days=lookback), today + timedelta(days=lookahead))
    added = 0
    for season, games in window.groupby("season"):
        added += write_season(int(season), games)
    upcoming = window[window["home_pts"].isna() & (window["date"] >= today.isoformat())]
    SCHEDULE_PATH.parent.mkdir(parents=True, exist_ok=True)
    upcoming[["date", "stage", "home", "away", "neutral"]].sort_values(KEY).to_csv(
        SCHEDULE_PATH, index=False
    )
    return added


def load_games(raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    """Every completed game, oldest first."""
    files = sorted(raw_dir.glob("games_*.csv"))
    if not files:
        raise FileNotFoundError(f"no game files in {raw_dir}; run `nbawin backfill`")
    games = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    games["date"] = pd.to_datetime(games["date"])
    return games.sort_values(KEY).reset_index(drop=True)
