"""
Tests for app/services/analytics.py.

Pure function tests need no DB. DB-backed tests use the db_session fixture
(in-memory SQLite with transactional rollback) and seed data via the
upload service so the join logic is exercised realistically.
"""

import pytest

from app.services.analytics import (
    RoundData,
    RoundAnalytics,
    compute_history,
    compute_next_targets,
    compute_signal,
    ppm_trend,
    fetch_asset_history,
    fetch_next_round,
    get_asset_analytics,
)
from app.services.upload import upsert_asset_values, upsert_asset_points


# ── Seed helpers ──────────────────────────────────────────────────────────────

def _value(round_number: int, price: float, entity_key: str = "VER") -> dict:
    return {
        "season": "2026",
        "round_number": str(round_number),
        "event_name": f"Round {round_number}",
        "entity_type": "driver",
        "entity_key": entity_key,
        "entity_name": "Max Verstappen" if entity_key == "VER" else entity_key,
        "price_million": str(price),
    }


def _points(round_number: int, pts: float, entity_key: str = "VER") -> dict:
    return {
        "season": "2026",
        "round_number": str(round_number),
        "event_name": f"Round {round_number}",
        "entity_type": "driver",
        "entity_key": entity_key,
        "entity_name": "Max Verstappen" if entity_key == "VER" else entity_key,
        "fantasy_points": str(pts),
    }


def _seed(db, rounds: list[tuple[int, float, float]], entity_key: str = "VER"):
    """Seed (round_number, price, points) triples for an entity."""
    upsert_asset_values(db, [_value(r, p, entity_key) for r, p, _ in rounds])
    upsert_asset_points(db, [_points(r, pts, entity_key) for r, _, pts in rounds])


# ── TestComputeHistory ────────────────────────────────────────────────────────

class TestComputeHistory:
    def test_single_round(self):
        rounds = [RoundData(1, "Bahrain", 30.0, 45.0)]
        history = compute_history(rounds)
        assert len(history) == 1
        h = history[0]
        assert h.ppm == pytest.approx(45.0 / 30.0)
        # Round 1: avg = ppm / 3 (two zero pads) = 1.5 / 3 = 0.5
        assert h.rolling_avg_ppm == pytest.approx((45.0 / 30.0) / 3)
        # At round 1, thresholds are (0.6, 0.9, 1.2); avg=0.5 → Terrible
        assert h.rating == "Terrible"

    def test_early_season_zero_padding(self):
        rounds = [
            RoundData(1, "Bahrain", 10.0, 6.0),   # ppm=0.6, avg=0.2
            RoundData(2, "Saudi", 10.0, 9.0),      # ppm=0.9, avg=(0+0.6+0.9)/3=0.5
        ]
        history = compute_history(rounds)
        assert history[0].rolling_avg_ppm == pytest.approx(0.2)
        assert history[1].rolling_avg_ppm == pytest.approx(0.5)

    def test_round_3_no_padding(self):
        rounds = [
            RoundData(1, "R1", 10.0, 3.0),   # ppm=0.3
            RoundData(2, "R2", 10.0, 4.0),   # ppm=0.4
            RoundData(3, "R3", 10.0, 5.0),   # ppm=0.5; avg=(0.3+0.4+0.5)/3
        ]
        history = compute_history(rounds)
        assert history[2].rolling_avg_ppm == pytest.approx((0.3 + 0.4 + 0.5) / 3)

    def test_uses_only_last_three_for_rolling_avg(self):
        # Round 4: window should be rounds 2,3,4 only
        rounds = [
            RoundData(1, "R1", 10.0, 1.0),   # ppm=0.1
            RoundData(2, "R2", 10.0, 4.0),   # ppm=0.4
            RoundData(3, "R3", 10.0, 5.0),   # ppm=0.5
            RoundData(4, "R4", 10.0, 6.0),   # ppm=0.6; avg=(0.4+0.5+0.6)/3
        ]
        history = compute_history(rounds)
        assert history[3].rolling_avg_ppm == pytest.approx((0.4 + 0.5 + 0.6) / 3)

    def test_predicted_delta_tier_b_great(self):
        # Price 10.0 (Tier B), round 3+, high avg → Great → +0.6
        rounds = [
            RoundData(1, "R1", 10.0, 10.0),
            RoundData(2, "R2", 10.0, 10.0),
            RoundData(3, "R3", 10.0, 10.0),
        ]
        history = compute_history(rounds)
        assert history[2].predicted_delta == pytest.approx(0.6)

    def test_empty_returns_empty(self):
        assert compute_history([]) == []


# ── TestComputeNextTargets ────────────────────────────────────────────────────

class TestComputeNextTargets:
    def test_targets_match_formula(self):
        # Two scored rounds: ppm=0.2, ppm=0.3
        history = compute_history([
            RoundData(1, "R1", 10.0, 2.0),  # ppm=0.2
            RoundData(2, "R2", 10.0, 3.0),  # ppm=0.3
        ])
        targets = compute_next_targets(history, next_price=10.0, next_round_number=3)
        # Poor threshold = 0.2: 3*0.2 - 0.2 - 0.3 = 0.1 → 10 * 0.1 = 1.0
        assert targets.points_for_poor == pytest.approx(1.0)
        # Good threshold = 0.3: 3*0.3 - 0.2 - 0.3 = 0.4 → 10 * 0.4 = 4.0
        assert targets.points_for_good == pytest.approx(4.0)
        # Great threshold = 0.4: 3*0.4 - 0.2 - 0.3 = 0.7 → 10 * 0.7 = 7.0
        assert targets.points_for_great == pytest.approx(7.0)

    def test_locked_in_clamps_to_zero(self):
        # Very high prior PPMs → all targets already locked in
        history = compute_history([
            RoundData(1, "R1", 10.0, 20.0),  # ppm=2.0
            RoundData(2, "R2", 10.0, 20.0),  # ppm=2.0
        ])
        targets = compute_next_targets(history, next_price=10.0, next_round_number=3)
        assert targets.points_for_poor == 0.0
        assert targets.points_for_good == 0.0
        assert targets.points_for_great == 0.0

    def test_round_1_uses_scaled_thresholds(self):
        # No history (before first race) — both p1 and p2 are 0
        targets = compute_next_targets([], next_price=10.0, next_round_number=1)
        # Poor threshold at round 1 = 0.6: 3*0.6 - 0 - 0 = 1.8 → 10 * 1.8 = 18.0
        assert targets.points_for_poor == pytest.approx(18.0)

    def test_uses_last_two_ppms(self):
        history = compute_history([
            RoundData(1, "R1", 10.0, 1.0),   # ppm=0.1  ← not in window
            RoundData(2, "R2", 10.0, 2.0),   # ppm=0.2  ← p1
            RoundData(3, "R3", 10.0, 3.0),   # ppm=0.3  ← p2
        ])
        targets = compute_next_targets(history, next_price=10.0, next_round_number=4)
        # Poor threshold (round 4+) = 0.2: 3*0.2 - 0.2 - 0.3 = 0.1 → 10 * 0.1 = 1.0
        assert targets.points_for_poor == pytest.approx(1.0)


# ── TestPpmTrend ──────────────────────────────────────────────────────────────

class TestPpmTrend:
    def test_returns_last_three(self):
        rounds = [RoundData(i, f"R{i}", 10.0, float(i)) for i in range(1, 6)]
        history = compute_history(rounds)
        trend = ppm_trend(history)
        assert len(trend) == 3
        assert trend == [h.ppm for h in history[-3:]]

    def test_fewer_than_three_rounds(self):
        history = compute_history([RoundData(1, "R1", 10.0, 5.0)])
        assert len(ppm_trend(history)) == 1

    def test_empty_history(self):
        assert ppm_trend([]) == []


# ── TestComputeSignal ─────────────────────────────────────────────────────────

class TestComputeSignal:
    def test_tier_a_is_neutral(self):
        for rating in ("Terrible", "Poor", "Good", "Great"):
            assert compute_signal("A", rating, [1.0, 0.5, 0.2]) == "Neutral"

    def test_tier_b_great_is_hold(self):
        assert compute_signal("B", "Great", [0.3, 0.4, 0.5]) == "Hold"

    def test_tier_b_good_stable_is_hold(self):
        assert compute_signal("B", "Good", [0.3, 0.35, 0.4]) == "Hold"

    def test_tier_b_good_declining_is_watch(self):
        # Most recent PPM lower than previous
        assert compute_signal("B", "Good", [0.5, 0.4, 0.3]) == "Watch"

    def test_tier_b_poor_is_sell_warning(self):
        assert compute_signal("B", "Poor", [0.1, 0.1, 0.1]) == "Sell Warning"

    def test_tier_b_terrible_is_sell_warning(self):
        assert compute_signal("B", "Terrible", [0.0, 0.0, 0.0]) == "Sell Warning"

    def test_great_declining_is_still_hold(self):
        # Great with declining trend — still Hold (only Good triggers Watch)
        assert compute_signal("B", "Great", [0.9, 0.8, 0.7]) == "Hold"

    def test_single_trend_entry_no_watch(self):
        # Cannot compare two values — no Watch signal
        assert compute_signal("B", "Good", [0.3]) == "Hold"


# ── TestFetchAssetHistory ─────────────────────────────────────────────────────

class TestFetchAssetHistory:
    def test_returns_empty_for_unknown_entity(self, db_session):
        result = fetch_asset_history(db_session, 2026, "NOBODY")
        assert result == []

    def test_returns_rounds_with_both_price_and_points(self, db_session):
        _seed(db_session, [(1, 30.0, 45.0), (2, 30.3, 50.0)])
        result = fetch_asset_history(db_session, 2026, "VER")
        assert len(result) == 2
        assert result[0].round_number == 1
        assert result[0].price_million == pytest.approx(30.0)
        assert result[0].fantasy_points == pytest.approx(45.0)

    def test_excludes_rounds_with_no_points(self, db_session):
        # Upload price for round 1 and 2, but only points for round 1
        upsert_asset_values(db_session, [_value(1, 30.0), _value(2, 30.3)])
        upsert_asset_points(db_session, [_points(1, 45.0)])
        result = fetch_asset_history(db_session, 2026, "VER")
        assert len(result) == 1
        assert result[0].round_number == 1

    def test_ordered_by_round_number(self, db_session):
        # Insert in reverse order to confirm SQL ordering
        _seed(db_session, [(3, 31.0, 40.0), (1, 30.0, 45.0), (2, 30.3, 50.0)])
        result = fetch_asset_history(db_session, 2026, "VER")
        assert [r.round_number for r in result] == [1, 2, 3]

    def test_season_isolation(self, db_session):
        # Insert same entity in two seasons — only current season returned
        upsert_asset_values(db_session, [{**_value(1, 30.0), "season": "2025"}])
        upsert_asset_points(db_session, [{**_points(1, 45.0), "season": "2025"}])
        _seed(db_session, [(1, 30.0, 45.0)])  # 2026
        result = fetch_asset_history(db_session, 2026, "VER")
        assert len(result) == 1


# ── TestFetchNextRound ────────────────────────────────────────────────────────

class TestFetchNextRound:
    def test_returns_none_when_all_rounds_have_points(self, db_session):
        _seed(db_session, [(1, 30.0, 45.0), (2, 30.3, 50.0)])
        assert fetch_next_round(db_session, 2026, "VER") is None

    def test_returns_upcoming_round_when_only_values_uploaded(self, db_session):
        _seed(db_session, [(1, 30.0, 45.0)])
        upsert_asset_values(db_session, [_value(2, 30.3)])  # no points for round 2
        result = fetch_next_round(db_session, 2026, "VER")
        assert result == (2, pytest.approx(30.3))

    def test_returns_highest_unscored_round(self, db_session):
        _seed(db_session, [(1, 30.0, 45.0)])
        upsert_asset_values(db_session, [_value(2, 30.3), _value(3, 30.5)])
        result = fetch_next_round(db_session, 2026, "VER")
        # Both 2 and 3 are unscored; should return the highest (3)
        assert result[0] == 3

    def test_returns_none_for_unknown_entity(self, db_session):
        assert fetch_next_round(db_session, 2026, "NOBODY") is None


# ── TestGetAssetAnalytics ─────────────────────────────────────────────────────

class TestGetAssetAnalytics:
    def test_returns_none_for_unknown_entity(self, db_session):
        assert get_asset_analytics(db_session, 2026, "NOBODY") is None

    def test_full_analytics_shape(self, db_session):
        _seed(db_session, [(1, 30.0, 45.0), (2, 30.3, 50.0), (3, 30.4, 48.0)])
        result = get_asset_analytics(db_session, 2026, "VER")
        assert result is not None
        assert result.entity_key == "VER"
        assert len(result.history) == 3
        assert all(h.ppm > 0 for h in result.history)
        assert result.signal is not None

    def test_next_targets_use_uploaded_price(self, db_session):
        _seed(db_session, [(1, 30.0, 45.0)])
        upsert_asset_values(db_session, [_value(2, 30.3)])  # uploaded but unscored
        result = get_asset_analytics(db_session, 2026, "VER")
        assert result.next_targets is not None
        assert result.next_targets.price_is_estimated is False
        assert result.next_targets.price_million == pytest.approx(30.3)

    def test_next_targets_estimate_price_when_not_uploaded(self, db_session):
        _seed(db_session, [(1, 30.0, 45.0), (2, 30.3, 50.0)])
        # No round 3 price uploaded
        result = get_asset_analytics(db_session, 2026, "VER")
        assert result.next_targets is not None
        assert result.next_targets.price_is_estimated is True
        # Estimated price = last_price + last_predicted_delta
        last = result.history[-1]
        expected = round(last.price_million + last.predicted_delta, 1)
        assert result.next_targets.price_million == pytest.approx(expected)

    def test_no_history_but_price_exists(self, db_session):
        # Price uploaded but no points yet — entity known, empty history
        upsert_asset_values(db_session, [_value(1, 30.0)])
        result = get_asset_analytics(db_session, 2026, "VER")
        assert result is not None
        assert result.history == []
        assert result.signal is None
