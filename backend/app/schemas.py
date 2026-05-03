from pydantic import BaseModel
from typing import Literal

from app.analytics.ppm import Rating

EntityType = Literal["driver", "constructor"]


class AssetValueSchema(BaseModel):
    season: int
    round_number: int
    event_name: str
    entity_type: EntityType
    entity_key: str
    entity_name: str
    price_million: float

    model_config = {"from_attributes": True}


class AssetPointsSchema(BaseModel):
    season: int
    round_number: int
    event_name: str
    entity_type: EntityType
    entity_key: str
    entity_name: str
    fantasy_points: float

    model_config = {"from_attributes": True}


class HealthResponse(BaseModel):
    status: str


# ── Analytics response schemas ────────────────────────────────────────────────

class RoundAnalyticsSchema(BaseModel):
    round_number: int
    event_name: str
    price_million: float
    fantasy_points: float
    ppm: float
    rolling_avg_ppm: float
    rating: Rating
    predicted_delta: float

    model_config = {"from_attributes": True}


class NextRoundTargetsSchema(BaseModel):
    round_number: int
    price_million: float
    price_is_estimated: bool
    points_for_poor: float
    points_for_good: float
    points_for_great: float

    model_config = {"from_attributes": True}


class RecentResultSchema(BaseModel):
    round_number: int
    session_type: str
    position: int | None
    status: str | None

    model_config = {"from_attributes": True}


class DriverStatsSchema(BaseModel):
    recent_finishes: list[RecentResultSchema]
    recent_qualifying: list[RecentResultSchema]
    dnf_count: int
    dns_count: int
    dsq_count: int

    model_config = {"from_attributes": True}


class ConstructorStatsSchema(BaseModel):
    relative_pitstop_seconds: float | None
    pitstop_race_count: int
    q2_plus_count: int
    q3_count: int
    dnf_count: int
    dns_count: int
    dsq_count: int

    model_config = {"from_attributes": True}


class AssetAnalyticsSchema(BaseModel):
    entity_key: str
    entity_name: str
    entity_type: str
    history: list[RoundAnalyticsSchema]
    next_targets: NextRoundTargetsSchema | None
    signal: Literal["Hold", "Sell Warning", "Watch", "Neutral"] | None
    driver_stats: DriverStatsSchema | None = None
    constructor_stats: ConstructorStatsSchema | None = None

    model_config = {"from_attributes": True}


class SeasonRoundSchema(BaseModel):
    round_number: int
    event_name: str
