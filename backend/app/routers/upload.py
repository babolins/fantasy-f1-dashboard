import csv
import io

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.upload import upsert_asset_values, upsert_asset_points

router = APIRouter(tags=["upload"])


def _parse_csv(file: UploadFile) -> list[dict]:
    content = file.file.read().decode("utf-8")
    return list(csv.DictReader(io.StringIO(content)))


@router.post("/upload/values")
def upload_values(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """
    Upload a CSV of asset prices. Expected headers:
    season, round_number, event_name, entity_type, entity_key, entity_name, price_million
    """
    rows = _parse_csv(file)
    try:
        count = upsert_asset_values(db, rows)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"upserted": count}


@router.post("/upload/points")
def upload_points(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """
    Upload a CSV of fantasy points. Expected headers:
    season, round_number, event_name, entity_type, entity_key, entity_name, fantasy_points
    """
    rows = _parse_csv(file)
    try:
        count = upsert_asset_points(db, rows)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"upserted": count}
