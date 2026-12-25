"""Bulk history from the shufinskiy/nba_data mirror of stats.nba.com.

The mirror publishes compressed play-by-play and shot charts, not game logs, so each game is
rebuilt from two files: the shot chart gives date, home and visitor; the play-by-play gives the
final score. Unlike stats.nba.com it is served by GitHub, so a clean machine or a CI runner can
rebuild the training set. Play-in games and the NBA Cup final are not in the mirror.
"""

from __future__ import annotations

import io
import tarfile

import pandas as pd
import requests

from nbawin.data.sources import COLUMNS, SourceError
from nbawin.teams import canonical

BASE = "https://raw.githubusercontent.com/shufinskiy/nba_data/main/datasets"
LAST_COMPLETE_SEASON = 2025


def _read(name: str, usecols: list[str]) -> pd.DataFrame:
    try:
        r = requests.get(f"{BASE}/{name}.tar.xz", timeout=120)
        r.raise_for_status()
    except requests.RequestException as exc:
        raise SourceError(f"archive {name}: {exc}") from exc
    with tarfile.open(fileobj=io.BytesIO(r.content), mode="r:xz") as tar:
        member = next(m for m in tar.getmembers() if m.name.endswith(".csv"))
        return pd.read_csv(tar.extractfile(member), usecols=usecols)


def games_from_events(
    shots: pd.DataFrame, plays: pd.DataFrame, season: int, stage: str
) -> pd.DataFrame:
    """Combine shot-chart metadata with the last recorded score of each game."""
    meta = shots.drop_duplicates("GAME_ID").set_index("GAME_ID")
    # Scores only ever rise, so the maximum is the final even if events are out of order.
    final = plays.groupby("gameId")[["scoreHome", "scoreAway"]].max()
    g = meta.join(final, how="inner")
    day = pd.to_datetime(g["GAME_DATE"].astype(str), format="%Y%m%d").dt.strftime("%Y-%m-%d")
    out = pd.DataFrame(
        {
            "date": day,
            "season": season,
            "stage": stage,
            "home": g["HTM"].map(canonical),
            "away": g["VTM"].map(canonical),
            "home_pts": g["scoreHome"].astype(int),
            "away_pts": g["scoreAway"].astype(int),
            # No venue flag in the feed; the 2020 bubble is the only large neutral-site block.
            "neutral": day.between("2020-07-01", "2020-10-31").astype(int),
            "source": "archive",
        }
    )
    return out.dropna(subset=["home", "away"]).reset_index(drop=True)[COLUMNS]


def fetch_archive(season: int) -> pd.DataFrame:
    frames = []
    for infix, stage in (("", "regular"), ("po_", "playoffs")):
        shots = _read(f"shotdetail_{infix}{season}", ["GAME_ID", "GAME_DATE", "HTM", "VTM"])
        plays = _read(f"nbastatsv3_{infix}{season}", ["gameId", "scoreHome", "scoreAway"])
        frames.append(games_from_events(shots, plays, season, stage))
    return pd.concat(frames, ignore_index=True)
