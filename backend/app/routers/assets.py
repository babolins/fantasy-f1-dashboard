import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import AssetAnalyticsSchema
from app.services.analytics import get_all_asset_summaries, get_asset_analytics

router = APIRouter(tags=["assets"])

_CURRENT_YEAR = datetime.date.today().year


@router.get("/assets", response_model=list[AssetAnalyticsSchema])
def list_assets(
    season: int = Query(default=_CURRENT_YEAR),
    entity_type: Literal["driver", "constructor"] | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """Return analytics for all assets in a season, optionally filtered by entity_type."""
    summaries = get_all_asset_summaries(db, season)
    if entity_type is not None:
        summaries = [s for s in summaries if s.entity_type == entity_type]
    return summaries


@router.get("/assets/{entity_key}/analytics", response_model=AssetAnalyticsSchema)
def asset_analytics(
    entity_key: str,
    season: int = Query(default=_CURRENT_YEAR),
    db: Session = Depends(get_db),
):
    """Return full analytics for a single asset."""
    result = get_asset_analytics(db, season, entity_key)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Asset '{entity_key}' not found for season {season}")
    return result
