from sqlalchemy import create_engine, text as sql_text
from sqlalchemy.orm import sessionmaker, DeclarativeBase, Session
from pathlib import Path
import os

# Project-root data/ directory: <project>/backend/app/database.py → 3 parents up = project root.
# Docker overrides DATABASE_URL via the Dockerfile ENV; this default is dev-only.
_DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"
DB_PATH = os.environ.get("DATABASE_URL", f"sqlite:///{_DEFAULT_DATA_DIR / 'f1fantasy.db'}")

engine = create_engine(DB_PATH, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def init_db() -> None:
    """Create all tables and ensure unique indexes exist on existing databases.

    `create_all()` only creates missing tables — it does not add new constraints
    to already-existing tables. The explicit `CREATE UNIQUE INDEX IF NOT EXISTS`
    calls below are idempotent and fix databases created before the constraints
    were defined in the ORM models.
    """
    from app import models  # noqa: F401 — ensures models are registered
    Base.metadata.create_all(bind=engine)

    # Ensure unique indexes exist even on databases created before these
    # constraints were added to the ORM models.
    _required_indexes = [
        (
            "uq_fastf1_sessions_season_round_type",
            "fastf1_sessions (season, round_number, session_type)",
        ),
        (
            "uq_fastf1_results_session_driver",
            "fastf1_results (session_id, driver_key)",
        ),
        (
            "uq_fastf1_pitstops_session_driver_lap",
            "fastf1_pitstops (session_id, driver_key, lap)",
        ),
        (
            "uq_fastf1_fp_pace_session_driver",
            "fastf1_fp_pace (session_id, driver_key)",
        ),
    ]
    with engine.connect() as conn:
        for index_name, columns_clause in _required_indexes:
            conn.execute(sql_text(
                f"CREATE UNIQUE INDEX IF NOT EXISTS {index_name} ON {columns_clause}"
            ))
        conn.commit()


def get_db():
    """FastAPI dependency that yields a database session.

    Commits on success; rolls back if the route raises an exception.
    """
    db: Session = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
