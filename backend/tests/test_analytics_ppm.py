"""
Unit tests for the PPM analytics module.

All functions under test are pure (no DB access), so no fixtures are needed.
"""

import pytest
from app.analytics.ppm import (
    compute_ppm,
    rolling_avg_ppm,
    get_rating,
    get_tier,
    predicted_price_change,
    points_targets,
    TIER_A_THRESHOLD,
)


class TestComputePpm:
    def test_basic(self):
        assert compute_ppm(30.0, 20.0) == pytest.approx(1.5)

    def test_zero_price_returns_zero(self):
        assert compute_ppm(30.0, 0.0) == 0.0

    def test_negative_points(self):
        assert compute_ppm(-20.0, 10.0) == pytest.approx(-2.0)


class TestRollingAvgPpm:
    def test_race_1_two_zeros_padded(self):
        # Round 1: (0 + 0 + ppm) / 3
        assert rolling_avg_ppm([0.9], round_number=1) == pytest.approx(0.3)

    def test_race_2_one_zero_padded(self):
        # Round 2: (0 + p1 + p2) / 3
        assert rolling_avg_ppm([0.6, 0.9], round_number=2) == pytest.approx(0.5)

    def test_race_3_no_padding(self):
        assert rolling_avg_ppm([0.2, 0.4, 0.6], round_number=3) == pytest.approx(0.4)

    def test_later_round_uses_last_three(self):
        # Only the last 3 values matter from round 4 onward
        assert rolling_avg_ppm([0.1, 0.2, 0.3, 0.6], round_number=4) == pytest.approx(
            rolling_avg_ppm([0.2, 0.3, 0.6], round_number=4)
        )


class TestGetRating:
    @pytest.mark.parametrize("avg,expected", [
        (0.05, "Terrible"),
        (0.25, "Poor"),
        (0.35, "Good"),
        (0.50, "Great"),
    ])
    def test_race_3_plus(self, avg, expected):
        assert get_rating(avg, round_number=3) == expected

    @pytest.mark.parametrize("avg,expected", [
        (0.1,  "Terrible"),
        (0.5,  "Poor"),
        (0.7,  "Good"),
        (1.0,  "Great"),
    ])
    def test_race_2(self, avg, expected):
        assert get_rating(avg, round_number=2) == expected

    @pytest.mark.parametrize("avg,expected", [
        (0.3,  "Terrible"),
        (0.7,  "Poor"),
        (1.0,  "Good"),
        (1.5,  "Great"),
    ])
    def test_race_1(self, avg, expected):
        assert get_rating(avg, round_number=1) == expected


class TestGetTier:
    def test_above_threshold_is_a(self):
        assert get_tier(TIER_A_THRESHOLD + 0.1) == "A"

    def test_at_threshold_is_b(self):
        assert get_tier(TIER_A_THRESHOLD) == "B"

    def test_below_threshold_is_b(self):
        assert get_tier(10.0) == "B"


class TestPredictedPriceChange:
    def test_tier_a_great(self):
        # Price > 18.5, Great rating → +0.3
        assert predicted_price_change(25.0, 0.5, round_number=3) == pytest.approx(0.3)

    def test_tier_b_terrible(self):
        # Price <= 18.5, Terrible rating → -0.6
        assert predicted_price_change(15.0, 0.05, round_number=3) == pytest.approx(-0.6)


class TestPointsTargets:
    def test_targets_are_non_negative(self):
        targets = points_targets(p1=0.3, p2=0.4, price_next=15.0, round_number=3)
        assert all(v >= 0 for v in targets.values())

    def test_locked_in_target_is_zero(self):
        # If p1 + p2 already exceed 3 * threshold, target clamps to 0
        targets = points_targets(p1=0.5, p2=0.5, price_next=15.0, round_number=3)
        # 3 * 0.2 - 0.5 - 0.5 = -0.4 → clamped to 0 for the Poor threshold
        assert targets["Poor"] == 0.0

    def test_targets_increase_with_threshold(self):
        targets = points_targets(p1=0.0, p2=0.0, price_next=10.0, round_number=3)
        assert targets["Poor"] <= targets["Good"] <= targets["Great"]
