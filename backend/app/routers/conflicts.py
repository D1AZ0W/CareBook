from fastapi import APIRouter

from app.config import SettingsDep
from app.db import DbDep
from app.models import ConflictsResponse
from app.rules.conflicts import evaluate_conflicts

router = APIRouter(prefix="/api/v1", tags=["conflicts"])


@router.get("/conflicts")
def get_conflicts(conn: DbDep, settings: SettingsDep) -> ConflictsResponse:
    return evaluate_conflicts(conn, settings.reference_date, settings.followup_date)
