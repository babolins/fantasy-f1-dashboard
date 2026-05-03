"""
CSV upload service functions.

Each function accepts a list of raw row dicts (from csv.DictReader),
validates them via Pydantic schemas, and upserts into the database.

Raises ValueError with a descriptive message on any validation failure;
callers (routers) translate this to HTTP 400.
"""

from sqlalchemy.orm import Session
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.models import AssetValue, AssetPoints
from app.schemas import AssetValueSchema, AssetPointsSchema


def upsert_asset_values(db: Session, rows: list[dict]) -> int:
    """Validate and upsert rows into asset_values. Returns number of rows upserted."""
    validated: list[AssetValueSchema] = []
    for i, row in enumerate(rows):
        try:
            validated.append(AssetValueSchema.model_validate(row))
        except Exception as exc:
            raise ValueError(f"Row {i + 1} failed validation: {exc}") from exc

    if not validated:
        return 0

    stmt = sqlite_insert(AssetValue).values(
        [v.model_dump() for v in validated]
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["season", "round_number", "entity_type", "entity_key"],
        set_={
            "event_name": stmt.excluded.event_name,
            "entity_name": stmt.excluded.entity_name,
            "price_million": stmt.excluded.price_million,
        },
    )
    db.execute(stmt)
    db.flush()
    return len(validated)


def upsert_asset_points(db: Session, rows: list[dict]) -> int:
    """Validate and upsert rows into asset_points. Returns number of rows upserted."""
    validated: list[AssetPointsSchema] = []
    for i, row in enumerate(rows):
        try:
            validated.append(AssetPointsSchema.model_validate(row))
        except Exception as exc:
            raise ValueError(f"Row {i + 1} failed validation: {exc}") from exc

    if not validated:
        return 0

    stmt = sqlite_insert(AssetPoints).values(
        [v.model_dump() for v in validated]
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["season", "round_number", "entity_type", "entity_key"],
        set_={
            "event_name": stmt.excluded.event_name,
            "entity_name": stmt.excluded.entity_name,
            "fantasy_points": stmt.excluded.fantasy_points,
        },
    )
    db.execute(stmt)
    db.flush()
    return len(validated)
