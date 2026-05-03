from fastapi import APIRouter, BackgroundTasks, Query

router = APIRouter(tags=["ingest"])


def _run_ingest_season(season: int) -> None:
    # Lazy import so fastf1 is not loaded at app startup (keeps test startup fast)
    from ingestion.fastf1_ingest import run_ingest_season
    run_ingest_season(season)


def _run_ingest_round(season: int, round_number: int) -> None:
    from ingestion.fastf1_ingest import run_ingest
    run_ingest(season, round_number)


@router.post("/ingest")
def trigger_ingest(
    background_tasks: BackgroundTasks,
    season: int = Query(...),
    round: int | None = Query(default=None),
):
    """
    Trigger FastF1 data ingestion.

    Without `round`: ingests all completed and in-progress rounds for the season.
    With `round`: ingests that specific round (skips only if Race already stored).

    Returns immediately; ingestion runs in the background.
    """
    if round is not None:
        background_tasks.add_task(_run_ingest_round, season, round)
        return {"status": "started", "season": season, "round": round}
    background_tasks.add_task(_run_ingest_season, season)
    return {"status": "started", "season": season, "round": "all"}
