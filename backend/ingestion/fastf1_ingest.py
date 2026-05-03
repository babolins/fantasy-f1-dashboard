"""
FastF1 data ingestion script.

Ingests qualifying, sprint, race results, pitstops, and (for the current
race weekend) free-practice race-pace estimates from long stints.

Typical usage — ingest every completed and in-progress round for the season:
    uv run python -m ingestion.fastf1_ingest --season 2026

Single-round manual override (forces re-ingestion even if already stored):
    uv run python -m ingestion.fastf1_ingest --season 2026 --round 5
"""

import argparse
import datetime
from pathlib import Path
import os

import fastf1
import pandas as pd
from sqlalchemy import text

from app.database import SessionLocal, init_db
from ingestion.writer import save_session, save_results, save_pitstops, save_fp_pace

# Mirrors /data/fastf1_cache in Docker; resolves to <project>/data/fastf1_cache in dev.
_DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"
FASTF1_CACHE_PATH = Path(os.environ.get("FASTF1_CACHE_PATH", str(_DEFAULT_DATA_DIR / "fastf1_cache")))

# Minimum consecutive laps on the same stint to count as a long (race-sim) run.
_MIN_LONG_STINT_LAPS = 8


# ── Internal helpers ──────────────────────────────────────────────────────────

def _normalize_results(ff1_results) -> list[dict]:
    """Convert a FastF1 Results DataFrame to a list of plain dicts."""
    rows = []
    for _, r in ff1_results.iterrows():
        rows.append({
            "driver_key": str(r.get("Abbreviation", r.get("DriverId", ""))),
            "constructor_key": str(r.get("TeamId", "")),
            "grid_position": _int_or_none(r.get("GridPosition")),
            "finish_position": _int_or_none(r.get("Position")),
            "status": str(r.get("Status", "")) or None,
            "overtakes": None,
        })
    return rows


def _normalize_pitstops(ff1_session) -> list[dict]:
    """Extract pitstop records from a race session's laps.

    FastF1 records PitInTime on the in-lap and PitOutTime on the out-lap —
    they are never on the same row.  We match them by pairing, for each driver,
    every in-lap with the next lap that carries a PitOutTime.

    constructor_key is resolved from session results (TeamId) to ensure it
    matches the same FastF1 slug stored in fastf1_results.
    """
    laps = ff1_session.laps
    if laps is None or laps.empty:
        return []

    # Build driver → TeamId map from session results (same source as fastf1_results).
    team_map: dict[str, str] = {}
    try:
        for _, r in ff1_session.results.iterrows():
            abbr = str(r.get("Abbreviation") or "").strip()
            team_id = str(r.get("TeamId") or "").strip()
            if abbr and team_id:
                team_map[abbr] = team_id
    except Exception:
        pass

    rows = []
    for driver, drv_laps in laps.groupby("Driver"):
        drv_laps = drv_laps.sort_values("LapNumber").reset_index(drop=True)

        in_laps  = drv_laps[drv_laps["PitInTime"].notna()].copy()
        out_laps = drv_laps[drv_laps["PitOutTime"].notna()].copy()

        if in_laps.empty or out_laps.empty:
            continue

        # Use merge_asof to pair each in-lap with the nearest following out-lap.
        merged = pd.merge_asof(
            in_laps[["LapNumber", "PitInTime"]].rename(columns={"LapNumber": "InLap"}),
            out_laps[["LapNumber", "PitOutTime"]].rename(columns={"LapNumber": "OutLap"}),
            left_on="InLap",
            right_on="OutLap",
            direction="forward",
        )
        merged = merged.dropna(subset=["PitOutTime"])

        constructor_key = team_map.get(str(driver), "")

        for _, pit in merged.iterrows():
            duration = (pit["PitOutTime"] - pit["PitInTime"]).total_seconds()
            if duration <= 0 or duration > 120:  # sanity-check; ignore SC/red-flag outliers
                continue
            rows.append({
                "driver_key": str(driver),
                "constructor_key": constructor_key,
                "lap": int(pit["InLap"]),
                "duration_seconds": round(duration, 3),
            })

    return rows


def _analyze_fp_long_stints(ff1_session) -> list[dict]:
    """Extract race pace estimates from free practice long stints.

    A long stint is a group of consecutive laps by the same driver on the
    same tyre that lasts at least _MIN_LONG_STINT_LAPS laps, excluding
    in-laps and out-laps (which are heavily distorted by pit-lane speed limits
    and slow warm-up / cool-down behaviour).

    Returns one dict per driver that ran at least one qualifying long stint.
    """
    laps = ff1_session.laps
    if laps is None or laps.empty:
        return []

    # Build driver → TeamId map from session results (more reliable than laps["Team"])
    team_map: dict[str, str] = {}
    try:
        for _, r in ff1_session.results.iterrows():
            abbr = str(r.get("Abbreviation") or "").strip()
            team_id = str(r.get("TeamId") or "").strip()
            if abbr and team_id:
                team_map[abbr] = team_id
    except Exception:
        pass

    # Exclude in-laps and out-laps
    clean = laps[laps["PitInTime"].isna() & laps["PitOutTime"].isna()].copy()

    # Convert LapTime to seconds; drop laps with no valid time
    clean["_sec"] = clean["LapTime"].dt.total_seconds()
    clean = clean[clean["_sec"].notna() & (clean["_sec"] > 0)]
    if clean.empty:
        return []

    # Drop obvious outliers (>115 % of the session median — slow laps behind safety cars, etc.)
    session_median = clean["_sec"].median()
    clean = clean[clean["_sec"] < session_median * 1.15]

    # Require a Stint column; skip session if stints aren't tracked
    if "Stint" not in clean.columns or clean["Stint"].isna().all():
        return []

    rows = []
    for driver, drv_laps in clean.groupby("Driver"):
        driver = str(driver)
        long_stint_times: list[float] = []
        long_stint_count = 0

        for _, stint_laps in drv_laps.groupby("Stint"):
            if len(stint_laps) >= _MIN_LONG_STINT_LAPS:
                long_stint_times.extend(stint_laps["_sec"].tolist())
                long_stint_count += 1

        if not long_stint_times:
            continue

        # Resolve constructor key: prefer TeamId from results, fall back to laps["Team"]
        constructor_key = team_map.get(driver, "")
        if not constructor_key:
            try:
                raw_team = str(drv_laps["Team"].dropna().mode().iloc[0])
                constructor_key = raw_team.lower().replace(" ", "_")
            except Exception:
                constructor_key = ""

        n = len(long_stint_times)
        rows.append({
            "driver_key": driver,
            "constructor_key": constructor_key,
            "avg_pace_seconds": round(sum(long_stint_times) / n, 3),
            "best_pace_seconds": round(min(long_stint_times), 3),
            "total_stint_laps": n,
            "stint_count": long_stint_count,
        })

    return rows


def _int_or_none(value) -> int | None:
    try:
        v = int(value)
        return v if v > 0 else None
    except (TypeError, ValueError):
        return None


def _session_date(ff1_session) -> datetime.date | None:
    try:
        return ff1_session.date.date()
    except Exception:
        return None


# ── Session-level ingest functions ────────────────────────────────────────────

def _ingest_race_session(db, ff1_session, season: int, round_number: int) -> None:
    """Load a Qualifying / Sprint / Race session and write results (+ pitstops for Race)."""
    ff1_session.load(laps=(ff1_session.name == "Race"), telemetry=False, weather=False, messages=False)

    session_orm = save_session(
        db,
        season=season,
        round_number=round_number,
        event_name=ff1_session.event["EventName"],
        session_type=ff1_session.name,
        session_date=_session_date(ff1_session),
    )

    results = _normalize_results(ff1_session.results)
    save_results(db, session_orm.id, results)
    print(f"  [{ff1_session.name}] {len(results)} driver results saved")

    if ff1_session.name == "Race":
        pitstops = _normalize_pitstops(ff1_session)
        save_pitstops(db, session_orm.id, pitstops)
        print(f"  [{ff1_session.name}] {len(pitstops)} pitstops saved")


def _ingest_fp_session(db, ff1_session, season: int, round_number: int) -> None:
    """Load a free practice session and store long-stint race pace estimates."""
    ff1_session.load(laps=True, telemetry=False, weather=False, messages=False)

    session_orm = save_session(
        db,
        season=season,
        round_number=round_number,
        event_name=ff1_session.event["EventName"],
        session_type=ff1_session.name,
        session_date=_session_date(ff1_session),
    )

    pace = _analyze_fp_long_stints(ff1_session)
    save_fp_pace(db, session_orm.id, pace)
    print(f"  [{ff1_session.name}] {len(pace)} driver pace estimates saved")


# ── Round-level ingest functions ──────────────────────────────────────────────

def _race_already_ingested(season: int, round_number: int) -> bool:
    """True only when the Race session has both metadata AND at least one result row.

    Checking just for a session row is not enough — the old buggy ingestion could
    write the session metadata row while the results INSERT failed, leaving an
    orphaned session that would cause this check to incorrectly skip re-ingestion.
    """
    with SessionLocal() as db:
        row = db.execute(
            text(
                "SELECT fs.id FROM fastf1_sessions fs "
                "JOIN fastf1_results fr ON fr.session_id = fs.id "
                "WHERE fs.season = :s AND fs.round_number = :r AND fs.session_type = 'Race' "
                "LIMIT 1"
            ),
            {"s": season, "r": round_number},
        ).fetchone()
    return row is not None


def _fp_already_ingested(season: int, round_number: int, fp_name: str) -> bool:
    with SessionLocal() as db:
        row = db.execute(
            text(
                "SELECT id FROM fastf1_sessions "
                "WHERE season = :s AND round_number = :r AND session_type = :t"
            ),
            {"s": season, "r": round_number, "t": fp_name},
        ).fetchone()
    return row is not None


def _ingest_past_round(season: int, round_number: int, is_sprint: bool) -> None:
    """Ingest a completed race weekend; skip silently if Race already stored."""
    if _race_already_ingested(season, round_number):
        print(f"  [Race] already ingested — skipping round")
        return

    session_names = (
        ["Sprint Qualifying", "Sprint", "Qualifying", "Race"]
        if is_sprint
        else ["Qualifying", "Race"]
    )
    for name in session_names:
        # Each session gets its own transaction so one failure doesn't block others.
        try:
            ff1_session = fastf1.get_session(season, round_number, name)
            with SessionLocal() as db:
                _ingest_race_session(db, ff1_session, season, round_number)
                db.commit()
        except Exception as exc:
            print(f"  [{name}] skipped — {exc}")


def _ingest_fp_pace_for_round(
    season: int, round_number: int, fp_name: str, event_name: str
) -> None:
    """Estimate race pace from FP long stints for the current weekend."""
    if _fp_already_ingested(season, round_number, fp_name):
        print(f"  [{fp_name}] pace already estimated — skipping")
        return

    try:
        ff1_session = fastf1.get_session(season, round_number, fp_name)
        with SessionLocal() as db:
            _ingest_fp_session(db, ff1_session, season, round_number)
            db.commit()
    except Exception as exc:
        print(f"  [{fp_name}] skipped — {exc}")


# ── Public entry points ───────────────────────────────────────────────────────

def run_ingest_season(season: int) -> None:
    """Ingest all completed and in-progress rounds for the season.

    For each round in the FastF1 event schedule:
    - Past rounds (race date ≤ today): ingest Qualifying + optional Sprint + Race,
      unless the Race session is already stored.
    - Current weekend (FP done, Race not yet): load FP2 (FP1 on sprint weekends)
      and extract race pace estimates from long stints.
    - Future rounds (FP not yet run): skip.

    Pit stop metrics are only collected from Grand Prix Race sessions.
    """
    FASTF1_CACHE_PATH.mkdir(parents=True, exist_ok=True)
    fastf1.Cache.enable_cache(str(FASTF1_CACHE_PATH))
    init_db()

    today = datetime.date.today()
    schedule = fastf1.get_event_schedule(season, include_testing=False)
    print(f"[fastf1_ingest] season={season} — {len(schedule)} rounds in schedule")

    for _, event in schedule.iterrows():
        round_number = int(event["RoundNumber"])
        event_name = str(event["EventName"])
        event_format = str(event.get("EventFormat", "conventional")).lower()
        is_sprint = "sprint" in event_format

        # Session5 is always the Race regardless of weekend format.
        try:
            race_date: datetime.date = event["Session5DateUtc"].date()
        except (KeyError, AttributeError, TypeError):
            print(f"\n[Round {round_number}] {event_name} — no race date found, skipping")
            continue

        print(f"\n[Round {round_number}] {event_name}  (race: {race_date})")

        if race_date <= today:
            # Completed race weekend.
            _ingest_past_round(season, round_number, is_sprint)
        else:
            # Upcoming race — try to estimate pace from the relevant FP session.
            # Sprint weekends have only FP1 (Session1); conventional weekends use FP2 (Session2).
            fp_session_key = "Session1DateUtc" if is_sprint else "Session2DateUtc"
            fp_name = "Practice 1" if is_sprint else "Practice 2"
            try:
                fp_date: datetime.date = event[fp_session_key].date()
            except (KeyError, AttributeError, TypeError):
                print(f"  No {fp_name} date available — skipping")
                continue

            if fp_date <= today:
                _ingest_fp_pace_for_round(season, round_number, fp_name, event_name)
            else:
                print(f"  {fp_name} hasn't occurred yet — skipping")

    print("\n[fastf1_ingest] done")


def run_ingest(season: int, round_number: int) -> None:
    """Ingest a single round (forces re-check even if partially stored).

    Skips only if the Race session is already fully ingested.
    Called by the FastAPI ingest endpoint when a specific round is requested.
    """
    FASTF1_CACHE_PATH.mkdir(parents=True, exist_ok=True)
    fastf1.Cache.enable_cache(str(FASTF1_CACHE_PATH))
    init_db()

    event = fastf1.get_event(season, round_number)
    event_format = str(event.get("EventFormat", "conventional")).lower()
    is_sprint = "sprint" in event_format

    print(f"[fastf1_ingest] season={season} round={round_number} ({event['EventName']})")
    _ingest_past_round(season, round_number, is_sprint)
    print("[fastf1_ingest] done")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Ingest FastF1 data into SQLite",
        epilog=(
            "Without --round, ingests all completed and in-progress rounds for the season. "
            "With --round, forces ingestion of that specific round."
        ),
    )
    parser.add_argument("--season", type=int, required=True, help="F1 season year")
    parser.add_argument(
        "--round", type=int, dest="round_number", default=None,
        help="Round number (optional; omit to ingest all rounds so far)",
    )
    args = parser.parse_args()

    if args.round_number is not None:
        run_ingest(args.season, args.round_number)
    else:
        run_ingest_season(args.season)


if __name__ == "__main__":
    main()

