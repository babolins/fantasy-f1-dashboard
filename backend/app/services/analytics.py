"""
Analytics service layer.

Bridges raw DB data to the pure ppm.py functions. All pure functions
(compute_history, compute_next_targets, compute_signal, ppm_trend) are
importable directly for unit testing without a DB.
"""

from __future__ import annotations

import dataclasses
from typing import Literal

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.analytics.ppm import (
    Rating,
    compute_ppm,
    rolling_avg_ppm,
    get_rating,
    get_tier,
    predicted_price_change,
    points_targets,
)

Signal = Literal["Hold", "Sell Warning", "Watch", "Neutral"]


# ── Data containers ───────────────────────────────────────────────────────────

@dataclasses.dataclass
class RecentResult:
    """A single qualifying or race result (used in DriverStats)."""
    round_number: int
    session_type: str  # "Race" | "Sprint" | "Qualifying" | "Sprint Qualifying"
    position: int | None
    status: str | None


@dataclasses.dataclass
class DriverStats:
    """FastF1-derived supplementary stats for a driver."""
    recent_finishes: list[RecentResult]   # up to 3 Race/Sprint, most recent first
    recent_qualifying: list[RecentResult] # up to 3 Qualifying/Sprint Qualifying, most recent first
    dnf_count: int
    dns_count: int
    dsq_count: int


@dataclasses.dataclass
class ConstructorStats:
    """FastF1-derived supplementary stats for a constructor."""
    relative_pitstop_seconds: float | None  # avg (constructor − field avg), negative = faster
    pitstop_race_count: int                 # races with pitstop data
    q2_plus_count: int   # total Q2+ appearances across both drivers for the season
    q3_count: int        # total Q3 appearances across both drivers for the season
    dnf_count: int       # across both drivers, Race + Sprint sessions
    dns_count: int
    dsq_count: int


@dataclasses.dataclass
class RoundData:
    """Raw DB data for a single scored round."""
    round_number: int
    event_name: str
    price_million: float
    fantasy_points: float


@dataclasses.dataclass
class RoundAnalytics:
    """Computed analytics for a single scored round."""
    round_number: int
    event_name: str
    price_million: float
    fantasy_points: float
    ppm: float
    rolling_avg_ppm: float
    rating: Rating
    predicted_delta: float


@dataclasses.dataclass
class NextRoundTargets:
    """Pre-race points targets for the upcoming round."""
    round_number: int
    price_million: float
    price_is_estimated: bool
    points_for_poor: float   # minimum to avoid Terrible (hold floor)
    points_for_good: float   # minimum to secure Good / price increase (gain floor)
    points_for_great: float  # minimum to secure Great / max price increase


@dataclasses.dataclass
class AssetAnalytics:
    """Full analytics for one asset."""
    entity_key: str
    entity_name: str
    entity_type: str
    history: list[RoundAnalytics]
    next_targets: NextRoundTargets | None
    signal: Signal | None
    driver_stats: DriverStats | None = None
    constructor_stats: ConstructorStats | None = None


# ── Pure functions ────────────────────────────────────────────────────────────

def compute_history(rounds: list[RoundData]) -> list[RoundAnalytics]:
    """
    Compute per-round analytics from raw round data.

    Rounds must be in chronological order (ascending round_number).
    Accumulates individual PPM values to feed the rolling average.
    """
    ppm_accumulator: list[float] = []
    result: list[RoundAnalytics] = []

    for rd in rounds:
        ppm = compute_ppm(rd.fantasy_points, rd.price_million)
        ppm_accumulator.append(ppm)

        avg = rolling_avg_ppm(ppm_accumulator, rd.round_number)
        rating = get_rating(avg, rd.round_number)
        delta = predicted_price_change(rd.price_million, avg, rd.round_number)

        result.append(RoundAnalytics(
            round_number=rd.round_number,
            event_name=rd.event_name,
            price_million=rd.price_million,
            fantasy_points=rd.fantasy_points,
            ppm=ppm,
            rolling_avg_ppm=avg,
            rating=rating,
            predicted_delta=delta,
        ))

    return result


def compute_next_targets(
    history: list[RoundAnalytics],
    next_price: float,
    next_round_number: int,
) -> NextRoundTargets:
    """
    Compute minimum points targets for the upcoming round.

    p1 and p2 are the PPM values from the two rounds prior to the upcoming one
    (zero if the season hasn't reached those rounds yet).
    """
    ppms = [r.ppm for r in history]
    p2 = ppms[-1] if len(ppms) >= 1 else 0.0
    p1 = ppms[-2] if len(ppms) >= 2 else 0.0

    targets = points_targets(p1=p1, p2=p2, price_next=next_price, round_number=next_round_number)

    return NextRoundTargets(
        round_number=next_round_number,
        price_million=next_price,
        price_is_estimated=False,  # caller sets this
        points_for_poor=targets["Poor"],
        points_for_good=targets["Good"],
        points_for_great=targets["Great"],
    )


def ppm_trend(history: list[RoundAnalytics]) -> list[float]:
    """Return the last (up to) 3 individual PPM values in chronological order."""
    return [r.ppm for r in history[-3:]]


def compute_signal(
    tier: Literal["A", "B"],
    rating: Rating,
    trend: list[float],
) -> Signal:
    """
    Derive a hold/sell/watch signal for a Tier B asset.

    Tier A assets always return "Neutral" — they are held unless a Tier B
    upgrade opportunity arises (handled in Phase 5 with team composition context).

    "Watch" is issued when a Tier B asset is currently Good but its most
    recent PPM is lower than the previous one — an early warning that it may
    slip to Poor next round.
    """
    if tier == "A":
        return "Neutral"

    if rating in ("Poor", "Terrible"):
        return "Sell Warning"

    # rating is Good or Great
    if rating == "Good" and len(trend) >= 2 and trend[-1] < trend[-2]:
        return "Watch"

    return "Hold"


# ── DB query functions ────────────────────────────────────────────────────────

# FastF1 uses lowercase-snake constructor ids that don't always match the
# human-readable names uploaded via CSV.  This dict covers the cases that
# can't be derived from a simple lowercase+underscore conversion.
_CONSTRUCTOR_KEY_OVERRIDES: dict[str, str] = {
    "red_bull_racing": "red_bull",
    "haas_f1_team": "haas",
    "racing_bulls": "rb",
}


def _fastf1_constructor_key(entity_key: str) -> str:
    """Map an asset_values entity_key to the corresponding FastF1 constructor_key."""
    normalized = entity_key.lower().replace(" ", "_")
    return _CONSTRUCTOR_KEY_OVERRIDES.get(normalized, normalized)


def fetch_asset_history(db: Session, season: int, entity_key: str) -> list[RoundData]:
    """
    Return rounds where both a price and fantasy points row exist for the entity,
    ordered by round_number ascending.
    """
    rows = db.execute(
        text("""
            SELECT
                av.round_number,
                av.event_name,
                av.price_million,
                ap.fantasy_points
            FROM asset_values av
            JOIN asset_points ap
                ON av.season = ap.season
                AND av.round_number = ap.round_number
                AND av.entity_type = ap.entity_type
                AND av.entity_key = ap.entity_key
            WHERE av.season = :season
              AND av.entity_key = :entity_key
            ORDER BY av.round_number ASC
        """),
        {"season": season, "entity_key": entity_key},
    ).fetchall()

    return [
        RoundData(
            round_number=r.round_number,
            event_name=r.event_name,
            price_million=r.price_million,
            fantasy_points=r.fantasy_points,
        )
        for r in rows
    ]


def fetch_next_round(
    db: Session, season: int, entity_key: str
) -> tuple[int, float] | None:
    """
    Return (round_number, price_million) for the next unscored round —
    the highest round_number in asset_values that has no matching asset_points row.
    Returns None if every uploaded price round has been scored.
    """
    row = db.execute(
        text("""
            SELECT av.round_number, av.price_million
            FROM asset_values av
            LEFT JOIN asset_points ap
                ON av.season = ap.season
                AND av.round_number = ap.round_number
                AND av.entity_type = ap.entity_type
                AND av.entity_key = ap.entity_key
            WHERE av.season = :season
              AND av.entity_key = :entity_key
              AND ap.id IS NULL
            ORDER BY av.round_number DESC
            LIMIT 1
        """),
        {"season": season, "entity_key": entity_key},
    ).fetchone()

    return (row.round_number, row.price_million) if row else None


def get_asset_analytics(
    db: Session, season: int, entity_key: str
) -> AssetAnalytics | None:
    """
    Full analytics for a single asset.

    Returns None if the entity has no data in the DB for the given season.
    """
    # Fetch scored history
    raw = fetch_asset_history(db, season, entity_key)
    if not raw:
        # Check whether any price row exists at all (entity known but no points yet)
        exists = db.execute(
            text(
                "SELECT entity_name, entity_type FROM asset_values "
                "WHERE season = :season AND entity_key = :entity_key LIMIT 1"
            ),
            {"season": season, "entity_key": entity_key},
        ).fetchone()
        if not exists:
            return None
        history: list[RoundAnalytics] = []
        entity_name = exists.entity_name
        entity_type = exists.entity_type
    else:
        history = compute_history(raw)
        entity_name = raw[0].event_name  # overwritten below
        # Pull entity_name from DB (not event_name)
        meta = db.execute(
            text(
                "SELECT entity_name, entity_type FROM asset_values "
                "WHERE season = :season AND entity_key = :entity_key LIMIT 1"
            ),
            {"season": season, "entity_key": entity_key},
        ).fetchone()
        entity_name = meta.entity_name
        entity_type = meta.entity_type

    # Determine next round
    next_targets: NextRoundTargets | None = None
    next_round = fetch_next_round(db, season, entity_key)

    if next_round is not None:
        next_round_number, next_price = next_round
        price_is_estimated = False
    elif history:
        # Estimate: last price + last predicted delta
        last = history[-1]
        next_price = round(last.price_million + last.predicted_delta, 1)
        next_round_number = last.round_number + 1
        price_is_estimated = True
    else:
        next_price = None

    if next_price is not None:
        next_targets = compute_next_targets(history, next_price, next_round_number)
        next_targets.price_is_estimated = price_is_estimated

    # Signal
    signal: Signal | None = None
    if history:
        last = history[-1]
        tier = get_tier(last.price_million)
        signal = compute_signal(tier, last.rating, ppm_trend(history))

    # FastF1 supplementary stats
    driver_stats: DriverStats | None = None
    constructor_stats: ConstructorStats | None = None
    if entity_type == "driver":
        driver_stats = fetch_driver_stats(db, season, entity_key)
    elif entity_type == "constructor":
        constructor_stats = fetch_constructor_stats(db, season, entity_key)

    return AssetAnalytics(
        entity_key=entity_key,
        entity_name=entity_name,
        entity_type=entity_type,
        history=history,
        next_targets=next_targets,
        signal=signal,
        driver_stats=driver_stats,
        constructor_stats=constructor_stats,
    )


def get_all_asset_summaries(db: Session, season: int) -> list[AssetAnalytics]:
    """Return analytics for every distinct entity in asset_values for the season."""
    keys = db.execute(
        text(
            "SELECT DISTINCT entity_key FROM asset_values WHERE season = :season"
        ),
        {"season": season},
    ).fetchall()

    return [
        analytics
        for row in keys
        if (analytics := get_asset_analytics(db, season, row.entity_key)) is not None
    ]


def fetch_driver_stats(db: Session, season: int, driver_key: str) -> DriverStats | None:
    """Return FastF1-derived stats for a driver, or None if no FastF1 data exists."""
    has_any = db.execute(
        text("""
            SELECT 1 FROM fastf1_results r
            JOIN fastf1_sessions s ON r.session_id = s.id
            WHERE s.season = :season AND r.driver_key = :dk
            LIMIT 1
        """),
        {"season": season, "dk": driver_key},
    ).fetchone()
    if not has_any:
        return None

    # Last 3 Race/Sprint finishes, most recent first
    finish_rows = db.execute(
        text("""
            SELECT s.round_number, s.session_type, r.finish_position, r.status
            FROM fastf1_results r
            JOIN fastf1_sessions s ON r.session_id = s.id
            WHERE s.season = :season
              AND r.driver_key = :dk
              AND s.session_type IN ('Race', 'Sprint')
            ORDER BY s.round_number DESC
            LIMIT 3
        """),
        {"season": season, "dk": driver_key},
    ).fetchall()

    recent_finishes = [
        RecentResult(
            round_number=r.round_number,
            session_type=r.session_type,
            position=r.finish_position,
            status=r.status,
        )
        for r in finish_rows
    ]

    # Last 3 regular Qualifying results, most recent first.
    # LEFT JOIN so rounds where the driver didn't participate still appear as a
    # blank slot (null position/status). EXISTS guard ensures we only include
    # sessions that have already been ingested (skips future rounds).
    # Sprint Qualifying is excluded — FastF1 provides no position data for it.
    qual_rows = db.execute(
        text("""
            SELECT s.round_number, s.session_type, r.finish_position, r.status
            FROM fastf1_sessions s
            LEFT JOIN fastf1_results r ON r.session_id = s.id AND r.driver_key = :dk
            WHERE s.season = :season
              AND s.session_type = 'Qualifying'
              AND EXISTS (
                  SELECT 1 FROM fastf1_results r2 WHERE r2.session_id = s.id
              )
            ORDER BY s.round_number DESC
            LIMIT 3
        """),
        {"season": season, "dk": driver_key},
    ).fetchall()

    recent_qualifying = [
        RecentResult(
            round_number=r.round_number,
            session_type=r.session_type,
            position=r.finish_position,
            status=r.status,
        )
        for r in qual_rows
    ]

    # Incident counts across Race + Sprint sessions
    inc = db.execute(
        text("""
            SELECT
                SUM(CASE WHEN LOWER(r.status) = 'did not start' THEN 1 ELSE 0 END) AS dns,
                SUM(CASE WHEN LOWER(r.status) = 'disqualified'  THEN 1 ELSE 0 END) AS dsq,
                SUM(CASE
                    WHEN r.status IS NOT NULL
                     AND r.status != ''
                     AND LOWER(r.status) NOT IN ('finished', 'did not start', 'disqualified')
                     AND LOWER(r.status) NOT LIKE '+% lap%'
                    THEN 1 ELSE 0
                END) AS dnf
            FROM fastf1_results r
            JOIN fastf1_sessions s ON r.session_id = s.id
            WHERE s.season = :season
              AND r.driver_key = :dk
              AND s.session_type IN ('Race', 'Sprint')
        """),
        {"season": season, "dk": driver_key},
    ).fetchone()

    return DriverStats(
        recent_finishes=recent_finishes,
        recent_qualifying=recent_qualifying,
        dnf_count=int(inc.dnf or 0),
        dns_count=int(inc.dns or 0),
        dsq_count=int(inc.dsq or 0),
    )


def fetch_constructor_stats(db: Session, season: int, constructor_key: str) -> ConstructorStats | None:
    """Return FastF1-derived stats for a constructor, or None if no FastF1 data exists."""
    # Translate human-readable entity_key to FastF1's lowercase-snake constructor_key.
    ff1_ck = _fastf1_constructor_key(constructor_key)

    has_any = db.execute(
        text("""
            SELECT 1 FROM fastf1_results r
            JOIN fastf1_sessions s ON r.session_id = s.id
            WHERE s.season = :season AND r.constructor_key = :ck
            LIMIT 1
        """),
        {"season": season, "ck": ff1_ck},
    ).fetchone()
    if not has_any:
        return None

    # Relative pit stop performance: constructor's per-race average minus field average
    pit_row = db.execute(
        text("""
            WITH session_field_avg AS (
                SELECT p.session_id, AVG(p.duration_seconds) AS field_avg
                FROM fastf1_pitstops p
                JOIN fastf1_sessions s ON p.session_id = s.id
                WHERE s.season = :season
                GROUP BY p.session_id
            ),
            constructor_session_avg AS (
                SELECT p.session_id, AVG(p.duration_seconds) AS cons_avg
                FROM fastf1_pitstops p
                JOIN fastf1_sessions s ON p.session_id = s.id
                WHERE s.season = :season
                  AND p.constructor_key = :ck
                GROUP BY p.session_id
            )
            SELECT
                AVG(csa.cons_avg - sfa.field_avg) AS relative_avg_seconds,
                COUNT(*) AS race_count
            FROM constructor_session_avg csa
            JOIN session_field_avg sfa ON csa.session_id = sfa.session_id
        """),
        {"season": season, "ck": ff1_ck},
    ).fetchone()

    relative_pit = float(pit_row.relative_avg_seconds) if pit_row and pit_row.race_count else None
    pit_race_count = int(pit_row.race_count or 0) if pit_row else 0

    # Q2+ and Q3 entries across both drivers for the season.
    # Q2+ = finish_position <= 15 (advancing past Q1 in a 20-car field)
    # Q3  = finish_position <= 10 (advancing past Q2)
    # Only count rows with a valid position (Sprint Qualifying positions are not
    # available from FastF1 and are stored as NULL).
    qual_row = db.execute(
        text("""
            SELECT
                SUM(CASE WHEN r.finish_position <= 15 THEN 1 ELSE 0 END) AS q2_plus,
                SUM(CASE WHEN r.finish_position <= 10 THEN 1 ELSE 0 END) AS q3
            FROM fastf1_results r
            JOIN fastf1_sessions s ON r.session_id = s.id
            WHERE s.season = :season
              AND r.constructor_key = :ck
              AND s.session_type IN ('Qualifying', 'Sprint Qualifying')
              AND r.finish_position IS NOT NULL
        """),
        {"season": season, "ck": ff1_ck},
    ).fetchone()

    # Incident counts across both drivers, Race + Sprint
    inc = db.execute(
        text("""
            SELECT
                SUM(CASE WHEN LOWER(r.status) = 'did not start' THEN 1 ELSE 0 END) AS dns,
                SUM(CASE WHEN LOWER(r.status) = 'disqualified'  THEN 1 ELSE 0 END) AS dsq,
                SUM(CASE
                    WHEN r.status IS NOT NULL
                     AND r.status != ''
                     AND LOWER(r.status) NOT IN ('finished', 'did not start', 'disqualified')
                     AND LOWER(r.status) NOT LIKE '+% lap%'
                    THEN 1 ELSE 0
                END) AS dnf
            FROM fastf1_results r
            JOIN fastf1_sessions s ON r.session_id = s.id
            WHERE s.season = :season
              AND r.constructor_key = :ck
              AND s.session_type IN ('Race', 'Sprint')
        """),
        {"season": season, "ck": ff1_ck},
    ).fetchone()

    return ConstructorStats(
        relative_pitstop_seconds=relative_pit,
        pitstop_race_count=pit_race_count,
        q2_plus_count=int(qual_row.q2_plus or 0) if qual_row else 0,
        q3_count=int(qual_row.q3 or 0) if qual_row else 0,
        dnf_count=int(inc.dnf or 0) if inc else 0,
        dns_count=int(inc.dns or 0) if inc else 0,
        dsq_count=int(inc.dsq or 0) if inc else 0,
    )


def fetch_season_rounds(db: Session, season: int) -> list[dict]:
    """
    Return the distinct rounds known for a season, ordered by round_number.

    Driven by asset_values (the pricing calendar), not fastf1_sessions — a round
    only appears once its price data has been uploaded.
    """
    rows = db.execute(
        text(
            "SELECT DISTINCT round_number, event_name "
            "FROM asset_values "
            "WHERE season = :season "
            "ORDER BY round_number ASC"
        ),
        {"season": season},
    ).fetchall()
    return [{"round_number": r.round_number, "event_name": r.event_name} for r in rows]
