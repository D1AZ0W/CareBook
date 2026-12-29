from datetime import date

from fastapi import APIRouter

from app.db import DbDep, RuntimeSettingsDep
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
def get_story(conn: DbDep, settings: RuntimeSettingsDep) -> StoryResponse:
    allergy_rows = conn.execute(
        "SELECT document_id, allergen, reaction, source_quote FROM allergies ORDER BY document_id ASC"
    ).fetchall()
    grouped_allergies: dict[str, dict[str, object]] = {}
    for row in allergy_rows:
        allergen_name = str(row["allergen"]).strip()
        key = allergen_name.lower()
        if key not in grouped_allergies:
            grouped_allergies[key] = {
                "allergen": allergen_name,
                "reaction": str(row["reaction"]).strip() if row["reaction"] else None,
                "doc_ids": set(),
                "sample_quote": str(row["source_quote"]),
            }
        entry = grouped_allergies[key]
        entry["doc_ids"].add(int(row["document_id"]))
        if not entry["reaction"] and row["reaction"]:
            entry["reaction"] = str(row["reaction"]).strip()

    allergy_summaries = [
        AllergySummaryOut(
            allergen=str(entry["allergen"]),
            reaction=entry["reaction"],
            documented_in_count=len(entry["doc_ids"]),
            doc_ids=sorted(entry["doc_ids"]),
            sample_quote=str(entry["sample_quote"]),
        )
        for entry in grouped_allergies.values()
    ]
    my_history_allergies = [
        str(r["label"]).strip()
        for r in conn.execute(
            "SELECT label FROM patient_history_items "
            "WHERE category = 'allergy' AND is_active = 1 ORDER BY id ASC"
        ).fetchall()
    ]

    height_row = conn.execute(
        "SELECT value_num FROM clinical_observations WHERE metric_key = 'height_cm' LIMIT 1"
    ).fetchone()
    height_cm = round(float(height_row["value_num"])) if height_row else 156

    if allergy_summaries:
        primary_allergy = allergy_summaries[0]
        allergy_banner = (
            f"{primary_allergy.allergen} allergy ({primary_allergy.reaction})"
            if primary_allergy.reaction
            else f"{primary_allergy.allergen} allergy"
        )
        allergy_doc_count = primary_allergy.documented_in_count
    else:
        allergy_banner = "No clinic-recorded allergies"
        allergy_doc_count = 0

    patient = PatientProfile(
        name="Maya Example",
        age=52,
        sex="F",
        patient_no="SV-0001",
        height_cm=height_cm,
        conditions=["Type 2 diabetes", "High blood pressure", "High cholesterol"],
        allergy_banner=allergy_banner,
        allergy_doc_count=allergy_doc_count,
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
    next_appt, effective_date, days_until = get_next_appointment(
        conn, settings.reference_date, settings.followup_date
    )
    ref_after_feb9 = settings.reference_date >= date(2027, 2, 10)
    preventive_items: list[PreventiveItemOut] = []
    for r in prev_rows:
        item_key = str(r["item_key"])
        item_status = str(r["status"])
        item_details = str(r["details"])
        if item_key == "urine_acr":
            if ref_after_feb9:
                item_status = "follow_up_open"
                item_details = (
                    "Last recorded on 2026-02-10 (18 mg/g, normal). It has been a year since "
                    "your last recorded urine test — if it has not been repeated yet, ask your "
                    "doctor at your next general clinic visit."
                )
            elif "ask on 9 feb" in item_details.lower() and (
                next_appt is None or next_appt.appointment_date != "2027-02-09"
            ):
                item_details = item_details.replace(
                    "Ask on 9 Feb whether a repeat urine test is due.",
                    "Ask at your upcoming clinic visit whether a repeat urine test is due.",
                )
        elif item_key == "pneumonia_vaccine" and ref_after_feb9:
            item_status = "follow_up_open"
            item_details = (
                "Mentioned in your Sep 2026 vaccination record and not yet recorded as given. "
                "If not discussed yet, ask Dr. A. Sample at your next clinic visit."
            )
        preventive_items.append(
            PreventiveItemOut(
                id=int(r["id"]),
                item_key=item_key,
                label=str(r["label"]),
                last_done_date=r["last_done_date"],
                next_due_date=r["next_due_date"],
                status=item_status,
                details=item_details,
                source_doc_id=int(r["source_doc_id"]),
                source_doc_title=str(r["doc_title"]),
                source_doc_date=str(r["doc_date"]),
                provenance_lane=str(r["provenance_lane"]),
                source_quote=str(r["source_quote"]),
            )
        )
    conflicts = evaluate_conflicts(
        conn,
        settings.reference_date,
        effective_date,
        fasting_required=next_appt.fasting_required if next_appt is not None else False,
        has_upcoming_visit=next_appt is not None,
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
        my_history_allergies=my_history_allergies,
        headline_metrics=headline_metrics,
        timeline=timeline,
        preventive_items=preventive_items,
        top_conflicts=top_conflicts,
    )


@router.get("/trends")
@router.get("/progress")
def get_trends(conn: DbDep, settings: RuntimeSettingsDep) -> TrendsResponse:
    return compute_trends(conn, settings.reference_date)


@router.get("/medicines/summary")
@router.get("/medicines")
def get_medicines(conn: DbDep, settings: RuntimeSettingsDep) -> MedicineSummaryResponse:
    return reconcile_medicines(conn, settings.reference_date)
