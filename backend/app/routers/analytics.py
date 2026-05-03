import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import AssetAnalyticsSchema
from app.services.analytics import get_all_asset_summaries

router = APIRouter(tags=["analytics"])

_CURRENT_YEAR = datetime.date.today().year


@router.get("/analytics/targets", response_model=list[AssetAnalyticsSchema])
def targets_for_round(
    round: int,
    season: int = Query(default=_CURRENT_YEAR),
    db: Session = Depends(get_db),
):
    """
    Return analytics for all assets whose next unscored round matches `round`.
    Use this to surface points targets for the upcoming race weekend.
    """
    summaries = get_all_asset_summaries(db, season)
    return [
        s for s in summaries
        if s.next_targets is not None and s.next_targets.round_number == round
    ]
