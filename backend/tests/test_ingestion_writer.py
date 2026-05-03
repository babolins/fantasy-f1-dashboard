"""
Tests for ingestion/writer.py DB-write functions.
No FastF1 imports — all data supplied as plain dicts.
"""

import datetime
import pytest
from sqlalchemy import select

from app.models import FastF1Session, FastF1Result, FastF1Pitstop, FastF1FPPace
from ingestion.writer import save_session, save_results, save_pitstops, save_fp_pace


# ── Shared helpers ────────────────────────────────────────────────────────────

def _session_kwargs(**overrides) -> dict:
    base = dict(
        season=2026,
        round_number=1,
        event_name="Bahrain Grand Prix",
        session_type="Race",
        session_date=datetime.date(2026, 3, 21),
    )
    base.update(overrides)
    return base


def _make_session(db, **overrides) -> FastF1Session:
    return save_session(db, **_session_kwargs(**overrides))


def _result(driver_key="VER", **overrides) -> dict:
    base = dict(
        driver_key=driver_key,
        constructor_key="RED",
        grid_position=1,
        finish_position=1,
        status="Finished",
        overtakes=None,
    )
    base.update(overrides)
    return base


def _pitstop(driver_key="VER", lap=20, **overrides) -> dict:
    base = dict(
        driver_key=driver_key,
        constructor_key="RED",
        lap=lap,
        duration_seconds=2.45,
    )
    base.update(overrides)
    return base


# ── save_session ──────────────────────────────────────────────────────────────

class TestSaveSession:
    def test_creates_record(self, db_session):
        session = _make_session(db_session)
        assert session.id is not None
        assert session.event_name == "Bahrain Grand Prix"
        assert session.session_type == "Race"
        assert session.season == 2026

    def test_idempotent(self, db_session):
        _make_session(db_session)
        _make_session(db_session)
        rows = db_session.execute(select(FastF1Session)).scalars().all()
        assert len(rows) == 1

    def test_updates_event_name(self, db_session):
        _make_session(db_session, event_name="Old Name")
        _make_session(db_session, event_name="Bahrain Grand Prix")
        row = db_session.execute(select(FastF1Session)).scalar_one()
        assert row.event_name == "Bahrain Grand Prix"

    def test_updates_session_date(self, db_session):
        _make_session(db_session, session_date=datetime.date(2026, 3, 20))
        _make_session(db_session, session_date=datetime.date(2026, 3, 21))
        row = db_session.execute(select(FastF1Session)).scalar_one()
        assert row.session_date == datetime.date(2026, 3, 21)

    def test_nullable_session_date(self, db_session):
        session = _make_session(db_session, session_date=None)
        assert session.session_date is None

    def test_different_session_types_are_separate_rows(self, db_session):
        _make_session(db_session, session_type="Race")
        _make_session(db_session, session_type="Qualifying")
        rows = db_session.execute(select(FastF1Session)).scalars().all()
        assert len(rows) == 2


# ── save_results ──────────────────────────────────────────────────────────────

class TestSaveResults:
    def test_creates_records(self, db_session):
        session = _make_session(db_session)
        count = save_results(db_session, session.id, [_result("VER"), _result("NOR")])
        assert count == 2
        rows = db_session.execute(select(FastF1Result)).scalars().all()
        assert len(rows) == 2

    def test_idempotent(self, db_session):
        session = _make_session(db_session)
        save_results(db_session, session.id, [_result("VER")])
        save_results(db_session, session.id, [_result("VER")])
        rows = db_session.execute(select(FastF1Result)).scalars().all()
        assert len(rows) == 1

    def test_updates_finish_position(self, db_session):
        session = _make_session(db_session)
        save_results(db_session, session.id, [_result("VER", finish_position=2)])
        save_results(db_session, session.id, [_result("VER", finish_position=1)])
        row = db_session.execute(select(FastF1Result)).scalar_one()
        assert row.finish_position == 1

    def test_empty_list_returns_zero(self, db_session):
        session = _make_session(db_session)
        assert save_results(db_session, session.id, []) == 0

    def test_stores_none_overtakes(self, db_session):
        session = _make_session(db_session)
        save_results(db_session, session.id, [_result("VER", overtakes=None)])
        row = db_session.execute(select(FastF1Result)).scalar_one()
        assert row.overtakes is None


# ── save_pitstops ─────────────────────────────────────────────────────────────

class TestSavePitstops:
    def test_creates_records(self, db_session):
        session = _make_session(db_session)
        count = save_pitstops(db_session, session.id, [_pitstop("VER", 20), _pitstop("VER", 40)])
        assert count == 2
        rows = db_session.execute(select(FastF1Pitstop)).scalars().all()
        assert len(rows) == 2

    def test_idempotent(self, db_session):
        session = _make_session(db_session)
        save_pitstops(db_session, session.id, [_pitstop("VER", 20)])
        save_pitstops(db_session, session.id, [_pitstop("VER", 20)])
        rows = db_session.execute(select(FastF1Pitstop)).scalars().all()
        assert len(rows) == 1

    def test_updates_duration(self, db_session):
        session = _make_session(db_session)
        save_pitstops(db_session, session.id, [_pitstop("VER", 20, duration_seconds=3.1)])
        save_pitstops(db_session, session.id, [_pitstop("VER", 20, duration_seconds=2.45)])
        row = db_session.execute(select(FastF1Pitstop)).scalar_one()
        assert row.duration_seconds == pytest.approx(2.45)

    def test_same_driver_different_laps_are_separate(self, db_session):
        session = _make_session(db_session)
        save_pitstops(db_session, session.id, [_pitstop("VER", 20), _pitstop("VER", 42)])
        rows = db_session.execute(select(FastF1Pitstop)).scalars().all()
        assert len(rows) == 2

    def test_empty_list_returns_zero(self, db_session):
        session = _make_session(db_session)
        assert save_pitstops(db_session, session.id, []) == 0


# ── save_fp_pace ──────────────────────────────────────────────────────────────

def _pace(driver_key="VER", **overrides) -> dict:
    base = dict(
        driver_key=driver_key,
        constructor_key="red_bull",
        avg_pace_seconds=92.450,
        best_pace_seconds=91.800,
        total_stint_laps=20,
        stint_count=2,
    )
    base.update(overrides)
    return base


class TestSaveFPPace:
    def test_creates_records(self, db_session):
        session = _make_session(db_session, session_type="Practice 2")
        count = save_fp_pace(db_session, session.id, [_pace("VER"), _pace("NOR")])
        assert count == 2
        rows = db_session.execute(select(FastF1FPPace)).scalars().all()
        assert len(rows) == 2

    def test_idempotent(self, db_session):
        session = _make_session(db_session, session_type="Practice 2")
        save_fp_pace(db_session, session.id, [_pace("VER")])
        save_fp_pace(db_session, session.id, [_pace("VER")])
        rows = db_session.execute(select(FastF1FPPace)).scalars().all()
        assert len(rows) == 1

    def test_updates_avg_pace(self, db_session):
        session = _make_session(db_session, session_type="Practice 2")
        save_fp_pace(db_session, session.id, [_pace("VER", avg_pace_seconds=93.0)])
        save_fp_pace(db_session, session.id, [_pace("VER", avg_pace_seconds=92.1)])
        row = db_session.execute(select(FastF1FPPace)).scalar_one()
        assert row.avg_pace_seconds == pytest.approx(92.1)

    def test_empty_list_returns_zero(self, db_session):
        session = _make_session(db_session, session_type="Practice 2")
        assert save_fp_pace(db_session, session.id, []) == 0

    def test_stores_stint_metrics(self, db_session):
        session = _make_session(db_session, session_type="Practice 2")
        save_fp_pace(db_session, session.id, [_pace("VER", total_stint_laps=18, stint_count=2)])
        row = db_session.execute(select(FastF1FPPace)).scalar_one()
        assert row.total_stint_laps == 18
        assert row.stint_count == 2
