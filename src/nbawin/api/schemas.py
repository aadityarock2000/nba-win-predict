"""Request and response models. Ranges and team codes come from the core package."""

from __future__ import annotations

import datetime as dt
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from nbawin.predictor import ADJUSTABLE
from nbawin.teams import TEAMS, canonical


def _tricode(value: str) -> str:
    code = canonical(value)
    if code is None:
        raise ValueError(f"unknown team {value!r}; use one of {', '.join(sorted(TEAMS))}")
    return code


Tricode = Annotated[str, AfterValidator(_tricode)]


def _adjustable(name: str, description: str) -> Any:
    lo, hi = ADJUSTABLE[name]
    return Field(None, ge=lo, le=hi, allow_inf_nan=False, description=description)


class Overrides(BaseModel):
    """Hypothetical inputs for one team; omitted fields keep their real values."""

    model_config = ConfigDict(extra="forbid")

    elo: float | None = _adjustable("elo", "Elo rating; 1500 is league average")
    form_margin: float | None = _adjustable("form_margin", "Mean point margin, last 10 games")
    season_margin: float | None = _adjustable("season_margin", "Mean point margin this season")
    rest_days: int | None = _adjustable("rest_days", "Full days off; 0 is a back-to-back")
    games_last_7: int | None = _adjustable("games_last_7", "Games played in the last 7 days")

    def given(self) -> dict[str, float]:
        return self.model_dump(exclude_none=True)


class PredictRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {"home": "BOS", "away": "LAL"},
                {"home": "BOS", "away": "LAL", "home_overrides": {"rest_days": 0, "elo": 1600}},
            ]
        },
    )

    home: Tricode = Field(description="Home team tricode, any case")
    away: Tricode = Field(description="Away team tricode, any case")
    date: dt.date | None = Field(
        None,
        description="Game day; defaults to today (US Eastern). Predictions always use the latest "
        "team state, so a day already covered by results becomes the day after them.",
    )
    neutral: bool = Field(False, description="Neutral court: removes home advantage")
    playoffs: bool = False
    home_overrides: Overrides | None = None
    away_overrides: Overrides | None = None

    @model_validator(mode="after")
    def _distinct(self) -> PredictRequest:
        if self.home == self.away:
            raise ValueError("home and away must be different teams")
        return self


class Profile(BaseModel):
    """Team state before tip-off, after any overrides."""

    model_config = ConfigDict(from_attributes=True)

    team: str
    elo: float
    form_margin: float
    form_win_pct: float
    season_margin: float
    home_margin: float
    away_margin: float
    rest_days: int
    games_last_7: int
    games_played: int
    home_games: int
    away_games: int
    wins: int
    lineup: float = Field(
        description="Rating of the expected lineup minus that of the team's recent lineups; "
        "negative when someone important is out"
    )


class Absence(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    status: str
    minutes: float


class PredictResponse(BaseModel):
    home: str
    away: str
    date: dt.date
    home_win_prob: float
    away_win_prob: float
    baseline_home_win_prob: float | None = Field(
        None, description="Home probability without overrides; null when none were sent"
    )
    drivers: dict[str, float] = Field(
        description="Log-odds toward the home side, relative to equal teams on a neutral court. "
        "The model gives that reference game a small fixed lean, which is not listed."
    )
    trial_home_win_prob: float | None = Field(
        description="Home probability from the trial model, which also sees who is available"
    )
    home_absences: list[Absence] = Field(description="Regulars on the injury report")
    away_absences: list[Absence]
    home_profile: Profile
    away_profile: Profile
    model_version: str
    data_through: dt.date


class Health(BaseModel):
    status: Literal["ok"] = "ok"
    model_version: str
    data_through: dt.date


class ModelInfo(BaseModel):
    """The champion's metadata.json; training may add keys, which pass through."""

    model_config = ConfigDict(extra="allow")

    kind: str
    version: str
    trained_through: dt.date
    metrics: dict[str, float]
    features: list[str]


class Team(BaseModel):
    team: str
    name: str
    elo: float
    wins: int
    losses: int
    rest_days: int


class SlateGame(BaseModel):
    date: dt.date
    stage: str
    home: str
    away: str
    neutral: bool
    home_win_prob: float
    away_win_prob: float
