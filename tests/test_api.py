"""The API against the committed champion and data."""

import math
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from nbawin.api import main
from nbawin.api.schemas import Overrides
from nbawin.features.build import FEATURES
from nbawin.predictor import ADJUSTABLE, DRIVERS


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


def post(client, home="BOS", away="LAL", **extra):
    return client.post("/predict", json={"home": home, "away": away} | extra)


def test_root_redirects_to_docs(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 307
    assert r.headers["location"] == "/docs"


def test_health_reports_version_and_freshness(client):
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["model_version"]
    assert date.fromisoformat(body["data_through"]) > date(2026, 1, 1)


def test_model_exposes_metadata_and_features(client):
    body = client.get("/model").json()
    assert body["features"] == list(FEATURES)
    # Metric names differ between a full training run and an in-season retrain.
    losses = [v for k, v in body["metrics"].items() if k.endswith("log_loss")]
    assert losses and all(0 < v < math.log(2) for v in losses)


def test_teams_lists_the_league_by_elo(client):
    teams = client.get("/teams").json()
    assert len({t["team"] for t in teams}) == 30
    assert [t["elo"] for t in teams] == sorted((t["elo"] for t in teams), reverse=True)


def test_predict_happy_path(client):
    r = post(client)
    assert r.status_code == 200
    body = r.json()
    assert body["home_win_prob"] + body["away_win_prob"] == pytest.approx(1)
    assert set(body["drivers"]) == set(DRIVERS)
    assert body["home_profile"]["team"] == "BOS"
    assert body["baseline_home_win_prob"] is None


def test_drivers_account_for_the_probability(client):
    """Log-odds minus the listed drivers is the same constant for every request."""

    def unexplained(**request):
        body = post(client, **request).json()
        p = body["home_win_prob"]
        return math.log(p / (1 - p)) - sum(body["drivers"].values())

    lopsided = unexplained(home="OKC", away="WAS", away_overrides={"rest_days": 0}, playoffs=True)
    assert lopsided == pytest.approx(unexplained(neutral=True))


def test_tricodes_ignore_case(client):
    assert post(client, "bos", "Lal").json() == post(client).json()


def test_neutral_court_costs_the_home_side(client):
    assert post(client, neutral=True).json()["home_win_prob"] < post(client).json()["home_win_prob"]


@pytest.mark.parametrize("side,sign", [("home_overrides", 1), ("away_overrides", -1)])
def test_overrides_move_probability_the_right_way(client, side, sign):
    base = post(client).json()["home_win_prob"]
    strong = post(client, **{side: {"elo": 1800, "form_margin": 15}}).json()
    weak = post(client, **{side: {"elo": 1200, "form_margin": -15}}).json()
    assert strong["baseline_home_win_prob"] == weak["baseline_home_win_prob"] == base
    assert sign * (strong["home_win_prob"] - base) > 0.05
    assert sign * (weak["home_win_prob"] - base) < -0.05


def test_override_schema_covers_everything_the_predictor_adjusts():
    assert set(Overrides.model_fields) == set(ADJUSTABLE)


@pytest.mark.parametrize(
    "payload,message",
    [
        ({"home": "XXX", "away": "LAL"}, "unknown team 'XXX'"),
        ({"home": "BOS", "away": "bos"}, "different teams"),
        ({"home": "BOS"}, "Field required"),
        ({"home": "BOS", "away": "LAL", "home_overrides": {"elo": 5000}}, "1900"),
        ({"home": "BOS", "away": "LAL", "home_overrides": {"height": 7}}, "not permitted"),
        ({"home": "BOS", "away": "LAL", "date": "2099-01-01"}, "on or before"),
    ],
)
def test_invalid_requests_explain_themselves(client, payload, message):
    r = client.post("/predict", json=payload)
    assert r.status_code == 422
    assert message in r.text


def test_nan_override_is_a_client_error(client):
    raw = '{"home": "BOS", "away": "LAL", "home_overrides": {"elo": NaN}}'
    r = client.post("/predict", content=raw, headers={"content-type": "application/json"})
    assert r.status_code == 422


def test_dates_cannot_roll_the_ledger_into_an_unstarted_season(client, monkeypatch):
    service = client.app.state.service
    summer = date(service.data_through.year + 1, 7, 25)
    monkeypatch.setattr(main, "today", lambda: summer)
    with pytest.raises(ValueError, match="not started"):
        service.check_date(summer + timedelta(days=10))
    service.check_date(summer)


def test_concurrent_requests_agree(client):
    with ThreadPoolExecutor(8) as pool:
        bodies = list(pool.map(lambda _: post(client).json(), range(24)))
    assert all(b == bodies[0] for b in bodies)


def test_slate_is_empty_without_a_schedule(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SCHEDULE_PATH", tmp_path / "missing.csv")
    assert client.get("/slate").json() == []


def test_slate_prices_upcoming_games_only(client, monkeypatch, tmp_path):
    day = main.today()
    path = tmp_path / "schedule.csv"
    path.write_text(
        "date,stage,home,away,neutral\n"
        f"{day - timedelta(days=1)},regular,MIA,ORL,False\n"
        f"{day + timedelta(days=1)},regular,DEN,UTA,False\n"
        f"{day},regular,BOS,LAL,False\n"
    )
    monkeypatch.setattr(main, "SCHEDULE_PATH", path)
    games = client.get("/slate").json()
    assert [(g["date"], g["home"]) for g in games] == [
        (str(day), "BOS"),
        (str(day + timedelta(days=1)), "DEN"),
    ]
    assert games[0]["home_win_prob"] == pytest.approx(post(client).json()["home_win_prob"])
