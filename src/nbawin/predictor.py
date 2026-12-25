"""Prediction facade used by the API, the dashboard and the nightly job."""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from nbawin.config import CHAMPION_DIR, season_of
from nbawin.data.ingest import load_games
from nbawin.features.build import FEATURES, TeamProfile, matchup_features, replay
from nbawin.models.model import WinModel
from nbawin.teams import TEAMS

# Reader-facing grouping of the ten raw features.
DRIVERS = {
    "Team strength (Elo)": ["elo_diff"],
    "Recent form": ["form_margin_diff", "form_win_pct_diff"],
    "Season margin": ["season_margin_diff", "venue_margin_diff"],
    "Rest & schedule": ["home_rest", "away_rest", "schedule_load_diff"],
    "Home court & stage": ["home_court", "playoffs"],
}

# Inputs a user may override, with the range the API accepts.
ADJUSTABLE: dict[str, tuple[float, float]] = {
    "elo": (1100, 1900),
    "form_margin": (-30, 30),
    "form_win_pct": (0, 1),
    "season_margin": (-20, 20),
    "rest_days": (0, 4),
    "games_last_7": (0, 5),
}


@dataclass(frozen=True)
class Prediction:
    home: str
    away: str
    date: date
    home_win_prob: float
    drivers: dict[str, float]  # log-odds toward the home side, relative to an even matchup
    home_profile: TeamProfile
    away_profile: TeamProfile
    model_version: str

    @property
    def away_win_prob(self) -> float:
        return 1.0 - self.home_win_prob


class Predictor:
    """Loads the champion and replays results once; predictions afterwards are cheap."""

    def __init__(self, champion_dir: Path = CHAMPION_DIR, games: pd.DataFrame | None = None):
        self.model = WinModel.load(champion_dir)
        self.meta = json.loads((champion_dir / "metadata.json").read_text())
        games = load_games() if games is None else games
        self.history, self.ledger = replay(games)
        self.data_through: date = games["date"].max().date()

    def profile(self, team: str, on: date | None = None) -> TeamProfile:
        """Current team state. Dates inside the recorded history move to the day after it."""
        if team not in TEAMS:
            raise KeyError(team)
        on = max(on or date.today(), self.data_through + timedelta(days=1))
        self._roll_to(on)
        return self.ledger.profile(team, on)

    def _roll_to(self, on: date) -> None:
        season = season_of(on)
        if self.ledger.season is not None and season > self.ledger.season:
            self.ledger.start_season(season)

    def predict(
        self,
        home: str,
        away: str,
        on: date | None = None,
        *,
        neutral: bool = False,
        playoffs: bool = False,
        home_overrides: dict | None = None,
        away_overrides: dict | None = None,
    ) -> Prediction:
        if home == away:
            raise ValueError("home and away must be different teams")
        on = max(on or date.today(), self.data_through + timedelta(days=1))
        h = _apply(self.profile(home, on), home_overrides)
        a = _apply(self.profile(away, on), away_overrides)
        x = pd.DataFrame([matchup_features(h, a, neutral, playoffs)])
        even = pd.DataFrame([_even_matchup()])
        # Report contributions against a neutral-court game between identical teams, so that
        # "home court" shows its full effect instead of its deviation from the training mean.
        parts = self.model.contributions(pd.concat([x, even], ignore_index=True))
        delta = dict(zip([*FEATURES, "base"], parts[0] - parts[1], strict=True))
        drivers = {name: float(sum(delta[f] for f in cols)) for name, cols in DRIVERS.items()}
        p = float(1 / (1 + np.exp(-parts[0].sum())))
        return Prediction(home, away, on, p, drivers, h, a, str(self.meta["version"]))


def _even_matchup() -> dict[str, float]:
    twin = TeamProfile("X")
    return matchup_features(twin, twin, neutral=True)


def _apply(profile: TeamProfile, overrides: dict | None) -> TeamProfile:
    if not overrides:
        return profile
    for name, value in overrides.items():
        if name not in ADJUSTABLE:
            raise ValueError(f"{name} cannot be overridden")
        lo, hi = ADJUSTABLE[name]
        if not lo <= value <= hi:
            raise ValueError(f"{name} must be between {lo} and {hi}")
    # Overridden form is taken at face value: early in a season the shrinkage toward average
    # would otherwise mute the very input the user is asking about.
    full = {}
    if {"form_margin", "form_win_pct", "season_margin"} & set(overrides):
        full["games_played"] = max(profile.games_played, 10)
    return replace(profile, **(full | overrides))
