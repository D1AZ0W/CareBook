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
