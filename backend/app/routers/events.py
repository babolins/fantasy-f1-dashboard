import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import SeasonRoundSchema
from app.services.analytics import fetch_season_rounds

router = APIRouter(tags=["events"])

_CURRENT_YEAR = datetime.date.today().year


@router.get("/events", response_model=list[SeasonRoundSchema])
def list_events(
    season: int = Query(default=_CURRENT_YEAR),
    db: Session = Depends(get_db),
):
    """Return the rounds known for a season, ordered by round_number."""
    return fetch_season_rounds(db, season)
