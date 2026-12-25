# NBA win probability

[![CI](https://github.com/aadityarock2000/nba-win-predict/actions/workflows/ci.yml/badge.svg)](https://github.com/aadityarock2000/nba-win-predict/actions/workflows/ci.yml)
[![Nightly update](https://github.com/aadityarock2000/nba-win-predict/actions/workflows/nightly.yml/badge.svg)](https://github.com/aadityarock2000/nba-win-predict/actions/workflows/nightly.yml)

Pre-game win probabilities for any NBA matchup, from a pipeline that pulls results every morning, retrains itself behind a promotion gate, and explains each prediction.

**[Open the dashboard](https://aadityarock2000.github.io/nba-win-predict/)**. It runs in your browser, so the first load takes up to a minute.

![Dashboard: model accuracy on the left, team cards and a tug-of-war win probability bar on the right](docs/img/matchup.png)

## Results

Each model was scored on the 2025-26 season (1,315 games, regular season and playoffs) after being trained only on earlier seasons. The model was chosen on 2020-21 to 2024-25, not on this season.

| Model | Log-loss | Brier | Accuracy | AUC |
|---|---|---|---|---|
| Always pick the home rate | 0.687 | 0.247 | 55.4% | 0.500 |
| Elo only | 0.603 | 0.208 | 68.5% | 0.731 |
| Logistic regression | 0.599 | 0.206 | 68.6% | 0.737 |
| LightGBM | 0.598 | 0.205 | 68.2% | 0.737 |
| **Blend (champion)** | **0.598** | **0.205** | **69.1%** | **0.738** |

How to read this:

- **Elo does most of the work.** The blend improves on it by 0.005 log-loss, with a 95% interval of 0.0002 to 0.010. That is a real but small gain.
- **Logistic regression, LightGBM and the blend are statistically tied.** The blend was chosen on validation log-loss, not because it is clearly better.
- **2025-26 was an easy season to predict.** Average validation accuracy over the five earlier seasons was 64.5%, which is the safer number to expect.
- **This season is harder.** Trained only through 2025-26, the blend has a log-loss of 0.634 and 64.5% accuracy on the first 453 games of 2026-27. Elo alone has 0.646 and 62.9%.
- **The main model does not count injuries, on purpose.** I built a version that does. On seven unseen seasons (8,190 games) it improved log-loss by only 0.0004, with a 95% interval that includes zero, so it was not promoted. The limit is data: told who actually played, the same model gains 0.0051. It now runs as a live trial on each morning's injury report. See [docs/DESIGN.md](docs/DESIGN.md#player-availability-a-live-trial).

## How it works

```mermaid
flowchart LR
  subgraph Sources
    A[stats.nba.com archive<br/>11 seasons]
    B[ESPN<br/>results, schedule,<br/>box scores, injuries]
  end
  subgraph Pipeline["Nightly GitHub Actions job"]
    C[Ingest and validate] --> D[(CSV per season<br/>in git)]
    D --> E[Ledger replay<br/>Elo, form, rest, lineups]
    E --> F[Train and gate]
    F --> G[(MLflow<br/>tracking and registry)]
    F --> H[Exported champion and trial<br/>JSON and LightGBM text]
    E --> I[Prediction log, both models<br/>written before tip-off]
  end
  A --> C
  B --> C
  H --> J[FastAPI service]
  H --> K[Streamlit dashboard<br/>GitHub Pages]
  D --> J
  D --> K
```

| Path | What it does |
|---|---|
| `src/nbawin/data` | Source adapters, incremental ingest, data checks |
| `src/nbawin/features` | Elo and the `Ledger` that builds features for training and serving |
| `src/nbawin/models` | Candidates, walk-forward validation, MLflow, promotion gate |
| `src/nbawin/predictor.py` | The one prediction interface behind the API, dashboard and nightly job |
| `src/nbawin/api` | FastAPI service |
| `dashboard` | Streamlit app |
| `.github/workflows` | CI, nightly update, dashboard deploy |

The reasoning behind each piece is in [docs/DESIGN.md](docs/DESIGN.md).

## Run it

```bash
pip install -e ".[pipeline,api,dashboard,dev]"

streamlit run dashboard/app.py          # dashboard on :8501
uvicorn nbawin.api.main:app             # API on :8000, docs at /docs
pytest                                  # tests
```

Or with Docker: `docker compose up` starts the API and the dashboard.

Rebuild everything from the raw sources:

```bash
nbawin backfill    # download every season since 2015-16
nbawin refresh     # latest results and the next week's schedule
nbawin train       # validate, test, refit, register, export
nbawin slate       # log predictions for scheduled games
mlflow ui --backend-store-uri sqlite:///mlflow.db
```

Ask the API for a prediction, with a what-if:

```bash
curl -s localhost:8000/predict -H 'content-type: application/json' \
  -d '{"home": "BOS", "away": "NYK", "home_overrides": {"rest_days": 0}}'
```

## Data

Game results come from stats.nba.com, through the [shufinskiy/nba_data](https://github.com/shufinskiy/nba_data) archive for finished seasons, and from ESPN's public scoreboard for the season in progress. `nba_api` is supported as a direct source. The archive does not include play-in games or NBA Cup finals. This project is not affiliated with the NBA or ESPN.

## License

MIT
