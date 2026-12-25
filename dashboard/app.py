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

import charts  # noqa: E402
import components as ui  # noqa: E402
import theme  # noqa: E402
from nbawin.config import CHAMPION_DIR, RAW_DIR, REPORTS_DIR, season_label, season_of  # noqa: E402
from nbawin.predictor import ADJUSTABLE, Predictor  # noqa: E402
from nbawin.slate import live_metrics, read_log, read_schedule  # noqa: E402
from nbawin.teams import TEAMS  # noqa: E402

# field -> label, step, format
SLIDERS = {
    "elo": ("Elo rating", 1, "%d"),
    "form_margin": ("Average margin, last 10 games", 0.1, "%+.1f"),
    "season_margin": ("Average margin, whole season", 0.1, "%+.1f"),
    "rest_days": ("Full days of rest (4 means 4 or more)", 1, "%d"),
}
MODELS = {
    "home_rate": "Always the home rate",
    "elo_only": "Elo alone",
    "logistic": "Logistic regression",
    "lightgbm": "LightGBM",
    "blend": "Blend",
}


def html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def plot(fig, key: str) -> None:
    st.plotly_chart(fig, key=key, config=charts.CONFIG, theme=None)


def data_stamp() -> tuple:
    """Changes when the nightly job publishes, so a long-lived server picks up new data."""
    files = [*sorted(RAW_DIR.glob("games_*.csv")), CHAMPION_DIR / "metadata.json"]
    return tuple((f.name, f.stat().st_mtime) for f in files)


@st.cache_resource(show_spinner="Replaying every game since 2015", max_entries=1)
def load_predictor(stamp: tuple) -> Predictor:
    return Predictor()


# --- Matchup -----------------------------------------------------------------------------


def default_matchup(predictor: Predictor, today: date) -> tuple[str, str]:
    """The next scheduled game, or the two best teams when there is no schedule."""
    games = upcoming(today)
    if len(games):
        return games.iloc[0]["away"], games.iloc[0]["home"]
    home, away = sorted(TEAMS, key=lambda t: -predictor.profile(t, today).elo)[:2]
    return away, home


def start_values(profile) -> dict[str, float]:
    """Slider positions for a team as it stands, rounded to what the slider can show."""
    return {
        field: round(getattr(profile, field), 1 if step < 1 else None)
        for field, (_, step, _) in SLIDERS.items()
    }


def team_sliders(side: str, profile, today: date) -> dict[str, float]:
    """Draw one team's sliders and return only the values the user changed."""
    start, overrides = start_values(profile), {}
    if profile.games_played:
        note = f"{profile.wins}-{profile.games_played - profile.wins} this season"
    else:
        note = f"no {season_label(season_of(today))} games yet"
    html(
        f'<div class="side"><span class="t">{TEAMS[profile.team]}</span>'
        f'<span class="r">{side.title()}, {note}</span></div>'
    )
    for field, (label, step, fmt) in SLIDERS.items():
        key = f"{side}_{field}_{profile.team}"
        low, high = map(type(step), ADJUSTABLE[field])
        st.session_state.setdefault(key, start[field])
        value = st.slider(label, low, high, step=step, format=fmt, key=key)
        if abs(value - start[field]) > step / 2:
            overrides[field] = value
    return overrides


def reset(positions: dict[str, float]) -> None:
    st.session_state.update(positions)


@st.fragment  # moving a slider redraws this view only
def matchup_view(predictor: Predictor, today: date) -> None:
    first_away, first_home = default_matchup(predictor, today)
    codes = sorted(TEAMS, key=TEAMS.get)
    pick_away, pick_home, options = st.columns([3, 3, 1.6], vertical_alignment="bottom")
    away = pick_away.selectbox(
        "Away team", codes, codes.index(first_away), format_func=TEAMS.get, key="away"
    )
    home = pick_home.selectbox(
        "Home team", codes, codes.index(first_home), format_func=TEAMS.get, key="home"
    )
    with options.container(key="options"):
        neutral = st.toggle("Neutral court", key="neutral")
        playoffs = st.toggle("Playoff game", key="playoffs")
    if home == away:
        html(ui.empty("Pick two different teams", "A team cannot play itself."))
        return

    actual = predictor.predict(home, away, today)
    # The bar sits above the sliders that drive it, so reserve its place and fill it last.
    # Their shared container is what the bar sticks to while the sliders scroll under it.
    bench = st.container()
    hero = bench.container(key="hero")
    left, right = bench.columns(2)
    with left.container(key="away_panel"):
        away_edits = team_sliders("away", actual.away_profile, today)
    with right.container(key="home_panel"):
        home_edits = team_sliders("home", actual.home_profile, today)

    edited = bool(away_edits or home_edits or neutral or playoffs)
    now = predictor.predict(
        home, away, today, neutral=neutral, playoffs=playoffs,
        home_overrides=home_edits, away_overrides=away_edits,
    )  # fmt: skip
    with hero:
        html(ui.hero(away, home, now.home_win_prob, actual.home_win_prob, edited=edited))
    profiles = (actual.away_profile, actual.home_profile)
    positions = {
        f"{side}_{field}_{p.team}": value
        for side, p in zip(("away", "home"), profiles, strict=True)
        for field, value in start_values(p).items()
    } | {"neutral": False, "playoffs": False}
    st.button("Reset to actual", on_click=reset, args=(positions,), disabled=not edited)

    why, compare = st.columns(2)
    with why:
        html(
            ui.section(
                "What is driving it",
                "Longer bars pull harder. The numbers are log-odds and add up to the win chance: a "
                "total of 0 is an even game, and near there 0.10 is worth about 2.5 points.",
            )
        )
        plot(charts.drivers(now.drivers, away, home), "drivers")
    with compare:
        note = "Underlined values were changed with a slider. " if away_edits or home_edits else ""
        if not all(p.games_played for p in profiles):
            note += "A dash means no games this season, so there is nothing to average yet."
        html(ui.section("Side by side", note))
        tale = ui.tape((now.away_profile, now.home_profile), profiles, (away_edits, home_edits))
        html(f'<div class="panel">{tale}</div>')


# --- Slate -------------------------------------------------------------------------------


def upcoming(today: date) -> pd.DataFrame:
    games = read_schedule()
    return games[games["date"].astype(str) >= today.isoformat()].sort_values(["date", "home"])


def test_report() -> dict | None:
    path = REPORTS_DIR / "metrics.json"
    return json.loads(path.read_text()) if path.exists() else None


def slate_view(predictor: Predictor, today: date) -> None:
    html(ui.section("Upcoming games", "Away on the left. The knot sits nearer the likely winner."))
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
            "Live track record",
            "Each prediction is saved before the game and never edited afterwards. Finished "
            "games are scored here.",
        )
    )
    log = read_log()
    live = live_metrics(log)
    if not live["settled"]:
        html(
            ui.empty(
                "No finished predictions yet",
                "The record starts with the first game that was predicted ahead of time. For "
                "results on past seasons, see the Model report.",
            )
        )
        return
    items = [("Games scored", f"{live['settled']:,}", f"{len(log) - live['settled']} to come")]
    if "log_loss" in live:
        report = test_report()
        test = report["test"][report["selected"]] if report else {}
        for label, k, fmt, hint in (
            ("Winners picked", "accuracy", ".1%", ""),
            ("Log loss", "log_loss", ".3f", ", lower is better"),
            ("Brier score", "brier", ".3f", ", lower is better"),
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
        html(ui.section("Season trend", "Rating after each game. Compare up to four teams."))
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
            "Power ranking",
            "Elo rises with every win, more for a big one or one over a strong team. An average "
            f"team sits at 1500.{carried}",
        )
    )
    spread = max(abs(p.elo - 1500) for p in profiles)
    head = ["", "Team", "Elo", "vs. average"]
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
    return MODELS[model].replace("Logistic", "logistic").replace("Blend", "blend")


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
    html(ui.section("How good is it?", verdict(m)))
    head = ("Model", "Validation<br>log loss", "Test<br>log loss", "Test<br>Brier",
            "Winners<br>picked", "Test<br>AUC", "Calibration<br>error")  # fmt: skip
    rows = [
        (MODELS[name], f"{m['validation'][name]['log_loss']:.4f}", f"{t['log_loss']:.4f}",
         f"{t['brier']:.4f}", f"{t['accuracy']:.1%}", f"{t['auc']:.3f}", f"{t['ece']:.3f}")
        for name, t in m["test"].items()
    ]  # fmt: skip
    first, last = m["validation_seasons"][0], m["validation_seasons"][-1]
    grid = ui.table(head, rows, css="grid models", on=list(m["test"]).index(m["selected"]))
    html(f'<div class="panel">{grid}</div>')
    html(
        '<div class="notice">The highlighted model is the one in use, chosen on validation: '
        f"{season_label(first)} to {season_label(last)}, each season predicted using only earlier "
        "ones. For log loss, Brier and calibration error, lower is better. For AUC, higher is "
        "better and 0.5 is guessing.</div>"
    )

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
                "Lead over the alternatives",
                "Difference in test log loss, with its 95% interval. An interval that crosses "
                "zero is a tie.",
            )
        )
        rivals = {k: v for k, v in m["test_log_loss_vs"].items() if k != "home_rate"}
        plot(charts.versus(rivals, MODELS), "versus")
        html(
            '<div class="notice"><b>What it does not know:</b> injuries, lineups, trades and '
            "betting odds. It sees results, dates and venues only.</div>"
        )
    with right:
        meta = predictor.meta
        html(ui.section("Model card", "Refitted on every finished game up to the training date."))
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
        '<div class="mast"><div><div class="name">Scouting Terminal</div>'
        '<div class="sub">NBA win probability for any matchup</div></div><div class="facts">'
        f'<div class="fact"><div class="k">Data through</div><div class="v">{ui.day(through)}'
        '</div></div><div class="fact"><div class="k">Model</div>'
        f'<div class="v">{predictor.version}</div></div></div></div>'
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
    matchup, slate, ratings, report = st.tabs(["Matchup", "Slate", "Ratings", "Model report"])
    with matchup:
        matchup_view(predictor, today)
    with slate:
        slate_view(predictor, today)
    with ratings:
        ratings_view(predictor, stamp, today)
    with report:
        report_view(predictor)


main()
