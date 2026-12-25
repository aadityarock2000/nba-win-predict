"""Read side of the data directory. Kept free of network imports so serving stays light."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from nbawin.config import RAW_DIR

KEY = ["date", "home", "away"]


def load_games(raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    """Every completed game, oldest first."""
    files = sorted(raw_dir.glob("games_*.csv"))
    if not files:
        raise FileNotFoundError(f"no game files in {raw_dir}; run `nbawin backfill`")
    games = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    games["date"] = pd.to_datetime(games["date"])
    return games.sort_values(KEY).reset_index(drop=True)
