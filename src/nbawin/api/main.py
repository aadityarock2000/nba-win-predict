"""FastAPI prediction service: ``uvicorn nbawin.api.main:app``."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from threading import Lock
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse

from nbawin.api.schemas import (
    Absence,
    Health,
    ModelInfo,
    PredictRequest,
    PredictResponse,
    Profile,
    SlateGame,
    Team,
)
from nbawin.config import SCHEDULE_PATH, season_of
from nbawin.features.build import FEATURES
from nbawin.predictor import Prediction, Predictor
from nbawin.slate import read_schedule
from nbawin.teams import TEAMS

MAX_DAYS_AHEAD = 14
EASTERN = ZoneInfo("America/New_York")


def today() -> date:
    """The NBA's calendar day; servers run on UTC, which is already tomorrow at tip-off."""
    return datetime.now(EASTERN).date()


class PredictionService:
    """Thread-safe access to one shared ``Predictor``.

    Sync endpoints run in a thread pool, and the predictor changes its ledger the first time it
    is asked about a new season, so calls are serialised. They take milliseconds.
    """

    def __init__(self, predictor: Predictor):
        self._predictor = predictor
        self._lock = Lock()
        self.meta = predictor.meta
        self.version = predictor.version
        self.data_through = predictor.data_through

    def check_date(self, on: date) -> None:
        """Raise ValueError for client-supplied dates too far ahead of the known team state.

        The season check matters for more than accuracy: rolling into the next season regresses
        every rating, and that cannot be undone for later requests.
        """
        now = max(today(), self.data_through)
        latest = now + timedelta(days=MAX_DAYS_AHEAD)
        if on > latest:
            raise ValueError(f"date must be on or before {latest}")
        if season_of(on) > season_of(now):
            raise ValueError("date falls in a season that has not started")

    def predict(self, home: str, away: str, on: date, **options) -> Prediction:
        with self._lock:
            return self._predictor.predict(home, away, on, **options)

    def profiles(self) -> list[Profile]:
        on = today()
        with self._lock:
            return [Profile.model_validate(self._predictor.profile(t, on)) for t in TEAMS]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.service = PredictionService(Predictor())
    yield


def get_service(request: Request) -> PredictionService:
    return request.app.state.service


Service = Annotated[PredictionService, Depends(get_service)]

app = FastAPI(
    title="NBA win probability",
    summary="Pre-game win probabilities with the reasons behind them.",
    description="Serves the current champion model. Predictions use Elo, recent form, season "
    "margin, rest and venue. Injuries are listed and feed only the trial probability.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.exception_handler(RequestValidationError)
def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
    """FastAPI's default 422 minus the echoed input: a NaN there cannot be encoded as JSON."""
    detail = [{key: e[key] for key in ("type", "loc", "msg")} for e in exc.errors()]
    return JSONResponse({"detail": detail}, status_code=422)


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse("/docs")


@app.get("/health", tags=["service"], summary="Liveness, model version and data freshness")
def health(service: Service) -> Health:
    return Health(model_version=service.version, data_through=service.data_through)


@app.get("/model", tags=["service"], summary="Champion metadata, metrics and features")
def model(service: Service) -> ModelInfo:
    return ModelInfo(**service.meta, features=list(FEATURES))


@app.get("/teams", tags=["predictions"], summary="All 30 teams as of today, strongest first")
def teams(service: Service) -> list[Team]:
    rows = [
        Team(
            team=p.team,
            name=TEAMS[p.team],
            elo=p.elo,
            wins=p.wins,
            losses=p.games_played - p.wins,
            rest_days=p.rest_days,
        )
        for p in service.profiles()
    ]
    return sorted(rows, key=lambda t: t.elo, reverse=True)


@app.post("/predict", tags=["predictions"], summary="Win probability for one matchup")
def predict(body: PredictRequest, service: Service) -> PredictResponse:
    """Send two tricodes for a real matchup; add overrides to ask what-if questions.

    With overrides, `baseline_home_win_prob` holds the prediction without them.
    """
    context = {"neutral": body.neutral, "playoffs": body.playoffs}
    overrides = {
        side: values.given()
        for side in ("home_overrides", "away_overrides")
        if (values := getattr(body, side)) and values.given()
    }
    on = body.date or today()
    try:
        service.check_date(on)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    result = service.predict(body.home, body.away, on, **context, **overrides)
    baseline = service.predict(body.home, body.away, on, **context) if overrides else None
    return PredictResponse(
        home=result.home,
        away=result.away,
        date=result.date,
        home_win_prob=result.home_win_prob,
        away_win_prob=result.away_win_prob,
        baseline_home_win_prob=baseline.home_win_prob if baseline else None,
        drivers=result.drivers,
        trial_home_win_prob=result.trial_home_win_prob,
        home_absences=[Absence.model_validate(x) for x in result.home_absences],
        away_absences=[Absence.model_validate(x) for x in result.away_absences],
        home_profile=Profile.model_validate(result.home_profile),
        away_profile=Profile.model_validate(result.away_profile),
        model_version=result.model_version,
        data_through=service.data_through,
    )


@app.get("/slate", tags=["predictions"], summary="Upcoming scheduled games with probabilities")
def slate(service: Service) -> list[SlateGame]:
    """Empty when no schedule has been ingested or no games are coming up."""
    schedule = read_schedule(SCHEDULE_PATH)
    upcoming = schedule[schedule["date"] >= today().isoformat()].sort_values("date", kind="stable")
    games = []
    for g in upcoming.itertuples(index=False):
        p = service.predict(
            g.home,
            g.away,
            date.fromisoformat(g.date),
            neutral=bool(g.neutral),
            playoffs=g.stage != "regular",
        )
        games.append(
            SlateGame(
                date=g.date,
                stage=g.stage,
                home=p.home,
                away=p.away,
                neutral=bool(g.neutral),
                home_win_prob=p.home_win_prob,
                away_win_prob=p.away_win_prob,
            )
        )
    return games
