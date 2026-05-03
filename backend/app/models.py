"""
SQLAlchemy ORM models.

Tables are populated via:
  - CSV upload endpoints  → asset_values, asset_points
  - FastF1 ingestion script → fastf1_sessions, fastf1_results, fastf1_pitstops
"""

from sqlalchemy import Column, Integer, String, Float, Date, ForeignKey, UniqueConstraint
from app.database import Base


class AssetValue(Base):
    """Price of a driver or constructor entering each round."""

    __tablename__ = "asset_values"
    __table_args__ = (
        UniqueConstraint("season", "round_number", "entity_type", "entity_key"),
    )

    id = Column(Integer, primary_key=True)
    season = Column(Integer, nullable=False)
    round_number = Column(Integer, nullable=False)
    event_name = Column(String, nullable=False)
    entity_type = Column(String, nullable=False)   # "driver" | "constructor"
    entity_key = Column(String, nullable=False)    # stable slug/code
    entity_name = Column(String, nullable=False)
    price_million = Column(Float, nullable=False)


class AssetPoints(Base):
    """Fantasy points scored by a driver or constructor in each round."""

    __tablename__ = "asset_points"
    __table_args__ = (
        UniqueConstraint("season", "round_number", "entity_type", "entity_key"),
    )

    id = Column(Integer, primary_key=True)
    season = Column(Integer, nullable=False)
    round_number = Column(Integer, nullable=False)
    event_name = Column(String, nullable=False)
    entity_type = Column(String, nullable=False)
    entity_key = Column(String, nullable=False)
    entity_name = Column(String, nullable=False)
    fantasy_points = Column(Float, nullable=False)


class FastF1Session(Base):
    """Metadata for a FastF1 session (qualifying / sprint / race)."""

    __tablename__ = "fastf1_sessions"
    __table_args__ = (
        UniqueConstraint("season", "round_number", "session_type"),
    )

    id = Column(Integer, primary_key=True)
    season = Column(Integer, nullable=False)
    round_number = Column(Integer, nullable=False)
    event_name = Column(String, nullable=False)
    session_type = Column(String, nullable=False)  # "Qualifying" | "Sprint" | "Race"
    session_date = Column(Date, nullable=True)


class FastF1Result(Base):
    """Per-driver result for a FastF1 session."""

    __tablename__ = "fastf1_results"
    __table_args__ = (
        UniqueConstraint("session_id", "driver_key"),
    )

    id = Column(Integer, primary_key=True)
    session_id = Column(Integer, ForeignKey("fastf1_sessions.id"), nullable=False)
    driver_key = Column(String, nullable=False)    # driver code (e.g. "VER")
    constructor_key = Column(String, nullable=False)
    grid_position = Column(Integer, nullable=True)
    finish_position = Column(Integer, nullable=True)
    status = Column(String, nullable=True)         # "Finished" | "DNF" | "DSQ" | etc.
    overtakes = Column(Integer, nullable=True)


class FastF1Pitstop(Base):
    """Individual pitstop record for a constructor in a race session."""

    __tablename__ = "fastf1_pitstops"
    __table_args__ = (
        UniqueConstraint("session_id", "driver_key", "lap"),
    )

    id = Column(Integer, primary_key=True)
    session_id = Column(Integer, ForeignKey("fastf1_sessions.id"), nullable=False)
    driver_key = Column(String, nullable=False)
    constructor_key = Column(String, nullable=False)
    lap = Column(Integer, nullable=False)
    duration_seconds = Column(Float, nullable=False)


class FastF1FPPace(Base):
    """Per-driver race pace estimate derived from free practice long stints.

    Populated for the current race weekend (before the GP) using laps from
    FP2 (conventional weekends) or FP1 (sprint weekends), where teams run
    high-fuel long stints that approximate race pace.
    """

    __tablename__ = "fastf1_fp_pace"
    __table_args__ = (
        UniqueConstraint("session_id", "driver_key"),
    )

    id = Column(Integer, primary_key=True)
    session_id = Column(Integer, ForeignKey("fastf1_sessions.id"), nullable=False)
    driver_key = Column(String, nullable=False)
    constructor_key = Column(String, nullable=False)
    avg_pace_seconds = Column(Float, nullable=True)   # mean lap time over long stints
    best_pace_seconds = Column(Float, nullable=True)  # fastest single lap in long stints
    total_stint_laps = Column(Integer, nullable=True) # total laps counted
    stint_count = Column(Integer, nullable=True)      # number of qualifying long stints
