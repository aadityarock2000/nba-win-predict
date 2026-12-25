"""The servable model: a log-odds average of one or more components.

Averaging in log-odds space (not probability space) keeps explanations exact. Each component is
additive in log-odds, so the blend's per-feature contributions sum to its prediction.
Artifacts are a JSON file and LightGBM's text format: no pickles, readable anywhere.
"""

from __future__ import annotations

import json
import warnings
from dataclasses import dataclass
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from nbawin.features.build import FEATURES

NAMES = list(FEATURES)
LGB_PARAMS = {
    "objective": "binary", "learning_rate": 0.03, "num_leaves": 7, "min_child_samples": 50,
    "reg_lambda": 20.0, "subsample": 0.8, "subsample_freq": 1, "colsample_bytree": 0.7,
    "monotone_constraints": list(FEATURES.values()),
    "seed": 7, "deterministic": True, "force_row_wise": True, "verbosity": -1,
}  # fmt: skip
LGB_ROUNDS = 200


def sigmoid(z):
    return 1.0 / (1.0 + np.exp(-z))


@dataclass
class ConstantModel:
    """Baseline: every home team wins at the historical home rate."""

    logit: float

    @classmethod
    def fit(cls, x: pd.DataFrame, y: pd.Series) -> ConstantModel:
        p = float(y.mean())
        return cls(float(np.log(p / (1 - p))))

    def contributions(self, x: pd.DataFrame) -> np.ndarray:
        out = np.zeros((len(x), len(NAMES) + 1))
        out[:, -1] = self.logit
        return out


@dataclass
class LinearModel:
    """Logistic regression, optionally restricted to a subset of features."""

    coef: np.ndarray  # per raw feature unit; zero for unused features
    center: np.ndarray
    intercept: float

    @classmethod
    def fit(
        cls, x: pd.DataFrame, y: pd.Series, use: list[str] | None = None, c: float = 0.1
    ) -> LinearModel:
        # Imported here so that serving a saved model does not need scikit-learn.
        from sklearn.linear_model import LogisticRegression

        mask = np.array([use is None or n in use for n in NAMES])
        raw = x[NAMES].to_numpy(float)
        mean, std = raw.mean(0), raw.std(0)
        std[std == 0] = 1.0
        with warnings.catch_warnings():
            # scikit-learn 1.10 renames C to alpha; C works on every version supported here.
            warnings.simplefilter("ignore", FutureWarning)
            lr = LogisticRegression(C=c, max_iter=1000).fit(((raw - mean) / std)[:, mask], y)
        coef = np.zeros(len(NAMES))
        coef[mask] = lr.coef_[0] / std[mask]
        return cls(coef, mean, float(lr.intercept_[0]))

    def contributions(self, x: pd.DataFrame) -> np.ndarray:
        parts = (x[NAMES].to_numpy(float) - self.center) * self.coef
        return np.column_stack([parts, np.full(len(x), self.intercept)])


@dataclass
class BoostedModel:
    """LightGBM with monotone constraints: more rest or a better rating never hurts."""

    booster: lgb.Booster

    @classmethod
    def fit(cls, x: pd.DataFrame, y: pd.Series, **overrides) -> BoostedModel:
        params = LGB_PARAMS | overrides
        rounds = params.pop("num_boost_round", LGB_ROUNDS)
        data = lgb.Dataset(x[NAMES].astype(float), label=y)
        return cls(lgb.train(params, data, num_boost_round=rounds))

    def contributions(self, x: pd.DataFrame) -> np.ndarray:
        # TreeSHAP values in log-odds; the last column is the expected value.
        return np.asarray(self.booster.predict(x[NAMES].astype(float), pred_contrib=True))


@dataclass
class WinModel:
    kind: str
    parts: list

    def contributions(self, x: pd.DataFrame) -> np.ndarray:
        """Log-odds contribution per feature, plus the base value in the last column."""
        return np.mean([p.contributions(x) for p in self.parts], axis=0)

    def predict(self, x: pd.DataFrame) -> np.ndarray:
        """P(home win)."""
        return sigmoid(self.contributions(x).sum(axis=1))

    def save(self, path: Path) -> None:
        path.mkdir(parents=True, exist_ok=True)
        spec: dict = {"kind": self.kind, "features": NAMES, "parts": []}
        for p in self.parts:
            if isinstance(p, LinearModel):
                spec["parts"].append(
                    {"type": "linear", "coef": p.coef.tolist(), "center": p.center.tolist(),
                     "intercept": p.intercept}
                )  # fmt: skip
            elif isinstance(p, BoostedModel):
                p.booster.save_model(str(path / "lightgbm.txt"))
                spec["parts"].append({"type": "lightgbm", "file": "lightgbm.txt"})
            else:
                spec["parts"].append({"type": "constant", "logit": p.logit})
        (path / "model.json").write_text(json.dumps(spec, indent=2) + "\n")

    @classmethod
    def load(cls, path: Path) -> WinModel:
        spec = json.loads((path / "model.json").read_text())
        if spec["features"] != NAMES:
            raise ValueError("model was trained on a different feature set; retrain it")
        parts = []
        for p in spec["parts"]:
            if p["type"] == "linear":
                parts.append(
                    LinearModel(np.array(p["coef"]), np.array(p["center"]), p["intercept"])
                )
            elif p["type"] == "lightgbm":
                parts.append(BoostedModel(lgb.Booster(model_file=str(path / p["file"]))))
            else:
                parts.append(ConstantModel(p["logit"]))
        return cls(spec["kind"], parts)


def fit(kind: str, x: pd.DataFrame, y: pd.Series) -> WinModel:
    """Train one of the candidate recipes."""
    recipes = {
        "home_rate": [lambda: ConstantModel.fit(x, y)],
        "elo_only": [lambda: LinearModel.fit(x, y, use=["elo_diff", "home_court"])],
        "logistic": [lambda: LinearModel.fit(x, y)],
        "lightgbm": [lambda: BoostedModel.fit(x, y)],
        "blend": [lambda: LinearModel.fit(x, y), lambda: BoostedModel.fit(x, y)],
    }
    return WinModel(kind, [make() for make in recipes[kind]])


CANDIDATES = ["home_rate", "elo_only", "logistic", "lightgbm", "blend"]
