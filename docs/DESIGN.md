# Design summary

What each piece does, why it is built that way, and what I would change next. Each section ends with a likely interview question.

## The problem

Estimate the probability that the home team wins, using only what is known before tip-off. The output is a probability, so models are chosen on **log-loss**, which punishes confident mistakes. Accuracy is reported because people ask for it, but it cannot tell a 51% call from a 95% call.

## 1. Data ingestion

**What it does.** Three adapters produce one schema: date, teams, score, stage and venue.

| Source | Used for | Why |
|---|---|---|
| nba_data archive on GitHub | Finished seasons | Can be rebuilt from any machine |
| `nba_api` (stats.nba.com) | Direct alternative | Official, but often blocks cloud servers |
| ESPN scoreboard | Nightly results and schedule | Serves upcoming games as well as results |

The nightly job re-reads the last 10 days, so late score corrections are picked up and a missed run repairs itself. Writes are keyed on date and teams, which makes them safe to repeat. Bad data (ties, duplicates, a team playing twice in a day) stops the run before training.

**Trade-off.** Data is stored as CSV files in git. At about 1,300 rows a season this gives free versioning and readable diffs. At play-by-play scale I would use Parquet on object storage.

**Found by testing live.** `stats.nba.com` timed out from the cloud. ESPN rejects day ranges, so the adapter reads whole months and stops if a response reaches the size limit.

> **How do you know the data is right?** On two overlapping months, all 399 games matched between ESPN and the archive, with no score differences. Automated checks run on every write, and a test compares the stored results with known records, such as Golden State's 73 wins in 2015-16.

## 2. Features

**What it does.** `Ledger` replays games in order. Before each game it describes both teams, and `matchup_features` turns the two descriptions into nine numbers:

- Elo difference
- Average margin over the last 10 games, over the season, and at home versus on the road
- Rest days for each side, and difference in games over the last 7 days
- Home court, and whether it is a playoff game

**No leakage, no train/serve skew.** Training and serving call the same functions. One test rewrites every future result and checks that earlier features do not change. Another checks that the features built live for a game equal the ones training sees.

**Elo.** The update grows with margin of victory, with diminishing returns. A quarter of each team's edge is removed between seasons. The constants (K=16, home court=65, carryover=0.75) came from a grid search on seasons before the validation period.

**Trade-off.** Features use only scores and dates. Shooting or turnover data would add some signal, but the sources report those differently, and a mismatch between training and live data would cost more than it gains.

> **Why shrink early-season form?** After one 30-point win, the average margin is +30. The feature is multiplied by n/(n+5), so it only counts fully once there are enough games.

## 3. Models and validation

**What it does.** Five candidates are compared: home win rate, Elo only, logistic regression, LightGBM, and a 50/50 blend of the last two.

**Time-based validation.** Each season from 2020-21 to 2024-25 is predicted by a model trained only on earlier seasons. The lowest average log-loss wins. 2025-26 was held out for the final test. Random cross-validation would train on the future.

| | Validation log-loss | Test log-loss | Test accuracy |
|---|---|---|---|
| Elo only | 0.6316 | 0.6030 | 68.5% |
| Logistic regression | 0.6277 | 0.5985 | 68.6% |
| LightGBM | 0.6283 | 0.5977 | 68.2% |
| Blend | 0.6274 | 0.5976 | 69.1% |

**The gap is small.** The blend beats Elo on the test season by 0.0054 log-loss (95% interval 0.0002 to 0.0104). Its lead over logistic regression and LightGBM is within noise.

**A bug worth telling.** The first logistic model gave recent win share a *negative* weight, because win share and average margin carry the same information. Accuracy was fine, but raising a team's win share lowered its chances. A test on the sliders caught it. The fix was to constrain the sign of every coefficient, matching LightGBM's monotone constraints. Win share then got a weight of zero, so I removed it, and validation improved slightly.

**This season so far.** Trained only through 2025-26, the blend has a log-loss of 0.634 and 64.5% accuracy on the first 453 games of 2026-27, against 0.646 and 62.9% for Elo alone. That is close to the validation average.

**One caveat.** That fix came after I had seen the first test-season score. It was made for behaviour, not to improve the score, and the test log-loss stayed at 0.598. Still, the test season was scored more than once.

> **Why blend in log-odds?** Both models are additive in log-odds, so their average is too. The driver bars in the dashboard therefore add up exactly to the prediction. For LightGBM they are SHAP values.

## 4. Tracking and registry

**What it does.** MLflow records each candidate's validation metrics and each published model. The live version carries the `champion` alias. The champion is also exported as JSON and LightGBM text, so the API and dashboard do not need MLflow or pickle files.

**Trade-off.** The MLflow store is a SQLite file saved as a GitHub release asset between runs. This costs nothing and suits one writer. A team would set `MLFLOW_TRACKING_URI` to a shared server, with no code change.

> **Why not load the model from MLflow when serving?** The API would then fail whenever the tracking server is down. An exported file is versioned with the code and easy to roll back.

## 5. Nightly job

**What it does.** Every morning, after the previous night's games are final:

1. Pull new results and the coming week's schedule.
2. Retrain, if at least 150 games have been played since the champion was trained.
3. Log predictions for upcoming games and settle earlier ones.
4. Commit the changes and redeploy the dashboard.

Elo, form and rest update daily. Model weights change slowly, so retraining every few weeks is enough.

**Promotion gate.** Fresh games are split in time. The challenger trains up to the midpoint, and both models then predict the second half, which neither has seen. The challenger is rejected if its log-loss is more than 0.005 worse.

**First real run.** On 2026-12-25 a manual run took in 453 new games. On the 227-game holdout the challenger scored 0.6620 against the champion's 0.6613. That is a tie, so the fresher model was promoted as version 2.

**Trade-off.** At the 150-game minimum the holdout is about 75 games. With that few, the gate catches a broken model, not a slightly worse one. It is a safety check, not proof of improvement.

> **How do you know it works live?** Predictions are written to `data/predictions_log.csv` and committed before tip-off. The git history shows they were not edited afterwards.

## 6. API

FastAPI loads the champion once at startup. `POST /predict` returns the probability, the drivers, both team profiles, and the baseline when inputs were overridden. Inputs are validated, and override ranges come from the same table the sliders use.

> **How would you scale it?** Each instance is read-only after startup, so run more of them. The nightly model update would become a rolling restart.

## 7. Dashboard and hosting

The page is written for someone who has never seen a model. It opens with measured accuracy and what the data is, then two team cards to tap and two filters. Every number comes with a sentence saying what it means. Sliders sit behind "What if?", and metrics such as log-loss are explained in the How it works tab.

Streamlit, compiled to run in the browser with stlite and Pyodide, and hosted on GitHub Pages. There is no server to pay for or wake up. The cost is a slow first load, because the browser downloads a Python runtime. The same app also runs normally with `streamlit run` or Docker.

## 8. Tests, CI and containers

Tests cover leakage, train/serve parity, monotonic behaviour, the promotion gate, source parsing, the MLflow round trip, the API and the dashboard. CI runs them on two Python versions, then builds both Docker images and checks that each one starts.

## What I would do next

1. **Player availability.** Injuries and rest are the largest missing signal. Next step: lineup-weighted team ratings from the official injury report.
2. **Betting market benchmark.** Closing lines are the strongest public forecast. Comparing against them would show how much signal is left.
3. **Drift alerts.** Open an issue when live log-loss over the last 200 games moves outside its validation range.
