"""Player box scores and injury reports from ESPN.

One compact row per player per game, only for players who got on the court. Injury reports are
appended daily, because ESPN serves the current one only: today's snapshot is the pre-game
history that a later retrain will need.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pandas as pd

from nbawin.config import FIRST_SEASON, season_of
from nbawin.data.ingest import season_window
from nbawin.data.sources import (
    ESPN_LIMIT,
    ESPN_URL,
    SourceError,
    _get_json,
    _months,
    parse_espn_event,
)
from nbawin.data.store import KEY, PLAYER_NAMES, injury_path, player_path
from nbawin.teams import TEAMS, canonical

log = logging.getLogger(__name__)
SUMMARY_URL = ESPN_URL.replace("scoreboard", "summary")
INJURY_URL = ESPN_URL.replace("scoreboard", "injuries")
WORKERS = 4  # about 30 games a second; no reason to push a free service harder

COLUMNS = [*KEY, "team", "player_id", "minutes", "game_score", "plus_minus"]
INJURY_COLUMNS = ["date", "team", "player_id", "status"]
TEAM_BY_NAME = {name: code for code, name in TEAMS.items()}


def game_score(s: dict[str, str]) -> float:
    """Hollinger's game score: one number for a player's box-score line."""

    def made(stat: str) -> tuple[int, int]:
        m, a = s[stat].split("-")
        return int(m), int(a)

    fgm, fga = made("FG")
    ftm, fta = made("FT")
    n = {k: int(s[k]) for k in ("PTS", "OREB", "DREB", "STL", "AST", "BLK", "PF", "TO")}
    return (
        n["PTS"] + 0.4 * fgm - 0.7 * fga - 0.4 * (fta - ftm) + 0.7 * n["OREB"] + 0.3 * n["DREB"]
        + n["STL"] + 0.7 * n["AST"] + 0.7 * n["BLK"] - 0.4 * n["PF"] - n["TO"]
    )  # fmt: skip


def parse_box(summary: dict, game: dict) -> tuple[list[list], dict[int, str]]:
    """Rows for everyone who played, and the names behind the ids."""
    rows, names = [], {}
    for side in summary.get("boxscore", {}).get("players", []):
        team = canonical(side["team"]["abbreviation"])
        for block in side["statistics"]:
            for a in block["athletes"]:
                stats = dict(zip(block["names"], a["stats"], strict=False))
                if not stats.get("MIN", "").isdigit() or int(stats["MIN"]) == 0:
                    continue
                pid = int(a["athlete"]["id"])
                names[pid] = a["athlete"]["displayName"]
                rows.append(
                    [game["date"], game["home"], game["away"], team, pid, int(stats["MIN"]),
                     round(game_score(stats), 1), int(stats.get("+/-") or 0)]
                )  # fmt: skip
    return rows, names


def finished_events(start: date, end: date) -> dict[str, dict]:
    """ESPN event id -> game, for every completed game in the window."""
    found = {}
    for month in _months(start, end):
        for e in _get_json(ESPN_URL, {"dates": f"{month:%Y%m}", "limit": ESPN_LIMIT})["events"]:
            game = parse_espn_event(e)
            if game and game["home_pts"] is not None and start.isoformat() <= game["date"]:
                found[e["id"]] = game
    return found


def update_season(season: int, today: date) -> int:
    """Fetch box scores of finished games that are not stored yet. Returns games added."""
    path = player_path(season)
    old = pd.read_csv(path) if path.exists() else pd.DataFrame(columns=COLUMNS)
    have = set(old[KEY].itertuples(index=False, name=None))
    start, end = season_window(season)
    if len(old):  # recent weeks are enough once a season has been started
        start = max(start, date.fromisoformat(old["date"].max()) - timedelta(days=30))
    wanted = {
        i: g
        for i, g in finished_events(start, min(end, today)).items()
        if (g["date"], g["home"], g["away"]) not in have
    }

    def one(item: tuple[str, dict]) -> tuple[list[list], dict[int, str]]:
        return parse_box(_get_json(SUMMARY_URL, {"event": item[0]}), item[1])

    rows, names, empty = [], {}, 0
    with ThreadPoolExecutor(WORKERS) as pool:
        for r, n in pool.map(one, wanted.items()):
            rows += r
            names |= n
            empty += not r
    if empty:
        log.warning("season %s: %s games without a box score", season, empty)
    if not rows:
        return 0
    new = pd.DataFrame(rows, columns=COLUMNS)
    merged = new if old.empty else pd.concat([old, new], ignore_index=True)
    merged.sort_values([*KEY, "team", "player_id"]).to_csv(path, index=False)
    _remember_names(names)
    return len(wanted) - empty


def _remember_names(names: dict[int, str]) -> None:
    known = {}
    if PLAYER_NAMES.exists():
        known = pd.read_csv(PLAYER_NAMES).set_index("player_id")["name"].to_dict()
    table = pd.Series(known | names, name="name").rename_axis("player_id").sort_index()
    table.to_csv(PLAYER_NAMES)


def parse_injuries(payload: dict, today: date) -> tuple[pd.DataFrame, dict[int, str]]:
    rows, names = [], {}
    for team in payload.get("injuries", []):
        code = TEAM_BY_NAME.get(team["displayName"].replace("Los Angeles Clippers", "LA Clippers"))
        for i in team["injuries"]:
            # The athlete id is only present inside the player-card link.
            link = next((x["href"] for x in i["athlete"].get("links", [])), "")
            pid = link.partition("/id/")[2].split("/")[0]
            if code and pid.isdigit():
                rows.append([today.isoformat(), code, int(pid), i["status"]])
                names[int(pid)] = i["athlete"]["displayName"]
    return pd.DataFrame(rows, columns=INJURY_COLUMNS), names


def update_injuries(today: date) -> int:
    """Append today's injury report, replacing an earlier snapshot from the same day."""
    report, names = parse_injuries(_get_json(INJURY_URL, {}), today)
    if report.empty:
        raise SourceError("ESPN returned an empty injury report")
    path = injury_path(season_of(today))
    if path.exists():
        old = pd.read_csv(path)
        report = pd.concat([old[old["date"] != today.isoformat()], report], ignore_index=True)
    report.to_csv(path, index=False)
    _remember_names(names)
    return int((report["date"] == today.isoformat()).sum())


def backfill(today: date, first: int = FIRST_SEASON) -> None:
    for season in range(first, season_of(today) + 1):
        log.info("season %s: %+d box scores", season, update_season(season, today))
