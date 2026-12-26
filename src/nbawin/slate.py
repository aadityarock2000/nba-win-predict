"""Live track record: write predictions down before tip-off, settle them afterwards."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd

from nbawin.config import PREDICTION_LOG, SCHEDULE_PATH
from nbawin.data.store import KEY, load_games
from nbawin.models.evaluate import paired_bootstrap, score
from nbawin.predictor import Predictor

LOCK = timedelta(minutes=15)  # leaves time to commit the prediction before the game starts
LOG_COLUMNS = [*KEY, "p_home", "model_version", "predicted_at", "home_win"]
TRIAL = "p_home_trial"  # the player-availability model, logged beside the champion


def read_log(path: Path = PREDICTION_LOG) -> pd.DataFrame:
    columns = [*LOG_COLUMNS, TRIAL]
    if not path.exists():
        return pd.DataFrame(columns=columns)
    return pd.read_csv(path).reindex(columns=columns)


def read_schedule(path: Path = SCHEDULE_PATH) -> pd.DataFrame:
    columns = ["date", "stage", "home", "away", "neutral", "tipoff"]
    return pd.read_csv(path) if path.exists() else pd.DataFrame(columns=columns)


def settle(entries: pd.DataFrame, games: pd.DataFrame) -> pd.DataFrame:
    """Fill in outcomes. Probabilities are never touched."""
    results = {
        (g.date.date().isoformat(), g.home, g.away): int(g.home_pts > g.away_pts)
        for g in games.itertuples(index=False)
    }
    outcome = [results.get(k) for k in entries[KEY].itertuples(index=False, name=None)]
    return entries.assign(home_win=pd.array(outcome, dtype="Int64"))


def update_log(log_path: Path = PREDICTION_LOG, now: datetime | None = None) -> dict:
    """Refresh predictions of games that have not started; every other row stays as written.

    The lock is each game's own tip-off, not the date, because the scheduled job can start hours
    late. A game that is already under way gets no new row either: that would not be a forecast.
    """
    now = now or datetime.now(UTC)
    games, schedule = load_games(), read_schedule()
    predictor = Predictor(games=games)
    stamp = now.isoformat(timespec="seconds")
    upcoming = schedule[pd.to_datetime(schedule["tipoff"], utc=True) > now + LOCK]
    rows = []
    for g in upcoming.itertuples(index=False):
        p = predictor.predict(
            g.home, g.away, date.fromisoformat(g.date),
            neutral=bool(g.neutral), playoffs=g.stage != "regular",
        )  # fmt: skip
        trial = p.trial_home_win_prob
        rows.append(
            [g.date, g.home, g.away, round(p.home_win_prob, 4), p.model_version, stamp, None,
             None if trial is None else round(trial, 4)]
        )  # fmt: skip
    old = read_log(log_path)
    replaced = set(upcoming[KEY].itertuples(index=False, name=None))
    keep = [k not in replaced for k in old[KEY].itertuples(index=False, name=None)]
    old = old[keep]
    new = pd.DataFrame(rows, columns=[*LOG_COLUMNS, TRIAL])
    merged = new if old.empty else old if new.empty else pd.concat([old, new], ignore_index=True)
    merged = settle(merged.sort_values(KEY), games)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    merged.to_csv(log_path, index=False)
    return {"scheduled": len(rows)} | live_metrics(merged) | trial_metrics(merged)


def live_metrics(entries: pd.DataFrame) -> dict:
    """Score of every settled prediction (needs a handful of games to mean anything)."""
    done = entries.dropna(subset=["home_win"])
    if len(done) < 20 or done["home_win"].nunique() < 2:
        return {"settled": len(done)}
    y = done["home_win"].astype(int).to_numpy()
    return {"settled": len(done)} | {
        k: round(v, 4) for k, v in score(y, done["p_home"].to_numpy()).items()
    }


def trial_metrics(entries: pd.DataFrame) -> dict:
    """Trial minus champion log-loss on the same settled games; negative favours the trial."""
    both = entries.dropna(subset=["home_win", TRIAL])
    if len(both) < 20:
        return {"trial_games": len(both)}
    y = both["home_win"].astype(int).to_numpy()
    diff = paired_bootstrap(y, both[TRIAL].to_numpy(float), both["p_home"].to_numpy(float))
    keys = ("trial_log_loss_diff", "trial_diff_low", "trial_diff_high")
    return {"trial_games": len(both)} | {k: round(v, 4) for k, v in zip(keys, diff, strict=True)}
