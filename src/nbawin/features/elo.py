"""Margin-aware Elo ratings (the FiveThirtyEight formulation, constants re-tuned here)."""

from __future__ import annotations

import math
from dataclasses import dataclass

MEAN = 1500.0


@dataclass(frozen=True)
class EloConfig:
    k: float = 16.0  # update speed
    home_advantage: float = 65.0  # rating points added to the host
    carryover: float = 0.75  # share of a team's edge kept over the summer


def win_probability(diff: float) -> float:
    """P(win) for a side holding a ``diff`` rating advantage."""
    return 1.0 / (1.0 + 10.0 ** (-diff / 400.0))


def rating_change(diff: float, margin: int, k: float) -> float:
    """Points the host gains (negative: loses).

    ``diff`` is the host's pre-game advantage including home court. The multiplier rewards
    blowouts with diminishing returns, and shrinks when the favourite wins big so that strong
    teams do not inflate without bound.
    """
    won = 1.0 if margin > 0 else 0.0
    winner_diff = diff if margin > 0 else -diff
    multiplier = (abs(margin) + 3.0) ** 0.8 / (7.5 + 0.006 * winner_diff)
    return k * multiplier * (won - win_probability(diff))


def new_season(rating: float, cfg: EloConfig) -> float:
    return MEAN + cfg.carryover * (rating - MEAN)


def logit_to_elo(logit: float) -> float:
    return logit * 400.0 / math.log(10.0)
