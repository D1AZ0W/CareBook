from fastapi import APIRouter

from app.db import DbDep, RuntimeSettingsDep
from app.models import ConflictsResponse
from app.rules.conflicts import evaluate_conflicts
from app.rules.prep import get_next_appointment

router = APIRouter(prefix="/api/v1", tags=["conflicts"])


@router.get("/conflicts")
def get_conflicts(conn: DbDep, settings: RuntimeSettingsDep) -> ConflictsResponse:
    next_appt, effective_date, _ = get_next_appointment(
        conn, settings.reference_date, settings.followup_date
    )
    return evaluate_conflicts(
        conn,
        settings.reference_date,
        effective_date,
        fasting_required=next_appt.fasting_required if next_appt is not None else False,
        has_upcoming_visit=next_appt is not None,
    )
