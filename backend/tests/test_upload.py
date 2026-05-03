"""
Tests for CSV upload service functions and endpoints.
"""

import io
import pytest
from sqlalchemy import select

from app.models import AssetValue, AssetPoints
from app.services.upload import upsert_asset_values, upsert_asset_points


# ── Shared fixtures ──────────────────────────────────────────────────────────

def _value_row(**overrides) -> dict:
    base = {
        "season": "2026",
        "round_number": "1",
        "event_name": "Bahrain Grand Prix",
        "entity_type": "driver",
        "entity_key": "VER",
        "entity_name": "Max Verstappen",
        "price_million": "30.0",
    }
    base.update(overrides)
    return base


def _points_row(**overrides) -> dict:
    base = {
        "season": "2026",
        "round_number": "1",
        "event_name": "Bahrain Grand Prix",
        "entity_type": "driver",
        "entity_key": "VER",
        "entity_name": "Max Verstappen",
        "fantasy_points": "45.0",
    }
    base.update(overrides)
    return base


def _make_csv(headers: list[str], rows: list[dict]) -> bytes:
    lines = [",".join(headers)]
    for row in rows:
        lines.append(",".join(str(row.get(h, "")) for h in headers))
    return "\n".join(lines).encode()


_VALUES_HEADERS = [
    "season", "round_number", "event_name", "entity_type",
    "entity_key", "entity_name", "price_million",
]
_POINTS_HEADERS = [
    "season", "round_number", "event_name", "entity_type",
    "entity_key", "entity_name", "fantasy_points",
]


# ── Service-level tests (no HTTP) ────────────────────────────────────────────

class TestUpsertAssetValues:
    def test_returns_count(self, db_session):
        count = upsert_asset_values(db_session, [_value_row()])
        assert count == 1

    def test_idempotent(self, db_session):
        upsert_asset_values(db_session, [_value_row()])
        upsert_asset_values(db_session, [_value_row()])
        rows = db_session.execute(select(AssetValue)).scalars().all()
        assert len(rows) == 1

    def test_updates_price(self, db_session):
        upsert_asset_values(db_session, [_value_row(price_million="30.0")])
        upsert_asset_values(db_session, [_value_row(price_million="30.3")])
        row = db_session.execute(select(AssetValue)).scalar_one()
        assert row.price_million == pytest.approx(30.3)

    def test_multiple_rows(self, db_session):
        rows = [
            _value_row(entity_key="VER", price_million="30.0"),
            _value_row(entity_key="NOR", entity_name="Lando Norris", price_million="22.5"),
        ]
        count = upsert_asset_values(db_session, rows)
        assert count == 2
        db_rows = db_session.execute(select(AssetValue)).scalars().all()
        assert len(db_rows) == 2

    def test_invalid_entity_type_raises(self, db_session):
        with pytest.raises(ValueError, match="Row 1"):
            upsert_asset_values(db_session, [_value_row(entity_type="team")])

    def test_empty_list_returns_zero(self, db_session):
        assert upsert_asset_values(db_session, []) == 0


class TestUpsertAssetPoints:
    def test_returns_count(self, db_session):
        count = upsert_asset_points(db_session, [_points_row()])
        assert count == 1

    def test_idempotent(self, db_session):
        upsert_asset_points(db_session, [_points_row()])
        upsert_asset_points(db_session, [_points_row()])
        rows = db_session.execute(select(AssetPoints)).scalars().all()
        assert len(rows) == 1

    def test_updates_points(self, db_session):
        upsert_asset_points(db_session, [_points_row(fantasy_points="45.0")])
        upsert_asset_points(db_session, [_points_row(fantasy_points="52.0")])
        row = db_session.execute(select(AssetPoints)).scalar_one()
        assert row.fantasy_points == pytest.approx(52.0)

    def test_invalid_entity_type_raises(self, db_session):
        with pytest.raises(ValueError, match="Row 1"):
            upsert_asset_points(db_session, [_points_row(entity_type="team")])

    def test_empty_list_returns_zero(self, db_session):
        assert upsert_asset_points(db_session, []) == 0


# ── Endpoint-level tests (HTTP) ──────────────────────────────────────────────

class TestUploadValuesEndpoint:
    def test_happy_path(self, client):
        csv_bytes = _make_csv(_VALUES_HEADERS, [_value_row()])
        resp = client.post(
            "/api/upload/values",
            files={"file": ("values.csv", io.BytesIO(csv_bytes), "text/csv")},
        )
        assert resp.status_code == 200
        assert resp.json() == {"upserted": 1}

    def test_multiple_rounds(self, client):
        rows = [
            _value_row(round_number="1", entity_key="VER"),
            _value_row(round_number="2", entity_key="VER"),
            _value_row(round_number="1", entity_key="NOR", entity_name="Lando Norris", price_million="22.5"),
        ]
        csv_bytes = _make_csv(_VALUES_HEADERS, rows)
        resp = client.post(
            "/api/upload/values",
            files={"file": ("values.csv", io.BytesIO(csv_bytes), "text/csv")},
        )
        assert resp.status_code == 200
        assert resp.json() == {"upserted": 3}

    def test_invalid_entity_type_returns_400(self, client):
        csv_bytes = _make_csv(_VALUES_HEADERS, [_value_row(entity_type="team")])
        resp = client.post(
            "/api/upload/values",
            files={"file": ("values.csv", io.BytesIO(csv_bytes), "text/csv")},
        )
        assert resp.status_code == 400
        assert "Row 1" in resp.json()["detail"]

    def test_missing_column_returns_400(self, client):
        # CSV without price_million column
        headers = [h for h in _VALUES_HEADERS if h != "price_million"]
        csv_bytes = _make_csv(headers, [_value_row()])
        resp = client.post(
            "/api/upload/values",
            files={"file": ("values.csv", io.BytesIO(csv_bytes), "text/csv")},
        )
        assert resp.status_code == 400

    def test_empty_csv_returns_zero(self, client):
        csv_bytes = _make_csv(_VALUES_HEADERS, [])
        resp = client.post(
            "/api/upload/values",
            files={"file": ("values.csv", io.BytesIO(csv_bytes), "text/csv")},
        )
        assert resp.status_code == 200
        assert resp.json() == {"upserted": 0}


class TestUploadPointsEndpoint:
    def test_happy_path(self, client):
        csv_bytes = _make_csv(_POINTS_HEADERS, [_points_row()])
        resp = client.post(
            "/api/upload/points",
            files={"file": ("points.csv", io.BytesIO(csv_bytes), "text/csv")},
        )
        assert resp.status_code == 200
        assert resp.json() == {"upserted": 1}

    def test_invalid_entity_type_returns_400(self, client):
        csv_bytes = _make_csv(_POINTS_HEADERS, [_points_row(entity_type="team")])
        resp = client.post(
            "/api/upload/points",
            files={"file": ("points.csv", io.BytesIO(csv_bytes), "text/csv")},
        )
        assert resp.status_code == 400
