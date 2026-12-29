import sqlite3
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Response, status

from app.db import DbDep, RuntimeSettingsDep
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
        appointment_id=row["appointment_id"],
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
def get_prep(
    conn: DbDep,
    settings: RuntimeSettingsDep,
    appointment_id: Annotated[int | None, Query(gt=0)] = None,
) -> PrepResponse:
    return build_prep_summary(
        conn, settings.reference_date, settings.followup_date, appointment_id=appointment_id
    )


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
        appointment_id=row["appointment_id"],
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


_HOME_STRIP_MERGE_NOTE = "Home strip note: Metformin 500 mg strip entered in My History."


@router.post("/questions", status_code=status.HTTP_201_CREATED)
def create_question(
    payload: DoctorQuestionCreate,
    conn: DbDep,
    response: Response,
) -> DoctorQuestionOut:
    if payload.source_rule_code == "HIST_METFORMIN_500MG_DISCREPANCY":
        doc_q = conn.execute(
            """
            SELECT q.*, d.title AS doc_title, d.doc_date
            FROM doctor_questions q
            LEFT JOIN documents d ON d.id = q.source_doc_id
            WHERE q.source_rule_code = 'DOC_METFORMIN_DOSE_CONFLICT'
            """
        ).fetchone()
        if doc_q:
            existing_reason = str(doc_q["reason_text"] or "").strip()
            if _HOME_STRIP_MERGE_NOTE not in existing_reason:
                merged_reason = (
                    f"{existing_reason} {_HOME_STRIP_MERGE_NOTE}".strip()
                    if existing_reason
                    else _HOME_STRIP_MERGE_NOTE
                )
                with conn:
                    conn.execute(
                        "UPDATE doctor_questions SET reason_text = ?, updated_at = ? WHERE id = ?",
                        (merged_reason, _utc_now(), int(doc_q["id"])),
                    )
            response.status_code = status.HTTP_200_OK
            return _row_to_question(_fetch_question(conn, int(doc_q["id"])))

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

    target_appt_id = payload.appointment_id
    if target_appt_id is None:
        primary_row = conn.execute(
            "SELECT id FROM appointments WHERE source_type = 'document' ORDER BY id ASC LIMIT 1"
        ).fetchone()
        target_appt_id = int(primary_row["id"]) if primary_row else None

    now = _utc_now()
    with conn:
        cur = conn.execute(
            """
            INSERT INTO doctor_questions (
                appointment_id, question_text, reason_text, source_lane, source_doc_id,
                source_rule_code, source_quote, is_checked, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (
                target_appt_id,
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
        SELECT a.*, d.title AS doc_title, d.doc_date,
               (
                   SELECT COUNT(*)
                   FROM doctor_questions q
                   WHERE q.appointment_id = a.id AND q.is_checked = 0
               ) AS unanswered_question_count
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
    previous_id = payload.carry_over_from_appointment_id
    if previous_id is not None and not _fetch_appointment(conn, previous_id):
        raise HTTPException(status_code=404, detail="Original appointment not found")
    with conn:
        cur = conn.execute(
            """
            INSERT INTO appointments (
                title, appointment_date, location, notes, fasting_required,
                source_type, source_doc_id, original_doc_date, is_primary,
                status, created_at, updated_at, replaces_id
            ) VALUES (?, ?, ?, ?, ?, 'my_history', NULL, NULL, 0, 'upcoming', ?, ?, ?)
            """,
            (
                payload.title,
                payload.appointment_date,
                payload.location.strip(),
                payload.notes.strip(),
                1 if payload.fasting_required else 0,
                now,
                now,
                previous_id,
            ),
        )
        new_id = int(cur.lastrowid)
        checklist_label = (
            "Do not eat for 8 hours before this visit (water is allowed)"
            if payload.fasting_required
            else "Bring any notes, questions, or medicine strips you want to share"
        )
        checklist_cat = "fasting" if payload.fasting_required else "discuss"
        conn.execute(
            """
            INSERT INTO prep_checklist_items (
                appointment_id, item_key, label, category, source_doc_id,
                source_quote, is_completed, updated_at
            ) VALUES (?, ?, ?, ?, NULL, NULL, 0, ?)
            """,
            (new_id, f"appt_{new_id}_prep", checklist_label, checklist_cat, now),
        )
        if payload.carry_over_from_appointment_id is not None:
            conn.execute(
                "UPDATE doctor_questions SET appointment_id = ?, updated_at = ? "
                "WHERE appointment_id = ? AND is_checked = 0",
                (new_id, now, payload.carry_over_from_appointment_id),
            )
        conn.execute(
            "UPDATE doctor_questions SET appointment_id = ?, updated_at = ? "
            "WHERE appointment_id IS NULL AND is_checked = 0",
            (new_id, now),
        )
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
    existing_outcome = (
        str(existing["outcome_notes"] or "") if "outcome_notes" in existing.keys() else ""  # noqa: SIM118
    )
    new_outcome_notes = (
        payload.outcome_notes.strip() if payload.outcome_notes is not None else existing_outcome
    )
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
                outcome_notes = ?, fasting_required = ?, status = ?,
                original_doc_date = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                new_title,
                new_date,
                new_location,
                new_notes,
                new_outcome_notes,
                new_fasting,
                new_status,
                original_doc_date,
                now,
                appointment_id,
            ),
        )
    return row_to_appointment(_fetch_appointment(conn, appointment_id))


@router.delete("/appointments/{appointment_id}")
def delete_appointment(
    appointment_id: int,
    conn: DbDep,
    settings: RuntimeSettingsDep,
    question_action: Annotated[Literal["keep", "return", "delete"], Query()] = "keep",
    return_to_appointment_id: Annotated[int | None, Query(gt=0)] = None,
) -> dict[str, int | None]:
    existing = _fetch_appointment(conn, appointment_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Appointment not found")
    if str(existing["source_type"]) == "document":
        raise HTTPException(
            status_code=400,
            detail="Clinic-recorded visits cannot be deleted. You can reschedule them instead.",
        )

    preserved_count = 0
    target_id: int | None = None
    now = _utc_now()
    with conn:
        if question_action != "delete":
            preserved_count = int(
                conn.execute(
                    "SELECT COUNT(*) FROM doctor_questions "
                    "WHERE appointment_id = ? AND is_checked = 0",
                    (appointment_id,),
                ).fetchone()[0]
            )
            if question_action == "keep":
                row = conn.execute(
                    """
                    SELECT id FROM appointments
                    WHERE status = 'upcoming' AND appointment_date >= ? AND id != ?
                    ORDER BY appointment_date ASC, is_primary DESC, id ASC
                    LIMIT 1
                    """,
                    (settings.reference_date.isoformat(), appointment_id),
                ).fetchone()
                target_id = int(row["id"]) if row else None
            else:
                if (
                    return_to_appointment_id is not None
                    and return_to_appointment_id != appointment_id
                ):
                    valid_row = conn.execute(
                        "SELECT id FROM appointments WHERE id = ?",
                        (return_to_appointment_id,),
                    ).fetchone()
                    if valid_row:
                        target_id = int(valid_row["id"])
                if target_id is None:
                    primary_row = conn.execute(
                        "SELECT id FROM appointments "
                        "WHERE source_type = 'document' AND id != ? ORDER BY id ASC LIMIT 1",
                        (appointment_id,),
                    ).fetchone()
                    if primary_row:
                        target_id = int(primary_row["id"])
                    else:
                        recent_row = conn.execute(
                            "SELECT id FROM appointments WHERE id != ? "
                            "ORDER BY appointment_date DESC, id DESC LIMIT 1",
                            (appointment_id,),
                        ).fetchone()
                        target_id = int(recent_row["id"]) if recent_row else None
            if preserved_count > 0:
                conn.execute(
                    "UPDATE doctor_questions SET appointment_id = ?, updated_at = ? "
                    "WHERE appointment_id = ? AND is_checked = 0",
                    (target_id, now, appointment_id),
                )
        conn.execute("DELETE FROM appointments WHERE id = ?", (appointment_id,))
    return {
        "deleted_id": appointment_id,
        "preserved_questions": preserved_count,
        "target_appointment_id": target_id,
    }


@router.delete("/questions/{question_id}")
def delete_question(question_id: int, conn: DbDep) -> dict[str, int]:
    with conn:
        cur = conn.execute("DELETE FROM doctor_questions WHERE id = ?", (question_id,))
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="Doctor question not found")
    return {"deleted_id": question_id}
