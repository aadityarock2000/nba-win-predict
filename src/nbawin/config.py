"""Paths and season arithmetic shared by every stage."""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

ROOT = Path(os.environ.get("NBAWIN_ROOT", Path(__file__).resolve().parents[2]))
RAW_DIR = ROOT / "data" / "raw"
SCHEDULE_PATH = ROOT / "data" / "schedule.csv"
PREDICTION_LOG = ROOT / "data" / "predictions_log.csv"
CHAMPION_DIR = ROOT / "models" / "champion"
TRIAL_DIR = ROOT / "models" / "trial"  # runs beside the champion, see docs
REPORTS_DIR = ROOT / "reports"

FIRST_SEASON = 2015  # seasons are named by start year: 2015 == "2015-16"


def season_of(day: date) -> int:
    """Season start year for a calendar day.

    The rollover is 1 August, except 2020: the bubble ran the 2019-20 season to 11 October.
    """
    if day.year == 2020 and day.month < 11:
        return 2019
    return day.year if day.month >= 8 else day.year - 1


def season_label(season: int) -> str:
    return f"{season}-{(season + 1) % 100:02d}"
