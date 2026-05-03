"""
FastF1 data ingestion script.

Run this after each race weekend (e.g. via cron) to populate the
fastf1_sessions, fastf1_results, and fastf1_pitstops tables.

Usage:
    uv run python -m ingestion.fastf1_ingest --season 2026 --round 5

Dependencies (added separately from the main app):
    fastf1
"""

# TODO: Phase 2 — implement FastF1 ingestion
