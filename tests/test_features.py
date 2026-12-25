from datetime import date

import numpy as np
import pandas as pd
import pytest

from nbawin.data.store import load_box_scores, load_games
from nbawin.features.build import (
    FEATURES,
    TRIAL_FEATURES,
    Ledger,
    TeamProfile,
    matchup_features,
    replay,
)


@pytest.fixture(scope="module")
def games():
    g = load_games()
    return g[g["season"].isin([2023, 2024])].reset_index(drop=True)


def test_features_ignore_the_future(games):
    """Rewriting every later result must not change a single earlier feature row."""
    cut = 1500
    tampered = games.copy()
    later = tampered.index >= cut
    tampered.loc[later, ["home_pts", "away_pts"]] = tampered.loc[
        later, ["away_pts", "home_pts"]
    ].to_numpy()
    names = list(FEATURES)
    original, _ = replay(games)
    changed, _ = replay(tampered)
    # Row `cut` itself is included: its own result must not leak into its features.
    pd.testing.assert_frame_equal(original.loc[:cut, names], changed.loc[:cut, names])
    assert not original.loc[cut + 1 :, names].equals(changed.loc[cut + 1 :, names])


def test_serving_features_match_training_features(games):
    """The row built live for a game equals the row training sees for it."""
    k = 1800
    boxes = load_box_scores(2023)
    trained, _ = replay(games.iloc[: k + 1], box_scores=boxes)
    _, ledger = replay(games.iloc[:k], box_scores=boxes)
    g = games.iloc[k]
    day = g["date"].date()
    live = matchup_features(
        ledger.profile(g["home"], day), ledger.profile(g["away"], day),
        bool(g["neutral"]), g["stage"] != "regular",
    )  # fmt: skip
    assert live == pytest.approx(trained.iloc[-1][list(TRIAL_FEATURES)].to_dict())
    assert live["lineup_diff"] != 0


def test_elo_is_zero_sum(games):
    _, ledger = replay(games)
    ratings = [ledger.profile(t, date(2026, 7, 1)).elo for t in games["home"].unique()]
    assert np.mean(ratings) == pytest.approx(1500)


def test_rest_and_load():
    ledger = Ledger()
    ledger.start_season(2024)
    for d in (1, 3, 4):
        ledger.record(date(2024, 11, d), "BOS", "NYK", 10, False)
    p = ledger.profile("BOS", date(2024, 11, 5))
    assert (p.rest_days, p.games_last_7, p.form_margin, p.form_win_pct) == (0, 3, 10, 1.0)
    assert ledger.profile("BOS", date(2024, 11, 7)).rest_days == 2
    assert ledger.profile("BOS", date(2024, 11, 30)).rest_days == 4  # capped
    with pytest.raises(ValueError):
        ledger.profile("BOS", date(2024, 11, 4))


def test_new_season_clears_form_and_keeps_part_of_rating():
    ledger = Ledger()
    ledger.start_season(2024)
    ledger.record(date(2025, 4, 1), "BOS", "NYK", 20, False)
    before = ledger.profile("BOS", date(2025, 4, 3)).elo
    ledger.start_season(2025)
    p = ledger.profile("BOS", date(2025, 10, 21))
    assert p.games_played == 0 and p.form_margin == 0
    assert 1500 < p.elo < before


def test_small_samples_are_shrunk():
    one = TeamProfile("A", form_margin=30, games_played=1)
    ten = TeamProfile("A", form_margin=30, games_played=10)
    base = TeamProfile("B")
    a, b = (matchup_features(p, base)["form_margin_diff"] for p in (one, ten))
    assert 0 < a < b < 30
