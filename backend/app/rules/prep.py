import sqlite3
from datetime import date

from app.models import (
    AppointmentOut,
    DoctorQuestionOut,
    FollowupActionOut,
    PrepChecklistItemOut,
    PrepResponse,
)
from app.rules.conflicts import evaluate_conflicts


def row_to_appointment(row: sqlite3.Row) -> AppointmentOut:
    return AppointmentOut(
        id=int(row["id"]),
        title=str(row["title"]),
        appointment_date=str(row["appointment_date"]),
        location=str(row["location"]),
        notes=str(row["notes"]),
        outcome_notes=(
            str(row["outcome_notes"] or "") if "outcome_notes" in row.keys() else ""  # noqa: SIM118
        ),
        fasting_required=bool(row["fasting_required"]),
        source_type=str(row["source_type"]),
        source_doc_id=row["source_doc_id"],
        source_doc_title=row["doc_title"],
        source_doc_date=row["doc_date"],
        original_doc_date=row["original_doc_date"],
        is_primary=bool(row["is_primary"]),
        status=str(row["status"]),
        unanswered_question_count=(
            int(row["unanswered_question_count"] or 0)
            if "unanswered_question_count" in row.keys()  # noqa: SIM118
            else 0
        ),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def list_appointments(conn: sqlite3.Connection) -> list[AppointmentOut]:
    rows = conn.execute(
        """
        SELECT a.*, d.title AS doc_title, d.doc_date,
               (
                   SELECT COUNT(*)
                   FROM doctor_questions q
                   WHERE q.appointment_id = a.id AND q.is_checked = 0
               ) AS unanswered_question_count
        FROM appointments a
        LEFT JOIN documents d ON d.id = a.source_doc_id
        ORDER BY CASE WHEN a.status = 'upcoming' THEN 0 ELSE 1 END,
                 a.appointment_date ASC,
                 a.is_primary DESC,
                 a.id ASC
        """
    ).fetchall()
    return [row_to_appointment(r) for r in rows]


def get_next_appointment(
    conn: sqlite3.Connection,
    reference_date: date,
    fallback_date: date,
    *,
    appointments: list[AppointmentOut] | None = None,
) -> tuple[AppointmentOut | None, date, int]:
    all_appts = appointments if appointments is not None else list_appointments(conn)
    ref_iso = reference_date.isoformat()
    upcoming = [a for a in all_appts if a.status == "upcoming" and a.appointment_date >= ref_iso]
    if not upcoming:
        return None, fallback_date, (fallback_date - reference_date).days
    chosen = upcoming[0]
    effective_date = date.fromisoformat(chosen.appointment_date)
    return chosen, effective_date, (effective_date - reference_date).days


def build_prep_summary(
    conn: sqlite3.Connection,
    reference_date: date,
    followup_date: date,
    *,
    appointment_id: int | None = None,
) -> PrepResponse:
    appointments = list_appointments(conn)
    next_appt, effective_date, days_until = get_next_appointment(
        conn, reference_date, followup_date, appointments=appointments
    )
    selected_appt = (
        next((a for a in appointments if a.id == appointment_id), None)
        if appointment_id is not None
        else next_appt
    )
    if selected_appt is None:
        selected_appt = next_appt
    display_appt = selected_appt or next_appt
    is_past_display = display_appt is not None and (
        display_appt.appointment_date < reference_date.isoformat()
        or display_appt.status != "upcoming"
    )
    if display_appt is None:
        fasting_note = "No upcoming appointment scheduled yet."
    elif is_past_display:
        fasting_note = "This appointment date has passed."
    elif display_appt.fasting_required:
        fasting_note = "Do not eat for 8 hours before the blood test. Water is allowed."
    else:
        fasting_note = "No fasting required for this visit."
    action_rows = conn.execute(
        """
        SELECT f.*, d.title AS doc_title, d.doc_date
        FROM followup_actions f
        JOIN documents d ON d.id = f.document_id
        ORDER BY f.target_date ASC, f.id ASC
        """
    ).fetchall()
    followup_actions = [
        FollowupActionOut(
            id=int(r["id"]),
            action_key=str(r["action_key"]),
            document_id=int(r["document_id"]),
            doc_title=str(r["doc_title"]),
            doc_date=str(r["doc_date"]),
            target_date=str(r["target_date"]),
            category=str(r["category"]),
            title=str(r["title"]),
            details=str(r["details"]),
            source_quote=str(r["source_quote"]),
        )
        for r in action_rows
    ]

    if selected_appt is not None:
        checklist_rows = conn.execute(
            "SELECT * FROM prep_checklist_items WHERE appointment_id = ? ORDER BY id ASC",
            (selected_appt.id,),
        ).fetchall()
    else:
        checklist_rows = []
    checklist = [
        PrepChecklistItemOut(
            id=int(r["id"]),
            appointment_id=r["appointment_id"],
            item_key=str(r["item_key"]),
            label=str(r["label"]),
            category=str(r["category"]),
            source_doc_id=r["source_doc_id"],
            source_quote=r["source_quote"],
            is_completed=bool(r["is_completed"]),
            updated_at=str(r["updated_at"]),
        )
        for r in checklist_rows
    ]

    if selected_appt is not None:
        question_rows = conn.execute(
            """
            SELECT q.*, d.title AS doc_title, d.doc_date
            FROM doctor_questions q
            LEFT JOIN documents d ON d.id = q.source_doc_id
            WHERE q.appointment_id = ?
            ORDER BY q.is_checked ASC, q.id ASC
            """,
            (selected_appt.id,),
        ).fetchall()
    else:
        question_rows = conn.execute(
            """
            SELECT q.*, d.title AS doc_title, d.doc_date
            FROM doctor_questions q
            LEFT JOIN documents d ON d.id = q.source_doc_id
            WHERE q.appointment_id IS NULL
            ORDER BY q.is_checked ASC, q.id ASC
            """
        ).fetchall()
    questions = [
        DoctorQuestionOut(
            id=int(r["id"]),
            appointment_id=r["appointment_id"],
            question_text=str(r["question_text"]),
            reason_text=str(r["reason_text"]),
            source_lane=str(r["source_lane"]),
            source_doc_id=r["source_doc_id"],
            source_doc_title=r["doc_title"],
            source_doc_date=r["doc_date"],
            source_rule_code=r["source_rule_code"],
            source_quote=r["source_quote"],
            is_checked=bool(r["is_checked"]),
            created_at=str(r["created_at"]),
            updated_at=str(r["updated_at"]),
        )
        for r in question_rows
    ]

    conflicts = evaluate_conflicts(
        conn,
        reference_date,
        effective_date,
        fasting_required=next_appt.fasting_required if next_appt is not None else False,
        has_upcoming_visit=next_appt is not None,
    )
    if selected_appt is None or selected_appt.is_primary or selected_appt.source_type == "document":
        suggested_questions = [
            c for c in conflicts.items if c.suggested_question and not c.already_in_questions
        ]
    else:
        visit_text = f"{selected_appt.title} {selected_appt.notes} {selected_appt.location}".lower()
        is_eye_visit = any(k in visit_text for k in ("eye", "vision", "retina", "ophthalm"))
        is_bp_visit = any(k in visit_text for k in ("bp", "blood pressure", "heart"))
        is_med_or_diabetes = any(
            k in visit_text
            for k in ("diabetes", "sugar", "metformin", "medicine", "meds", "general", "follow-up")
        )
        suggested_questions = []
        for c in conflicts.items:
            if not c.suggested_question or c.already_in_questions:
                continue
            code = c.rule_code.upper()
            if (
                c.severity == "urgent"
                or (is_eye_visit and ("EYE" in code or "VISION" in code))
                or (is_bp_visit and "BP" in code)
                or is_med_or_diabetes
            ):
                suggested_questions.append(c)

    return PrepResponse(
        reference_date=reference_date.isoformat(),
        followup_date=effective_date.isoformat(),
        days_until_visit=days_until,
        days_until_next_visit=days_until,
        next_appointment=next_appt,
        selected_appointment=selected_appt,
        appointments=appointments,
        fasting_note=fasting_note,
        followup_actions=followup_actions,
        checklist=checklist,
        questions=questions,
        suggested_questions=suggested_questions,
    )
