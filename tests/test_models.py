import json

import numpy as np
import pandas as pd
import pytest

from nbawin.features.build import FEATURES
from nbawin.models import train as T
from nbawin.models.evaluate import paired_bootstrap, score
from nbawin.models.model import NAMES, WinModel, fit


@pytest.fixture(scope="module")
def data():
    d = T.training_table()
    return d[d["season"] >= 2022].reset_index(drop=True)


@pytest.fixture(scope="module")
def blend(data):
    past = data[data["season"] < 2025]
    return fit("blend", past[NAMES], past["home_win"])


def test_save_load_round_trip(blend, data, tmp_path):
    blend.save(tmp_path)
    x = data[NAMES].tail(50)
    np.testing.assert_allclose(WinModel.load(tmp_path).predict(x), blend.predict(x), rtol=1e-9)


def test_load_rejects_other_feature_sets(blend, tmp_path):
    blend.save(tmp_path)
    spec = json.loads((tmp_path / "model.json").read_text())
    spec["features"] = spec["features"][:-1]
    (tmp_path / "model.json").write_text(json.dumps(spec))
    with pytest.raises(ValueError, match="feature set"):
        WinModel.load(tmp_path)


def test_every_component_respects_feature_directions(blend, data):
    """Better inputs may never lower the probability, whatever the other features are."""
    x = data[NAMES].sample(200, random_state=0)
    for part in blend.parts:
        model = WinModel("single", [part])
        for name, sign in FEATURES.items():
            lo, hi = x.assign(**{name: data[name].min()}), x.assign(**{name: data[name].max()})
            assert (sign * (model.predict(hi) - model.predict(lo)) >= -1e-12).all(), name


def test_model_has_skill_out_of_sample(blend, data):
    test = data[data["season"] == 2025]
    s = score(test["home_win"], blend.predict(test[NAMES]))
    assert s["log_loss"] < 0.62 and s["accuracy"] > 0.65 and s["ece"] < 0.06


def test_walk_forward_trains_only_on_the_past(data, monkeypatch):
    seen = []

    class Dummy:
        def predict(self, x):
            return np.full(len(x), 0.5)

    monkeypatch.setattr(T, "fit", lambda kind, x, y: seen.append(x.index.max()) or Dummy())
    T.walk_forward(data, "blend", [2023, 2024])
    first = data.groupby("season").apply(lambda g: g.index.min(), include_groups=False)
    assert seen == [first[2023] - 1, first[2024] - 1]


def test_paired_bootstrap_detects_direction():
    y = np.array([0, 1] * 200)
    good, bad = np.where(y == 1, 0.8, 0.2), np.full(400, 0.5)
    mean, lo, hi = paired_bootstrap(y, good, bad)
    assert lo <= mean <= hi < 0


def _champion(tmp_path, model, through):
    model.save(tmp_path)
    meta = {"kind": "blend", "trained_through": through, "version": "1"}
    (tmp_path / "metadata.json").write_text(json.dumps(meta))


def test_retrain_waits_for_enough_games(blend, data, tmp_path, monkeypatch):
    monkeypatch.setattr(T, "CHAMPION_DIR", tmp_path)
    monkeypatch.setattr(T, "training_table", lambda: data)
    _champion(tmp_path, blend, data["date"].max().date().isoformat())
    assert T.retrain() == {"promoted": False, "reason": "0 fresh games, need 150"}


@pytest.mark.parametrize("sabotage", [False, True])
def test_retrain_gate(blend, data, tmp_path, monkeypatch, sabotage):
    monkeypatch.setattr(T, "CHAMPION_DIR", tmp_path)
    monkeypatch.setattr(T, "training_table", lambda: data)
    published = []
    monkeypatch.setattr(T, "publish", lambda *a, **k: published.append(a))
    _champion(tmp_path, blend, "2026-01-01")
    if sabotage:  # a challenger trained on flipped labels must never ship
        real = T.fit
        monkeypatch.setattr(T, "fit", lambda kind, x, y: real(kind, x, 1 - y))
    outcome = T.retrain()
    assert outcome["promoted"] is not sabotage
    assert bool(published) is not sabotage


def test_publish_registers_and_exports(data, tmp_path, monkeypatch):
    """The registered MLflow version and the exported champion give the same answer."""
    mlflow = pytest.importorskip("mlflow")
    monkeypatch.setenv("MLFLOW_TRACKING_URI", f"sqlite:///{tmp_path}/t.db")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(T, "CHAMPION_DIR", tmp_path / "champion")
    model = fit("logistic", data[NAMES], data["home_win"])
    meta = T.publish(model, data, {"m": 1.0}, "test")
    x = data[NAMES].tail(5).astype(float)
    registered = mlflow.pyfunc.load_model(f"models:/{T.REGISTERED_NAME}@champion")
    np.testing.assert_allclose(registered.predict(x), WinModel.load(T.CHAMPION_DIR).predict(x))
    assert meta["version"] == "1"
    assert pd.Timestamp(meta["trained_through"]) == data["date"].max()
