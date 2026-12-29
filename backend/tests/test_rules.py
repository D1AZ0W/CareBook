import json
from datetime import date

from app.rules.conflicts import evaluate_conflicts
from app.rules.medicines import reconcile_medicines
from app.rules.trends import compute_trends


def _insert_history(
    conn,
    category: str,
    label: str,
    structured: dict | None = None,
    notes: str = "",
) -> int:
    cur = conn.execute(
        """
        INSERT INTO patient_history_items (
            category, label, structured_json, notes, is_active,
            recorded_date, created_at, updated_at
        ) VALUES (?, ?, ?, ?, 1, '2026-12-28', '2026-12-28T00:00:00+00:00', '2026-12-28T00:00:00+00:00')
        """,
        (category, label, json.dumps(structured or {}), notes),
    )
    conn.commit()
    return int(cur.lastrowid)


def test_medicine_strip_reconciliation(seeded_conn) -> None:
    summary = reconcile_medicines(seeded_conn, date(2026, 12, 28))

    active_names = {m.medicine_name for m in summary.active_confirmed}
    assert active_names == {"Losartan", "Atorvastatin"}

    confirm_names = {m.medicine_name for m in summary.needs_doctor_confirmation}
    assert confirm_names == {"Metformin"}
    met = summary.needs_doctor_confirmation[0]
    assert met.status_code == "ACTIVE_NEEDS_CONFIRMATION"
    assert "cannot tell you which dose" in met.plain_note.lower()
    assert {c.doc_id for c in met.citations} == {5, 7, 10}

    stopped_pairs = {(m.medicine_name, m.dose) for m in summary.stopped_or_old_strips}
    assert stopped_pairs == {
        ("Amlodipine", "5 mg"),
        ("Atorvastatin", "10 mg"),
        ("Azithromycin", "500 mg"),
    }
    assert ("Metformin", "500 mg") not in stopped_pairs

    assert len(summary.inpatient_history) == 1
    assert "non-penicillin" in summary.inpatient_history[0].medicine_name.lower()


def test_all_lab_and_vital_trajectories(seeded_conn) -> None:
    trends = compute_trends(seeded_conn, date(2026, 12, 28))
    by_key = {m.metric_key: m for m in trends.metrics}

    assert by_key["hba1c"].first_value == "8.1"
    assert by_key["hba1c"].latest_value == "6.8"
    assert by_key["hba1c"].absolute_delta == -1.3
    assert by_key["hba1c"].direction == "improving"
    assert by_key["hba1c"].includes_embedded_visit_note is True
    assert len(by_key["hba1c"].points) == 3

    assert by_key["fasting_glucose"].first_value == "162"
    assert by_key["fasting_glucose"].latest_value == "131"
    assert by_key["fasting_glucose"].direction == "improving"
    assert len(by_key["fasting_glucose"].inpatient_notes) == 1

    assert by_key["bp"].first_value == "148/92"
    assert by_key["bp"].latest_value == "126/78"
    assert by_key["bp"].absolute_delta == -22.0
    assert by_key["bp"].secondary_delta == -14.0
    assert by_key["bp"].direction == "improving"
    assert len(by_key["bp"].inpatient_notes) == 2

    assert by_key["weight_kg"].first_value == "71"
    assert by_key["weight_kg"].latest_value == "67"
    assert by_key["weight_kg"].absolute_delta == -4.0

    assert by_key["ldl"].first_value == "148"
    assert by_key["ldl"].latest_value == "109"
    assert by_key["ldl"].includes_embedded_visit_note is True

    assert by_key["total_cholesterol"].first_value == "232"
    assert by_key["total_cholesterol"].latest_value == "190"

    assert by_key["creatinine"].latest_value == "0.8"
    assert by_key["creatinine"].direction == "stable"
    assert by_key["creatinine"].includes_embedded_visit_note is True
    assert len(by_key["creatinine"].inpatient_notes) == 2

    assert by_key["potassium"].first_value == "4.2"
    assert by_key["potassium"].latest_value == "4.4"
    assert by_key["potassium"].direction == "stable"
    assert by_key["potassium"].includes_embedded_visit_note is True


def test_default_demo_conflicts_surface_metformin_and_prep(seeded_conn) -> None:
    conflicts = evaluate_conflicts(seeded_conn, date(2026, 12, 28), date(2027, 2, 9))
    codes = {c.rule_code for c in conflicts.items}
    assert "DOC_METFORMIN_DOSE_CONFLICT" in codes
    assert "HIST_METFORMIN_500MG_DISCREPANCY" in codes
    assert "DOC_DISCHARGE_OMITTED_CHOLESTEROL" in codes
    assert "PREP_FEB9_COUNTDOWN_AND_FASTING" in codes
    assert "PREP_PNEUMONIA_VACCINE_PENDING" in codes
    assert "PREP_ANNUAL_URINE_ACR_DUE" in codes
    assert conflicts.urgent_count == 0


def test_stopped_and_superseded_strip_conflicts(seeded_conn) -> None:
    _insert_history(
        seeded_conn, "medicine", "Amlodipine 5 mg", {"medicine_name": "Amlodipine", "dose_mg": 5}
    )
    _insert_history(
        seeded_conn,
        "medicine",
        "Azithromycin 500 mg",
        {"medicine_name": "Azithromycin", "dose_mg": 500},
    )
    _insert_history(
        seeded_conn,
        "medicine",
        "Atorvastatin 10 mg",
        {"medicine_name": "Atorvastatin", "dose_mg": 10},
    )

    conflicts = evaluate_conflicts(seeded_conn, date(2026, 12, 28), date(2027, 2, 9))
    codes = {c.rule_code for c in conflicts.items}
    assert "HIST_STOPPED_MED_ACTIVE" in codes
    assert "HIST_COMPLETED_SHORT_COURSE_ACTIVE" in codes
    assert "HIST_SUPERSEDED_ATORVASTATIN_10MG" in codes


def test_penicillin_exposure_and_allergy_gap(seeded_conn) -> None:
    _insert_history(
        seeded_conn,
        "medicine",
        "Amoxicillin 500 mg",
        {"medicine_name": "Amoxicillin", "dose_mg": 500},
    )
    seeded_conn.execute("UPDATE patient_history_items SET is_active = 0 WHERE category = 'allergy'")
    seeded_conn.commit()

    conflicts = evaluate_conflicts(seeded_conn, date(2026, 12, 28), date(2027, 2, 9))
    by_code = {c.rule_code: c for c in conflicts.items}
    assert by_code["HIST_PENICILLIN_EXPOSURE"].severity == "urgent"
    assert by_code["HIST_PENICILLIN_ALLERGY_GAP"].severity == "amber"
    # Urgent items must sort before amber/info
    assert conflicts.items[0].severity == "urgent"


def test_symptom_safety_watches_and_leaflet_disclaimer(seeded_conn) -> None:
    _insert_history(seeded_conn, "symptom", "Unexplained muscle pain in thighs")
    _insert_history(seeded_conn, "symptom", "One leg painful and more swollen")
    _insert_history(seeded_conn, "symptom", "Trouble breathing and returning fever")
    _insert_history(seeded_conn, "symptom", "New flashes of light")
    _insert_history(seeded_conn, "symptom", "Non-healing cut on foot")

    conflicts = evaluate_conflicts(seeded_conn, date(2026, 12, 28), date(2027, 2, 9))
    by_code = {c.rule_code: c for c in conflicts.items}

    assert "HIST_STATIN_MUSCLE_SYMPTOM" in by_code
    assert by_code["HIST_SYMPTOM_UNILATERAL_LEG_SWELLING"].severity == "urgent"
    assert by_code["HIST_SYMPTOM_URGENT_CHEST_RETURN"].severity == "urgent"
    assert by_code["HIST_SYMPTOM_VISION_RED_FLAG"].severity == "urgent"

    foot_conflict = by_code["HIST_SYMPTOM_FOOT_WOUND"]
    leaflet_cites = [c for c in foot_conflict.citations if c.lane == "general_leaflet"]
    assert len(leaflet_cites) == 1
    assert "dr. a. sample" in (leaflet_cites[0].disclaimer or "").lower()
    assert "come first" in (leaflet_cites[0].disclaimer or "").lower()


def test_home_bp_watch_and_reference_date_shift(seeded_conn) -> None:
    _insert_history(seeded_conn, "bp_reading", "Home BP 152/96", {"systolic": 152, "diastolic": 96})
    conflicts_high = evaluate_conflicts(seeded_conn, date(2027, 1, 7), date(2027, 2, 9))
    by_code = {c.rule_code: c for c in conflicts_high.items}
    assert "HIST_BP_TREND_WATCH" in by_code
    assert "33 days away" in by_code["PREP_FEB9_COUNTDOWN_AND_FASTING"].title

    # Also test newest BP wins and malformed structured_data is skipped safely
    seeded_conn.execute("DELETE FROM patient_history_items WHERE category = 'bp_reading'")
    _insert_history(seeded_conn, "bp_reading", "Home BP 148/92", {"systolic": 148, "diastolic": 92})
    _insert_history(seeded_conn, "bp_reading", "Home BP 86/52", {"systolic": 86, "diastolic": 52})
    _insert_history(
        seeded_conn,
        "bp_reading",
        "Bad BP entry",
        {"systolic": "bad", "diastolic": "bad"},
    )
    conflicts_low = evaluate_conflicts(seeded_conn, date(2026, 12, 28), date(2027, 2, 9))
    bp_item = next(c for c in conflicts_low.items if c.rule_code == "HIST_BP_TREND_WATCH")
    assert "86/52" in bp_item.title
    assert "low" in bp_item.title.lower()

    # Documented warning signs, home BP, recorded_date citation, inpatient BP diastolic, clean mmHg
    _insert_history(
        seeded_conn,
        "symptom",
        "Difficulty breathing and sudden loss of vision",
        {},
    )
    _insert_history(
        seeded_conn, "bp_reading", "Home BP 185/120", {"systolic": 185, "diastolic": 120}
    )
    urgent_conflicts = evaluate_conflicts(seeded_conn, date(2026, 12, 28), date(2027, 2, 9))
    urgent_by_code = {c.rule_code: c for c in urgent_conflicts.items}
    assert urgent_by_code["HIST_SYMPTOM_URGENT_CHEST_RETURN"].severity == "urgent"
    assert urgent_by_code["HIST_SYMPTOM_VISION_RED_FLAG"].severity == "urgent"
    assert urgent_by_code["HIST_BP_TREND_WATCH"].severity == "amber"
    assert urgent_by_code["HIST_METFORMIN_500MG_DISCREPANCY"].citations[0].doc_date == "2026-12-28"

    from app.rules.trends import compute_trends

    bp_trend = next(
        m for m in compute_trends(seeded_conn, date(2026, 12, 28)).metrics if m.metric_key == "bp"
    )
    assert [n.value_text for n in bp_trend.inpatient_notes] == ["118/74", "128/80"]


def test_conflict_citations_share_one_document_lookup(seeded_conn):
    statements = []
    seeded_conn.set_trace_callback(statements.append)
    evaluate_conflicts(seeded_conn, date(2026, 12, 28), date(2027, 2, 9))
    seeded_conn.set_trace_callback(None)
    assert sum("FROM documents" in sql for sql in statements) == 1
