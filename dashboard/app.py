"""Scouting Terminal: the dashboard. Run with ``streamlit run dashboard/app.py``."""

from __future__ import annotations

import json
import sys
from contextlib import nullcontext
from datetime import date, timedelta
from importlib.util import find_spec
from pathlib import Path

import pandas as pd
import streamlit as st

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
if find_spec("nbawin") is None:  # hosted without installing the package
    sys.path.insert(0, str(HERE.parent / "src"))

import art  # noqa: E402
import charts  # noqa: E402
import components as ui  # noqa: E402
import theme  # noqa: E402
from nbawin.config import (  # noqa: E402
    CHAMPION_DIR,
    FIRST_SEASON,
    RAW_DIR,
    REPORTS_DIR,
    season_label,
    season_of,
)
from nbawin.predictor import ADJUSTABLE, Predictor  # noqa: E402
from nbawin.slate import live_metrics, read_log, read_schedule  # noqa: E402
from nbawin.teams import TEAMS  # noqa: E402

# field -> label, step, format, explanation
SLIDERS = {
    "rest_days": ("Days of rest", 1, "%d", "Full days off before the game. 4 means 4 or more."),
    "form_margin": (
        "Recent form", 0.1, "%+.1f",
        "Average points won or lost by over the last 10 games. +5 means winning by 5 on average.",
    ),
    "elo": (
        "Team strength", 1, "%d",
        "A rating that rises with wins and falls with losses. 1500 is average, 1700 is elite.",
    ),
}  # fmt: skip
PLACES = ["Home team's arena", "Neutral court"]
STAGES = ["Regular season", "Playoffs"]
REPO = "https://github.com/aadityarock2000/nba-win-predict"
MODELS = {
    "home_rate": "Always pick home",
    "elo_only": "Team rating only (Elo)",
    "logistic": "Logistic regression",
    "lightgbm": "LightGBM",
    "blend": "LightGBM + logistic blend",
}


def html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def plot(fig, key: str) -> None:
    st.plotly_chart(fig, key=key, config=charts.CONFIG, theme=None)


def data_stamp() -> tuple:
    """Changes when the nightly job publishes, so a long-lived server picks up new data."""
    files = [*sorted(RAW_DIR.glob("*.csv")), CHAMPION_DIR / "metadata.json"]
    return tuple((f.name, f.stat().st_mtime) for f in files)


@st.cache_resource(show_spinner="Replaying every game since 2015", max_entries=1)
def load_predictor(stamp: tuple) -> Predictor:
    return Predictor()


# --- About -------------------------------------------------------------------------------


def about_top(m: dict) -> None:
    """The headline result, in words a non-technical visitor can use."""
    test = m["test"]
    best = test[m["selected"]]["accuracy"]
    typical = m["validation"][m["selected"]]["accuracy"]
    html(
        f'<div class="kpi">{best:.0%}</div>'
        '<div class="kpi-t">of winners picked correctly</div>'
        f'<p class="say">That is last season: {m["test_games"]:,} games the model had never seen. '
        f"Across the five seasons before it, the average was {typical:.0%}, so expect "
        "roughly two right out of three.</p>"
    )
    rows = (
        ("Always pick the home team", test["home_rate"]["accuracy"], False),
        ("Pick the higher-rated team", test["elo_only"]["accuracy"], False),
        ("This model", best, True),
    )
    html(ui.bars(rows))


def about_more(predictor: Predictor) -> None:
    first = predictor.history["date"].min().year
    html(
        "<h3>What I built</h3>" + art.pipeline() + "<h3>The data</h3>"
        f'<p class="say"><b>{len(predictor.history):,} real NBA games</b> since {first}, from '
        "the NBA's stats feed and ESPN. New results are added every morning. The latest game "
        f"here is from {ui.day(predictor.data_through)}.</p>"
        '<p class="say">The main odds do not count injuries or trades. I tested adding them, and '
        "on past seasons the gain was too small to trust. So a version that reads each morning's "
        "injury list now runs beside it, and the better live record wins.</p>"
        "<h3>Under the hood</h3>"
        '<p class="say">LightGBM averaged with logistic regression, tested only on future '
        "seasons, tracked in MLflow, retrained by GitHub Actions and served with FastAPI. See "
        f'the How it works tab, or <a href="{REPO}" target="_blank">read the code</a>.</p>'
    )


# --- Predict a game ----------------------------------------------------------------------


def default_matchup(predictor: Predictor, today: date) -> tuple[str, str]:
    """The next scheduled game, or the two best teams when there is no schedule."""
    games = upcoming(today)
    if len(games):
        return games.iloc[0]["away"], games.iloc[0]["home"]
    home, away = sorted(TEAMS, key=lambda t: -predictor.profile(t, today).elo)[:2]
    return away, home


def set_matchup(away: str, home: str) -> None:
    st.session_state.update(away=away, home=home)


def choose(side: str, team: str) -> None:
    """Picking the team already on the other side swaps the two."""
    other = "home" if side == "away" else "away"
    if st.session_state[other] == team:
        st.session_state[other] = st.session_state[side]
    st.session_state[side] = team


@st.dialog("Choose a team", width="large")
def team_picker(side: str) -> None:
    html(f'<div class="lede">Tap a team to make it the {side} team.</div>')
    with st.container(key="tiles"):
        for team in sorted(TEAMS, key=TEAMS.get):
            if st.button(TEAMS[team], key=f"tile_{team}", width="stretch"):
                choose(side, team)
                st.rerun()


def next_games(today: date, count: int = 4) -> None:
    games = upcoming(today).head(count)
    if games.empty:
        return
    html('<div class="ask">Coming up. Tap a game to load it.</div>')
    with st.container(key="games"):
        for g in games.itertuples(index=False):
            d = date.fromisoformat(str(g.date))
            picked = (g.away, g.home) == (st.session_state["away"], st.session_state["home"])
            st.button(
                f"**{g.away} at {g.home}**  \n{d:%a}, {d:%b} {d.day}",
                key=f"next_{g.date}_{g.home}",
                type="primary" if picked else "secondary",
                on_click=set_matchup,
                args=(g.away, g.home),
                width="stretch",
            )


def team_card(side: str, profile) -> None:
    record = f"{profile.wins} wins, {profile.games_played - profile.wins} losses"
    note = record if profile.games_played else "No games yet this season"
    label = f"{side.title()} team  \n**{TEAMS[profile.team]}**  \n{note}  \nTap to change"
    if st.button(label, key=f"card_{side}", width="stretch"):
        team_picker(side)


def play_date(away: str, home: str, today: date) -> date:
    """The day these teams next meet this way round, so rest days are right; else today."""
    games = upcoming(today)
    match = games[(games["away"] == away) & (games["home"] == home)]
    return date.fromisoformat(str(match.iloc[0]["date"])) if len(match) else today


def slider_key(side: str, field: str, team: str, on: date) -> str:
    return f"{side}_{field}_{team}_{on}"


def start_values(profile) -> dict[str, float]:
    """Slider positions for a team as it stands, rounded to what the slider can show."""
    return {
        field: round(getattr(profile, field), 1 if step < 1 else None)
        for field, (_, step, _, _) in SLIDERS.items()
    }


def team_sliders(side: str, profile, on: date) -> dict[str, float]:
    """Draw one team's sliders and return only the values the user changed."""
    start, overrides = start_values(profile), {}
    html(f'<div class="side">{TEAMS[profile.team]}</div>')
    for field, (label, step, fmt, hint) in SLIDERS.items():
        key = slider_key(side, field, profile.team, on)
        low, high = map(type(step), ADJUSTABLE[field])
        st.session_state.setdefault(key, start[field])
        value = st.slider(label, low, high, step=step, format=fmt, key=key, help=hint)
        if abs(value - start[field]) > step / 2:
            overrides[field] = value
    return overrides


def reset(positions: dict[str, float]) -> None:
    st.session_state.update(positions)


def play(predictor: Predictor, today: date) -> None:
    if "home" not in st.session_state:
        set_matchup(*default_matchup(predictor, today))
    away, home = st.session_state["away"], st.session_state["home"]
    html(art.jerseys(away, home))
    on = play_date(away, home, today)
    actual = predictor.predict(home, away, on)

    html('<h2 class="sec">Who wins?</h2><div class="lede">Pick two teams to see the odds.</div>')
    next_games(today)
    html('<div class="ask">Or build your own. Tap a card to change the team.</div>')
    with st.container(key="cards"):
        team_card("away", actual.away_profile)
        html('<div class="at">at</div>')
        team_card("home", actual.home_profile)
    with st.container(key="filters"):
        place = st.segmented_control(
            "Where is it played?", PLACES, default=PLACES[0], required=True, key="place"
        )
        stage = st.segmented_control(
            "What kind of game?", STAGES, default=STAGES[0], required=True, key="stage"
        )
    neutral, playoffs = place == PLACES[1], stage == STAGES[1]

    # The bar sits above the sliders that drive it, so reserve its place and fill it last.
    # Their shared container is what the bar sticks to while the sliders scroll under it.
    bench = st.container()
    hero = bench.container(key="hero")
    with bench.expander("What if? Change the teams and watch the odds move"):
        html(
            '<div class="lede">Try a tired home team: drag its days of rest to 0. The dashed line '
            "marks the odds before your changes.</div>"
        )
        left, right = st.columns(2)
        with left.container(key="away_panel"):
            away_edits = team_sliders("away", actual.away_profile, on)
        with right.container(key="home_panel"):
            home_edits = team_sliders("home", actual.home_profile, on)
        positions = {
            slider_key(side, field, p.team, on): value
            for side, p in (("away", actual.away_profile), ("home", actual.home_profile))
            for field, value in start_values(p).items()
        }
        edited = bool(away_edits or home_edits)
        st.button("Undo my changes", key="undo", on_click=reset, args=(positions,),
                  disabled=not edited)  # fmt: skip

    context = {"neutral": neutral, "playoffs": playoffs}
    before = predictor.predict(home, away, on, **context)
    now = predictor.predict(
        home, away, on, **context, home_overrides=home_edits, away_overrides=away_edits
    )
    with hero:
        html(ui.hero(away, home, now.home_win_prob, before.home_win_prob, edited=edited))
    html(ui.missing(now, reported=predictor.injury_date is not None))

    html(ui.section("Why?", "What the model looked at, from the biggest push to the smallest."))
    html(ui.reasons(now, neutral=neutral))


@st.fragment  # moving a slider redraws this view only
def predict_view(predictor: Predictor, today: date) -> None:
    report = test_report()
    with st.container(key="page"):
        with st.container(key="about_top"):
            if report:
                about_top(report)
        with st.container(key="play"):
            play(predictor, today)
        with st.container(key="about_more"):
            about_more(predictor)


# --- Slate -------------------------------------------------------------------------------


def upcoming(today: date) -> pd.DataFrame:
    games = read_schedule()
    return games[games["date"].astype(str) >= today.isoformat()].sort_values(["date", "home"])


def test_report() -> dict | None:
    path = REPORTS_DIR / "metrics.json"
    return json.loads(path.read_text()) if path.exists() else None


def slate_view(predictor: Predictor, today: date) -> None:
    html(
        ui.section(
            "This week's games",
            "Away team on the left, home team on the right. The marker leans toward the team "
            "more likely to win.",
        )
    )
    games = upcoming(today)
    if games.empty:
        html(
            ui.empty(
                "No upcoming games loaded",
                "The nightly job writes the next seven days of games here. It has not published "
                "a schedule yet, or the league is on a break.",
            )
        )
    later = None
    for i, (day, rows) in enumerate(games.groupby("date")):
        if i == 3:
            later = st.expander("Later this week")
        d = date.fromisoformat(str(day))
        markup = f'<div class="day">{d:%A}, {d:%B} {d.day}</div>'
        for g in rows.itertuples(index=False):
            context = {"neutral": bool(g.neutral), "playoffs": g.stage != "regular"}
            p = predictor.predict(g.home, g.away, d, **context).home_win_prob
            markup += ui.game_row(g.away, g.home, p, **context)
        with later or nullcontext():
            html(f'<div class="panel">{markup}</div>')

    html(
        ui.section(
            "How is it doing this season?",
            "Every prediction is saved before the game and never edited. Once the game is over, "
            "it is scored here.",
        )
    )
    log = read_log()
    live = live_metrics(log)
    if not live["settled"]:
        html(
            ui.empty(
                "No finished predictions yet",
                "The record starts with the first game that was predicted ahead of time. For "
                "results on past seasons, see How it works.",
            )
        )
        return
    items = [("Games scored", f"{live['settled']:,}", f"{len(log) - live['settled']} to come")]
    if "log_loss" in live:
        report = test_report()
        test = report["test"][report["selected"]] if report else {}
        for label, k, fmt, hint in (
            ("Winners picked", "accuracy", ".1%", ""),
            (
                "Average miss (log loss)",
                "log_loss",
                ".3f",
                ". Lower is better",
            ),
        ):
            note = f"{test[k]:{fmt}} in testing{hint}" if test else ""
            items.append((label, f"{live[k]:{fmt}}", note))
    html(f'<div class="panel">{ui.stats(items)}</div>')
    if "log_loss" not in live:
        html('<div class="notice">Accuracy and log loss appear after 20 finished games.</div>')
    recent = log.dropna(subset=["home_win"]).sort_values("date", ascending=False).head(10)
    rows = []
    for g in recent.itertuples(index=False):
        winner, chance = (g.home, g.p_home) if g.home_win else (g.away, 1 - g.p_home)
        played = date.fromisoformat(str(g.date))
        rows.append((f"{played:%b} {played.day}", f"{g.away} at {g.home}", winner, f"{chance:.1%}"))
    head = ("Date", "Game", "Winner", "Our chance for the winner")
    html(f'<div class="panel">{ui.table(head, rows, left=(0, 1, 2))}</div>')


# --- Ratings -----------------------------------------------------------------------------


def team_colours(teams: list[str]) -> dict[str, str]:
    """A team keeps its colour while it stays selected, whatever else is added or removed."""
    kept = {t: c for t, c in st.session_state.get("team_colours", {}).items() if t in teams}
    free = [c for c in theme.SERIES if c not in kept.values()]
    for team in teams:
        if team not in kept:
            kept[team] = free.pop(0)
    st.session_state["team_colours"] = kept
    return {t: kept[t] for t in teams}


@st.cache_data(show_spinner=False, max_entries=1)
def elo_trace(stamp: tuple) -> pd.DataFrame:
    rows = load_predictor(stamp).ledger.elo_trace
    trace = pd.DataFrame(rows, columns=["date", "season", "team", "rating"])
    return trace.assign(date=pd.to_datetime(trace["date"]))


@st.fragment
def ratings_view(predictor: Predictor, stamp: tuple, today: date) -> None:
    profiles = sorted((predictor.profile(t, today) for t in TEAMS), key=lambda p: -p.elo)
    ranks, trend = st.columns([5, 6])
    with ranks:
        ranking(profiles, season_label(season_of(today)))
    with trend:
        html(
            ui.section(
                "How a season unfolds",
                "Each line is a team's rating after every game. Compare up to four.",
            )
        )
        trace = elo_trace(stamp)
        pick, when = st.columns([3, 1.3])
        chosen = pick.multiselect(
            "Teams",
            sorted(TEAMS, key=TEAMS.get),
            [p.team for p in profiles[:3]],
            format_func=TEAMS.get,
            max_selections=len(theme.SERIES),
        )
        seasons = sorted(trace["season"].unique(), reverse=True)
        year = when.selectbox("Season", seasons, format_func=season_label)
        if not chosen:
            html(ui.empty("No teams selected", "Pick at least one team to draw its season."))
            return
        colours = team_colours(chosen)
        html(ui.legend((TEAMS[t], c) for t, c in colours.items()))
        shown = trace[(trace["season"] == year) & trace["team"].isin(chosen)]
        plot(charts.elo_trend(shown, colours), "elo_trend")
        span = shown.groupby("team")["rating"].agg(["first", "min", "max", "last"])
        rows = [
            (ui.team_name(t), *(f"{v:.0f}" for v in span.loc[t])) for t in chosen if t in span.index
        ]
        head = ("Team", "First", "Low", "High", "Last")
        html(f'<div class="panel">{ui.table(head, rows)}</div>')


def ranking(profiles: list, season: str) -> None:
    started = any(p.games_played for p in profiles)
    carried = (
        ""
        if started
        else f" No {season} games are loaded, so these are last season's ratings pulled part of "
        "the way back to average."
    )
    html(
        ui.section(
            "Team rankings",
            "The strength rating (Elo) rises with every win, more for a big win or one over a "
            f"strong team. An average team sits at 1500.{carried}",
        )
    )
    spread = max(abs(p.elo - 1500) for p in profiles)
    head = ["", "Team", "Rating", "vs. average"]
    rows = [
        [str(i), ui.team_name(p.team), f"{p.elo:.0f}", ui.elo_bar(p.elo, spread)]
        for i, p in enumerate(profiles, 1)
    ]
    if started:
        head.insert(2, "Record")
        for row, p in zip(rows, profiles, strict=True):
            row.insert(2, f"{p.wins}-{p.games_played - p.wins}")
    html(f'<div class="panel">{ui.table(head, rows, css="grid ranks", left=(1,))}</div>')


# --- Model report ------------------------------------------------------------------------


def in_prose(model: str) -> str:
    name = MODELS[model]
    return name if name.startswith("LightGBM") else name[0].lower() + name[1:]


def verdict(m: dict) -> str:
    """The result in words, derived from the numbers so it cannot go stale."""
    best, test = m["selected"], m["test"]
    better, tied, worse = [], [], []
    for other, d in m["test_log_loss_vs"].items():
        if other == "home_rate":
            continue
        name = in_prose(other)
        if d["high"] < 0:
            gain = -d["mean"] / test[other]["log_loss"]
            better.append(f"{name} by {-d['mean']:.4f}, a {gain:.1%} improvement")
        elif d["low"] > 0:
            worse.append(name)
        else:
            tied.append(name)
    text = (
        f"The model in use is the {in_prose(best)}. On "
        f"the {m['test_games']:,} games of {season_label(m['test_season'])}, held out until the "
        f"choice was made, it picked {test[best]['accuracy']:.1%} of winners."
    )
    if better:
        text += f" On log loss it beats {' and '.join(better)}."
    if tied:
        text += (
            f" Its difference from {' and '.join(tied)} is too small to tell apart from chance: "
            "call it a tie."
        )
    if worse:
        text += f" It loses to {' and '.join(worse)}."
    return text


def confidence_buckets(backtest: pd.DataFrame) -> pd.DataFrame:
    sure = backtest["p"].clip(lower=1 - backtest["p"])
    bucket = pd.cut(
        sure,
        [0.5, 0.6, 0.7, 0.8, 1.0],
        labels=["50-60%", "60-70%", "70-80%", "80%+"],
        include_lowest=True,
    )
    right = (backtest["p"] > 0.5) == (backtest["home_win"] == 1)
    frame = pd.DataFrame({"right": right, "sure": sure})
    return frame.groupby(bucket, observed=True).agg(
        accuracy=("right", "mean"), expected=("sure", "mean"), games=("right", "size")
    )


def report_view(predictor: Predictor) -> None:
    m = test_report()
    if m is None:
        html(ui.empty("No report yet", "Train the model to create reports/metrics.json."))
        return
    html(
        ui.section(
            "Tested only on the future",
            "A model that has seen the answers looks brilliant. So every season is predicted by a "
            "model that learned only from earlier ones, and the last full season was kept back "
            "for the final score.",
        )
    )
    live = season_of(predictor.data_through)
    html(art.timeline(FIRST_SEASON, m["validation_seasons"], m["test_season"], live))
    html(ui.section("What it looks at", "Nine numbers per game, all known before tip-off."))
    html(
        ui.glossary(
            (
                ("Team strength", "Elo rating: goes up with wins, down with losses."),
                ("Recent form", "Average winning or losing margin over the last 10 games."),
                ("Season margin", "The same average for the whole season, and for home and road."),
                ("Rest and schedule", "Days off for each team, and games in the last week."),
                ("Setting", "Home or neutral court, regular season or playoffs."),
            )
        )
    )
    html(ui.section("Which model won?", verdict(m)))
    head = ("Model", "Choosing<br>log loss", "Exam<br>log loss", "Exam<br>Brier",
            "Winners<br>picked", "Exam<br>AUC", "Calibration<br>error")  # fmt: skip
    rows = [
        (MODELS[name], f"{m['validation'][name]['log_loss']:.4f}", f"{t['log_loss']:.4f}",
         f"{t['brier']:.4f}", f"{t['accuracy']:.1%}", f"{t['auc']:.3f}", f"{t['ece']:.3f}")
        for name, t in m["test"].items()
    ]  # fmt: skip
    first, last = m["validation_seasons"][0], m["validation_seasons"][-1]
    grid = ui.table(head, rows, css="grid models", on=list(m["test"]).index(m["selected"]))
    html(f'<div class="panel">{grid}</div>')
    html(
        ui.glossary(
            (
                ("Log loss", "How far off the percentages were. Confident misses cost the most. "
                 "Lower is better, and a coin flip scores 0.693."),
                ("Brier", "Another measure of how far off the percentages were. Lower is better."),
                ("AUC", "How well it tells winners from losers. 0.5 is guessing, 1 is perfect."),
                ("Calibration error", "The gap between what it said and what happened. A 3-point "
                 "gap shows as 0.03."),
                ("Choosing and exam", f"Choosing is {season_label(first)} to "
                 f"{season_label(last)}. Exam is {season_label(m['test_season'])}."),
            )
        )
    )  # fmt: skip

    left, right = st.columns(2)
    with left:
        html(
            ui.section(
                "Do the percentages mean what they say?",
                "Each dot is a tenth of the test games. On the dashed line, a 70% call wins 70% "
                "of the time. Bars are 95% ranges for luck in that many games.",
            )
        )
        plot(charts.reliability(pd.read_csv(REPORTS_DIR / "reliability.csv")), "reliability")
    with right:
        html(
            ui.section(
                "Is it right more often when it is sure?",
                "Test games grouped by how confident the pick was. The white mark is the accuracy "
                "the model expected of itself.",
            )
        )
        backtest = pd.read_csv(REPORTS_DIR / "backtest.csv")
        plot(charts.confidence(confidence_buckets(backtest)), "confidence")

    left, right = st.columns(2)
    with left:
        html(
            ui.section(
                "Is the lead real?",
                "Difference in log loss against each alternative. The line is the 95% range: if it "
                "crosses zero, call it a tie.",
            )
        )
        rivals = {k: v for k, v in m["test_log_loss_vs"].items() if k != "home_rate"}
        plot(charts.versus(rivals, MODELS), "versus")
    with right:
        meta = predictor.meta
        html(
            ui.section(
                "The model in use today",
                "Retrained on every game up to its training date.",
            )
        )
        card = [
            ("Recipe", MODELS.get(meta["kind"], meta["kind"])),
            ("Version", predictor.version),
            ("Trained on", f"{meta['training_games']:,} games"),
            ("Trained through", ui.day(date.fromisoformat(meta["trained_through"]))),
            ("Why it was published", meta["reason"].capitalize()),
            ("Published", ui.day(date.fromisoformat(meta["trained_at"][:10]))),
            ("Boosting rounds", str(meta["lgb_rounds"])),
            ("Elo step size (K)", f"{meta['elo_k']:g}"),
            ("Elo home edge", f"{meta['elo_home']:g} points"),
            ("Elo kept between seasons", f"{meta['elo_carryover']:.0%}"),
        ]
        gate = meta["metrics"]
        if "gate_log_loss" in gate:  # an in-season retrain, checked against the model it replaced
            both = f"{gate['gate_log_loss']:.4f} / {gate['gate_champion_log_loss']:.4f}"
            card.insert(5, ("Log loss on new games, this / previous", both))
        html(f'<div class="panel">{ui.table(("", ""), card, css="grid card")}</div>')


# --- Page --------------------------------------------------------------------------------


def header(predictor: Predictor, today: date) -> None:
    through = predictor.data_through
    html(
        '<div class="mast"><h1>Scouting Terminal</h1>'
        '<div class="sub">A machine-learning model that predicts who wins NBA games</div></div>'
    )
    season = season_of(today)
    if season_of(through) < season:
        html(
            f'<div class="notice"><b>No {season_label(season)} results are loaded yet.</b> Teams '
            "start from last season's Elo, pulled part of the way back to average, with recent "
            "form left neutral.</div>"
        )
    elif today - through > timedelta(days=9):
        html(f'<div class="notice">No results are loaded after <b>{ui.day(through)}</b>.</div>')


def main() -> None:
    st.set_page_config("Scouting Terminal: NBA win probability", layout="wide")
    html(theme.stylesheet())
    today, stamp = date.today(), data_stamp()
    predictor = load_predictor(stamp)
    header(predictor, today)
    tabs = ["Predict a game", "This week's games", "Team rankings", "How it works"]
    predict, slate, ratings, report = st.tabs(tabs)
    with predict:
        predict_view(predictor, today)
    with slate:
        slate_view(predictor, today)
    with ratings:
        ratings_view(predictor, stamp, today)
    with report:
        report_view(predictor)


main()
