"""The dashboard runs headless against the committed data and champion."""

import json
import re
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest

pytest.importorskip("streamlit")
pytest.importorskip("plotly")
from streamlit.testing.v1 import AppTest  # noqa: E402

import nbawin.slate  # noqa: E402
from nbawin.config import REPORTS_DIR  # noqa: E402

APP = Path(__file__).resolve().parents[1] / "dashboard" / "app.py"


@pytest.fixture
def slate(monkeypatch):
    """Point the slate at in-memory data, so the tests do not depend on tonight's games."""

    def use(schedule=None, log=None):
        columns = ["date", "stage", "home", "away", "neutral"]
        empty = pd.DataFrame(columns=columns)
        monkeypatch.setattr(
            nbawin.slate, "read_schedule", lambda: empty if schedule is None else schedule
        )
        if log is None:
            log = pd.DataFrame(columns=nbawin.slate.LOG_COLUMNS)
        monkeypatch.setattr(nbawin.slate, "read_log", lambda: log)

    use()
    return use


def run() -> AppTest:
    app = AppTest.from_file(str(APP), default_timeout=60).run()
    assert not app.exception
    return app


def text(app: AppTest) -> str:
    return " ".join(m.value for m in app.markdown[1:])  # the first one is the stylesheet


def hero(app: AppTest) -> str:
    return next(m.value for m in app.markdown if 'class="tug"' in m.value)


def home_chance(app: AppTest) -> float:
    return float(re.search(r"home ([\d.]+)%", hero(app))[1])


def knot(app: AppTest) -> float:
    return float(re.search(r'class="knot" style="left:([\d.]+)%', hero(app))[1])


def slider(app: AppTest, side: str, field: str):
    return next(s for s in app.slider if s.key.startswith(f"{side}_{field}_"))


def button(app: AppTest, key: str):
    return next(b for b in app.button if b.key == key)


def test_every_view_renders_with_nothing_to_show(slate):
    app = run()
    tabs = [t.label for t in app.tabs]
    assert tabs == ["Predict a game", "This week's games", "Team rankings", "How it works"]
    assert "Your changes" not in hero(app)
    assert "No upcoming games loaded" in text(app)
    assert "No finished predictions yet" in text(app)


def test_page_leads_with_the_measured_accuracy(slate):
    report = json.loads((REPORTS_DIR / "metrics.json").read_text())
    accuracy = report["test"][report["selected"]]["accuracy"]
    assert f'<div class="kpi">{accuracy:.0%}</div>' in text(run())


def test_slider_moves_the_knot_and_undo_restores_it(slate):
    app = run()
    start = home_chance(app)
    elo = slider(app, "home", "elo")
    elo.set_value(elo.value - 150).run()
    assert not app.exception
    assert home_chance(app) < start
    assert knot(app) == pytest.approx(home_chance(app), abs=0.06)
    moved = float(re.search(r"Your changes: ([\d.]+) points", hero(app))[1])
    assert moved == pytest.approx(start - home_chance(app), abs=0.05)

    button(app, "undo").click().run()
    assert home_chance(app) == start
    assert "Your changes" not in hero(app)


def test_team_card_opens_the_picker(slate):
    app = run()
    button(app, "card_home").click().run()
    team = "UTA" if app.session_state["home"] != "UTA" else "CHI"
    button(app, f"tile_{team}").click().run()
    assert not app.exception
    assert app.session_state["home"] == team


def test_picking_the_opponent_swaps_sides(slate):
    app = run()
    away, home = app.session_state["away"], app.session_state["home"]
    button(app, "card_home").click().run()
    button(app, f"tile_{away}").click().run()
    assert (app.session_state["away"], app.session_state["home"]) == (home, away)


def test_neutral_court_helps_the_away_team(slate):
    app = run()
    start = home_chance(app)
    place = next(c for c in app.segmented_control if c.key == "place")
    place.set_value("Neutral court").run()
    assert home_chance(app) < start
    assert "nobody gets the home boost" in text(app)


def test_slate_and_track_record_fill_in(slate):
    today = date.today()
    schedule = pd.DataFrame(
        [[(today + timedelta(days=1)).isoformat(), "regular", "DEN", "BOS", 0]],
        columns=["date", "stage", "home", "away", "neutral"],
    )
    rows = [
        [(today - timedelta(days=i + 1)).isoformat(), "DEN", "BOS", 0.7, "1", "", i % 3 > 0]
        for i in range(24)
    ]
    slate(schedule, pd.DataFrame(rows, columns=nbawin.slate.LOG_COLUMNS))
    app = run()
    assert app.session_state["home"] == "DEN"  # opens on the next game
    assert 'class="game"' in text(app)
    assert "Games scored" in text(app) and "66.7%" in text(app)


def test_injuries_are_shown_with_the_trial_and_apart_from_the_main_odds(slate):
    app = run()
    assert "Out or doubtful" in text(app)
    assert "The odds above do not count injuries" in text(app)
    assert "Out or doubtful" not in hero(app)
