"""Does knowing who is available improve the model? Writes reports/player_trial.json.

Walk-forward, one season at a time, against the champion's recipe on the same games:
  guessed  availability estimated from games already missed: the honest historical test
  known    the same model told who really played: a ceiling, because it includes late scratches
"""

import json

import numpy as np

from nbawin.config import REPORTS_DIR
from nbawin.data.store import load_box_scores, load_games
from nbawin.features.build import replay
from nbawin.models.evaluate import paired_bootstrap, score
from nbawin.models.model import NAMES, TRIAL_NAMES, fit
from nbawin.models.train import TEST_SEASON, VALIDATION

SEASONS = [*VALIDATION, TEST_SEASON, TEST_SEASON + 1]


def summary(y, p, base) -> dict:
    s = score(y, p)
    diff = dict(zip(("mean", "low", "high"), paired_bootstrap(y, p, base), strict=True))
    return {
        "log_loss": round(s["log_loss"], 4),
        "accuracy": round(s["accuracy"], 4),
        "vs_champion": {k: round(v, 4) for k, v in diff.items()},
    }


def main() -> None:
    games, boxes = load_games(), load_box_scores()
    guessed, _ = replay(games, box_scores=boxes)
    known, _ = replay(games, box_scores=boxes, reveal_lineups=True)
    preds: dict[str, dict[int, np.ndarray]] = {k: {} for k in ("y", "champion", "guessed", "known")}
    for season in SEASONS:
        past = (guessed["season"] > games["season"].min()) & (guessed["season"] < season)
        now, y = guessed["season"] == season, guessed["home_win"]
        champion = fit("blend", guessed.loc[past, NAMES], y[past])
        trial = fit("blend", guessed.loc[past, TRIAL_NAMES], y[past])
        preds["y"][season] = y[now].to_numpy()
        preds["champion"][season] = champion.predict(guessed[now])
        preds["guessed"][season] = trial.predict(guessed[now])
        preds["known"][season] = trial.predict(known[now])
    groups = {
        "validation": VALIDATION, "test": [TEST_SEASON], "current": [TEST_SEASON + 1],
        "all": SEASONS,
    }  # fmt: skip
    out = {}
    for name, seasons in groups.items():
        y, base, g, k = (np.concatenate([preds[c][s] for s in seasons]) for c in preds)
        s = score(y, base)
        out[name] = {
            "seasons": seasons,
            "games": len(y),
            "champion": {m: round(s[m], 4) for m in ("log_loss", "accuracy")},
            "guessed": summary(y, g, base),
            "known": summary(y, k, base),
        }
    text = json.dumps(out, indent=2) + "\n"
    (REPORTS_DIR / "player_trial.json").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
