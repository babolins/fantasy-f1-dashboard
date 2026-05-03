"""
Endpoint-level tests for the Phase 4 API routes.
All tests use the `client` fixture (TestClient + in-memory DB override).
Data is seeded via the upload service functions.
"""

import pytest

from app.services.upload import upsert_asset_values, upsert_asset_points


# ── Seed helpers ──────────────────────────────────────────────────────────────

def _value(round_number: int, price: float, entity_key: str = "VER",
           entity_type: str = "driver", season: int = 2026) -> dict:
    return {
        "season": str(season),
        "round_number": str(round_number),
        "event_name": f"Round {round_number} GP",
        "entity_type": entity_type,
        "entity_key": entity_key,
        "entity_name": entity_key,
        "price_million": str(price),
    }


def _points(round_number: int, pts: float, entity_key: str = "VER",
            entity_type: str = "driver", season: int = 2026) -> dict:
    return {
        "season": str(season),
        "round_number": str(round_number),
        "event_name": f"Round {round_number} GP",
        "entity_type": entity_type,
        "entity_key": entity_key,
        "entity_name": entity_key,
        "fantasy_points": str(pts),
    }


def _seed(db, rounds: list[tuple[int, float, float]],
          entity_key: str = "VER", entity_type: str = "driver", season: int = 2026):
    upsert_asset_values(db, [_value(r, p, entity_key, entity_type, season) for r, p, _ in rounds])
    upsert_asset_points(db, [_points(r, pts, entity_key, entity_type, season) for r, _, pts in rounds])


# ── GET /api/assets ───────────────────────────────────────────────────────────

class TestListAssets:
    def test_empty_db_returns_empty_list(self, client):
        resp = client.get("/api/assets?season=2026")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_returns_all_entities(self, client, db_session):
        _seed(db_session, [(1, 30.0, 45.0)], entity_key="VER")
        _seed(db_session, [(1, 22.0, 38.0)], entity_key="NOR")
        resp = client.get("/api/assets?season=2026")
        assert resp.status_code == 200
        keys = {a["entity_key"] for a in resp.json()}
        assert keys == {"VER", "NOR"}

    def test_filter_by_entity_type_driver(self, client, db_session):
        _seed(db_session, [(1, 30.0, 45.0)], entity_key="VER", entity_type="driver")
        _seed(db_session, [(1, 25.0, 60.0)], entity_key="RED", entity_type="constructor")
        resp = client.get("/api/assets?season=2026&entity_type=driver")
        assert resp.status_code == 200
        assert len(resp.json()) == 1
        assert resp.json()[0]["entity_key"] == "VER"

    def test_filter_by_entity_type_constructor(self, client, db_session):
        _seed(db_session, [(1, 30.0, 45.0)], entity_key="VER", entity_type="driver")
        _seed(db_session, [(1, 25.0, 60.0)], entity_key="RED", entity_type="constructor")
        resp = client.get("/api/assets?season=2026&entity_type=constructor")
        assert resp.status_code == 200
        assert len(resp.json()) == 1
        assert resp.json()[0]["entity_key"] == "RED"

    def test_response_shape(self, client, db_session):
        _seed(db_session, [(1, 30.0, 45.0)], entity_key="VER")
        resp = client.get("/api/assets?season=2026")
        assert resp.status_code == 200
        asset = resp.json()[0]
        assert "entity_key" in asset
        assert "entity_name" in asset
        assert "entity_type" in asset
        assert "history" in asset
        assert "next_targets" in asset
        assert "signal" in asset

    def test_history_contains_round_analytics(self, client, db_session):
        _seed(db_session, [(1, 30.0, 45.0), (2, 30.3, 50.0)], entity_key="VER")
        resp = client.get("/api/assets?season=2026")
        assert resp.status_code == 200
        history = resp.json()[0]["history"]
        assert len(history) == 2
        assert "ppm" in history[0]
        assert "rolling_avg_ppm" in history[0]
        assert "rating" in history[0]
        assert "predicted_delta" in history[0]

    def test_season_isolation(self, client, db_session):
        _seed(db_session, [(1, 30.0, 45.0)], entity_key="VER", season=2025)
        resp = client.get("/api/assets?season=2026")
        assert resp.status_code == 200
        assert resp.json() == []


# ── GET /api/assets/{entity_key}/analytics ────────────────────────────────────

class TestAssetDetail:
    def test_unknown_entity_returns_404(self, client):
        resp = client.get("/api/assets/NOBODY/analytics?season=2026")
        assert resp.status_code == 404

    def test_returns_analytics_for_known_entity(self, client, db_session):
        _seed(db_session, [(1, 30.0, 45.0), (2, 30.3, 50.0), (3, 30.6, 48.0)], entity_key="VER")
        resp = client.get("/api/assets/VER/analytics?season=2026")
        assert resp.status_code == 200
        data = resp.json()
        assert data["entity_key"] == "VER"
        assert len(data["history"]) == 3
        assert data["signal"] is not None

    def test_next_targets_present_when_future_price_uploaded(self, client, db_session):
        _seed(db_session, [(1, 30.0, 45.0)], entity_key="VER")
        upsert_asset_values(db_session, [_value(2, 30.3, "VER")])
        resp = client.get("/api/assets/VER/analytics?season=2026")
        assert resp.status_code == 200
        targets = resp.json()["next_targets"]
        assert targets is not None
        assert targets["price_is_estimated"] is False
        assert targets["round_number"] == 2

    def test_season_isolation_returns_404(self, client, db_session):
        _seed(db_session, [(1, 30.0, 45.0)], entity_key="VER", season=2025)
        resp = client.get("/api/assets/VER/analytics?season=2026")
        assert resp.status_code == 404


# ── GET /api/analytics/targets ────────────────────────────────────────────────

class TestAnalyticsTargets:
    def test_returns_assets_with_matching_next_round(self, client, db_session):
        # VER: rounds 1+2 scored, round 3 price uploaded → next_round = 3
        _seed(db_session, [(1, 30.0, 45.0), (2, 30.3, 50.0)], entity_key="VER")
        upsert_asset_values(db_session, [_value(3, 30.6, "VER")])
        resp = client.get("/api/analytics/targets?season=2026&round=3")
        assert resp.status_code == 200
        assert len(resp.json()) == 1
        assert resp.json()[0]["entity_key"] == "VER"

    def test_returns_empty_for_non_matching_round(self, client, db_session):
        _seed(db_session, [(1, 30.0, 45.0)], entity_key="VER")
        upsert_asset_values(db_session, [_value(2, 30.3, "VER")])
        resp = client.get("/api/analytics/targets?season=2026&round=99")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_excludes_assets_with_different_next_round(self, client, db_session):
        # VER: next round = 3; NOR: next round = 2
        _seed(db_session, [(1, 30.0, 45.0), (2, 30.3, 50.0)], entity_key="VER")
        upsert_asset_values(db_session, [_value(3, 30.6, "VER")])
        _seed(db_session, [(1, 15.0, 20.0)], entity_key="NOR")
        upsert_asset_values(db_session, [_value(2, 15.2, "NOR")])
        resp = client.get("/api/analytics/targets?season=2026&round=3")
        assert resp.status_code == 200
        assert len(resp.json()) == 1
        assert resp.json()[0]["entity_key"] == "VER"

    def test_targets_contain_points_targets(self, client, db_session):
        _seed(db_session, [(1, 15.0, 20.0)], entity_key="NOR")
        upsert_asset_values(db_session, [_value(2, 15.2, "NOR")])
        resp = client.get("/api/analytics/targets?season=2026&round=2")
        assert resp.status_code == 200
        targets = resp.json()[0]["next_targets"]
        assert "points_for_poor" in targets
        assert "points_for_good" in targets
        assert "points_for_great" in targets


# ── GET /api/events ───────────────────────────────────────────────────────────

class TestEventsEndpoint:
    def test_empty_season_returns_empty(self, client):
        resp = client.get("/api/events?season=2026")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_returns_distinct_rounds(self, client, db_session):
        # Two entities, same 3 rounds → should return 3 distinct rounds, not 6
        _seed(db_session, [(1, 30.0, 45.0), (2, 30.3, 50.0), (3, 30.6, 48.0)], entity_key="VER")
        _seed(db_session, [(1, 15.0, 20.0), (2, 15.2, 22.0), (3, 15.4, 25.0)], entity_key="NOR")
        resp = client.get("/api/events?season=2026")
        assert resp.status_code == 200
        assert len(resp.json()) == 3

    def test_ordered_by_round_number(self, client, db_session):
        _seed(db_session, [(3, 30.6, 48.0), (1, 30.0, 45.0), (2, 30.3, 50.0)], entity_key="VER")
        resp = client.get("/api/events?season=2026")
        assert resp.status_code == 200
        round_numbers = [e["round_number"] for e in resp.json()]
        assert round_numbers == sorted(round_numbers)

    def test_response_shape(self, client, db_session):
        _seed(db_session, [(1, 30.0, 45.0)], entity_key="VER")
        resp = client.get("/api/events?season=2026")
        assert resp.status_code == 200
        event = resp.json()[0]
        assert "round_number" in event
        assert "event_name" in event

    def test_season_isolation(self, client, db_session):
        _seed(db_session, [(1, 30.0, 45.0)], entity_key="VER", season=2025)
        _seed(db_session, [(1, 30.0, 45.0), (2, 30.3, 50.0)], entity_key="VER", season=2026)
        resp = client.get("/api/events?season=2026")
        assert resp.status_code == 200
        assert len(resp.json()) == 2
