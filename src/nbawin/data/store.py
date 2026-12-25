"""Read side of the data directory. Kept free of network imports so serving stays light."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from nbawin.config import FIRST_SEASON, RAW_DIR

KEY = ["date", "home", "away"]
PLAYER_NAMES = RAW_DIR / "player_names.csv"


def player_path(season: int) -> Path:
    return RAW_DIR / f"players_{season}.csv"


def injury_path(season: int) -> Path:
    return RAW_DIR / f"injuries_{season}.csv"


def load_games(raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    """Every completed game, oldest first."""
    files = sorted(raw_dir.glob("games_*.csv"))
    if not files:
        raise FileNotFoundError(f"no game files in {raw_dir}; run `nbawin backfill`")
    games = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    games["date"] = pd.to_datetime(games["date"])
    return games.sort_values(KEY).reset_index(drop=True)


def load_box_scores(since: int = FIRST_SEASON, raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    """Player lines from season ``since`` on; empty before the first download."""
    files = [f for f in sorted(raw_dir.glob("players_*.csv")) if int(f.stem[-4:]) >= since]
    if not files:
        return pd.DataFrame(columns=[*KEY, "team", "player_id", "minutes", "game_score"])
    return pd.concat((pd.read_csv(f) for f in files), ignore_index=True)


def load_injuries(season: int, raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    """The latest injury snapshot of a season: date, team, player_id, status, name."""
    path = raw_dir / injury_path(season).name
    if not path.exists():
        return pd.DataFrame(columns=["date", "team", "player_id", "status", "name"])
    report = pd.read_csv(path)
    report = report[report["date"] == report["date"].max()]
    return report.merge(pd.read_csv(raw_dir / PLAYER_NAMES.name), on="player_id", how="left")
