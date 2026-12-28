from app.db import sanitize_fts5_query
from app.ingest.seed import ingest_documents


def test_ingests_all_10_pdfs_and_distinguishes_leaflet(seeded_conn) -> None:
    rows = seeded_conn.execute(
        "SELECT doc_number, provenance_lane, is_general_info, doc_type FROM documents ORDER BY doc_number"
    ).fetchall()
    assert len(rows) == 10

    leaflets = [r for r in rows if r["is_general_info"] == 1]
    assert len(leaflets) == 1
    assert leaflets[0]["doc_number"] == 4
    assert leaflets[0]["provenance_lane"] == "general_leaflet"
    assert leaflets[0]["doc_type"] == "leaflet"

    records = [r for r in rows if r["provenance_lane"] == "medical_record"]
    assert len(records) == 9


def test_ingestion_is_idempotent(seeded_conn, test_settings) -> None:
    before_chunks = seeded_conn.execute("SELECT COUNT(*) FROM document_chunks").fetchone()[0]
    before_fts = seeded_conn.execute("SELECT COUNT(*) FROM document_chunks_fts").fetchone()[0]
    before_obs = seeded_conn.execute("SELECT COUNT(*) FROM clinical_observations").fetchone()[0]
    before_meds = seeded_conn.execute("SELECT COUNT(*) FROM medication_events").fetchone()[0]

    second = ingest_documents(seeded_conn, test_settings, force=False)
    assert second.skipped is True
    assert second.documents_count == 10
    assert second.chunks_count == before_chunks
    assert second.fts_count == before_fts
    assert second.observations_count == before_obs
    assert second.medication_events_count == before_meds


def test_fts5_search_and_query_sanitization(seeded_conn) -> None:
    for term, expected_doc in (
        ("Metformin", 5),
        ("Penicillin", 1),
        ("Azithromycin", 7),
        ("pneumonia", 9),
        ("109", 10),
    ):
        q = sanitize_fts5_query(term)
        doc_ids = {
            int(r["document_id"])
            for r in seeded_conn.execute(
                "SELECT document_id FROM document_chunks_fts WHERE document_chunks_fts MATCH ?",
                (q,),
            ).fetchall()
        }
        assert expected_doc in doc_ids, (
            f"Expected doc {expected_doc} for term '{term}', got {doc_ids}"
        )

    # Malformed FTS5 syntax should never crash or raise OperationalError
    weird = sanitize_fts5_query('unbalanced "quote * : NOT OR NEAR (test-1)')
    assert weird
    seeded_conn.execute(
        "SELECT document_id FROM document_chunks_fts WHERE document_chunks_fts MATCH ?",
        (weird,),
    ).fetchall()
    assert sanitize_fts5_query("!!! --- ***") == ""


def test_embedded_november_labs_extracted_from_visit_note(seeded_conn) -> None:
    rows = seeded_conn.execute(
        """
        SELECT metric_key, value_num, is_embedded_in_note
        FROM clinical_observations
        WHERE document_id = 10 AND context = 'outpatient'
        """
    ).fetchall()
    obs = {str(r["metric_key"]): (r["value_num"], bool(r["is_embedded_in_note"])) for r in rows}

    assert obs["hba1c"] == (6.8, True)
    assert obs["ldl"] == (109.0, True)
    assert obs["creatinine"] == (0.8, True)
    assert obs["potassium"] == (4.4, True)
    assert obs["bp_systolic"] == (126.0, False)
    assert obs["bp_diastolic"] == (78.0, False)
    assert obs["weight_kg"] == (67.0, False)


def test_all_six_medicines_allergies_and_followups(seeded_conn) -> None:
    med_names = {
        str(r["medicine_name"])
        for r in seeded_conn.execute(
            "SELECT DISTINCT medicine_name FROM medication_events"
        ).fetchall()
    }
    assert {
        "Metformin",
        "Amlodipine",
        "Atorvastatin",
        "Losartan",
        "Azithromycin",
        "IV antibiotic (unnamed, non-penicillin)",
    }.issubset(med_names)

    # Doc 07 Metformin must be recorded as unverified hospital recall
    doc7_met = seeded_conn.execute(
        """
        SELECT dose, action, authority FROM medication_events
        WHERE document_id = 7 AND lower(medicine_name) = 'metformin'
        """
    ).fetchone()
    assert doc7_met["dose"] == "500 mg"
    assert doc7_met["action"] == "unverified_recall"
    assert doc7_met["authority"] == "hospital_unverified"

    # Penicillin allergy across 6 clinical documents
    allergy_docs = {
        int(r["document_id"])
        for r in seeded_conn.execute(
            "SELECT document_id FROM allergies WHERE lower(allergen) = 'penicillin'"
        ).fetchall()
    }
    assert allergy_docs == {1, 3, 5, 7, 9, 10}

    # Preventive & follow-up actions
    prev_keys = {
        str(r["item_key"])
        for r in seeded_conn.execute("SELECT item_key FROM preventive_items").fetchall()
    }
    assert {"eye_screening", "flu_vaccine", "pneumonia_vaccine", "urine_acr", "foot_exam"}.issubset(
        prev_keys
    )
    followup_count = seeded_conn.execute("SELECT COUNT(*) FROM followup_actions").fetchone()[0]
    assert followup_count == 5
