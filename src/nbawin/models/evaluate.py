"""Probability-first evaluation."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, brier_score_loss, log_loss, roc_auc_score


def reliability(y: np.ndarray, p: np.ndarray, bins: int = 10) -> pd.DataFrame:
    """Predicted versus observed win rate in equal-count bins."""
    frame = pd.DataFrame({"y": np.asarray(y), "p": np.asarray(p)})
    bucket = pd.qcut(frame["p"].rank(method="first"), bins, labels=False)
    return frame.groupby(bucket).agg(
        predicted=("p", "mean"), observed=("y", "mean"), games=("y", "size")
    )


def score(y: np.ndarray, p: np.ndarray) -> dict[str, float]:
    r = reliability(y, p)
    return {
        "log_loss": float(log_loss(y, p, labels=[0, 1])),
        "brier": float(brier_score_loss(y, p)),
        "accuracy": float(accuracy_score(y, np.asarray(p) > 0.5)),
        "auc": float(roc_auc_score(y, p)),
        "ece": float(((r["predicted"] - r["observed"]).abs() * r["games"]).sum() / len(y)),
    }


def _losses(y: np.ndarray, p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-9, 1 - 1e-9)
    return -np.where(np.asarray(y) == 1, np.log(p), np.log(1 - p))


def paired_bootstrap(
    y: np.ndarray, p_new: np.ndarray, p_old: np.ndarray, draws: int = 2000, seed: int = 7
) -> tuple[float, float, float]:
    """Mean log-loss difference (new - old) with a 95% interval; negative favours ``new``."""
    d = _losses(y, p_new) - _losses(y, p_old)
    idx = np.random.default_rng(seed).integers(0, len(d), (draws, len(d)))
    lo, hi = np.percentile(d[idx].mean(axis=1), [2.5, 97.5])
    return float(d.mean()), float(lo), float(hi)
