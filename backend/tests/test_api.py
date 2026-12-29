def test_health_story_trends_medicines_and_documents(client) -> None:
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    h = health.json()
    assert h["documents_count"] == 10
    assert h["reference_date"] == "2026-12-28"
    assert h["chunks_count"] == h["fts_count"]

    story = client.get("/api/v1/story").json()
    assert story["days_until_visit"] == 43
    assert story["patient"]["patient_no"] == "SV-0001"
    assert story["patient"]["allergy_doc_count"] == 6
    assert len(story["timeline"]) == 10
    assert len(story["headline_metrics"]) == 4

    assert client.get("/api/v1/trends").json() == client.get("/api/v1/progress").json()
    assert client.get("/api/v1/medicines/summary").json() == client.get("/api/v1/medicines").json()

    docs = client.get("/api/v1/documents").json()
    assert docs["total"] == 10

    leaflet_only = client.get("/api/v1/documents?provenance_lane=general_leaflet").json()
    assert leaflet_only["total"] == 1
    assert leaflet_only["items"][0]["doc_number"] == 4
    assert leaflet_only["items"][0]["plain_summary"]["disclaimer"] is not None

    search = client.get("/api/v1/documents?q=azithromycin").json()
    assert search["total"] >= 1
    assert search["items"][0]["doc_number"] == 7
    assert search["items"][0]["match_snippet"]

    doc10 = client.get("/api/v1/documents/10").json()
    assert any(o["metric_key"] == "hba1c" and o["value_num"] == 6.8 for o in doc10["observations"])
    assert client.get("/api/v1/documents/999").status_code == 404


def test_history_crud_updates_conflicts_live_and_demo_reset(client) -> None:
    initial = client.get("/api/v1/history").json()
    assert len(initial["items"]) >= 10
    assert "DOC_METFORMIN_DOSE_CONFLICT" in {c["rule_code"] for c in initial["conflicts"]["items"]}

    created = client.post(
        "/api/v1/history",
        json={
            "category": "medicine",
            "label": "Amlodipine 5 mg",
            "structured_data": {"medicine_name": "Amlodipine", "dose_mg": 5},
            "notes": "Found old strip",
        },
    )
    assert created.status_code == 201
    item_id = created.json()["item"]["id"]
    assert "HIST_STOPPED_MED_ACTIVE" in {
        c["rule_code"] for c in created.json()["conflicts"]["items"]
    }

    patched = client.patch(f"/api/v1/history/{item_id}", json={"is_active": False})
    assert patched.status_code == 200
    assert "HIST_STOPPED_MED_ACTIVE" not in {
        c["rule_code"] for c in patched.json()["conflicts"]["items"]
    }

    deleted = client.delete(f"/api/v1/history/{item_id}")
    assert deleted.status_code == 200
    assert client.delete(f"/api/v1/history/{item_id}").status_code == 404

    # Add extra item, then reset demo — Lane 2 resets, Lane 1 stays at 10 docs
    client.post(
        "/api/v1/history",
        json={"category": "symptom", "label": "Dizziness when standing"},
    )
    reset_resp = client.post("/api/v1/demo/reset")
    assert reset_resp.status_code == 200
    assert reset_resp.json()["reset"] is True
    assert "HIST_SYMPTOM_DIZZINESS" not in {
        c["rule_code"] for c in reset_resp.json()["conflicts"]["items"]
    }
    assert client.get("/api/v1/documents").json()["total"] == 10


def test_prep_checklist_and_doctor_questions_crud_idempotent(client) -> None:
    prep = client.get("/api/v1/prep").json()
    assert prep["days_until_visit"] == 43
    assert len(prep["checklist"]) == 4
    assert len(prep["questions"]) == 2
    assert len(prep["followup_actions"]) == 5

    checklist_id = prep["checklist"][0]["id"]
    toggled = client.patch(f"/api/v1/prep/checklist/{checklist_id}", json={"is_completed": True})
    assert toggled.status_code == 200
    assert toggled.json()["is_completed"] is True

    # Add question with source_rule_code twice — must be idempotent
    payload = {
        "question_text": "Should we repeat my Urine ACR kidney test on 9 February?",
        "reason_text": "Last done 10 Feb 2026.",
        "source_lane": "medical_record",
        "source_doc_id": 2,
        "source_rule_code": "PREP_ANNUAL_URINE_ACR_DUE",
    }
    first = client.post("/api/v1/prep/questions", json=payload)
    assert first.status_code == 201
    second = client.post("/api/v1/prep/questions", json=payload)
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]

    conflicts = client.get("/api/v1/conflicts").json()
    acr_rule = next(c for c in conflicts["items"] if c["rule_code"] == "PREP_ANNUAL_URINE_ACR_DUE")
    assert acr_rule["already_in_questions"] is True

    q_id = first.json()["id"]
    updated = client.patch(f"/api/v1/prep/questions/{q_id}", json={"is_checked": True})
    assert updated.status_code == 200
    assert updated.json()["is_checked"] is True

    assert client.delete(f"/api/v1/prep/questions/{q_id}").status_code == 200
    assert client.delete(f"/api/v1/prep/questions/{q_id}").status_code == 404


def test_appointments_crud_reschedule_and_dynamic_countdown(client) -> None:
    prep = client.get("/api/v1/prep").json()
    assert prep["days_until_visit"] == 43
    assert prep["days_until_next_visit"] == 43
    assert len(prep["appointments"]) == 1

    primary = prep["appointments"][0]
    assert primary["source_type"] == "document"
    assert primary["source_doc_id"] == 10
    assert primary["appointment_date"] == "2027-02-09"
    assert primary["original_doc_date"] == "2027-02-09"

    # Lane 1 clinic-recorded visit cannot be deleted
    assert client.delete(f"/api/v1/prep/appointments/{primary['id']}").status_code == 400

    # Rescheduling preserves original_doc_date and shifts countdown everywhere
    rescheduled = client.patch(
        f"/api/v1/prep/appointments/{primary['id']}",
        json={"appointment_date": "2027-02-20"},
    )
    assert rescheduled.status_code == 200
    assert rescheduled.json()["appointment_date"] == "2027-02-20"
    assert rescheduled.json()["source_type"] == "document"
    assert rescheduled.json()["source_doc_id"] == 10
    assert rescheduled.json()["original_doc_date"] == "2027-02-09"

    prep_after_reschedule = client.get("/api/v1/prep").json()
    story_after_reschedule = client.get("/api/v1/story").json()
    assert prep_after_reschedule["days_until_next_visit"] == 54
    assert story_after_reschedule["days_until_next_visit"] == 54
    assert story_after_reschedule["followup_date"] == "2027-02-20"

    # Adding an earlier My History visit becomes the next active countdown
    created = client.post(
        "/api/v1/prep/appointments",
        json={
            "title": "Lab check with Dr. A. Sample",
            "appointment_date": "2027-01-15",
            "location": "Sample Valley Clinic",
            "fasting_required": False,
        },
    )
    assert created.status_code == 201
    new_appt = created.json()
    assert new_appt["source_type"] == "my_history"

    prep_earlier = client.get("/api/v1/prep").json()
    story_earlier = client.get("/api/v1/story").json()
    conflicts_earlier = client.get("/api/v1/conflicts").json()
    assert prep_earlier["followup_date"] == "2027-01-15"
    assert prep_earlier["days_until_next_visit"] == 18
    assert story_earlier["followup_date"] == "2027-01-15"
    assert story_earlier["days_until_next_visit"] == 18
    assert any(
        c["rule_code"] == "PREP_FEB9_COUNTDOWN_AND_FASTING"
        and "15 January visit is 18 days away" in c["title"]
        for c in conflicts_earlier["items"]
    )

    # Deleting the user-added visit restores the rescheduled Doc 10 countdown
    assert client.delete(f"/api/v1/prep/appointments/{new_appt['id']}").status_code == 200
    assert client.get("/api/v1/prep").json()["days_until_next_visit"] == 54

    # Reset demo data restores Doc 10 to 2027-02-09 (43 days)
    assert client.post("/api/v1/demo/reset").status_code == 200
    reset_prep = client.get("/api/v1/prep").json()
    assert len(reset_prep["appointments"]) == 1
    assert reset_prep["followup_date"] == "2027-02-09"
    assert reset_prep["days_until_next_visit"] == 43


def test_appointment_backfill_invalid_date_and_non_fasting_copy(
    client, seeded_conn, test_settings
) -> None:
    from app.ingest.seed import seed_lane2_demo

    # Existing populated DB backfill restores Doc 10 without wiping patient_history_items
    before_history = int(
        seeded_conn.execute("SELECT COUNT(*) FROM patient_history_items").fetchone()[0]
    )
    assert before_history > 0
    with seeded_conn:
        seeded_conn.execute("DELETE FROM appointments")
    assert int(seeded_conn.execute("SELECT COUNT(*) FROM appointments").fetchone()[0]) == 0
    assert seed_lane2_demo(seeded_conn, test_settings, force_reset=False) is False
    after_history = int(
        seeded_conn.execute("SELECT COUNT(*) FROM patient_history_items").fetchone()[0]
    )
    assert after_history == before_history
    backfilled = seeded_conn.execute("SELECT * FROM appointments").fetchall()
    assert len(backfilled) == 1
    assert backfilled[0]["source_type"] == "document"
    assert backfilled[0]["source_doc_id"] == 10
    assert backfilled[0]["appointment_date"] == "2027-02-09"

    # Invalid ISO calendar date is rejected with HTTP 422
    bad_date = client.post(
        "/api/v1/prep/appointments",
        json={"title": "Bad date visit", "appointment_date": "2027-02-30"},
    )
    assert bad_date.status_code == 422

    # Earlier non-fasting visit omits fasting wording in conflicts and Daughter Update
    created = client.post(
        "/api/v1/prep/appointments",
        json={
            "title": "Quick BP check",
            "appointment_date": "2026-12-28",
            "fasting_required": False,
        },
    )
    assert created.status_code == 201
    conflicts = client.get("/api/v1/conflicts").json()
    prep_rule = next(
        c for c in conflicts["items"] if c["rule_code"] == "PREP_FEB9_COUNTDOWN_AND_FASTING"
    )
    assert "28 December visit is today" == prep_rule["title"]
    assert "(fasting test)" not in prep_rule["title"]
    assert "no fasting" in prep_rule["message"].lower()

    daughter = client.get("/api/v1/ai/daughter-update/latest").json()
    assert "28 Dec 2026 (today), no fasting needed" in daughter["draft_text"]
    assert "8-hour fasting" not in daughter["draft_text"]


def test_story_allergies_are_dynamic_from_db(client, seeded_conn) -> None:
    default_story = client.get("/api/v1/story").json()
    assert len(default_story["allergies"]) == 1
    assert default_story["allergies"][0]["allergen"] == "Penicillin"
    assert default_story["allergies"][0]["documented_in_count"] == 6
    assert default_story["my_history_allergies"] == ["Penicillin"]

    with seeded_conn:
        seeded_conn.execute(
            """
            INSERT INTO allergies (document_id, allergen, reaction, notes, source_quote)
            VALUES (10, 'Sulfa', 'hives', '', 'Sulfa (hives)')
            """
        )
        seeded_conn.execute(
            """
            INSERT INTO patient_history_items (
                category, label, structured_json, notes, is_active,
                recorded_date, created_at, updated_at
            ) VALUES ('allergy', 'Peanuts', '{}', '', 1, '2026-12-28',
                      '2026-12-28T00:00:00+00:00', '2026-12-28T00:00:00+00:00')
            """
        )

    updated = client.get("/api/v1/story").json()
    assert [a["allergen"] for a in updated["allergies"]] == ["Penicillin", "Sulfa"]
    assert updated["allergies"][1]["reaction"] == "hives"
    assert updated["my_history_allergies"] == ["Penicillin", "Peanuts"]

    with seeded_conn:
        seeded_conn.execute("DELETE FROM allergies")
    empty = client.get("/api/v1/story").json()
    assert empty["allergies"] == []
    assert empty["patient"]["allergy_banner"] == "No clinic-recorded allergies"
    assert empty["patient"]["allergy_doc_count"] == 0


def test_prep_scoping_merge_past_visit_and_daughter_preview(
    client, seeded_conn, test_settings
) -> None:
    from app.db import init_schema
    from app.ingest.seed import ensure_default_appointment

    # Personal visit has its own checklist and questions, isolated from Feb 9 visit
    personal = client.post(
        "/api/v1/prep/appointments",
        json={
            "title": "Eye review",
            "appointment_date": "2027-01-12",
            "location": "Tea Clinic",
            "fasting_required": False,
        },
    )
    assert personal.status_code == 201
    personal_id = personal.json()["id"]

    personal_prep = client.get(f"/api/v1/prep?appointment_id={personal_id}").json()
    assert personal_prep["selected_appointment"]["id"] == personal_id
    assert "No fasting" in personal_prep["fasting_note"]
    assert len(personal_prep["checklist"]) == 1
    assert personal_prep["questions"] == []

    feb_id = next(a["id"] for a in personal_prep["appointments"] if a["source_type"] == "document")
    feb_prep = client.get(f"/api/v1/prep?appointment_id={feb_id}").json()
    assert len(feb_prep["checklist"]) == 4
    assert len(feb_prep["questions"]) == 2

    # Merging HIST_METFORMIN_500MG_DISCREPANCY updates DOC_METFORMIN_DOSE_CONFLICT in place
    doc_q = next(
        q for q in feb_prep["questions"] if q["source_rule_code"] == "DOC_METFORMIN_DOSE_CONFLICT"
    )
    merged = client.post(
        "/api/v1/prep/questions",
        json={
            "question_text": "Which dose of Metformin should I take?",
            "reason_text": "Home strip check",
            "source_lane": "my_history",
            "source_rule_code": "HIST_METFORMIN_500MG_DISCREPANCY",
        },
    )
    assert merged.status_code == 200
    assert merged.json()["id"] == doc_q["id"]
    assert "Home strip note:" in merged.json()["reason_text"]
    assert len(client.get(f"/api/v1/prep?appointment_id={feb_id}").json()["questions"]) == 2

    # Backfill migration fills NULL appointment_id cleanly
    with seeded_conn:
        seeded_conn.execute("UPDATE prep_checklist_items SET appointment_id = NULL")
        seeded_conn.execute("UPDATE doctor_questions SET appointment_id = NULL")
    init_schema(seeded_conn)
    ensure_default_appointment(seeded_conn, test_settings)
    null_checks = int(
        seeded_conn.execute(
            "SELECT COUNT(*) FROM prep_checklist_items WHERE appointment_id IS NULL"
        ).fetchone()[0]
    )
    null_qs = int(
        seeded_conn.execute(
            "SELECT COUNT(*) FROM doctor_questions WHERE appointment_id IS NULL"
        ).fetchone()[0]
    )
    assert null_checks == 0
    assert null_qs == 0

    # Past visit (before REFERENCE_DATE) is never picked as next_appointment
    past = client.post(
        "/api/v1/prep/appointments",
        json={"title": "Past check", "appointment_date": "2026-12-01", "fasting_required": False},
    )
    assert past.status_code == 201
    after_past = client.get("/api/v1/prep").json()
    assert after_past["next_appointment"]["appointment_date"] == "2027-01-12"

    # Daughter preview immediately reflects toggled topics without HbA1c/LDL when excluded
    preview = client.post(
        "/api/v1/ai/daughter-update/preview",
        json={"topics": ["lifestyle_wins"], "tone": "short_whatsapp"},
    )
    assert preview.status_code == 200
    text = preview.json()["draft_text"]
    assert "tea without sugar" in text.lower()
    assert "hba1c" not in text.lower()
    assert "ldl" not in text.lower()


def test_eye_visit_filters_unrelated_suggestions_and_dedupes_metformin(client) -> None:
    # Feb 9 default prep already contains DOC_METFORMIN_DOSE_CONFLICT, so
    # HIST_METFORMIN_500MG_DISCREPANCY must NOT be suggested as a duplicate question.
    feb_prep = client.get("/api/v1/prep").json()
    suggested_codes = {s["rule_code"] for s in feb_prep["suggested_questions"]}
    assert "HIST_METFORMIN_500MG_DISCREPANCY" not in suggested_codes

    # Custom Eye review visit should not suggest Metformin/diabetes clinic questions.
    eye = client.post(
        "/api/v1/prep/appointments",
        json={
            "title": "Eye review",
            "appointment_date": "2027-01-12",
            "location": "Tea Clinic",
            "fasting_required": False,
        },
    )
    assert eye.status_code == 201
    eye_prep = client.get(f"/api/v1/prep?appointment_id={eye.json()['id']}").json()
    assert eye_prep["suggested_questions"] == []


def test_demo_reference_date_advances_visits_and_resets(client) -> None:
    eye = client.post(
        "/api/v1/prep/appointments",
        json={
            "title": "Eye review",
            "appointment_date": "2027-01-12",
            "location": "Tea Clinic",
            "fasting_required": False,
        },
    )
    assert eye.status_code == 201
    assert client.get("/api/v1/prep").json()["next_appointment"]["appointment_date"] == "2027-01-12"

    # Simulate returning on 13 Jan 2027 (day after eye visit)
    shifted = client.put(
        "/api/v1/demo/reference-date",
        json={"reference_date": "2027-01-13"},
    )
    assert shifted.status_code == 200
    assert shifted.json()["reference_date"] == "2027-01-13"
    assert shifted.json()["is_custom"] is True

    health = client.get("/api/v1/health").json()
    assert health["reference_date"] == "2027-01-13"
    assert health["default_reference_date"] == "2026-12-28"
    assert health["is_custom_reference_date"] is True

    prep = client.get("/api/v1/prep").json()
    assert prep["next_appointment"]["appointment_date"] == "2027-02-09"
    assert prep["days_until_next_visit"] == 27

    # Reset demo restores reference_date back to 2026-12-28
    reset = client.post("/api/v1/demo/reset")
    assert reset.status_code == 200
    health_after = client.get("/api/v1/health").json()
    assert health_after["reference_date"] == "2026-12-28"
    assert health_after["is_custom_reference_date"] is False


def test_expired_appointment_clears_upcoming_state_and_records_outcome(client) -> None:
    # Advance demo date to 10 Feb 2027 (day after the default 9 Feb appointment)
    client.put("/api/v1/demo/reference-date", json={"reference_date": "2027-02-10"})

    prep = client.get("/api/v1/prep").json()
    assert prep["next_appointment"] is None
    assert prep["selected_appointment"] is None
    assert prep["checklist"] == []
    assert prep["questions"] == []
    assert "no upcoming appointment" in prep["fasting_note"].lower()

    conflicts = client.get("/api/v1/conflicts").json()
    visit_rule = next(
        c for c in conflicts["items"] if c["rule_code"] == "PREP_FEB9_COUNTDOWN_AND_FASTING"
    )
    assert visit_rule["title"] == "No upcoming visit scheduled"
    assert "yesterday" in visit_rule["message"].lower()
    assert "1 days" not in visit_rule["message"].lower()
    assert "8 hours" not in visit_rule["message"].lower()

    # Maya can record what happened on the expired visit without overwriting original notes
    feb_id = prep["appointments"][0]["id"]
    orig_notes = prep["appointments"][0]["notes"]
    assert orig_notes
    assert prep["appointments"][0]["status"] == "upcoming"
    recorded = client.patch(
        f"/api/v1/prep/appointments/{feb_id}",
        json={"status": "completed", "outcome_notes": "Doctor confirmed Metformin 1000 mg."},
    )
    assert recorded.status_code == 200
    assert recorded.json()["status"] == "completed"
    assert recorded.json()["outcome_notes"] == "Doctor confirmed Metformin 1000 mg."
    assert recorded.json()["notes"] == orig_notes

    # Clearing outcome_notes still leaves original pre-visit instructions untouched
    cleared = client.patch(
        f"/api/v1/prep/appointments/{feb_id}",
        json={"outcome_notes": ""},
    )
    assert cleared.status_code == 200
    assert cleared.json()["outcome_notes"] == ""
    assert cleared.json()["notes"] == orig_notes

    # Yearly checks become neutral open follow-ups once Feb 9 passes
    story = client.get("/api/v1/story").json()
    acr = next(p for p in story["preventive_items"] if p["item_key"] == "urine_acr")
    assert acr["status"] == "follow_up_open"
    assert "9 feb" not in acr["details"].lower()
    assert "if it has not been repeated yet" in acr["details"].lower()


def test_missed_appointment_reschedule_carries_over_unanswered_questions(client) -> None:
    prep = client.get("/api/v1/prep").json()
    feb_id = prep["appointments"][0]["id"]
    unanswered_before = [q["question_text"] for q in prep["questions"] if not q["is_checked"]]
    assert len(unanswered_before) >= 1

    # Mark Feb 9 missed (also verifies DB CHECK allows 'missed')
    upd = client.patch(
        f"/api/v1/prep/appointments/{feb_id}",
        json={"status": "missed", "outcome_notes": "Could not leave the shop."},
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "missed"

    # Schedule replacement visit carrying over unanswered questions
    repl = client.post(
        "/api/v1/prep/appointments",
        json={
            "title": "Follow-up replacement",
            "appointment_date": "2027-02-20",
            "location": "Sample Valley Clinic",
            "fasting_required": True,
            "carry_over_from_appointment_id": feb_id,
        },
    )
    assert repl.status_code == 201
    repl_id = repl.json()["id"]

    repl_prep = client.get(f"/api/v1/prep?appointment_id={repl_id}").json()
    carried = [q["question_text"] for q in repl_prep["questions"]]
    assert carried == unanswered_before
    old_prep = client.get(f"/api/v1/prep?appointment_id={feb_id}").json()
    assert old_prep["questions"] == []


def test_delete_replacement_appointment_question_actions(client) -> None:
    prep = client.get("/api/v1/prep").json()
    feb_id = prep["appointments"][0]["id"]
    unanswered = [q["question_text"] for q in prep["questions"] if not q["is_checked"]]
    assert len(unanswered) == 2

    # Advance past Feb 9 and mark it missed
    client.put("/api/v1/demo/reference-date", json={"reference_date": "2027-02-10"})
    client.patch(f"/api/v1/prep/appointments/{feb_id}", json={"status": "missed"})

    # 1. Carry questions to Feb 22, then delete with question_action=return -> back on Feb 9
    repl1 = client.post(
        "/api/v1/prep/appointments",
        json={
            "title": "Replacement 1",
            "appointment_date": "2027-02-22",
            "fasting_required": True,
            "carry_over_from_appointment_id": feb_id,
        },
    ).json()
    assert repl1["unanswered_question_count"] == 2
    del1 = client.delete(
        f"/api/v1/prep/appointments/{repl1['id']}?question_action=return&return_to_appointment_id={feb_id}"
    )
    assert del1.status_code == 200
    assert del1.json()["preserved_questions"] == 2
    assert del1.json()["target_appointment_id"] == feb_id
    feb_after_return = client.get(f"/api/v1/prep?appointment_id={feb_id}").json()
    assert [q["question_text"] for q in feb_after_return["questions"]] == unanswered

    # 2. Carry again to Feb 22, delete with default question_action=keep -> unassigned & visible in prep
    repl2 = client.post(
        "/api/v1/prep/appointments",
        json={
            "title": "Replacement 2",
            "appointment_date": "2027-02-22",
            "fasting_required": True,
            "carry_over_from_appointment_id": feb_id,
        },
    ).json()
    del2 = client.delete(f"/api/v1/prep/appointments/{repl2['id']}")
    assert del2.status_code == 200
    assert del2.json()["preserved_questions"] == 2
    assert del2.json()["target_appointment_id"] is None
    unassigned_prep = client.get("/api/v1/prep").json()
    assert unassigned_prep["selected_appointment"] is None
    assert [q["question_text"] for q in unassigned_prep["questions"]] == unanswered

    # Adding a new future appointment auto-attaches preserved unassigned questions
    repl3 = client.post(
        "/api/v1/prep/appointments",
        json={
            "title": "Replacement 3",
            "appointment_date": "2027-02-25",
            "fasting_required": True,
        },
    ).json()
    assert repl3["unanswered_question_count"] == 2
    repl3_prep = client.get(f"/api/v1/prep?appointment_id={repl3['id']}").json()
    assert [q["question_text"] for q in repl3_prep["questions"]] == unanswered

    # 3. Explicit question_action=delete removes them
    del3 = client.delete(f"/api/v1/prep/appointments/{repl3['id']}?question_action=delete")
    assert del3.status_code == 200
    assert del3.json()["preserved_questions"] == 0
    assert client.get("/api/v1/prep").json()["questions"] == []
    assert client.get(f"/api/v1/prep?appointment_id={feb_id}").json()["questions"] == []


def test_local_api_boundary(client):
    assert client.get("/docs").status_code == client.get("/redoc").status_code == 404
    assert client.get("/openapi.json").status_code == 200
    path = "/api/v1/story"
    assert client.get(path).headers["cache-control"] == "no-store"
    assert client.get(path, headers={"Host": "other.invalid"}).status_code == 400
    for origin in ["null", "https://other.invalid", "http://127.0.0.1:9000"]:
        assert client.post("/api/v1/demo/reset", headers={"Origin": origin}).status_code == 403
    assert (
        client.post("/api/v1/demo/reset", headers={"Origin": "http://127.0.0.1:5173"}).status_code
        == 200
    )


def test_unanswered_question_lookup_uses_index(seeded_conn):
    plan = seeded_conn.execute(
        "EXPLAIN QUERY PLAN SELECT COUNT(*) FROM doctor_questions "
        "WHERE appointment_id = ? AND is_checked = 0",
        (1,),
    )
    assert any("idx_questions_visit_checked" in row["detail"] for row in plan)
