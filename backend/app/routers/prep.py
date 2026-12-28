import sqlite3
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Response, status

from app.config import SettingsDep
from app.db import DbDep
from app.models import (
    AppointmentCreate,
    AppointmentOut,
    AppointmentUpdate,
    DoctorQuestionCreate,
    DoctorQuestionOut,
    DoctorQuestionUpdate,
    PrepChecklistItemOut,
    PrepChecklistUpdate,
    PrepResponse,
)
from app.rules.prep import build_prep_summary, list_appointments, row_to_appointment

router = APIRouter(prefix="/api/v1/prep", tags=["prep"])


def _utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def _row_to_question(row: sqlite3.Row) -> DoctorQuestionOut:
    return DoctorQuestionOut(
        id=int(row["id"]),
        question_text=str(row["question_text"]),
        reason_text=str(row["reason_text"]),
        source_lane=str(row["source_lane"]),
        source_doc_id=row["source_doc_id"],
        source_doc_title=row["doc_title"],
        source_doc_date=row["doc_date"],
        source_rule_code=row["source_rule_code"],
        source_quote=row["source_quote"],
        is_checked=bool(row["is_checked"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def _fetch_question(conn: sqlite3.Connection, question_id: int) -> sqlite3.Row | None:
    return conn.execute(
        """
        SELECT q.*, d.title AS doc_title, d.doc_date
        FROM doctor_questions q
        LEFT JOIN documents d ON d.id = q.source_doc_id
        WHERE q.id = ?
        """,
        (question_id,),
    ).fetchone()


@router.get("")
def get_prep(conn: DbDep, settings: SettingsDep) -> PrepResponse:
    return build_prep_summary(conn, settings.reference_date, settings.followup_date)


@router.patch("/checklist/{item_id}")
def update_checklist_item(
    item_id: int,
    payload: PrepChecklistUpdate,
    conn: DbDep,
) -> PrepChecklistItemOut:
    existing = conn.execute(
        "SELECT * FROM prep_checklist_items WHERE id = ?", (item_id,)
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="Checklist item not found")
    now = _utc_now()
    with conn:
        conn.execute(
            "UPDATE prep_checklist_items SET is_completed = ?, updated_at = ? WHERE id = ?",
            (1 if payload.is_completed else 0, now, item_id),
        )
    row = conn.execute("SELECT * FROM prep_checklist_items WHERE id = ?", (item_id,)).fetchone()
    return PrepChecklistItemOut(
        id=int(row["id"]),
        item_key=str(row["item_key"]),
        label=str(row["label"]),
        category=str(row["category"]),
        source_doc_id=row["source_doc_id"],
        source_quote=row["source_quote"],
        is_completed=bool(row["is_completed"]),
        updated_at=str(row["updated_at"]),
    )


@router.get("/questions")
def list_questions(conn: DbDep) -> list[DoctorQuestionOut]:
    rows = conn.execute(
        """
        SELECT q.*, d.title AS doc_title, d.doc_date
        FROM doctor_questions q
        LEFT JOIN documents d ON d.id = q.source_doc_id
        ORDER BY q.is_checked ASC, q.id ASC
        """
    ).fetchall()
    return [_row_to_question(r) for r in rows]


@router.post("/questions", status_code=status.HTTP_201_CREATED)
def create_question(
    payload: DoctorQuestionCreate,
    conn: DbDep,
    response: Response,
) -> DoctorQuestionOut:
    if payload.source_rule_code:
        existing = conn.execute(
            """
            SELECT q.*, d.title AS doc_title, d.doc_date
            FROM doctor_questions q
            LEFT JOIN documents d ON d.id = q.source_doc_id
            WHERE q.source_rule_code = ?
            """,
            (payload.source_rule_code,),
        ).fetchone()
        if existing:
            response.status_code = status.HTTP_200_OK
            return _row_to_question(existing)

    now = _utc_now()
    with conn:
        cur = conn.execute(
            """
            INSERT INTO doctor_questions (
                question_text, reason_text, source_lane, source_doc_id,
                source_rule_code, source_quote, is_checked, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (
                payload.question_text,
                payload.reason_text,
                payload.source_lane,
                payload.source_doc_id,
                payload.source_rule_code,
                payload.source_quote,
                now,
                now,
            ),
        )
        new_id = int(cur.lastrowid)
    row = _fetch_question(conn, new_id)
    return _row_to_question(row)


@router.patch("/questions/{question_id}")
def update_question(
    question_id: int,
    payload: DoctorQuestionUpdate,
    conn: DbDep,
) -> DoctorQuestionOut:
    existing = _fetch_question(conn, question_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Doctor question not found")

    q_text = (
        payload.question_text
        if payload.question_text is not None
        else str(existing["question_text"])
    )
    r_text = (
        payload.reason_text if payload.reason_text is not None else str(existing["reason_text"])
    )
    is_checked = (
        (1 if payload.is_checked else 0)
        if payload.is_checked is not None
        else int(existing["is_checked"])
    )
    now = _utc_now()
    with conn:
        conn.execute(
            """
            UPDATE doctor_questions
            SET question_text = ?, reason_text = ?, is_checked = ?, updated_at = ?
            WHERE id = ?
            """,
            (q_text, r_text, is_checked, now, question_id),
        )
    return _row_to_question(_fetch_question(conn, question_id))


def _fetch_appointment(conn: sqlite3.Connection, appointment_id: int) -> sqlite3.Row | None:
    return conn.execute(
        """
        SELECT a.*, d.title AS doc_title, d.doc_date
        FROM appointments a
        LEFT JOIN documents d ON d.id = a.source_doc_id
        WHERE a.id = ?
        """,
        (appointment_id,),
    ).fetchone()


@router.get("/appointments")
def get_appointments(conn: DbDep) -> list[AppointmentOut]:
    return list_appointments(conn)


@router.post("/appointments", status_code=status.HTTP_201_CREATED)
def create_appointment(payload: AppointmentCreate, conn: DbDep) -> AppointmentOut:
    now = _utc_now()
    with conn:
        cur = conn.execute(
            """
            INSERT INTO appointments (
                title, appointment_date, location, notes, fasting_required,
                source_type, source_doc_id, original_doc_date, is_primary,
                status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, 'my_history', NULL, NULL, 0, 'upcoming', ?, ?)
            """,
            (
                payload.title,
                payload.appointment_date,
                payload.location.strip(),
                payload.notes.strip(),
                1 if payload.fasting_required else 0,
                now,
                now,
            ),
        )
        new_id = int(cur.lastrowid)
    return row_to_appointment(_fetch_appointment(conn, new_id))


@router.patch("/appointments/{appointment_id}")
def update_appointment(
    appointment_id: int,
    payload: AppointmentUpdate,
    conn: DbDep,
) -> AppointmentOut:
    existing = _fetch_appointment(conn, appointment_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Appointment not found")

    new_title = payload.title if payload.title is not None else str(existing["title"])
    new_date = (
        payload.appointment_date
        if payload.appointment_date is not None
        else str(existing["appointment_date"])
    )
    new_location = (
        payload.location.strip() if payload.location is not None else str(existing["location"])
    )
    new_notes = payload.notes.strip() if payload.notes is not None else str(existing["notes"])
    new_fasting = (
        (1 if payload.fasting_required else 0)
        if payload.fasting_required is not None
        else int(existing["fasting_required"])
    )
    new_status = payload.status if payload.status is not None else str(existing["status"])
    # Preserve the clinic-recorded date whenever a Lane 1 appointment is rescheduled.
    original_doc_date = existing["original_doc_date"]
    if str(existing["source_type"]) == "document" and not original_doc_date:
        original_doc_date = str(existing["appointment_date"])
    now = _utc_now()
    with conn:
        conn.execute(
            """
            UPDATE appointments
            SET title = ?, appointment_date = ?, location = ?, notes = ?,
                fasting_required = ?, original_doc_date = ?, status = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                new_title,
                new_date,
                new_location,
                new_notes,
                new_fasting,
                original_doc_date,
                new_status,
                now,
                appointment_id,
            ),
        )
    return row_to_appointment(_fetch_appointment(conn, appointment_id))


@router.delete("/appointments/{appointment_id}")
def delete_appointment(appointment_id: int, conn: DbDep) -> dict[str, int]:
    existing = _fetch_appointment(conn, appointment_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Appointment not found")
    if str(existing["source_type"]) == "document":
        raise HTTPException(
            status_code=400,
            detail="Clinic-recorded visits cannot be deleted. You can reschedule them instead.",
        )
    with conn:
        conn.execute("DELETE FROM appointments WHERE id = ?", (appointment_id,))
    return {"deleted_id": appointment_id}


@router.delete("/questions/{question_id}")
def delete_question(question_id: int, conn: DbDep) -> dict[str, int]:
    with conn:
        cur = conn.execute("DELETE FROM doctor_questions WHERE id = ?", (question_id,))
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="Doctor question not found")
    return {"deleted_id": question_id}
