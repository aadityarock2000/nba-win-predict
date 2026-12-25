"""Who is likely to play, and how much that changes a team.

Elo and form already contain the players who earned them. What they miss is change: a star who
got hurt last night, or one who is back. So each team gets a lineup strength for the next game,
and the feature is its difference from the lineups behind the team's recent results.

Only finished games feed the ratings. The box score of the game being predicted would say
exactly who played, and would leak: late scratches are not known before tip-off. History
therefore uses the chance that a player returns given how many games in a row he has missed.
Live predictions know more, because they have the current injury report.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

import pandas as pd

ROTATION_GAMES = 10  # a player is in the rotation if he appeared in the last ten team games
DECAY = 0.97  # weight kept per game in a player's rating; half-life about 23 games
PRIOR_MINUTES = 2500.0  # evidence needed before a rating leaves replacement level
REPLACEMENT = 0.32  # game score per minute of a freely available player
# Share of regulars who appear, by consecutive games missed; measured on 2016-17 to 2019-20.
RETURN_CHANCE = (0.95, 0.49, 0.29, 0.22, 0.11, 0.11, 0.12, 0.09, 0.07, 0.07)
QUESTIONABLE = 0.5
BASELINE_RATE = 0.06  # how quickly the "recent lineups" average follows new games


@dataclass
class Player:
    team: str = ""
    score: float = 0.0  # decayed game score
    minutes: float = 0.0  # decayed minutes
    usual_minutes: float = 0.0  # moving average when playing
    last_game: int = -99  # index of the team game he last appeared in
    season: int = 0

    @property
    def rating(self) -> float:
        """Game score per 36 minutes above replacement, pulled to zero on thin evidence."""
        above = self.score - REPLACEMENT * self.minutes
        return 36 * above / (self.minutes + PRIOR_MINUTES)


@dataclass
class _Team:
    games: int = 0
    season: int = 0
    baseline: float | None = None
    roster: set[int] = field(default_factory=set)  # everyone used this season


@dataclass(frozen=True)
class Member:
    player_id: int
    rating: float
    minutes: float
    chance: float  # that he plays the next game


class Lineups:
    """Replays box scores and answers: who should play next, and how good is that group?"""

    def __init__(self) -> None:
        self.players: dict[int, Player] = defaultdict(Player)
        self.teams: dict[str, _Team] = defaultdict(_Team)

    def rotation(self, team: str, report: dict[int, float] | None = None) -> list[Member]:
        """Players used in the last ten games, most valuable first.

        ``report`` maps listed players to their chance of playing. Unlisted players are treated
        as healthy. None means there is no report, so the return curve decides.
        """
        t = self.teams[team]
        members = []
        for pid in t.roster:
            p = self.players[pid]
            if p.team == team and p.season == t.season and t.games - p.last_game < ROTATION_GAMES:
                if report is None:
                    chance = RETURN_CHANCE[t.games - p.last_game]
                else:
                    chance = report.get(pid, RETURN_CHANCE[0])
                members.append(Member(pid, p.rating, p.usual_minutes, chance))
        return sorted(members, key=lambda m: -m.rating * m.minutes)

    @staticmethod
    def strength(members: list[Member]) -> float | None:
        """Average rating over the expected minutes; absent minutes go to those who are left."""
        minutes = sum(m.minutes * m.chance for m in members)
        if minutes < 120:  # not enough known players to describe a team
            return None
        return sum(m.rating * m.minutes * m.chance for m in members) / minutes

    def change(self, team: str, season: int, report: dict[int, float] | None = None) -> float:
        """Next lineup minus recent lineups; 0 when there is nothing to compare yet."""
        t = self.teams[team]
        if t.season != season or t.baseline is None:
            return 0.0
        now = self.strength(self.rotation(team, report))
        return 0.0 if now is None else now - t.baseline

    def record(self, team: str, season: int, box: list[tuple[int, int, float]]) -> None:
        """Fold in one team's finished game: (player_id, minutes, game_score) rows."""
        t = self.teams[team]
        if t.season != season:
            self.teams[team] = t = _Team(season=season)
        t.games += 1
        played = []
        for pid, minutes, score in box:
            p = self.players[pid]
            # Rated on what was known before the game, so the baseline cannot chase results.
            played.append(Member(pid, p.rating, minutes, 1.0))
            p.usual_minutes = minutes if p.minutes == 0 else 0.8 * p.usual_minutes + 0.2 * minutes
            p.score = DECAY * p.score + score
            p.minutes = DECAY * p.minutes + minutes
            p.team, p.season, p.last_game = team, season, t.games
        t.roster.update(pid for pid, _, _ in box)
        level = self.strength(played)
        if level is not None:
            t.baseline = (
                level
                if t.baseline is None
                else (1 - BASELINE_RATE) * t.baseline + BASELINE_RATE * level
            )


def group_boxes(box_scores: pd.DataFrame) -> dict[tuple[str, str], list[tuple[int, int, float]]]:
    """(date, team) -> player rows."""
    grouped: dict[tuple[str, str], list] = defaultdict(list)
    cols = ["date", "team", "player_id", "minutes", "game_score"]
    for day, team, pid, minutes, score in box_scores[cols].itertuples(index=False, name=None):
        grouped[day, team].append((pid, minutes, score))
    return grouped
