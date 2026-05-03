"""
DB-write functions for FastF1 ingestion.

These functions have no FastF1 imports — they accept plain Python dicts
so they can be unit-tested in isolation from the FastF1 library.
"""

import datetime
from sqlalchemy.orm import Session
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.models import FastF1Session, FastF1Result, FastF1Pitstop, FastF1FPPace


def save_session(
    db: Session,
    *,
    season: int,
    round_number: int,
    event_name: str,
    session_type: str,
    session_date: datetime.date | None,
) -> FastF1Session:
    """
    Upsert a session row and return the ORM object.

    Conflict key: (season, round_number, session_type)
    On conflict: update event_name and session_date.
    """
    stmt = sqlite_insert(FastF1Session).values(
        season=season,
        round_number=round_number,
        event_name=event_name,
        session_type=session_type,
        session_date=session_date,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["season", "round_number", "session_type"],
        set_={
            "event_name": stmt.excluded.event_name,
            "session_date": stmt.excluded.session_date,
        },
    )
    db.execute(stmt)
    db.flush()

    return db.execute(
        db.query(FastF1Session)
        .filter_by(season=season, round_number=round_number, session_type=session_type)
        .statement
    ).scalar_one()


def save_results(db: Session, session_id: int, results: list[dict]) -> int:
    """
    Upsert per-driver results for a session.

    Each dict must have:
        driver_key, constructor_key, grid_position, finish_position, status, overtakes

    Conflict key: (session_id, driver_key)
    Returns number of rows processed.
    """
    if not results:
        return 0

    rows = [{"session_id": session_id, **r} for r in results]
    stmt = sqlite_insert(FastF1Result).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=["session_id", "driver_key"],
        set_={
            "constructor_key": stmt.excluded.constructor_key,
            "grid_position": stmt.excluded.grid_position,
            "finish_position": stmt.excluded.finish_position,
            "status": stmt.excluded.status,
            "overtakes": stmt.excluded.overtakes,
        },
    )
    db.execute(stmt)
    db.flush()
    return len(results)


def save_pitstops(db: Session, session_id: int, pitstops: list[dict]) -> int:
    """
    Upsert pitstop records for a session.

    Each dict must have:
        driver_key, constructor_key, lap, duration_seconds

    Conflict key: (session_id, driver_key, lap)
    Returns number of rows processed.
    """
    if not pitstops:
        return 0

    rows = [{"session_id": session_id, **p} for p in pitstops]
    stmt = sqlite_insert(FastF1Pitstop).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=["session_id", "driver_key", "lap"],
        set_={
            "constructor_key": stmt.excluded.constructor_key,
            "duration_seconds": stmt.excluded.duration_seconds,
        },
    )
    db.execute(stmt)
    db.flush()
    return len(pitstops)


def save_fp_pace(db: Session, session_id: int, pace_rows: list[dict]) -> int:
    """
    Upsert free-practice race pace estimates for a session.

    Each dict must have:
        driver_key, constructor_key, avg_pace_seconds, best_pace_seconds,
        total_stint_laps, stint_count

    Conflict key: (session_id, driver_key)
    Returns number of rows processed.
    """
    if not pace_rows:
        return 0

    rows = [{"session_id": session_id, **r} for r in pace_rows]
    stmt = sqlite_insert(FastF1FPPace).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=["session_id", "driver_key"],
        set_={
            "constructor_key": stmt.excluded.constructor_key,
            "avg_pace_seconds": stmt.excluded.avg_pace_seconds,
            "best_pace_seconds": stmt.excluded.best_pace_seconds,
            "total_stint_laps": stmt.excluded.total_stint_laps,
            "stint_count": stmt.excluded.stint_count,
        },
    )
    db.execute(stmt)
    db.flush()
    return len(pace_rows)
