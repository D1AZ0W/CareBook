import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime

from app.config import Settings
from app.ingest.parsers import parse_document
from app.ingest.pdf_loader import load_all_pdfs
from app.ingest.summaries import build_plain_summary


@dataclass(slots=True)
class IngestResult:
    skipped: bool
    documents_count: int
    chunks_count: int
    fts_count: int
    observations_count: int
    medication_events_count: int
    allergies_count: int


def _utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def ingest_documents(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    force: bool = False,
) -> IngestResult:
    pdf_paths = sorted(settings.documents_dir.glob("*.pdf"))
    if len(pdf_paths) != 10:
        raise ValueError(f"Expected 10 PDFs in {settings.documents_dir}, found {len(pdf_paths)}")

    # Hash raw PDF bytes before calling PyMuPDF table extraction so idempotent startups stay instant.
    expected_map: dict[int, str] = {}
    for path in pdf_paths:
        match = re.match(r"^(\d+)_", path.name)
        if not match:
            raise ValueError(f"Unexpected PDF filename format: {path.name}")
        expected_map[int(match.group(1))] = hashlib.sha256(path.read_bytes()).hexdigest()

    existing_rows = conn.execute(
        "SELECT doc_number, sha256 FROM documents ORDER BY doc_number"
    ).fetchall()
    existing_map = {int(row["doc_number"]): str(row["sha256"]) for row in existing_rows}

    if not force and existing_map == expected_map and len(existing_map) == 10:
        return IngestResult(
            skipped=True,
            documents_count=conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0],
            chunks_count=conn.execute("SELECT COUNT(*) FROM document_chunks").fetchone()[0],
            fts_count=conn.execute("SELECT COUNT(*) FROM document_chunks_fts").fetchone()[0],
            observations_count=conn.execute(
                "SELECT COUNT(*) FROM clinical_observations"
            ).fetchone()[0],
            medication_events_count=conn.execute(
                "SELECT COUNT(*) FROM medication_events"
            ).fetchone()[0],
            allergies_count=conn.execute("SELECT COUNT(*) FROM allergies").fetchone()[0],
        )

    pdfs = load_all_pdfs(settings.documents_dir)
    parsed_docs = [parse_document(pdf, settings.reference_date) for pdf in pdfs]
    parsed_docs.sort(key=lambda d: d.doc_number)

    now = _utc_now()
    with conn:
        # Clear only Lane 1 tables; never touch Lane 2 patient history/questions.
        conn.execute("DELETE FROM document_chunks_fts")
        conn.execute("DELETE FROM document_chunks")
        conn.execute("DELETE FROM clinical_observations")
        conn.execute("DELETE FROM medication_events")
        conn.execute("DELETE FROM allergies")
        conn.execute("DELETE FROM clinical_timeline_events")
        conn.execute("DELETE FROM preventive_items")
        conn.execute("DELETE FROM followup_actions")
        conn.execute("DELETE FROM documents")

        for doc in parsed_docs:
            summary = build_plain_summary(doc)
            conn.execute(
                """
                INSERT INTO documents (
                    id, doc_number, filename, title, doc_type, doc_date,
                    provenance_lane, is_general_info, clinician, facility,
                    raw_text, plain_summary_json, sha256, ingested_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc.doc_number,
                    doc.doc_number,
                    doc.filename,
                    doc.title,
                    doc.doc_type,
                    doc.doc_date,
                    doc.provenance_lane,
                    1 if doc.is_general_info else 0,
                    doc.clinician,
                    doc.facility,
                    doc.raw_text,
                    summary.model_dump_json(),
                    doc.sha256,
                    now,
                ),
            )

            for chunk in doc.chunks:
                cur = conn.execute(
                    """
                    INSERT INTO document_chunks (
                        document_id, page_number, section_title, content, chunk_order
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        doc.doc_number,
                        chunk.page_number,
                        chunk.section_title,
                        chunk.content,
                        chunk.chunk_order,
                    ),
                )
                chunk_id = int(cur.lastrowid)
                conn.execute(
                    """
                    INSERT INTO document_chunks_fts (
                        section_title, content, document_id, chunk_id
                    ) VALUES (?, ?, ?, ?)
                    """,
                    (chunk.section_title, chunk.content, doc.doc_number, chunk_id),
                )

            for obs in doc.observations:
                conn.execute(
                    """
                    INSERT INTO clinical_observations (
                        document_id, observed_date, metric_key, metric_label,
                        value_num, value_text, unit, flag, reference_range,
                        is_embedded_in_note, context, source_quote
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        doc.doc_number,
                        obs.observed_date,
                        obs.metric_key,
                        obs.metric_label,
                        obs.value_num,
                        obs.value_text,
                        obs.unit,
                        obs.flag,
                        obs.reference_range,
                        1 if obs.is_embedded_in_note else 0,
                        obs.context,
                        obs.source_quote,
                    ),
                )

            for med in doc.medication_events:
                conn.execute(
                    """
                    INSERT INTO medication_events (
                        document_id, event_date, medicine_name, dose,
                        frequency, timing_note, action, authority, source_quote
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        doc.doc_number,
                        med.event_date,
                        med.medicine_name,
                        med.dose,
                        med.frequency,
                        med.timing_note,
                        med.action,
                        med.authority,
                        med.source_quote,
                    ),
                )

            for allergy in doc.allergies:
                conn.execute(
                    """
                    INSERT INTO allergies (
                        document_id, allergen, reaction, notes, source_quote
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        doc.doc_number,
                        allergy.allergen,
                        allergy.reaction,
                        allergy.notes,
                        allergy.source_quote,
                    ),
                )

            for event in doc.timeline_events:
                conn.execute(
                    """
                    INSERT INTO clinical_timeline_events (
                        document_id, event_date, chapter_title, headline,
                        plain_detail, mood, source_quote
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        doc.doc_number,
                        event.event_date,
                        event.chapter_title,
                        event.headline,
                        event.plain_detail,
                        event.mood,
                        event.source_quote,
                    ),
                )

            for item in doc.preventive_items:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO preventive_items (
                        item_key, label, last_done_date, next_due_date,
                        status, details, source_doc_id, source_quote
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item.item_key,
                        item.label,
                        item.last_done_date,
                        item.next_due_date,
                        item.status,
                        item.details,
                        doc.doc_number,
                        item.source_quote,
                    ),
                )

            for action in doc.followup_actions:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO followup_actions (
                        action_key, document_id, target_date, category,
                        title, details, source_quote
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        action.action_key,
                        doc.doc_number,
                        action.target_date,
                        action.category,
                        action.title,
                        action.details,
                        action.source_quote,
                    ),
                )

    return IngestResult(
        skipped=False,
        documents_count=conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0],
        chunks_count=conn.execute("SELECT COUNT(*) FROM document_chunks").fetchone()[0],
        fts_count=conn.execute("SELECT COUNT(*) FROM document_chunks_fts").fetchone()[0],
        observations_count=conn.execute("SELECT COUNT(*) FROM clinical_observations").fetchone()[0],
        medication_events_count=conn.execute("SELECT COUNT(*) FROM medication_events").fetchone()[
            0
        ],
        allergies_count=conn.execute("SELECT COUNT(*) FROM allergies").fetchone()[0],
    )


def _insert_default_appointment(
    conn: sqlite3.Connection,
    settings: Settings,
    now: str,
) -> int:
    followup_iso = settings.followup_date.isoformat()
    cur = conn.execute(
        """
        INSERT INTO appointments (
            title, appointment_date, location, notes, fasting_required,
            source_type, source_doc_id, original_doc_date, is_primary,
            status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, 1, 'document', 10, ?, 1, 'upcoming', ?, ?)
        """,
        (
            "General Medicine Follow-Up — Dr. A. Sample",
            followup_iso,
            "Sample Valley Clinic",
            (
                "Fasting blood test (do not eat for 8 hours; water allowed). "
                "Bring all current medicine strips; discuss pneumonia vaccine."
            ),
            followup_iso,
            now,
            now,
        ),
    )
    return int(cur.lastrowid)


def ensure_default_appointment(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    now: str | None = None,
) -> None:
    """Backfill the Document 10 visit and scope existing prep rows on upgrade."""
    ts = now or _utc_now()
    with conn:
        count = int(conn.execute("SELECT COUNT(*) FROM appointments").fetchone()[0])
        if count == 0:
            primary_id = _insert_default_appointment(conn, settings, ts)
        else:
            row = conn.execute(
                "SELECT id FROM appointments WHERE source_type = 'document' ORDER BY id ASC LIMIT 1"
            ).fetchone()
            primary_id = int(row["id"]) if row else None
        if primary_id is not None:
            conn.execute(
                "UPDATE prep_checklist_items SET appointment_id = ? WHERE appointment_id IS NULL",
                (primary_id,),
            )
            conn.execute(
                "UPDATE doctor_questions SET appointment_id = ? WHERE appointment_id IS NULL",
                (primary_id,),
            )
        conn.execute(
            "UPDATE prep_checklist_items SET label = ? WHERE item_key = 'fasting_8hr'",
            ("Do not eat for 8 hours before the fasting blood test (water is allowed)",),
        )


def seed_lane2_demo(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    force_reset: bool = False,
) -> bool:
    """Seed realistic Dec 28, 2026 Maya My History state into Lane 2."""
    # Ensure existing populated DBs receive the seeded Document 10 visit on startup.
    if not force_reset:
        ensure_default_appointment(conn, settings)
    existing_count = conn.execute("SELECT COUNT(*) FROM patient_history_items").fetchone()[0]
    if existing_count > 0 and not force_reset:
        return False

    now = _utc_now()
    ref_iso = settings.reference_date.isoformat()

    history_rows = [
        (
            "allergy",
            "Penicillin",
            {"reaction": "skin rash"},
            "Causes a skin rash — always mention before antibiotics.",
            1,
            "2026-02-10",
        ),
        (
            "family_history",
            "Mother — Type 2 diabetes",
            {"relation": "mother", "condition": "type 2 diabetes"},
            "",
            1,
            "2026-02-10",
        ),
        (
            "family_history",
            "Father — High blood pressure",
            {"relation": "father", "condition": "high blood pressure"},
            "",
            1,
            "2026-02-10",
        ),
        (
            "condition",
            "Type 2 diabetes",
            {"diagnosed_date": "2026-02-10"},
            "Managed with meals, daily walks, and regular tablets.",
            1,
            "2026-02-10",
        ),
        (
            "condition",
            "High blood pressure",
            {"diagnosed_date": "2026-02-10"},
            "Switched from Amlodipine to Losartan in May 2026.",
            1,
            "2026-02-10",
        ),
        (
            "condition",
            "High cholesterol",
            {"diagnosed_date": "2026-02-24"},
            "LDL improved from 148 to 109 mg/dL; Atorvastatin raised to 20 mg in November.",
            1,
            "2026-02-24",
        ),
        (
            "past_illness",
            "Chest infection (July 2026 — recovered)",
            {"hospitalized": True, "dates": "2026-07-17 to 2026-07-19"},
            "Fully recovered; no lingering cough or breathlessness.",
            1,
            "2026-07-19",
        ),
        (
            "habit",
            "Tea shop owner — tea with zero sugar",
            {"tea_cups_per_day": 2, "sugar_free": True},
            "On feet most of the day running the tea shop. Down from 6–8 sweet teas/day.",
            1,
            "2026-11-10",
        ),
        (
            "habit",
            "Daily walking (~30 minutes most days)",
            {"walk_minutes": 30},
            "Built up steadily from 20-minute morning walks in May.",
            1,
            "2026-11-10",
        ),
        (
            "medicine",
            "Losartan 50 mg",
            {
                "medicine_name": "Losartan",
                "dose_mg": 50,
                "frequency": "once daily",
                "timing": "morning",
            },
            "Current strip for blood pressure.",
            1,
            ref_iso,
        ),
        (
            "medicine",
            "Atorvastatin 20 mg",
            {
                "medicine_name": "Atorvastatin",
                "dose_mg": 20,
                "frequency": "once daily",
                "timing": "night",
            },
            "New higher-strength strip started after 10 Nov visit.",
            1,
            ref_iso,
        ),
        (
            "medicine",
            "Metformin 500 mg",
            {
                "medicine_name": "Metformin",
                "dose_mg": 500,
                "frequency": "twice daily",
                "timing": "with meals",
            },
            "Strip still in my drawer; discharge summary also wrote 500 mg twice daily.",
            1,
            ref_iso,
        ),
    ]

    checklist_rows = [
        (
            "fasting_8hr",
            "Do not eat for 8 hours before the fasting blood test (water is allowed)",
            "fasting",
            10,
            "Next visit 2027-02-09, with a fasting blood test. Do not eat for 8 hours before the test. Water is allowed.",
            0,
        ),
        (
            "bring_current_strips",
            "Pack all medicine strips you are currently taking (including Metformin strips)",
            "strips",
            10,
            "Bring all current medicines to the next visit.",
            0,
        ),
        (
            "return_old_strips",
            "Return old/unused strips to the pharmacy (Amlodipine 5 mg, Atorvastatin 10 mg, Azithromycin)",
            "strips",
            10,
            "Return old and unused medicine strips to the pharmacy.",
            0,
        ),
        (
            "discuss_vaccines_and_urine",
            "Ask about the pneumonia vaccine and whether a yearly urine kidney test (ACR) is due",
            "discuss",
            9,
            "Pneumonia vaccine was mentioned but not given. To be discussed with her doctor.",
            0,
        ),
    ]

    question_rows = [
        (
            "Can you confirm my exact Metformin dose? My May clinic note says 1000 mg twice daily, but my July hospital summary wrote 500 mg twice daily.",
            "Hospital discharge summary relied on unverified recall; November note referred back to May doses without printing the number.",
            "medical_record",
            7,
            "DOC_METFORMIN_DOSE_CONFLICT",
            "Regular medicines (as told by the patient, not checked against records): Metformin 500 mg twice daily",
            0,
        ),
        (
            "Should I get the pneumonia vaccine at this visit?",
            "Mentioned in September vaccination record and deferred to the 9 February visit.",
            "medical_record",
            9,
            "PREP_PNEUMONIA_VACCINE_PENDING",
            "Pneumonia vaccine was mentioned but not given. To be discussed with her doctor.",
            0,
        ),
    ]

    with conn:
        conn.execute("DELETE FROM patient_history_items")
        conn.execute("DELETE FROM doctor_questions")
        conn.execute("DELETE FROM prep_checklist_items")
        conn.execute("DELETE FROM chat_messages")
        conn.execute("DELETE FROM daughter_update_drafts")
        conn.execute("DELETE FROM appointments")
        conn.execute("DELETE FROM demo_settings")
        primary_appt_id = _insert_default_appointment(conn, settings, now)

        for category, label, structured, notes, is_active, recorded_date in history_rows:
            conn.execute(
                """
                INSERT INTO patient_history_items (
                    category, label, structured_json, notes, is_active,
                    recorded_date, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    category,
                    label,
                    json.dumps(structured),
                    notes,
                    is_active,
                    recorded_date,
                    now,
                    now,
                ),
            )

        for item_key, label, category, doc_id, quote, is_completed in checklist_rows:
            conn.execute(
                """
                INSERT INTO prep_checklist_items (
                    appointment_id, item_key, label, category, source_doc_id, source_quote,
                    is_completed, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (primary_appt_id, item_key, label, category, doc_id, quote, is_completed, now),
            )

        for q_text, reason, lane, doc_id, rule_code, quote, is_checked in question_rows:
            conn.execute(
                """
                INSERT INTO doctor_questions (
                    appointment_id, question_text, reason_text, source_lane, source_doc_id,
                    source_rule_code, source_quote, is_checked, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    primary_appt_id,
                    q_text,
                    reason,
                    lane,
                    doc_id,
                    rule_code,
                    quote,
                    is_checked,
                    now,
                    now,
                ),
            )

    return True
