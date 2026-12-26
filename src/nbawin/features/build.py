"""Pre-game team profiles and the matchup feature vector.

There is one code path. ``Ledger`` replays games in order and can describe any team as of any
date using only games already recorded. Training calls it before each historical game, serving
calls it after the last one, and both hand the result to ``matchup_features``. That removes the
two usual failure modes of sports models: leakage and train/serve skew.
"""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta

import pandas as pd

from nbawin.features.elo import MEAN, EloConfig, new_season, rating_change
from nbawin.features.lineup import Lineups, group_boxes

WINDOW = 10  # games in the "recent form" window
MAX_REST = 4  # rest is capped: a fifth day off adds nothing measurable
SHRINK = 5.0  # pseudo-games of league-average form, so one blowout in week 1 is not "form"

# name -> direction in which it must move P(home win); 0 leaves the model free
FEATURES: dict[str, int] = {
    "elo_diff": 1,
    "form_margin_diff": 1,
    "season_margin_diff": 1,
    "venue_margin_diff": 1,
    "home_rest": 1,
    "away_rest": -1,
    "schedule_load_diff": -1,
    "home_court": 1,
    "playoffs": 0,
}
# The trial model also sees who is available. It has not beaten the champion yet.
TRIAL_FEATURES: dict[str, int] = FEATURES | {"lineup_diff": 1}


@dataclass(frozen=True)
class TeamProfile:
    """What is known about a team before tip-off."""

    team: str
    elo: float = MEAN
    form_margin: float = 0.0  # mean point margin, last 10 games this season
    form_win_pct: float = 0.5  # win share over the same window; display only
    season_margin: float = 0.0  # mean point margin this season
    home_margin: float = 0.0  # mean margin in home games this season
    away_margin: float = 0.0  # mean margin in road games this season
    rest_days: int = MAX_REST  # full days off before this game; 0 is a back-to-back
    games_last_7: int = 0
    games_played: int = 0
    home_games: int = 0
    away_games: int = 0
    wins: int = 0
    lineup: float = 0.0  # expected lineup rating minus that of recent lineups

    def as_dict(self) -> dict:
        return asdict(self)


def _shrunk(value: float, n: int) -> float:
    return value * n / (n + SHRINK)


def matchup_features(
    home: TeamProfile, away: TeamProfile, neutral: bool = False, playoffs: bool = False
) -> dict[str, float]:
    """The model input. Every value is derived from the two profiles and the game context."""

    def form(p: TeamProfile) -> float:
        return _shrunk(p.form_margin, min(p.games_played, WINDOW))

    return {
        "elo_diff": home.elo - away.elo,
        "form_margin_diff": form(home) - form(away),
        "season_margin_diff": _shrunk(home.season_margin, home.games_played)
        - _shrunk(away.season_margin, away.games_played),
        "venue_margin_diff": _shrunk(home.home_margin, home.home_games)
        - _shrunk(away.away_margin, away.away_games),
        "lineup_diff": home.lineup - away.lineup,
        "home_rest": float(min(home.rest_days, MAX_REST)),
        "away_rest": float(min(away.rest_days, MAX_REST)),
        "schedule_load_diff": float(home.games_last_7 - away.games_last_7),
        "home_court": 0.0 if neutral else 1.0,
        "playoffs": float(playoffs),
    }


@dataclass
class _Record:
    elo: float = MEAN
    recent: deque = field(default_factory=lambda: deque(maxlen=WINDOW))
    dates: deque = field(default_factory=lambda: deque(maxlen=8))
    margin_sum: dict[bool, float] = field(default_factory=lambda: {True: 0.0, False: 0.0})
    games: dict[bool, int] = field(default_factory=lambda: {True: 0, False: 0})
    wins: int = 0


class Ledger:
    """Replays results chronologically and reports each team's state."""

    def __init__(self, elo: EloConfig | None = None):
        self.elo_cfg = elo or EloConfig()
        self.season: int | None = None
        self.last_date: date | None = None
        self.elo_trace: list[tuple[date, int, str, float]] = []  # date, season, team, rating
        self._teams: dict[str, _Record] = defaultdict(_Record)
        self.lineups = Lineups()
        # Current injury report: team -> player -> chance of playing. None when there is none.
        self.injuries: dict[str, dict[int, float]] | None = None

    def start_season(self, season: int) -> None:
        """Regress ratings toward the mean and clear in-season form."""
        if season == self.season:
            return
        if self.season is not None:
            for team, rec in self._teams.items():
                self._teams[team] = _Record(elo=new_season(rec.elo, self.elo_cfg))
        self.season = season

    def profile(self, team: str, on: date) -> TeamProfile:
        """State of ``team`` on the morning of ``on``."""
        r = self._teams[team]
        if r.dates and on <= r.dates[-1]:
            raise ValueError(f"{team} already has a result on {r.dates[-1]}; asked for {on}")
        n, n_home, n_away = sum(r.games.values()), r.games[True], r.games[False]
        rest = min((on - r.dates[-1]).days - 1, MAX_REST) if r.dates else MAX_REST
        return TeamProfile(
            team=team,
            elo=r.elo,
            form_margin=sum(r.recent) / len(r.recent) if r.recent else 0.0,
            form_win_pct=sum(m > 0 for m in r.recent) / len(r.recent) if r.recent else 0.5,
            season_margin=sum(r.margin_sum.values()) / n if n else 0.0,
            home_margin=r.margin_sum[True] / n_home if n_home else 0.0,
            away_margin=r.margin_sum[False] / n_away if n_away else 0.0,
            rest_days=rest,
            games_last_7=sum(d >= on - timedelta(days=7) for d in r.dates),
            games_played=n,
            home_games=n_home,
            away_games=n_away,
            wins=r.wins,
            lineup=self.lineups.change(team, self.season or 0, self.report(team)),
        )

    def last_played(self, team: str) -> date | None:
        dates = self._teams[team].dates
        return dates[-1] if dates else None

    def report(self, team: str) -> dict[int, float] | None:
        return None if self.injuries is None else self.injuries.get(team, {})

    def reveal(self, teams: tuple[str, str], boxes: tuple) -> None:
        """Set availability from the coming box scores. Leaks by design; see ``replay``."""
        self.injuries = None
        if all(boxes):
            self.injuries = {
                team: {p: float(p in played) for p in self.lineups.teams[team].roster}
                for team, played in zip(teams, ({r[0] for r in b} for b in boxes), strict=True)
            }

    def record(
        self, day: date, home: str, away: str, margin: int, neutral: bool, boxes: tuple = ()
    ) -> None:
        """Fold in a final result; ``margin`` is home minus away. ``boxes`` is home, away."""
        h, a = self._teams[home], self._teams[away]
        edge = 0.0 if neutral else self.elo_cfg.home_advantage
        delta = rating_change(h.elo - a.elo + edge, margin, self.elo_cfg.k)
        sides = ((home, h, margin, delta, True), (away, a, -margin, -delta, False))
        for team, rec, m, d, at_home in sides:
            rec.elo += d
            self.elo_trace.append((day, self.season, team, rec.elo))
            rec.recent.append(m)
            rec.dates.append(day)
            rec.margin_sum[at_home] += m
            rec.games[at_home] += 1
            rec.wins += m > 0
        for team, box in zip((home, away), boxes, strict=False):
            if box:
                self.lineups.record(team, self.season or 0, box)
        self.last_date = day


def replay(
    games: pd.DataFrame,
    elo: EloConfig | None = None,
    box_scores: pd.DataFrame | None = None,
    reveal_lineups: bool = False,
) -> tuple[pd.DataFrame, Ledger]:
    """Return one pre-game feature row per game, plus the ledger after the final game.

    ``reveal_lineups`` tells each row who actually played. That leaks, so it is only for
    measuring the most a perfect injury report could add.
    """
    boxes = {} if box_scores is None else group_boxes(box_scores)
    ledger, rows = Ledger(elo), []
    for g in games.itertuples(index=False):
        ledger.start_season(int(g.season))
        day = g.date.date()
        iso = day.isoformat()
        box = (boxes.get((iso, g.home)), boxes.get((iso, g.away)))
        if reveal_lineups:
            ledger.reveal((g.home, g.away), box)
        x = matchup_features(
            ledger.profile(g.home, day),
            ledger.profile(g.away, day),
            neutral=bool(g.neutral),
            playoffs=g.stage != "regular",
        )
        margin = int(g.home_pts - g.away_pts)
        rows.append(
            {"date": g.date, "season": int(g.season), "home": g.home, "away": g.away}
            | x
            | {"home_win": int(margin > 0)}
        )
        ledger.record(day, g.home, g.away, margin, bool(g.neutral), box)
    return pd.DataFrame(rows), ledger
