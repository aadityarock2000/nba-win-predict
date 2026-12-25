"""The servable model: a log-odds average of one or more components.

Averaging in log-odds space (not probability space) keeps explanations exact. Each component is
additive in log-odds, so the blend's per-feature contributions sum to its prediction.
Artifacts are a JSON file and LightGBM's text format: no pickles, readable anywhere.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from nbawin.features.build import FEATURES, TRIAL_FEATURES

NAMES = list(FEATURES)
TRIAL_NAMES = list(TRIAL_FEATURES)
LGB_PARAMS = {
    "objective": "binary", "learning_rate": 0.03, "num_leaves": 7, "min_child_samples": 50,
    "reg_lambda": 20.0, "subsample": 0.8, "subsample_freq": 1, "colsample_bytree": 0.7,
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
        out = np.zeros((len(x), x.shape[1] + 1))
        out[:, -1] = self.logit
        return out


@dataclass
class LinearModel:
    """L2-regularised logistic regression with sign constraints.

    The form features are collinear. Left free, the fit gives some of them the wrong sign and
    offsets it elsewhere: harmless for accuracy, nonsense once someone moves a single input.
    The coefficients therefore obey the same directions as the boosted trees.
    """

    coef: np.ndarray  # per raw feature unit; zero for unused features
    center: np.ndarray
    intercept: float

    @classmethod
    def fit(
        cls, x: pd.DataFrame, y: pd.Series, use: list[str] | None = None, l2: float = 10.0
    ) -> LinearModel:
        from scipy.optimize import minimize

        raw, target = x.to_numpy(float), np.asarray(y, dtype=float)
        center, scale = raw.mean(0), raw.std(0)
        scale[scale == 0] = 1.0
        z = np.column_stack([(raw - center) / scale, np.ones(len(raw))])
        penalty = np.append(np.full(x.shape[1], l2), 0.0)  # the intercept is not shrunk

        def objective(w: np.ndarray) -> tuple[float, np.ndarray]:
            eta = z @ w
            loss = np.logaddexp(0, eta).sum() - target @ eta + 0.5 * penalty @ w**2
            return loss, z.T @ (sigmoid(eta) - target) + penalty * w

        direction = {1: (0, None), -1: (None, 0), 0: (None, None)}
        bounds = [
            direction[TRIAL_FEATURES[name]] if use is None or name in use else (0, 0)
            for name in x.columns
        ]
        w = minimize(
            objective, np.zeros(z.shape[1]), jac=True, method="L-BFGS-B",
            bounds=[*bounds, (None, None)],
        ).x  # fmt: skip
        return cls(w[:-1] / scale, center, float(w[-1]))

    def contributions(self, x: pd.DataFrame) -> np.ndarray:
        parts = (x.to_numpy(float) - self.center) * self.coef
        return np.column_stack([parts, np.full(len(x), self.intercept)])


@dataclass
class BoostedModel:
    """LightGBM with monotone constraints: more rest or a better rating never hurts."""

    booster: lgb.Booster

    @classmethod
    def fit(cls, x: pd.DataFrame, y: pd.Series, **overrides) -> BoostedModel:
        signs = [TRIAL_FEATURES[name] for name in x.columns]
        params = LGB_PARAMS | {"monotone_constraints": signs} | overrides
        rounds = params.pop("num_boost_round", LGB_ROUNDS)
        data = lgb.Dataset(x.astype(float), label=y)
        return cls(lgb.train(params, data, num_boost_round=rounds))

    def contributions(self, x: pd.DataFrame) -> np.ndarray:
        # TreeSHAP values in log-odds; the last column is the expected value.
        return np.asarray(self.booster.predict(x.astype(float), pred_contrib=True))


@dataclass
class WinModel:
    kind: str
    parts: list
    names: list[str] = field(default_factory=lambda: NAMES)  # inputs, in training order

    def contributions(self, x: pd.DataFrame) -> np.ndarray:
        """Log-odds contribution per feature, plus the base value in the last column."""
        return np.mean([p.contributions(x[self.names]) for p in self.parts], axis=0)

    def predict(self, x: pd.DataFrame) -> np.ndarray:
        """P(home win)."""
        return sigmoid(self.contributions(x).sum(axis=1))

    def save(self, path: Path) -> None:
        path.mkdir(parents=True, exist_ok=True)
        spec: dict = {"kind": self.kind, "features": self.names, "parts": []}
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
        if spec["features"] not in (NAMES, TRIAL_NAMES):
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
        return cls(spec["kind"], parts, spec["features"])


def fit(kind: str, x: pd.DataFrame, y: pd.Series) -> WinModel:
    """Train one of the candidate recipes on the columns of ``x``."""
    recipes = {
        "home_rate": [lambda: ConstantModel.fit(x, y)],
        "elo_only": [lambda: LinearModel.fit(x, y, use=["elo_diff", "home_court"])],
        "logistic": [lambda: LinearModel.fit(x, y)],
        "lightgbm": [lambda: BoostedModel.fit(x, y)],
        "blend": [lambda: LinearModel.fit(x, y), lambda: BoostedModel.fit(x, y)],
    }
    return WinModel(kind, [make() for make in recipes[kind]], list(x.columns))


CANDIDATES = ["home_rate", "elo_only", "logistic", "lightgbm", "blend"]
