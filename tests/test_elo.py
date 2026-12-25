import pytest

from nbawin.features.elo import EloConfig, new_season, rating_change, win_probability


def test_win_probability_is_symmetric():
    assert win_probability(0) == 0.5
    assert win_probability(120) + win_probability(-120) == pytest.approx(1)


def test_upsets_and_blowouts_move_ratings_more():
    favourite_wins = rating_change(200, 5, k=16)
    underdog_wins = rating_change(-200, 5, k=16)
    assert 0 < favourite_wins < underdog_wins
    assert rating_change(0, 25, k=16) > rating_change(0, 3, k=16)
    assert rating_change(200, -5, k=16) == pytest.approx(-underdog_wins)


def test_new_season_regresses_toward_mean():
    assert new_season(1700, EloConfig(carryover=0.75)) == pytest.approx(1650)
