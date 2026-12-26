from datetime import UTC, date, datetime

import pandas as pd
import pytest

from nbawin import slate
from nbawin.data.store import load_games
from nbawin.predictor import Predictor


@pytest.fixture(scope="module")
def predictor():
    return Predictor()


def log_odds(p):
    from math import log

    return log(p / (1 - p))


@pytest.mark.parametrize("neutral", [False, True])
def test_drivers_add_up_to_the_prediction(predictor, neutral):
    p = predictor.predict("OKC", "WAS", neutral=neutral)
    assert sum(p.drivers.values()) == pytest.approx(log_odds(p.home_win_prob))


def test_neutral_games_do_not_depend_on_listing_order(predictor):
    one = predictor.predict("OKC", "WAS", neutral=True).home_win_prob
    other = predictor.predict("WAS", "OKC", neutral=True).away_win_prob
    assert one == pytest.approx(other)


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


def test_a_late_run_touches_only_games_that_have_not_started(tmp_path, monkeypatch):
    """Christmas 2026: the job ran at 19:52 UTC, after one game ended and another had started."""
    now = datetime(2026, 12, 25, 19, 52, tzinfo=UTC)
    tips = {"BOS": "2026-12-25T19:30", "LAL": "2026-12-25T22:00", "MIN": "2026-12-25T20:00"}
    away = {"BOS": "MIA", "LAL": "PHI", "MIN": "OKC", "NYK": "SAS", "GSW": "DEN"}
    schedule = pd.DataFrame(
        [["2026-12-25", "regular", h, away[h], 0, f"{t}:00+00:00"] for h, t in tips.items()],
        columns=["date", "stage", "home", "away", "neutral", "tipoff"],
    )
    monkeypatch.setattr(slate, "read_schedule", lambda: schedule)
    path = tmp_path / "log.csv"
    # NYK is final and gone from the schedule; BOS is under way; MIN starts within the lock.
    saved = [["2026-12-25", h, away[h], 0.123, "1", "morning", None] for h in ("BOS", "LAL", "NYK")]
    pd.DataFrame(saved, columns=slate.LOG_COLUMNS).to_csv(path, index=False)
    assert slate.update_log(path, now)["scheduled"] == 1
    out = pd.read_csv(path).set_index("home")
    assert sorted(out.index) == ["BOS", "LAL", "NYK"]  # MIN was never forecast in time
    assert out.loc[["BOS", "NYK"], "p_home"].tolist() == [0.123, 0.123]
    assert out.loc["LAL", "p_home"] != 0.123


def test_rest_days_ignore_other_teams_results():
    """One finished game must not push the rest of that day's games to the next day."""
    games = load_games()
    games = games[games["date"] < "2026-12-25"]
    early = games.iloc[[-1]].assign(date=pd.Timestamp("2026-12-25"), home="NYK", away="SAS")
    before = Predictor(games=games).predict("LAL", "PHI", date(2026, 12, 25))
    after = Predictor(games=pd.concat([games, early])).predict("LAL", "PHI", date(2026, 12, 25))
    assert after.date == before.date == date(2026, 12, 25)
    assert after.home_profile.rest_days == before.home_profile.rest_days
    assert after.home_win_prob == before.home_win_prob
