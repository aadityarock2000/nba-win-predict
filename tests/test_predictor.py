from datetime import date

import pandas as pd
import pytest

from nbawin import slate
from nbawin.predictor import Predictor


@pytest.fixture(scope="module")
def predictor():
    return Predictor()


def log_odds(p):
    from math import log

    return log(p / (1 - p))


def test_drivers_add_up_to_the_prediction(predictor):
    """Explanations are exact: they sum to the gap from an even neutral-court game."""
    a = predictor.predict("OKC", "WAS")
    b = predictor.predict("DEN", "BOS", neutral=True)
    gap = log_odds(a.home_win_prob) - log_odds(b.home_win_prob)
    assert sum(a.drivers.values()) - sum(b.drivers.values()) == pytest.approx(gap)


@pytest.mark.parametrize(
    ("override", "up"),
    [({"elo": 1800}, True), ({"form_margin": 15}, True), ({"form_margin": -15}, False),
     ({"season_margin": 12}, True), ({"rest_days": 0}, False)],
)  # fmt: skip
def test_overrides_move_the_right_way(predictor, override, up):
    base = predictor.predict("CHI", "ORL").home_win_prob
    new = predictor.predict("CHI", "ORL", home_overrides=override).home_win_prob
    assert (new > base) is up and new != base


def test_home_court_matters(predictor):
    at_home = predictor.predict("CHI", "ORL").home_win_prob
    assert at_home > predictor.predict("CHI", "ORL", neutral=True).home_win_prob


def test_bad_requests(predictor):
    with pytest.raises(ValueError):
        predictor.predict("BOS", "BOS")
    with pytest.raises(KeyError):
        predictor.predict("XXX", "BOS")
    with pytest.raises(ValueError):
        predictor.predict("NYK", "BOS", home_overrides={"elo": 9000})
    with pytest.raises(ValueError):
        predictor.predict("NYK", "BOS", home_overrides={"wins": 3})


def test_settle_never_rewrites_probabilities():
    entries = pd.DataFrame(
        {"date": ["2024-11-01", "2024-11-02"], "home": ["BOS", "LAL"], "away": ["NYK", "DEN"],
         "p_home": [0.7, 0.4], "home_win": [None, None]}
    )  # fmt: skip
    games = pd.DataFrame(
        {"date": [pd.Timestamp("2024-11-01")], "home": ["BOS"], "away": ["NYK"],
         "home_pts": [99], "away_pts": [101]}
    )  # fmt: skip
    out = slate.settle(entries, games)
    assert out["p_home"].tolist() == [0.7, 0.4]
    assert out["home_win"].iloc[0] == 0 and pd.isna(out["home_win"].iloc[1])


def test_update_log_keeps_past_rows(tmp_path, monkeypatch):
    monkeypatch.setattr(
        slate, "read_schedule",
        lambda: pd.DataFrame({"date": ["2026-12-26"], "stage": ["regular"], "home": ["BOS"],
                              "away": ["NYK"], "neutral": [0]}),
    )  # fmt: skip
    path = tmp_path / "log.csv"
    past = ["2026-12-20", "LAL", "DEN", 0.41, "1", "2026-12-20T14:00:00+00:00", None]
    pd.DataFrame([past], columns=slate.LOG_COLUMNS).to_csv(path, index=False)
    assert slate.update_log(date(2026, 12, 26), path)["scheduled"] == 1
    out = pd.read_csv(path)
    assert out["home"].tolist() == ["LAL", "BOS"]
    assert out["p_home"].iloc[0] == 0.41
