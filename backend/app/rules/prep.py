import sqlite3
from datetime import date

from app.models import (
    DoctorQuestionOut,
    FollowupActionOut,
    PrepChecklistItemOut,
    PrepResponse,
)
from app.rules.conflicts import evaluate_conflicts


def build_prep_summary(
    conn: sqlite3.Connection,
    reference_date: date,
    followup_date: date,
) -> PrepResponse:
    days_until = (followup_date - reference_date).days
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

    checklist_rows = conn.execute("SELECT * FROM prep_checklist_items ORDER BY id ASC").fetchall()
    checklist = [
        PrepChecklistItemOut(
            id=int(r["id"]),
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

    question_rows = conn.execute(
        """
        SELECT q.*, d.title AS doc_title, d.doc_date
        FROM doctor_questions q
        LEFT JOIN documents d ON d.id = q.source_doc_id
        ORDER BY q.is_checked ASC, q.id ASC
        """
    ).fetchall()
    questions = [
        DoctorQuestionOut(
            id=int(r["id"]),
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

    conflicts = evaluate_conflicts(conn, reference_date, followup_date)
    suggested_questions = [
        c for c in conflicts.items if c.suggested_question and not c.already_in_questions
    ]

    return PrepResponse(
        reference_date=reference_date.isoformat(),
        followup_date=followup_date.isoformat(),
        days_until_visit=days_until,
        fasting_note="Do not eat for 8 hours before the blood test. Water is allowed.",
        followup_actions=followup_actions,
        checklist=checklist,
        questions=questions,
        suggested_questions=suggested_questions,
    )
