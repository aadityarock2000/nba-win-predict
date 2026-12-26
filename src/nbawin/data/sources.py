"""Adapters for public NBA data.

Live sources, both producing the same schema (bulk history lives in ``archive``):

* ``nba_api`` (stats.nba.com) - the league's own logs. It drops traffic from many cloud IP
  ranges, so it is dependable on a laptop and unreliable on a CI runner.
* ESPN's public scoreboard JSON - reachable from CI, and it carries the upcoming schedule.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import requests

from nbawin.config import season_label, season_of
from nbawin.teams import canonical

log = logging.getLogger(__name__)

EASTERN = ZoneInfo("America/New_York")
ESPN_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
ESPN_LIMIT = 500  # events per response; a full month has about 240
ESPN_STAGE = {2: "regular", 3: "playoffs", 5: "playin"}
NBA_STAGE = {"Regular Season": "regular", "PlayIn": "playin", "Playoffs": "playoffs"}

COLUMNS = [
    "date", "season", "stage", "home", "away", "home_pts", "away_pts", "neutral", "source",
]  # fmt: skip


class SourceError(RuntimeError):
    """A source could not be read; callers may fall back to another one."""


def _get_json(url: str, params: dict, attempts: int = 4) -> dict:
    for i in range(attempts):
        try:
            r = requests.get(url, params=params, timeout=30)
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError) as exc:
            if i == attempts - 1:
                raise SourceError(f"{url} {params}: {exc}") from exc
            time.sleep(2**i)
    raise AssertionError("unreachable")


# --- ESPN --------------------------------------------------------------------------------


def parse_espn_event(event: dict) -> dict | None:
    """One scoreboard event -> one row. None if it is not a countable NBA game."""
    stage = ESPN_STAGE.get(event.get("season", {}).get("type"))
    comp = event["competitions"][0]
    sides = {c["homeAway"]: c for c in comp["competitors"]}
    if stage is None or set(sides) != {"home", "away"}:
        return None
    home = canonical(sides["home"]["team"].get("abbreviation", ""))
    away = canonical(sides["away"]["team"].get("abbreviation", ""))
    if home is None or away is None:
        return None
    status = event["status"]["type"]
    if status.get("name") in {"STATUS_POSTPONED", "STATUS_CANCELED"}:
        return None
    final = bool(status.get("completed"))
    # Tip-offs are published in UTC; a 10pm ET game belongs to the previous calendar day.
    start = datetime.fromisoformat(event["date"].replace("Z", "+00:00"))
    tip = start.astimezone(EASTERN)
    return {
        "date": tip.date().isoformat(),
        "season": season_of(tip.date()),
        "stage": stage,
        "home": home,
        "away": away,
        "home_pts": int(sides["home"]["score"]) if final else None,
        "away_pts": int(sides["away"]["score"]) if final else None,
        "neutral": int(bool(comp.get("neutralSite"))),
        "source": "espn",
        "tipoff": start.astimezone(UTC).isoformat(),
    }


def _months(start: date, end: date) -> Iterator[date]:
    month = start.replace(day=1)
    while month <= end:
        yield month
        month = (month + timedelta(days=32)).replace(day=1)


def fetch_espn(start: date, end: date) -> pd.DataFrame:
    """All games (played and scheduled) between two dates, inclusive.

    The endpoint accepts a whole month (YYYYMM) but answers 400 to a day range, so this reads
    whole months and trims.
    """
    rows = []
    for month in _months(start, end):
        events = _get_json(ESPN_URL, {"dates": f"{month:%Y%m}", "limit": ESPN_LIMIT})["events"]
        if len(events) >= ESPN_LIMIT:
            raise SourceError(f"ESPN response for {month:%Y-%m} hit the {ESPN_LIMIT}-event limit")
        rows += [row for e in events if (row := parse_espn_event(e))]
    games = pd.DataFrame(rows, columns=[*COLUMNS, "tipoff"])
    in_range = games["date"].between(start.isoformat(), end.isoformat())
    return games[in_range].reset_index(drop=True)


# --- stats.nba.com -----------------------------------------------------------------------


def parse_nba_log(frame: pd.DataFrame, season: int, stage: str) -> pd.DataFrame:
    """LeagueGameLog has one row per team; fold the two sides into one row per game."""
    if frame.empty:
        return pd.DataFrame(columns=COLUMNS)
    f = frame.assign(is_home=frame["MATCHUP"].str.contains("vs."))
    home = f[f["is_home"]].set_index("GAME_ID").add_suffix("_h")
    away = f[~f["is_home"]].set_index("GAME_ID").add_suffix("_a")
    g = home.join(away, how="inner")
    out = pd.DataFrame(
        {
            "date": g["GAME_DATE_h"],
            "season": season,
            "stage": stage,
            "home": g["TEAM_ABBREVIATION_h"].map(canonical),
            "away": g["TEAM_ABBREVIATION_a"].map(canonical),
            "home_pts": g["PTS_h"],
            "away_pts": g["PTS_a"],
            # The feed has no venue flag; the 2020 bubble is the only large neutral block.
            "neutral": g["GAME_DATE_h"].between("2020-07-01", "2020-10-31").astype(int),
            "source": "nba_api",
        }
    )
    return out.dropna(subset=["home", "away"]).reset_index(drop=True)[COLUMNS]


def fetch_nba_api(season: int, timeout: int = 20) -> pd.DataFrame:
    from nba_api.stats.endpoints import leaguegamelog

    frames = []
    for season_type, stage in NBA_STAGE.items():
        try:
            res = leaguegamelog.LeagueGameLog(
                season=season_label(season), season_type_all_star=season_type, timeout=timeout
            )
            frames.append(parse_nba_log(res.get_data_frames()[0], season, stage))
        except Exception as exc:  # nba_api surfaces blocks as timeouts, KeyErrors, JSON errors
            raise SourceError(f"stats.nba.com {season_label(season)} {season_type}: {exc}") from exc
        time.sleep(0.7)
    return pd.concat(frames, ignore_index=True)
