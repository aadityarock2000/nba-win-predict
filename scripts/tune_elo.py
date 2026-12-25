"""Grid-search the Elo constants on 2016-17 to 2019-20, before the validation window starts."""

from concurrent.futures import ProcessPoolExecutor
from itertools import product

from nbawin.data.ingest import load_games
from nbawin.features.build import replay
from nbawin.features.elo import EloConfig, win_probability
from nbawin.models.evaluate import score

GRID = list(product([8, 12, 16, 20, 24], [50, 65, 80, 95], [0.6, 0.75, 0.9]))


def evaluate(combo: tuple) -> tuple[float, EloConfig]:
    cfg = EloConfig(*combo)
    games = load_games()
    rows, _ = replay(games[games["season"] < 2020], cfg)
    rows = rows[rows["season"] >= 2016]
    p = win_probability(rows["elo_diff"] + cfg.home_advantage * rows["home_court"])
    return score(rows["home_win"].to_numpy(), p.to_numpy())["log_loss"], cfg


if __name__ == "__main__":
    with ProcessPoolExecutor() as pool:
        for loss, cfg in sorted(pool.map(evaluate, GRID), key=lambda r: r[0])[:10]:
            print(f"{loss:.4f}  {cfg}")
