from fastapi import APIRouter

from app.config import SettingsDep
from app.db import DbDep
from app.models import (
    AllergySummaryOut,
    MedicineSummaryResponse,
    PatientProfile,
    PreventiveItemOut,
    StoryResponse,
    TimelineEventOut,
    TrendsResponse,
)
from app.rules.conflicts import evaluate_conflicts
from app.rules.medicines import reconcile_medicines
from app.rules.prep import get_next_appointment
from app.rules.trends import compute_trends

router = APIRouter(prefix="/api/v1", tags=["story"])


@router.get("/story")
def get_story(conn: DbDep, settings: SettingsDep) -> StoryResponse:
    allergy_rows = conn.execute(
        "SELECT document_id, allergen, reaction, source_quote FROM allergies ORDER BY document_id ASC"
    ).fetchall()
    doc_ids = sorted({int(r["document_id"]) for r in allergy_rows})
    reaction = next((str(r["reaction"]) for r in allergy_rows if r["reaction"]), "skin rash")
    sample_quote = (
        str(allergy_rows[0]["source_quote"]) if allergy_rows else "Penicillin (skin rash)."
    )
    allergy_summaries = [
        AllergySummaryOut(
            allergen="Penicillin",
            reaction=reaction,
            documented_in_count=len(doc_ids),
            doc_ids=doc_ids,
            sample_quote=sample_quote,
        )
    ]

    height_row = conn.execute(
        "SELECT value_num FROM clinical_observations WHERE metric_key = 'height_cm' LIMIT 1"
    ).fetchone()
    height_cm = round(float(height_row["value_num"])) if height_row else 156

    patient = PatientProfile(
        name="Maya Example",
        age=52,
        sex="F",
        patient_no="SV-0001",
        height_cm=height_cm,
        conditions=["Type 2 diabetes", "High blood pressure", "High cholesterol"],
        allergy_banner=f"Penicillin allergy ({reaction})",
        allergy_doc_count=len(doc_ids),
        family_history=["Mother: Type 2 diabetes", "Father: High blood pressure"],
    )

    trends = compute_trends(conn, settings.reference_date)
    headline_keys = {"hba1c", "bp", "weight_kg", "ldl"}
    headline_metrics = [m for m in trends.metrics if m.metric_key in headline_keys]

    timeline_rows = conn.execute(
        """
        SELECT t.*, d.title AS doc_title, d.provenance_lane
        FROM clinical_timeline_events t
        JOIN documents d ON d.id = t.document_id
        ORDER BY t.event_date ASC, t.document_id ASC
        """
    ).fetchall()
    timeline = [
        TimelineEventOut(
            id=int(r["id"]),
            document_id=int(r["document_id"]),
            doc_title=str(r["doc_title"]),
            event_date=str(r["event_date"]),
            chapter_title=str(r["chapter_title"]),
            headline=str(r["headline"]),
            plain_detail=str(r["plain_detail"]),
            mood=str(r["mood"]),
            provenance_lane=str(r["provenance_lane"]),
            source_quote=str(r["source_quote"]),
        )
        for r in timeline_rows
    ]

    prev_rows = conn.execute(
        """
        SELECT p.*, d.title AS doc_title, d.doc_date, d.provenance_lane
        FROM preventive_items p
        JOIN documents d ON d.id = p.source_doc_id
        ORDER BY p.id ASC
        """
    ).fetchall()
    preventive_items = [
        PreventiveItemOut(
            id=int(r["id"]),
            item_key=str(r["item_key"]),
            label=str(r["label"]),
            last_done_date=r["last_done_date"],
            next_due_date=r["next_due_date"],
            status=str(r["status"]),
            details=str(r["details"]),
            source_doc_id=int(r["source_doc_id"]),
            source_doc_title=str(r["doc_title"]),
            source_doc_date=str(r["doc_date"]),
            provenance_lane=str(r["provenance_lane"]),
            source_quote=str(r["source_quote"]),
        )
        for r in prev_rows
    ]

    next_appt, effective_date, days_until = get_next_appointment(
        conn, settings.reference_date, settings.followup_date
    )
    conflicts = evaluate_conflicts(
        conn,
        settings.reference_date,
        effective_date,
        fasting_required=next_appt.fasting_required if next_appt is not None else True,
    )
    top_conflicts = [c for c in conflicts.items if c.severity in {"urgent", "amber"}][:4]

    return StoryResponse(
        reference_date=settings.reference_date.isoformat(),
        followup_date=effective_date.isoformat(),
        days_until_visit=days_until,
        days_until_next_visit=days_until,
        next_appointment=next_appt,
        patient=patient,
        allergies=allergy_summaries,
        headline_metrics=headline_metrics,
        timeline=timeline,
        preventive_items=preventive_items,
        top_conflicts=top_conflicts,
    )


@router.get("/trends")
@router.get("/progress")
def get_trends(conn: DbDep, settings: SettingsDep) -> TrendsResponse:
    return compute_trends(conn, settings.reference_date)


@router.get("/medicines/summary")
@router.get("/medicines")
def get_medicines(conn: DbDep, settings: SettingsDep) -> MedicineSummaryResponse:
    return reconcile_medicines(conn, settings.reference_date)
