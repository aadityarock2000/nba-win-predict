from datetime import date

import pandas as pd
import pytest

from nbawin.config import season_of
from nbawin.data import ingest, sources
from nbawin.data.archive import games_from_events
from nbawin.data.sources import COLUMNS, parse_espn_event, parse_nba_log
from nbawin.data.store import load_games


def espn_event(home="NY", away="GS", completed=True, kind=2, when="2026-12-25T03:00Z", **status):
    def side(where, code, score):
        return {"homeAway": where, "team": {"abbreviation": code}, "score": score}

    return {
        "date": when,
        "season": {"type": kind},
        "status": {"type": {"completed": completed, "name": "STATUS_FINAL"} | status},
        "competitions": [{"neutralSite": False, "competitors": [
            side("home", home, "110"), side("away", away, "101")]}],
    }  # fmt: skip


def game(**kw):
    base = dict(date="2024-11-01", season=2024, stage="regular", home="BOS", away="NYK",
                home_pts=110, away_pts=100, neutral=0, source="espn")  # fmt: skip
    return base | kw


def frame(*rows):
    return pd.DataFrame(rows, columns=COLUMNS)


def test_espn_event_maps_codes_and_uses_eastern_date():
    row = parse_espn_event(espn_event())
    assert (row["home"], row["away"]) == ("NYK", "GSW")
    assert row["date"] == "2026-12-24"  # 03:00 UTC is still the evening before in New York
    assert (row["home_pts"], row["away_pts"], row["season"]) == (110, 101, 2026)


def test_espn_event_filters():
    assert parse_espn_event(espn_event(completed=False))["home_pts"] is None
    assert parse_espn_event(espn_event(home="WEST")) is None  # All-Star side
    assert parse_espn_event(espn_event(kind=1)) is None  # preseason
    assert parse_espn_event(espn_event(name="STATUS_POSTPONED")) is None


def test_nba_log_folds_two_rows_into_one_game():
    raw = pd.DataFrame(
        {
            "GAME_ID": ["1", "1"],
            "GAME_DATE": ["2024-11-01"] * 2,
            "TEAM_ABBREVIATION": ["NYK", "BOS"],
            "MATCHUP": ["NYK @ BOS", "BOS vs. NYK"],
            "PTS": [100, 110],
        }
    )
    out = parse_nba_log(raw, 2024, "regular").iloc[0]
    assert (out["home"], out["home_pts"], out["away"], out["away_pts"]) == ("BOS", 110, "NYK", 100)


def test_archive_uses_the_final_score():
    shots = pd.DataFrame(
        {"GAME_ID": [7, 7], "GAME_DATE": [20241101] * 2, "HTM": ["BOS"] * 2, "VTM": ["NYK"] * 2}
    )
    plays = pd.DataFrame(
        {"gameId": [7, 7, 7], "scoreHome": [2, 110, None], "scoreAway": [0, 100, None]}
    )
    out = games_from_events(shots, plays, 2024, "regular").iloc[0]
    assert (out["date"], out["home_pts"], out["away_pts"]) == ("2024-11-01", 110, 100)


def test_write_season_is_idempotent_and_takes_corrections(tmp_path):
    assert ingest.write_season(2024, frame(game()), tmp_path) == 1
    assert ingest.write_season(2024, frame(game()), tmp_path) == 0
    assert ingest.write_season(2024, frame(game(home_pts=112)), tmp_path) == 0
    assert load_games(tmp_path)["home_pts"].tolist() == [112]


def test_unplayed_games_are_not_stored(tmp_path):
    assert ingest.write_season(2024, frame(game(home_pts=None, away_pts=None)), tmp_path) == 0


def test_refresh_splits_results_from_schedule(tmp_path, monkeypatch):
    rows = frame(
        game(date="2024-11-01"),
        game(date="2024-11-03", home="LAL", home_pts=None, away_pts=None),
    ).assign(tipoff="2024-11-03T20:00:00+00:00")
    monkeypatch.setattr(ingest, "fetch_espn", lambda *_: rows)
    monkeypatch.setattr(ingest, "SCHEDULE_PATH", tmp_path / "schedule.csv")
    written = []
    monkeypatch.setattr(ingest, "write_season", lambda s, g: written.append((s, len(g))) or 1)
    assert ingest.refresh(date(2024, 11, 2)) == 1
    assert written == [(2024, 2)]
    assert pd.read_csv(tmp_path / "schedule.csv")["home"].tolist() == ["LAL"]
    assert "tipoff" in pd.read_csv(tmp_path / "schedule.csv")


@pytest.mark.parametrize(
    "bad", [{"home_pts": 100}, {"home_pts": 12}, {"away": "BOS"}, {"home_pts": None}]
)
def test_validation_rejects_bad_rows(bad):
    with pytest.raises(ingest.DataQualityError):
        ingest.validate(frame(game(**bad)))


def test_validation_rejects_team_playing_twice():
    with pytest.raises(ingest.DataQualityError):
        ingest.validate(frame(game(), game(away="LAL")))


def test_season_boundaries():
    assert season_of(date(2026, 6, 13)) == 2025
    assert season_of(date(2026, 10, 20)) == 2026
    assert season_of(date(2020, 9, 30)) == 2019  # bubble


def test_committed_history_is_complete():
    games = load_games()
    for _, season in games.groupby("season"):
        ingest.validate(season.drop(columns="date").assign(date=season["date"].astype(str)))
    regular = games[games["stage"] == "regular"]
    full = regular.groupby("season").size()
    assert (full.loc[[2015, 2016, 2017, 2018, 2021, 2022, 2023, 2024, 2025]] == 1230).all()
    # Independent check against famous records.
    won = regular["home"].where(regular["home_pts"] > regular["away_pts"], regular["away"])
    wins = won.groupby([regular["season"], won]).size()
    assert wins[2015, "GSW"] == 73 and wins[2015, "PHI"] == 10 and wins[2023, "BOS"] == 64


def test_espn_is_read_by_month_and_trimmed(monkeypatch):
    asked = []

    def fake(url, params):
        asked.append(params["dates"])
        return {"events": [espn_event(when=f"2026-12-{d}T20:00Z") for d in ("05", "25")]}

    monkeypatch.setattr(sources, "_get_json", fake)
    out = sources.fetch_espn(date(2026, 12, 20), date(2027, 1, 2))
    assert asked == ["202612", "202701"]
    assert set(out["date"]) == {"2026-12-25"}


def test_truncated_espn_response_is_an_error(monkeypatch):
    full = {"events": [espn_event()] * sources.ESPN_LIMIT}
    monkeypatch.setattr(sources, "_get_json", lambda *_: full)
    with pytest.raises(sources.SourceError, match="limit"):
        sources.fetch_espn(date(2026, 12, 1), date(2026, 12, 2))
