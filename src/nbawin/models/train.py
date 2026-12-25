"""Time-aware training, model selection, tracking and promotion.

Protocol
  2015-16          Elo burn-in, never trained on
  2020-21..2024-25 walk-forward validation: each season is predicted by a model that has only
                   seen earlier seasons; the candidate with the lowest mean log-loss is chosen
  2025-26          held-out test, scored after selection
The chosen recipe is then refit on every game and published to ``models/champion``.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from nbawin.config import CHAMPION_DIR, REPORTS_DIR, ROOT, TRIAL_DIR
from nbawin.data.store import load_box_scores, load_games
from nbawin.features.build import replay
from nbawin.features.elo import EloConfig
from nbawin.models.evaluate import paired_bootstrap, reliability, score
from nbawin.models.model import (
    CANDIDATES,
    LGB_PARAMS,
    LGB_ROUNDS,
    NAMES,
    TRIAL_NAMES,
    WinModel,
    fit,
)

log = logging.getLogger(__name__)

BURN_IN = 2015
VALIDATION = [2020, 2021, 2022, 2023, 2024]
TEST_SEASON = 2025
EXPERIMENT = "nba-win-probability"
REGISTERED_NAME = "nba-win-probability"

MIN_FRESH_GAMES = 150  # about three weeks of results
TOLERANCE = 0.005  # log-loss a challenger may give up and still replace a staler champion


# --- evaluation --------------------------------------------------------------------------


def walk_forward(data: pd.DataFrame, kind: str, seasons: list[int]) -> pd.DataFrame:
    """Out-of-sample predictions, one expanding-window fold per season."""
    out = []
    for season in seasons:
        past, now = data[data["season"] < season], data[data["season"] == season]
        model = fit(kind, past[NAMES], past["home_win"])
        out.append(now[["date", "season", "home", "away", "home_win"]].assign(
            p=model.predict(now[NAMES])))  # fmt: skip
    return pd.concat(out, ignore_index=True)


def compare_candidates(data: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    """Mean per-season validation metrics per candidate, and the winner on log-loss."""
    rows = []
    for kind in CANDIDATES:
        preds = walk_forward(data, kind, VALIDATION)
        folds = [score(f["home_win"], f["p"]) for _, f in preds.groupby("season")]
        rows.append({"model": kind} | pd.DataFrame(folds).mean().to_dict())
    table = pd.DataFrame(rows).set_index("model")
    return table, str(table["log_loss"].idxmin())


# --- tracking ----------------------------------------------------------------------------


def _mlflow():
    """MLflow pointed at the configured store: local SQLite unless the environment overrides it."""
    os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")
    os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
    import mlflow

    local = f"sqlite:///{ROOT}/mlflow.db"
    uri = os.environ.get("MLFLOW_TRACKING_URI", local)
    mlflow.set_tracking_uri(uri)
    if mlflow.get_experiment_by_name(EXPERIMENT) is None:
        artifacts = (ROOT / "mlartifacts").as_uri() if uri == local else None
        mlflow.create_experiment(EXPERIMENT, artifacts)
    mlflow.set_experiment(EXPERIMENT)
    return mlflow


def _track(model: WinModel, params: dict, metrics: dict, tags: dict, artifacts: list[Path]) -> str:
    """Log a run, register the model, move its role's alias. Returns the version."""
    mlflow = _mlflow()
    from nbawin.models.mlflow_model import WinModelPyfunc

    with mlflow.start_run(run_name=f"{model.kind}-{params['trained_through']}"):
        mlflow.log_params(params)
        mlflow.log_metrics(metrics)
        mlflow.set_tags(tags)
        for path in artifacts:
            mlflow.log_artifact(str(path))
        with tempfile.TemporaryDirectory() as tmp:
            model.save(Path(tmp) / "model")
            info = mlflow.pyfunc.log_model(
                name="model",
                python_model=WinModelPyfunc(),
                artifacts={"model_dir": str(Path(tmp) / "model")},
                registered_model_name=REGISTERED_NAME,
                pip_requirements=["lightgbm", "scikit-learn", "pandas", "numpy"],
            )
    version = str(info.registered_model_version)
    mlflow.MlflowClient().set_registered_model_alias(REGISTERED_NAME, tags["stage"], version)
    return version


def log_candidates(table: pd.DataFrame) -> None:
    """One MLflow run per candidate, so the comparison is browsable in the UI."""
    mlflow = _mlflow()
    for kind, row in table.iterrows():
        with mlflow.start_run(run_name=f"cv-{kind}"):
            mlflow.set_tags({"stage": "validation", "candidate": kind})
            if kind in {"lightgbm", "blend"}:
                mlflow.log_params({f"lgb_{k}": v for k, v in LGB_PARAMS.items()})
            mlflow.log_metrics({f"cv_{k}": v for k, v in row.items()})


def publish(
    model: WinModel, data: pd.DataFrame, metrics: dict, reason: str, artifacts=(), role="champion"
) -> dict:
    """Register in MLflow, then export the files that the API and dashboard load."""
    folder = {"champion": CHAMPION_DIR, "trial": TRIAL_DIR}[role]
    elo = EloConfig()
    through = data["date"].max().date().isoformat()
    params = {
        "kind": model.kind, "trained_through": through, "training_games": len(data),
        "elo_k": elo.k, "elo_home": elo.home_advantage, "elo_carryover": elo.carryover,
        "lgb_rounds": LGB_ROUNDS,
    }  # fmt: skip
    version = _track(model, params, metrics, {"stage": role, "reason": reason}, artifacts)
    model.save(folder)
    meta = params | {
        "version": version,
        "trained_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "reason": reason,
        "metrics": {k: round(v, 4) for k, v in metrics.items()},
    }
    (folder / "metadata.json").write_text(json.dumps(meta, indent=2) + "\n")
    log.info("published %s version %s (%s)", role, version, reason)
    return meta


def publish_trial(data: pd.DataFrame, kind: str) -> dict:
    """Same recipe and games as the champion, plus player availability. Only logged, never served
    as the answer: the live record decides whether it takes over."""
    model = fit(kind, data[TRIAL_NAMES], data["home_win"])
    return publish(model, data, {}, "live trial of player availability", role="trial")


# --- entry points ------------------------------------------------------------------------


def training_table() -> pd.DataFrame:
    data, _ = replay(load_games(), box_scores=load_box_scores())
    return data[data["season"] > BURN_IN].reset_index(drop=True)


def train() -> dict:
    """Full protocol: validate every candidate, test the winner, refit, publish."""
    data = training_table()
    table, best = compare_candidates(data)
    log.info("validation\n%s\nselected: %s", table.round(4), best)
    log_candidates(table)

    test = {k: walk_forward(data, k, [TEST_SEASON]) for k in CANDIDATES}
    y = test[best]["home_win"].to_numpy()
    results = {
        "selected": best,
        "validation_seasons": VALIDATION,
        "test_season": TEST_SEASON,
        "test_games": len(y),
        "validation": table.round(4).to_dict("index"),
        "test": {k: {m: round(v, 4) for m, v in score(y, f["p"]).items()} for k, f in test.items()},
        "test_log_loss_vs": {
            k: dict(zip(["mean", "low", "high"],
                        np.round(paired_bootstrap(y, test[best]["p"], test[k]["p"]), 4).tolist(),
                        strict=True))
            for k in CANDIDATES if k != best
        },
    }  # fmt: skip
    REPORTS_DIR.mkdir(exist_ok=True)
    out = REPORTS_DIR / "metrics.json"
    out.write_text(json.dumps(results, indent=2) + "\n")
    backtest = REPORTS_DIR / "backtest.csv"
    test[best].round({"p": 4}).to_csv(backtest, index=False)
    reliability(y, test[best]["p"]).round(4).to_csv(REPORTS_DIR / "reliability.csv", index=False)

    metrics = {f"test_{k}": v for k, v in results["test"][best].items()}
    metrics["cv_log_loss"] = float(table.loc[best, "log_loss"])
    final = fit(best, data[NAMES], data["home_win"])
    publish_trial(data, best)
    return publish(final, data, metrics, "full training run", [out, backtest])


def gate(champion_loss: float, challenger_loss: float) -> bool:
    """Non-inferiority: fresher data wins ties, a clearly worse challenger is rejected."""
    return challenger_loss <= champion_loss + TOLERANCE


def retrain(min_fresh: int = MIN_FRESH_GAMES) -> dict:
    """In-season retrain, scored only on games the current champion has never seen.

    Fresh games are split in time. The challenger trains through the first half, then both
    models predict the second half. If the challenger passes the gate, the recipe is refit on
    everything and published.
    """
    data = training_table()
    meta = json.loads((CHAMPION_DIR / "metadata.json").read_text())
    fresh = data[data["date"] > pd.Timestamp(meta["trained_through"])]
    needed = max(min_fresh, 20)  # below this a holdout score is pure noise
    if len(fresh) < needed:
        return {"promoted": False, "reason": f"{len(fresh)} fresh games, need {needed}"}

    cut = fresh["date"].iloc[len(fresh) // 2]
    seen, holdout = data[data["date"] < cut], data[data["date"] >= cut]
    challenger = fit(meta["kind"], seen[NAMES], seen["home_win"])
    y = holdout["home_win"]
    old = score(y, WinModel.load(CHAMPION_DIR).predict(holdout[NAMES]))
    new = score(y, challenger.predict(holdout[NAMES]))
    outcome = {
        "promoted": gate(old["log_loss"], new["log_loss"]),
        "holdout_games": len(holdout),
        "champion_log_loss": round(old["log_loss"], 4),
        "challenger_log_loss": round(new["log_loss"], 4),
    }
    if outcome["promoted"]:
        final = fit(meta["kind"], data[NAMES], data["home_win"])
        metrics = {f"gate_{k}": v for k, v in new.items()} | {
            "gate_champion_log_loss": old["log_loss"]
        }
        publish(final, data, metrics, f"in-season retrain on {len(fresh)} new games")
        publish_trial(data, meta["kind"])
    return outcome
