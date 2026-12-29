import json
import sqlite3
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.config import SettingsDep
from app.db import DbDep, RuntimeSettingsDep
from app.ingest.seed import seed_lane2_demo
from app.models import (
    DemoReferenceDateResponse,
    DemoReferenceDateUpdate,
    DemoResetResponse,
    HistoryDeleteResponse,
    HistoryItemCreate,
    HistoryItemOut,
    HistoryItemUpdate,
    HistoryListResponse,
    HistoryMutationResponse,
    QuickPreset,
)
from app.rules.conflicts import evaluate_conflicts
from app.rules.prep import get_next_appointment

router = APIRouter(prefix="/api/v1", tags=["history"])

QUICK_PRESETS: list[QuickPreset] = [
    QuickPreset(
        category="medicine",
        label="Amlodipine 5 mg",
        structured_data={"medicine_name": "Amlodipine", "dose_mg": 5, "frequency": "once daily"},
        notes="Found in home medicine drawer",
    ),
    QuickPreset(
        category="medicine",
        label="Atorvastatin 10 mg",
        structured_data={"medicine_name": "Atorvastatin", "dose_mg": 10, "frequency": "once daily"},
        notes="Older strip found at home",
    ),
    QuickPreset(
        category="medicine",
        label="Metformin 1000 mg",
        structured_data={"medicine_name": "Metformin", "dose_mg": 1000, "frequency": "twice daily"},
        notes="Matches 12 May clinic note",
    ),
    QuickPreset(
        category="medicine",
        label="Azithromycin 500 mg",
        structured_data={
            "medicine_name": "Azithromycin",
            "dose_mg": 500,
            "frequency": "once daily",
        },
        notes="Leftover hospital strip",
    ),
    QuickPreset(
        category="symptom",
        label="Unexplained muscle pain or weakness",
        notes="Check in relation to Atorvastatin 20 mg",
    ),
    QuickPreset(
        category="symptom",
        label="Ankle swelling",
        notes="Both ankles swollen in the evening",
    ),
    QuickPreset(
        category="symptom",
        label="Dizziness when standing up",
        notes="Started shortly after morning tablet",
    ),
    QuickPreset(
        category="symptom",
        label="Non-healing cut on foot",
        notes="Noticed during daily foot check",
    ),
    QuickPreset(
        category="symptom",
        label="New floaters or flashes of light",
        notes="Vision warning check",
    ),
    QuickPreset(
        category="symptom",
        label="Trouble breathing or returning fever",
        notes="Hospital urgent return sign",
    ),
]


def _utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def _row_to_item(row: sqlite3.Row) -> HistoryItemOut:
    return HistoryItemOut(
        id=int(row["id"]),
        category=str(row["category"]),
        label=str(row["label"]),
        structured_data=json.loads(str(row["structured_json"] or "{}")),
        notes=str(row["notes"]),
        is_active=bool(row["is_active"]),
        recorded_date=row["recorded_date"],
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


@router.get("/history")
def list_history(
    conn: DbDep,
    settings: RuntimeSettingsDep,
    category: Annotated[str | None, Query(max_length=40)] = None,
    active_only: bool = False,
) -> HistoryListResponse:
    clauses: list[str] = []
    params: list[object] = []
    if category:
        clauses.append("category = ?")
        params.append(category)
    if active_only:
        clauses.append("is_active = 1")
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"SELECT * FROM patient_history_items {where} ORDER BY category ASC, id DESC",
        params,
    ).fetchall()
    next_appt, effective_date, _ = get_next_appointment(
        conn, settings.reference_date, settings.followup_date
    )
    conflicts = evaluate_conflicts(
        conn,
        settings.reference_date,
        effective_date,
        fasting_required=next_appt.fasting_required if next_appt is not None else False,
        has_upcoming_visit=next_appt is not None,
    )
    return HistoryListResponse(
        items=[_row_to_item(r) for r in rows],
        quick_presets=QUICK_PRESETS,
        conflicts=conflicts,
    )


@router.post("/history", status_code=status.HTTP_201_CREATED)
def create_history_item(
    payload: HistoryItemCreate,
    conn: DbDep,
    settings: RuntimeSettingsDep,
) -> HistoryMutationResponse:
    now = _utc_now()
    rec_date = payload.recorded_date or settings.reference_date.isoformat()
    with conn:
        cur = conn.execute(
            """
            INSERT INTO patient_history_items (
                category, label, structured_json, notes, is_active,
                recorded_date, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.category,
                payload.label,
                json.dumps(payload.structured_data),
                payload.notes,
                1 if payload.is_active else 0,
                rec_date,
                now,
                now,
            ),
        )
        new_id = int(cur.lastrowid)
    row = conn.execute("SELECT * FROM patient_history_items WHERE id = ?", (new_id,)).fetchone()
    next_appt, effective_date, _ = get_next_appointment(
        conn, settings.reference_date, settings.followup_date
    )
    conflicts = evaluate_conflicts(
        conn,
        settings.reference_date,
        effective_date,
        fasting_required=next_appt.fasting_required if next_appt is not None else False,
        has_upcoming_visit=next_appt is not None,
    )
    return HistoryMutationResponse(item=_row_to_item(row), conflicts=conflicts)


@router.patch("/history/{item_id}")
def update_history_item(
    item_id: int,
    payload: HistoryItemUpdate,
    conn: DbDep,
    settings: RuntimeSettingsDep,
) -> HistoryMutationResponse:
    existing = conn.execute(
        "SELECT * FROM patient_history_items WHERE id = ?", (item_id,)
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="History item not found")

    new_label = payload.label if payload.label is not None else str(existing["label"])
    new_structured = (
        json.dumps(payload.structured_data)
        if payload.structured_data is not None
        else str(existing["structured_json"])
    )
    new_notes = payload.notes if payload.notes is not None else str(existing["notes"])
    new_active = (
        (1 if payload.is_active else 0)
        if payload.is_active is not None
        else int(existing["is_active"])
    )
    new_recorded = (
        payload.recorded_date if payload.recorded_date is not None else existing["recorded_date"]
    )
    now = _utc_now()
    with conn:
        conn.execute(
            """
            UPDATE patient_history_items
            SET label = ?, structured_json = ?, notes = ?, is_active = ?,
                recorded_date = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_label, new_structured, new_notes, new_active, new_recorded, now, item_id),
        )
    row = conn.execute("SELECT * FROM patient_history_items WHERE id = ?", (item_id,)).fetchone()
    next_appt, effective_date, _ = get_next_appointment(
        conn, settings.reference_date, settings.followup_date
    )
    conflicts = evaluate_conflicts(
        conn,
        settings.reference_date,
        effective_date,
        fasting_required=next_appt.fasting_required if next_appt is not None else False,
        has_upcoming_visit=next_appt is not None,
    )
    return HistoryMutationResponse(item=_row_to_item(row), conflicts=conflicts)


@router.delete("/history/{item_id}")
def delete_history_item(
    item_id: int,
    conn: DbDep,
    settings: RuntimeSettingsDep,
) -> HistoryDeleteResponse:
    with conn:
        cur = conn.execute("DELETE FROM patient_history_items WHERE id = ?", (item_id,))
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="History item not found")
    next_appt, effective_date, _ = get_next_appointment(
        conn, settings.reference_date, settings.followup_date
    )
    conflicts = evaluate_conflicts(
        conn,
        settings.reference_date,
        effective_date,
        fasting_required=next_appt.fasting_required if next_appt is not None else False,
        has_upcoming_visit=next_appt is not None,
    )
    return HistoryDeleteResponse(deleted_id=item_id, conflicts=conflicts)


@router.put("/demo/reference-date")
def set_demo_reference_date(
    payload: DemoReferenceDateUpdate,
    conn: DbDep,
    base_settings: SettingsDep,
) -> DemoReferenceDateResponse:
    default_iso = base_settings.reference_date.isoformat()
    if payload.reference_date is None or payload.reference_date == default_iso:
        with conn:
            conn.execute("DELETE FROM demo_settings WHERE key = 'reference_date'")
        return DemoReferenceDateResponse(
            reference_date=default_iso,
            default_reference_date=default_iso,
            is_custom=False,
        )
    with conn:
        conn.execute(
            "INSERT OR REPLACE INTO demo_settings (key, value) VALUES ('reference_date', ?)",
            (payload.reference_date,),
        )
    return DemoReferenceDateResponse(
        reference_date=payload.reference_date,
        default_reference_date=default_iso,
        is_custom=True,
    )


@router.post("/demo/reset")
def reset_demo_data(conn: DbDep, settings: SettingsDep) -> DemoResetResponse:
    seed_lane2_demo(conn, settings, force_reset=True)
    history_count = int(conn.execute("SELECT COUNT(*) FROM patient_history_items").fetchone()[0])
    questions_count = int(conn.execute("SELECT COUNT(*) FROM doctor_questions").fetchone()[0])
    checklist_count = int(conn.execute("SELECT COUNT(*) FROM prep_checklist_items").fetchone()[0])
    next_appt, effective_date, _ = get_next_appointment(
        conn, settings.reference_date, settings.followup_date
    )
    conflicts = evaluate_conflicts(
        conn,
        settings.reference_date,
        effective_date,
        fasting_required=next_appt.fasting_required if next_appt is not None else False,
        has_upcoming_visit=next_appt is not None,
    )
    return DemoResetResponse(
        reset=True,
        history_count=history_count,
        questions_count=questions_count,
        checklist_count=checklist_count,
        conflicts=conflicts,
    )
