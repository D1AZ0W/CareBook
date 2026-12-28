import sqlite3
from datetime import date

from app.models import (
    MedicationEventOut,
    MedicineStripItem,
    MedicineSummaryResponse,
    ProvenanceCitation,
    VaccineInfo,
)


def _doc_citation(
    conn: sqlite3.Connection,
    doc_id: int,
    fallback_quote: str,
) -> ProvenanceCitation:
    row = conn.execute(
        "SELECT id, title, doc_date, provenance_lane FROM documents WHERE id = ?",
        (doc_id,),
    ).fetchone()
    if not row:
        return ProvenanceCitation(lane="medical_record", doc_id=doc_id, quote=fallback_quote)
    return ProvenanceCitation(
        lane=row["provenance_lane"],
        doc_id=int(row["id"]),
        doc_title=str(row["title"]),
        doc_date=str(row["doc_date"]),
        quote=fallback_quote,
    )


def _latest_quote(
    conn: sqlite3.Connection, doc_id: int, medicine_prefix: str, fallback: str
) -> str:
    row = conn.execute(
        """
        SELECT source_quote FROM medication_events
        WHERE document_id = ? AND lower(medicine_name) LIKE ?
        ORDER BY id DESC LIMIT 1
        """,
        (doc_id, f"{medicine_prefix.lower()}%"),
    ).fetchone()
    return str(row["source_quote"]) if row else fallback


def reconcile_medicines(
    conn: sqlite3.Connection,
    reference_date: date,
) -> MedicineSummaryResponse:
    event_rows = conn.execute(
        """
        SELECT m.*, d.title AS doc_title
        FROM medication_events m
        JOIN documents d ON d.id = m.document_id
        ORDER BY m.event_date ASC, m.id ASC
        """
    ).fetchall()
    events = [
        MedicationEventOut(
            id=int(row["id"]),
            document_id=int(row["document_id"]),
            doc_title=str(row["doc_title"]),
            event_date=str(row["event_date"]),
            medicine_name=str(row["medicine_name"]),
            dose=row["dose"],
            frequency=row["frequency"],
            timing_note=row["timing_note"],
            action=str(row["action"]),
            authority=str(row["authority"]),
            source_quote=str(row["source_quote"]),
        )
        for row in event_rows
    ]

    active_confirmed = [
        MedicineStripItem(
            medicine_name="Losartan",
            dose="50 mg",
            frequency="Once daily",
            timing_note="Morning",
            group="active_confirmed",
            status_code="ACTIVE",
            status_label="Current strip",
            plain_note=(
                "Started on 12 May 2026 to replace Amlodipine after ankle swelling. "
                "Clinic notes in May, July, and November all match 50 mg once daily."
            ),
            action_label="Keep taking as prescribed & bring to your next visit",
            citations=[
                _doc_citation(
                    conn,
                    5,
                    _latest_quote(
                        conn, 5, "Losartan", "Losartan — Started: 50 mg once daily, morning"
                    ),
                ),
                _doc_citation(
                    conn,
                    10,
                    _latest_quote(
                        conn,
                        10,
                        "Losartan",
                        "Continue all other regular medicines at the doses set on 2026-05-12.",
                    ),
                ),
            ],
        ),
        MedicineStripItem(
            medicine_name="Atorvastatin",
            dose="20 mg",
            frequency="Once daily",
            timing_note="At night",
            group="active_confirmed",
            status_code="ACTIVE",
            status_label="Current strip (updated Nov)",
            plain_note=(
                "Increased from 10 mg to 20 mg at night on 10 November 2026 to lower LDL cholesterol. "
                "Tell the clinic about any unexplained muscle pain or weakness."
            ),
            action_label="Use the 20 mg strip; bring to your next visit",
            citations=[
                _doc_citation(
                    conn,
                    10,
                    _latest_quote(
                        conn,
                        10,
                        "Atorvastatin",
                        "Atorvastatin increased to 20 mg once daily, at night.",
                    ),
                ),
                _doc_citation(
                    conn,
                    3,
                    "Tell the clinic about muscle pain or weakness that has no clear cause.",
                ),
            ],
        ),
    ]

    needs_doctor_confirmation = [
        MedicineStripItem(
            medicine_name="Metformin",
            dose="500 mg vs 1000 mg",
            frequency="Twice daily",
            timing_note="With meals — dose conflict in records",
            group="needs_doctor_confirmation",
            status_code="ACTIVE_NEEDS_CONFIRMATION",
            status_label="Confirm dose at visit",
            plain_note=(
                "Your records disagree: Dr. A. Sample's 12 May note increased Metformin to "
                "1000 mg twice daily, and 10 November continued the 12 May doses without printing "
                "the number. Your 19 July hospital summary wrote 500 mg twice daily from "
                "unverified recall. CareBook cannot tell you which dose to take — please ask "
                "Dr. A. Sample to confirm."
            ),
            action_label="Bring your Metformin strips and confirm with Dr. A. Sample",
            citations=[
                _doc_citation(
                    conn,
                    5,
                    _latest_quote(
                        conn,
                        5,
                        "Metformin",
                        "Metformin — Increased: 1000 mg twice daily, with meals",
                    ),
                ),
                _doc_citation(
                    conn,
                    7,
                    _latest_quote(
                        conn,
                        7,
                        "Metformin",
                        "Regular medicines (as told by the patient, not checked against records): "
                        "Metformin 500 mg twice daily",
                    ),
                ),
                _doc_citation(
                    conn,
                    10,
                    _latest_quote(
                        conn,
                        10,
                        "Metformin",
                        "Continue all other regular medicines at the doses set on 2026-05-12.",
                    ),
                ),
            ],
        )
    ]

    stopped_or_old_strips = [
        MedicineStripItem(
            medicine_name="Amlodipine",
            dose="5 mg",
            frequency="Once daily",
            timing_note="Stopped 12 May 2026",
            group="stopped_or_old_strips",
            status_code="STOPPED",
            status_label="Stopped — return to pharmacy",
            plain_note=(
                "Stopped on 12 May 2026 because it was likely causing swelling in both ankles. "
                "Replaced by Losartan 50 mg."
            ),
            action_label="Do not take — return unused strip to pharmacy",
            citations=[
                _doc_citation(
                    conn,
                    5,
                    _latest_quote(conn, 5, "Amlodipine", "Amlodipine — Stopped: Do not take"),
                )
            ],
        ),
        MedicineStripItem(
            medicine_name="Atorvastatin",
            dose="10 mg",
            frequency="Once daily",
            timing_note="Replaced 10 Nov 2026",
            group="stopped_or_old_strips",
            status_code="SUPERSEDED",
            status_label="Old strength — return to pharmacy",
            plain_note=(
                "Your previous cholesterol strength. Dr. A. Sample increased Atorvastatin to "
                "20 mg at night on 10 November 2026."
            ),
            action_label="Old strip — set aside and return to pharmacy",
            citations=[
                _doc_citation(
                    conn,
                    3,
                    _latest_quote(
                        conn, 3, "Atorvastatin", "Atorvastatin 10 mg Once daily — At night"
                    ),
                ),
                _doc_citation(
                    conn,
                    10,
                    _latest_quote(
                        conn,
                        10,
                        "Atorvastatin",
                        "Atorvastatin increased to 20 mg once daily, at night.",
                    ),
                ),
            ],
        ),
        MedicineStripItem(
            medicine_name="Azithromycin",
            dose="500 mg",
            frequency="Once daily",
            timing_note="3-day course finished ~22 Jul 2026",
            group="stopped_or_old_strips",
            status_code="COMPLETED_SHORT_COURSE",
            status_label="Course finished",
            plain_note=(
                "Short antibiotic course given when leaving hospital on 19 July 2026 for your "
                "chest infection ('For 3 days, then stop')."
            ),
            action_label="Finished — return any leftover tablets to pharmacy",
            citations=[
                _doc_citation(
                    conn,
                    7,
                    _latest_quote(
                        conn,
                        7,
                        "Azithromycin",
                        "Azithromycin 500 mg Once daily — For 3 days, then stop",
                    ),
                )
            ],
        ),
        MedicineStripItem(
            medicine_name="Metformin",
            dose="500 mg",
            frequency="Twice daily",
            timing_note="Old or conflicting strength",
            group="stopped_or_old_strips",
            status_code="HOLD_TO_CONFIRM",
            status_label="Hold to confirm at visit",
            plain_note=(
                "Do not guess or mix 500 mg and 1000 mg strips. Keep any Metformin 500 mg strip "
                "separate and bring it to Dr. A. Sample at your next visit to confirm your exact dose."
            ),
            action_label="Bring to your next visit before discarding",
            citations=[
                _doc_citation(
                    conn,
                    5,
                    _latest_quote(
                        conn,
                        5,
                        "Metformin",
                        "Metformin — Increased: 1000 mg twice daily, with meals",
                    ),
                ),
                _doc_citation(
                    conn,
                    7,
                    _latest_quote(
                        conn,
                        7,
                        "Metformin",
                        "Metformin 500 mg twice daily",
                    ),
                ),
            ],
        ),
    ]

    inpatient_history = [
        MedicineStripItem(
            medicine_name="IV antibiotic (unnamed, non-penicillin)",
            dose="Hospital drip",
            frequency="17–19 Jul 2026",
            timing_note="Hospital-only course",
            group="inpatient_history",
            status_code="INPATIENT_COMPLETED",
            status_label="Hospital-only record",
            plain_note=(
                "Given through a drip during your July 2026 chest infection stay. The hospital "
                "explicitly chose it with your Penicillin allergy in mind. Not a home strip."
            ),
            action_label="No home strip needed — recorded for your safety history",
            citations=[
                _doc_citation(
                    conn,
                    7,
                    _latest_quote(
                        conn,
                        7,
                        "IV antibiotic",
                        "She was given an antibiotic through a drip, chosen with her penicillin allergy in mind, and fluids.",
                    ),
                )
            ],
        )
    ]

    vaccine_rows = conn.execute(
        """
        SELECT p.*, d.title AS doc_title, d.doc_date, d.provenance_lane
        FROM preventive_items p
        JOIN documents d ON d.id = p.source_doc_id
        WHERE p.item_key IN ('flu_vaccine', 'pneumonia_vaccine')
        ORDER BY p.item_key ASC
        """
    ).fetchall()
    vaccines = [
        VaccineInfo(
            item_key=str(row["item_key"]),
            label=str(row["label"]),
            last_done_date=row["last_done_date"],
            next_due_date=row["next_due_date"],
            status=str(row["status"]),
            details=str(row["details"]),
            citation=ProvenanceCitation(
                lane=row["provenance_lane"],
                doc_id=int(row["source_doc_id"]),
                doc_title=str(row["doc_title"]),
                doc_date=str(row["doc_date"]),
                quote=str(row["source_quote"]),
            ),
        )
        for row in vaccine_rows
    ]

    return MedicineSummaryResponse(
        reference_date=reference_date.isoformat(),
        active_confirmed=active_confirmed,
        needs_doctor_confirmation=needs_doctor_confirmation,
        stopped_or_old_strips=stopped_or_old_strips,
        inpatient_history=inpatient_history,
        vaccines=vaccines,
        events=events,
    )
