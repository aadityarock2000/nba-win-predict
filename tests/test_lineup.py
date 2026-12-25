"""Player data: parsing, and the rule that nothing from a game may leak into its own features."""

from datetime import date

import pandas as pd
import pytest

from nbawin import cli, predictor, slate
from nbawin.data.players import game_score, parse_box, parse_injuries
from nbawin.data.sources import SourceError
from nbawin.data.store import load_box_scores, load_games
from nbawin.features.build import Ledger, replay
from nbawin.features.lineup import Lineups
from nbawin.predictor import Predictor

NAMES = ["MIN", "PTS", "FG", "3PT", "FT", "REB", "AST"]
NAMES += ["TO", "STL", "BLK", "OREB", "DREB", "PF", "+/-"]
LINE = ["35", "25", "10-20", "2-5", "3-4", "8", "6", "3", "1", "1", "2", "6", "2", "+7"]


def test_game_score_matches_hollinger_by_hand():
    # 25 + 4.0 - 14.0 - 0.4 + 1.4 + 1.8 + 1 + 4.2 + 0.7 - 0.8 - 3
    assert game_score(dict(zip(NAMES, LINE, strict=True))) == pytest.approx(19.9)


def test_box_keeps_only_players_who_played():
    def athlete(pid, stats):
        return {"athlete": {"id": pid, "displayName": f"P{pid}"}, "stats": stats}

    blank = ["--"] + ["0"] * 13
    summary = {"boxscore": {"players": [{
        "team": {"abbreviation": "GS"},
        "statistics": [{"names": NAMES, "athletes": [
            athlete("1", LINE), athlete("2", []), athlete("3", blank)]}],
    }]}}  # fmt: skip
    rows, names = parse_box(summary, {"date": "2026-01-01", "home": "GSW", "away": "BOS"})
    assert rows == [["2026-01-01", "GSW", "BOS", "GSW", 1, 35, 19.9, 7]]
    assert names == {1: "P1"}


def test_injury_report_parsing():
    link = "https://www.espn.com/nba/player/_/id/77/some-player"
    payload = {"injuries": [{"displayName": "LA Clippers", "injuries": [
        {"status": "Out", "athlete": {"displayName": "Some Player", "links": [{"href": link}]}},
        {"status": "Out", "athlete": {"displayName": "No Link", "links": []}},
    ]}]}  # fmt: skip
    table, names = parse_injuries(payload, date(2026, 12, 25))
    assert table.to_numpy().tolist() == [["2026-12-25", "LAC", 77, "Out"]]
    assert names == {77: "Some Player"}


def test_a_games_own_box_score_never_reaches_its_features():
    games, boxes = load_games(), load_box_scores()
    games = games[games["season"] == 2024].reset_index(drop=True)
    day = games.loc[700, "date"]
    iso = day.date().isoformat()
    tampered = boxes[boxes["date"] < iso]  # that day and everything later is gone
    names = ["date", "home", "away", "lineup_diff"]
    full, _ = replay(games, box_scores=boxes)
    cut, _ = replay(games, box_scores=tampered)
    upto = full["date"] <= day
    pd.testing.assert_frame_equal(full.loc[upto, names], cut.loc[upto, names])
    assert full.loc[~upto, "lineup_diff"].ne(cut.loc[~upto, "lineup_diff"]).any()


def team_with_star(games=150):
    """Long enough for the ratings to settle."""
    lineups = Lineups()
    for _ in range(games):
        lineups.record("BOS", 2026, [(1, 36, 30.0)] + [(i, 26, 9.0) for i in range(2, 10)])
    return lineups


def test_losing_the_star_hurts_more_than_losing_a_role_player():
    lineups = team_with_star()
    everyone, no_star, no_reserve = (
        lineups.change("BOS", 2026, report) for report in ({}, {1: 0.0}, {9: 0.0})
    )
    assert everyone == pytest.approx(0, abs=0.1)
    assert no_star < everyone - 0.5
    assert no_star < lineups.change("BOS", 2026, {1: 0.5}) < everyone
    assert no_reserve > everyone  # his minutes go to better players


def test_an_absence_fades_as_results_catch_up():
    """Elo and form learn a long absence, so the feature must not keep counting it."""
    lineups = team_with_star()
    fresh = lineups.change("BOS", 2026, {1: 0.0})
    for _ in range(40):
        lineups.record("BOS", 2026, [(i, 30, 10.4) for i in range(2, 10)])
    assert fresh < -0.5
    assert abs(lineups.change("BOS", 2026, {1: 0.0})) < 0.25 * abs(fresh)


def test_no_player_data_means_a_neutral_feature():
    ledger = Ledger()
    ledger.start_season(2026)
    ledger.record(date(2026, 11, 1), "BOS", "NYK", 12, False)
    assert ledger.profile("BOS", date(2026, 11, 3)).lineup == 0.0


def test_revealed_lineups_change_the_rows_but_never_the_default():
    games, boxes = load_games(), load_box_scores(2025)
    games = games[games["season"] == 2026].reset_index(drop=True)
    honest, _ = replay(games, box_scores=boxes)
    leaky, _ = replay(games, box_scores=boxes, reveal_lineups=True)
    assert not honest["lineup_diff"].equals(leaky["lineup_diff"])


def with_report(monkeypatch, day, player, team, status="Out"):
    table = pd.DataFrame(
        [[day, team, player, status, "Test Player"]],
        columns=["date", "team", "player_id", "status", "name"],
    )
    monkeypatch.setattr(predictor, "load_injuries", lambda season: table)
    return Predictor()


def test_injuries_move_the_trial_and_leave_the_main_odds_alone(monkeypatch):
    monkeypatch.setattr(predictor, "load_injuries", lambda season: pd.DataFrame())
    clean = Predictor()
    before = clean.predict("SAS", "UTA")
    star = clean.ledger.lineups.rotation("SAS")[0].player_id
    after = with_report(monkeypatch, "2099-01-01", star, "SAS").predict("SAS", "UTA")
    assert after.home_win_prob == before.home_win_prob
    assert after.trial_home_win_prob < before.trial_home_win_prob
    assert [a.name for a in after.home_absences] == ["Test Player"]
    assert after.away_absences == ()


def test_a_report_older_than_the_results_is_ignored(monkeypatch):
    stale = with_report(monkeypatch, "2020-01-01", 1, "SAS")
    assert stale.injury_date is None and stale.ledger.injuries is None


def test_refresh_survives_missing_player_data(monkeypatch, capsys):
    def down(*_):
        raise SourceError("ESPN is down")

    monkeypatch.setattr(cli.ingest, "refresh", lambda today: 3)
    monkeypatch.setattr(cli.players, "update_season", down)
    monkeypatch.setattr(cli.players, "update_injuries", down)
    cli.main(["refresh"])
    assert "+3 games" in capsys.readouterr().out


def test_trial_is_scored_on_the_same_games_as_the_champion():
    won, trial = [1, 0] * 15 + [None], [0.7, 0.3] * 15 + [0.5]
    log = pd.DataFrame({"home_win": won, "p_home": 0.5, slate.TRIAL: trial})
    out = slate.trial_metrics(log)
    assert out["trial_games"] == 30 and out["trial_diff_high"] < 0
    assert slate.trial_metrics(log.head(5)) == {"trial_games": 5}
