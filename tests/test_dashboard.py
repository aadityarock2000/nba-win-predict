"""The dashboard runs headless against the committed data and champion."""

import re
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest

pytest.importorskip("streamlit")
pytest.importorskip("plotly")
from streamlit.testing.v1 import AppTest  # noqa: E402

import nbawin.slate  # noqa: E402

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


def test_every_view_renders_with_nothing_to_show(slate):
    app = run()
    assert [t.label for t in app.tabs] == ["Matchup", "Slate", "Ratings", "Model report"]
    assert "Both teams as they stand" in hero(app)
    assert "No upcoming games loaded" in text(app)
    assert "No finished predictions yet" in text(app)


def test_slider_moves_the_knot_and_reset_restores_it(slate):
    app = run()
    start = home_chance(app)
    elo = slider(app, "home", "elo")
    elo.set_value(elo.value - 150).run()
    assert not app.exception
    assert home_chance(app) < start
    assert knot(app) == pytest.approx(home_chance(app), abs=0.06)
    moved = float(re.search(r"\+([\d.]+) pts", hero(app))[1])
    assert moved == pytest.approx(start - home_chance(app), abs=0.05)

    app.button[0].click().run()
    assert home_chance(app) == start
    assert "Both teams as they stand" in hero(app)


def test_neutral_court_helps_the_away_team_and_can_be_reset(slate):
    app = run()
    start = home_chance(app)
    app.toggle(key="neutral").set_value(True).run()
    assert home_chance(app) < start
    app.button[0].click().run()
    assert not app.toggle(key="neutral").value
    assert home_chance(app) == start


def test_same_team_twice_is_explained(slate):
    app = run()
    app.selectbox(key="away").select(app.selectbox(key="home").value).run()
    assert not app.exception
    assert "Pick two different teams" in text(app)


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
    assert app.selectbox(key="home").value == "DEN"  # opens on the next game
    assert 'class="game"' in text(app)
    assert "Games scored" in text(app) and "66.7%" in text(app)
