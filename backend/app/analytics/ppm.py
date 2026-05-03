"""
Core PPM analytics.

All functions are pure (no database access) so they are straightforward to unit-test.
The API layer is responsible for fetching the required data and passing it in.
"""

from __future__ import annotations

from typing import Literal

Rating = Literal["Terrible", "Poor", "Good", "Great"]

# Thresholds for the 3-race rolling average PPM, keyed by round_number bucket.
# Rounds 1 and 2 use scaled thresholds to compensate for zero-padding.
# From round 3 onward the base thresholds apply.
_THRESHOLDS: dict[int, tuple[float, float, float]] = {
    1: (0.6, 0.9, 1.2),
    2: (0.4, 0.6, 0.8),
}
_BASE_THRESHOLDS = (0.2, 0.3, 0.4)

# Price deltas by tier and rating (in $M)
_PRICE_CHANGE: dict[str, dict[Rating, float]] = {
    "A": {"Terrible": -0.3, "Poor": -0.1, "Good": 0.1, "Great": 0.3},
    "B": {"Terrible": -0.6, "Poor": -0.2, "Good": 0.2, "Great": 0.6},
}

TIER_A_THRESHOLD = 18.5  # $M


def compute_ppm(fantasy_points: float, price_million: float) -> float:
    """Points Per Million for a single round."""
    if price_million <= 0:
        return 0.0
    return fantasy_points / price_million


def rolling_avg_ppm(ppm_history: list[float], round_number: int) -> float:
    """
    3-race rolling average PPM with early-season zero-padding.

    ppm_history should contain the PPM values for the last up-to-3 rounds in
    chronological order (oldest first). Entries for rounds before round 1 are
    treated as 0 by the game rules.

    round_number is the 1-based number of the current round in the season.
    """
    # Pad to exactly 3 entries with leading zeros
    padded = ([0.0] * max(0, 3 - round_number)) + list(ppm_history[-min(round_number, 3):])
    padded = padded[-3:]  # safety trim
    return sum(padded) / 3


def get_rating(avg_ppm: float, round_number: int) -> Rating:
    """Map a rolling average PPM to a performance rating."""
    terrible, poor, good = _THRESHOLDS.get(round_number, _BASE_THRESHOLDS)
    if avg_ppm < terrible:
        return "Terrible"
    elif avg_ppm < poor:
        return "Poor"
    elif avg_ppm < good:
        return "Good"
    else:
        return "Great"


def get_tier(price_million: float) -> Literal["A", "B"]:
    """Determine the pricing tier for an asset."""
    return "A" if price_million > TIER_A_THRESHOLD else "B"


def predicted_price_change(price_million: float, avg_ppm: float, round_number: int) -> float:
    """Expected price delta (in $M) after the current round."""
    tier = get_tier(price_million)
    rating = get_rating(avg_ppm, round_number)
    return _PRICE_CHANGE[tier][rating]


def points_targets(
    p1: float,
    p2: float,
    price_next: float,
    round_number: int,
) -> dict[Rating, float]:
    """
    Minimum points needed next race to reach each performance rating boundary.

    p1: PPM two races ago (0 if before round 1)
    p2: PPM last race (0 if round 1)
    price_next: asset price entering the next race
    round_number: the upcoming round number

    Returns a dict mapping each rating to the minimum points needed to achieve it.
    A value of 0 means the threshold is already locked in regardless of next result.
    """
    terrible, poor, good = _THRESHOLDS.get(round_number, _BASE_THRESHOLDS)
    results: dict[Rating, float] = {}
    # Each key is the rating you are trying to ACHIEVE; the threshold is the
    # lower bound of that band. Scoring >= the returned points guarantees that
    # the 3-race rolling avg will be >= threshold, landing in that band or above.
    for rating, threshold in [("Poor", terrible), ("Good", poor), ("Great", good)]:
        # avg >= threshold  ⟹  (p1 + p2 + ppm_next) / 3 >= threshold
        # ⟹  points_next >= price_next × max(0, 3T − p1 − p2)
        required_ppm = 3 * threshold - p1 - p2
        results[rating] = max(0.0, price_next * required_ppm)
    return results
