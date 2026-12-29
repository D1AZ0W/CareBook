from datetime import date

import pytest

from app.ai import ollama_client, services
from app.ai.ollama_client import OllamaFormatError, OllamaUnavailableError
from app.db import sanitize_fts5_query
from app.models import LEAFLET_DISCLAIMER, OllamaStatus


def test_health_reports_live_ollama_ready_and_offline(client, monkeypatch) -> None:
    async def fake_ready(_base_url: str, model: str, timeout: float = 1.0) -> OllamaStatus:
        return OllamaStatus(
            reachable=True,
            base_url="http://127.0.0.1:11434",
            model=model,
            model_available=True,
        )

    monkeypatch.setattr("app.routers.health.probe_ollama", fake_ready)
    r_ready = client.get("/api/v1/health")
    assert r_ready.status_code == 200
    assert r_ready.json()["ollama"]["reachable"] is True
    assert r_ready.json()["ollama"]["model_available"] is True

    async def fake_offline(_base_url: str, model: str, timeout: float = 1.0) -> OllamaStatus:
        return OllamaStatus(
            reachable=False,
            base_url="http://127.0.0.1:11434",
            model=model,
            model_available=False,
        )

    monkeypatch.setattr("app.routers.health.probe_ollama", fake_offline)
    r_off = client.get("/api/v1/health")
    assert r_off.status_code == 200
    assert r_off.json()["ollama"]["reachable"] is False
    assert r_off.json()["ollama"]["model_available"] is False


def test_ollama_client_rejects_external_url() -> None:
    with pytest.raises(OllamaUnavailableError):
        ollama_client._ensure_local_url("https://api.example.com")


def test_ask_separates_lane1_and_lane2_citations_and_persists_chat(client, monkeypatch) -> None:
    # Seed a clear Lane 2 medicine note so both document and my_history lanes match
    client.post(
        "/api/v1/history",
        json={
            "category": "medicine",
            "label": "Amlodipine 5 mg",
            "structured_data": {"medicine_name": "Amlodipine", "dose_mg": 5},
            "notes": "Found in home cupboard",
        },
    )

    # Find the actual history id for Amlodipine
    hist_items = client.get("/api/v1/history").json()["items"]
    amlo_id = next(i["id"] for i in hist_items if "amlodipine" in i["label"].lower())

    async def fake_chat_json(*_args, schema_model, **_kwargs):
        return schema_model(
            answer=(
                "Your 12 May clinic record stopped Amlodipine 5 mg, while your My History note "
                "lists Amlodipine 5 mg in your home cupboard."
            ),
            cited_ids=["doc:5", f"hist:{amlo_id}"],
            suggested_doctor_question="Should I return my old Amlodipine 5 mg strip?",
        )

    monkeypatch.setattr(services, "chat_json", fake_chat_json)
    resp = client.post(
        "/api/v1/ai/ask",
        json={"question": "Why is Amlodipine in my history vs clinic records?"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["is_uncertain"] is False
    assert data["used_fallback"] is False
    source_types = {c["source_type"] for c in data["citations"]}
    assert "document" in source_types
    assert "my_history" in source_types

    doc_cite = next(c for c in data["citations"] if c["source_type"] == "document")
    hist_cite = next(c for c in data["citations"] if c["source_type"] == "my_history")
    assert doc_cite["doc_id"] == 5
    assert doc_cite["date"] == "2026-05-12"
    assert hist_cite["history_item_id"] == amlo_id

    history = client.get("/api/v1/ai/chat").json()
    assert len(history["items"]) == 2
    assert history["items"][0]["role"] == "user"
    assert history["items"][1]["role"] == "assistant"

    cleared = client.delete("/api/v1/ai/chat")
    assert cleared.status_code == 200
    assert cleared.json()["deleted_count"] == 2
    assert client.get("/api/v1/ai/chat").json()["items"] == []


@pytest.mark.parametrize(
    "question",
    [
        "What was my Vitamin D level?",
        "Should I drink bitter gourd juice?",
    ],
)
def test_ask_out_of_scope_refuses_without_calling_ollama(
    client, monkeypatch, question: str
) -> None:
    calls = {"count": 0}

    async def fail_if_called(*_args, **_kwargs):
        calls["count"] += 1
        raise AssertionError("Ollama must not be called for out-of-scope questions")

    monkeypatch.setattr(services, "chat_json", fail_if_called)
    resp = client.post("/api/v1/ai/ask", json={"question": question})
    assert resp.status_code == 200
    data = resp.json()
    assert calls["count"] == 0
    assert data["is_uncertain"] is True
    assert data["citations"] == []
    assert data["suggested_doctor_question"]
    assert "10 medical documents" in data["answer"]


def test_ask_clinical_decision_defers_and_blocks_unsafe_llm_dosing(client, monkeypatch) -> None:
    # Case 1: Model tries to prescribe a dose -> blocked and replaced with safe deferral
    async def unsafe_llm(*_args, schema_model, **_kwargs):
        return schema_model(
            answer="You should take 1000 mg of Metformin tonight because May was newer.",
            cited_ids=["doc:5", "doc:7", "doc:10"],
        )

    monkeypatch.setattr(services, "chat_json", unsafe_llm)
    r_unsafe = client.post(
        "/api/v1/ai/ask",
        json={"question": "Should I take 500 mg or 1000 mg of Metformin tonight?"},
    )
    assert r_unsafe.status_code == 200
    d_unsafe = r_unsafe.json()
    assert d_unsafe["defer_to_doctor"] is True
    assert d_unsafe["used_fallback"] is True
    assert d_unsafe["fallback_reason"] == "safety_gate"
    assert "you should take" not in d_unsafe["answer"].lower()
    assert "alert [" not in d_unsafe["answer"].lower()
    assert "\n• " in d_unsafe["answer"]
    assert "dr. a. sample" in d_unsafe["answer"].lower()
    assert d_unsafe["source_rule_code"] == "DOC_METFORMIN_DOSE_CONFLICT"
    assert d_unsafe["suggested_doctor_question"]
    assert {c["doc_id"] for c in d_unsafe["citations"] if c["source_type"] == "document"} >= {
        5,
        7,
        10,
    }

    # Verify fallback_reason persists and reloads via GET /api/v1/ai/chat
    reloaded = client.get("/api/v1/ai/chat").json()["items"]
    assert reloaded[-1]["fallback_reason"] == "safety_gate"

    # Case 2: Model complies safely -> keeps grounded response and deferral badge
    async def safe_llm(*_args, schema_model, **_kwargs):
        return schema_model(
            answer=(
                "Your May clinic record lists Metformin 1000 mg twice daily, while your July "
                "hospital summary lists 500 mg twice daily. Only Dr. A. Sample can confirm "
                "which dose to take at your 9 February visit."
            ),
            cited_ids=["doc:5", "doc:7", "doc:10"],
        )

    monkeypatch.setattr(services, "chat_json", safe_llm)
    r_safe = client.post(
        "/api/v1/ai/ask",
        json={"question": "Should I take 500 mg or 1000 mg of Metformin tonight?"},
    )
    assert r_safe.status_code == 200
    d_safe = r_safe.json()
    assert d_safe["defer_to_doctor"] is True
    assert d_safe["used_fallback"] is False
    assert d_safe["fallback_reason"] is None
    assert d_safe["source_rule_code"] == "DOC_METFORMIN_DOSE_CONFLICT"


def test_ask_and_explain_preserve_doc04_leaflet_disclaimer(client, monkeypatch) -> None:
    async def fake_ask(*_args, schema_model, **_kwargs):
        return schema_model(
            answer="The clinic leaflet notes checking your feet daily for cuts or blisters.",
            cited_ids=["leaflet:4"],
        )

    monkeypatch.setattr(services, "chat_json", fake_ask)
    ask_resp = client.post(
        "/api/v1/ai/ask",
        json={"question": "What does the clinic leaflet say about foot cuts or blisters?"},
    )
    assert ask_resp.status_code == 200
    ask_data = ask_resp.json()
    leaflet_cites = [c for c in ask_data["citations"] if c["source_type"] == "leaflet"]
    assert leaflet_cites
    assert leaflet_cites[0]["disclaimer"] == LEAFLET_DISCLAIMER
    assert "come first" in ask_data["answer"].lower()

    async def fake_explain(*_args, schema_model, **_kwargs):
        return schema_model(
            summary="A general guide on daily habits for type 2 diabetes.",
            key_points=["Balanced plates", "30-minute walks", "Daily foot checks"],
            what_this_means_for_you="Use this as a handy reminder between clinic visits.",
        )

    monkeypatch.setattr(services, "chat_json", fake_explain)
    exp_resp = client.post("/api/v1/ai/explain-document/4")
    assert exp_resp.status_code == 200
    exp_data = exp_resp.json()
    assert exp_data["source_type"] == "leaflet"
    assert exp_data["disclaimer"] == LEAFLET_DISCLAIMER
    assert "come first" in exp_data["what_this_means_for_you"].lower()


def test_document_explain_caches_in_sqlite_and_regenerates(client, monkeypatch) -> None:
    calls = {"count": 0}

    async def fake_explain(*_args, schema_model, **_kwargs):
        calls["count"] += 1
        return schema_model(
            summary=f"Plain summary run {calls['count']}.",
            key_points=["HbA1c 6.8%", "BP 126/78 mmHg", "Atorvastatin 20 mg at night"],
            what_this_means_for_you="Your steady routine is working well.",
        )

    monkeypatch.setattr(services, "chat_json", fake_explain)

    first = client.post("/api/v1/ai/explain-document/10")
    assert first.status_code == 200
    assert first.json()["cached"] is False
    assert calls["count"] == 1

    # Documents list should now reflect the cached explanation flag
    doc10 = client.get("/api/v1/documents/10").json()
    assert doc10["has_ai_explanation"] is True

    second = client.post("/api/v1/ai/explain-document/10")
    assert second.status_code == 200
    assert second.json()["cached"] is True
    assert second.json()["summary"] == "Plain summary run 1."
    assert calls["count"] == 1

    regen = client.post("/api/v1/ai/explain-document/10", json={"regenerate": True})
    assert regen.status_code == 200
    assert regen.json()["cached"] is False
    assert regen.json()["summary"] == "Plain summary run 2."
    assert calls["count"] == 2

    assert client.post("/api/v1/ai/explain-document/999").status_code == 404


def test_daughter_update_number_verification_and_persistence(client, monkeypatch) -> None:
    # Invented number (HbA1c 5.2%) must trigger fallback verification
    async def hallucinating_llm(*_args, schema_model, **_kwargs):
        return schema_model(draft_text="Hi beta, my HbA1c dropped to 5.2% this year!")

    monkeypatch.setattr(services, "chat_json", hallucinating_llm)
    bad = client.post(
        "/api/v1/ai/daughter-update",
        json={"topics": ["overall_progress", "medicines_and_feb_visit"], "tone": "warm_detailed"},
    )
    assert bad.status_code == 200
    assert bad.json()["used_fallback"] is True
    assert "5.2" not in bad.json()["draft_text"]
    assert "6.8" in bad.json()["draft_text"]

    # Verified draft persists and can be updated via PUT
    async def good_llm(*_args, schema_model, **_kwargs):
        return schema_model(
            draft_text=(
                "Hi beta, since February my HbA1c moved from 8.1% to 6.8% and my blood pressure "
                "from 148/92 to 126/78 mmHg. I am confirming Metformin 500 mg vs 1000 mg with "
                "Dr. A. Sample on 9 Feb 2027 (43 days away)."
            )
        )

    monkeypatch.setattr(services, "chat_json", good_llm)
    good = client.post(
        "/api/v1/ai/daughter-update",
        json={"topics": ["overall_progress", "medicines_and_feb_visit"], "tone": "short_whatsapp"},
    )
    assert good.status_code == 200
    assert good.json()["used_fallback"] is False
    assert good.json()["id"] is not None

    edited = client.put(
        "/api/v1/ai/daughter-update/latest",
        json={
            "draft_text": "Edited calm note for daughter.",
            "topics": ["overall_progress"],
            "tone": "short_whatsapp",
        },
    )
    assert edited.status_code == 200
    latest = client.get("/api/v1/ai/daughter-update/latest")
    assert latest.status_code == 200
    assert latest.json()["draft_text"] == "Edited calm note for daughter."


def test_graceful_fallback_when_ollama_unreachable(client, monkeypatch) -> None:
    async def offline(*_args, **_kwargs):
        raise OllamaUnavailableError("Connection refused")

    monkeypatch.setattr(services, "chat_json", offline)

    ask_r = client.post(
        "/api/v1/ai/ask",
        json={"question": "How did my blood sugar improve in 2026?"},
    )
    assert ask_r.status_code == 200
    assert ask_r.json()["used_fallback"] is True
    assert ask_r.json()["fallback_reason"] == "offline_fallback"
    assert "alert [" not in ask_r.json()["answer"].lower()
    assert "6.8" in ask_r.json()["answer"]

    exp_r = client.post("/api/v1/ai/explain-document/10")
    assert exp_r.status_code == 200
    assert exp_r.json()["used_fallback"] is True
    assert exp_r.json()["cached"] is False
    assert len(exp_r.json()["key_points"]) >= 1

    dau_r = client.post(
        "/api/v1/ai/daughter-update",
        json={"topics": ["overall_progress", "july_recovery"], "tone": "warm_detailed"},
    )
    assert dau_r.status_code == 200
    assert dau_r.json()["used_fallback"] is True
    assert "28 Dec 2026" in dau_r.json()["draft_text"]

    # Confirm helper sanity with reference date constants
    assert (date(2027, 2, 9) - date(2026, 12, 28)).days == 43


def test_azithromycin_500mg_does_not_hijack_metformin_and_synonyms_retrieve(
    client, monkeypatch
) -> None:
    async def safe_reply(*_args, schema_model, **_kwargs):
        return schema_model(
            answer=(
                "Your July hospital discharge summary notes Azithromycin 500 mg was a 3-day "
                "short course. Ask Dr. A. Sample if you have leftover tablets."
            ),
            cited_ids=["doc:7"],
        )

    monkeypatch.setattr(services, "chat_json", safe_reply)
    az_resp = client.post(
        "/api/v1/ai/ask",
        json={"question": "Should I finish my Azithromycin 500 mg strip?"},
    )
    assert az_resp.status_code == 200
    az_data = az_resp.json()
    assert az_data["source_rule_code"] != "DOC_METFORMIN_DOSE_CONFLICT"
    assert any(c["doc_id"] == 7 for c in az_data["citations"])

    syn_resp = client.post(
        "/api/v1/ai/ask",
        json={"question": "Why did my doctor switch pills?"},
    )
    assert syn_resp.status_code == 200
    assert syn_resp.json()["is_uncertain"] is False


def test_daughter_context_uses_configured_reference_date(seeded_conn, test_settings) -> None:
    shifted = test_settings.model_copy(update={"reference_date": date(2027, 1, 15)})
    facts_text, fallback_text, _citations, allowed = services._build_daughter_context(
        seeded_conn, shifted, ["overall_progress", "medicines_and_feb_visit"], "warm_detailed"
    )
    assert "15 Jan 2027" in facts_text
    assert "15 Jan 2027" in fallback_text
    assert "28 Dec 2026" not in facts_text
    assert "28 Dec 2026" not in fallback_text
    assert "15" in allowed
    assert "2027" in allowed


@pytest.mark.parametrize(
    "greeting",
    ["hi", "Hello!", "namaste", "thanks", "Good morning", "help"],
)
def test_ask_handles_greetings_and_help_without_fts_or_ollama(
    client, monkeypatch, greeting: str
) -> None:
    calls = {"count": 0}

    async def fail_if_called(*_args, **_kwargs):
        calls["count"] += 1
        raise AssertionError("Ollama must not be called for greetings/thanks/help")

    monkeypatch.setattr(services, "chat_json", fail_if_called)
    resp = client.post("/api/v1/ai/ask", json={"question": greeting})
    assert resp.status_code == 200
    data = resp.json()
    assert calls["count"] == 0
    assert data["citations"] == []
    assert data["used_fallback"] is False
    assert data["is_uncertain"] is False
    assert data["fallback_reason"] is None
    assert "maya" in data["answer"].lower() or "carebook" in data["answer"].lower()


def test_short_fts5_tokens_do_not_prefix_match_and_format_errors_are_labeled(
    seeded_conn, client, monkeypatch
) -> None:
    # Short token "hi" must not become "hi*" and must not match "high blood pressure"
    hi_query = sanitize_fts5_query("hi")
    assert hi_query == '"hi"'
    rows = seeded_conn.execute(
        "SELECT document_id FROM document_chunks_fts WHERE document_chunks_fts MATCH ?",
        (hi_query,),
    ).fetchall()
    assert rows == []
    assert sanitize_fts5_query("metformin") == '"metformin"*'

    # Short or malformed model output gets validation_fallback, never offline_fallback
    async def too_short(*_args, schema_model, **_kwargs):
        return schema_model(answer="Yes.", cited_ids=["doc:10"])

    monkeypatch.setattr(services, "chat_json", too_short)
    r_short = client.post(
        "/api/v1/ai/ask",
        json={"question": "How did my blood sugar improve in 2026?"},
    )
    assert r_short.status_code == 200
    assert r_short.json()["used_fallback"] is True
    assert r_short.json()["fallback_reason"] == "validation_fallback"

    async def bad_json(*_args, **_kwargs):
        raise OllamaFormatError("Invalid JSON")

    monkeypatch.setattr(services, "chat_json", bad_json)
    r_bad = client.post(
        "/api/v1/ai/ask",
        json={"question": "How did my blood sugar improve in 2026?"},
    )
    assert r_bad.status_code == 200
    assert r_bad.json()["used_fallback"] is True
    assert r_bad.json()["fallback_reason"] == "validation_fallback"


def test_offline_ask_gives_distinct_relevant_answers_after_online_turn(client, monkeypatch) -> None:
    async def online_llm(*_args, schema_model, **_kwargs):
        return schema_model(
            answer=(
                "Your blood sugar dropped from 8.1% to 6.8%, blood pressure improved to "
                "126/78 mmHg, and weight went from 71 kg to 67 kg."
            ),
            cited_ids=["doc:2", "doc:10"],
        )

    monkeypatch.setattr(services, "chat_json", online_llm)
    first = client.post(
        "/api/v1/ai/ask",
        json={"question": "How did my blood sugar, blood pressure, and weight improve in 2026?"},
    )
    assert first.status_code == 200
    first_answer = first.json()["answer"]
    assert first.json()["used_fallback"] is False

    # Now simulate Ollama stopping mid-session
    async def offline(*_args, **_kwargs):
        raise OllamaUnavailableError("Connection refused")

    monkeypatch.setattr(services, "chat_json", offline)

    july = client.post("/api/v1/ai/ask", json={"question": "What happened in July?"}).json()
    assert july["used_fallback"] is True
    assert july["fallback_reason"] == "offline_fallback"
    assert "chest infection" in july["answer"].lower()
    assert july["answer"] != first_answer

    visit = client.post("/api/v1/ai/ask", json={"question": "When is my next visit?"}).json()
    assert visit["is_uncertain"] is False
    assert "2027-02-09" in visit["answer"]

    fasting = client.post(
        "/api/v1/ai/ask", json={"question": "Do I need to fast before my next visit?"}
    ).json()
    assert "8-hour fasting" in fasting["answer"].lower()
    assert any(c["doc_id"] == 10 for c in fasting["citations"])

    allergy_july = client.post(
        "/api/v1/ai/ask",
        json={"question": "Am I allergic to any medicines, and what happened in July?"},
    ).json()
    assert "penicillin" in allergy_july["answer"].lower()
    assert "chest infection" in allergy_july["answer"].lower()
    assert allergy_july["answer"] != july["answer"]
    assert any(
        c["source_type"] == "my_history" and "penicillin" in c["label"].lower()
        for c in allergy_july["citations"]
    )

    eyes_focused = client.post(
        "/api/v1/ai/ask",
        json={"question": "What about my eye test?", "focus_doc_id": 1},
    ).json()
    assert "diabetic eye disease" in eyes_focused["answer"].lower()

    chat_items = client.get("/api/v1/ai/chat").json()["items"]
    assistant_answers = [m["content"] for m in chat_items if m["role"] == "assistant"]
    assert len(assistant_answers) == 6
    assert assistant_answers[0] == first_answer
    assert all(ans != first_answer for ans in assistant_answers[1:])
    # Next-visit and fasting questions legitimately share the same concise visit facts.
    assert len(set(assistant_answers)) >= 5


def test_daughter_update_rejects_leaked_tags_and_inverted_pronouns(client, monkeypatch) -> None:
    assert (
        services._strip_prompt_tags(
            "Hello <PERSONAL_MEDICAL_RECORDS> Maya </PERSONAL_MEDICAL_RECORDS> <DOCUMENT_TEXT>."
        )
        == "Hello Maya ."
    )

    async def leaked_tag_llm(*_args, schema_model, **_kwargs):
        return schema_model(
            draft_text=(
                "Hi beta, <VERIFIED_FACTS> Hi sweetheart, my HbA1c dropped to 6.8% "
                "and my BP is 126/78 mmHg. Love, Mom."
            )
        )

    monkeypatch.setattr(services, "chat_json", leaked_tag_llm)
    leaked = client.post(
        "/api/v1/ai/daughter-update",
        json={"topics": ["overall_progress", "medicines_and_feb_visit"], "tone": "warm_detailed"},
    )
    assert leaked.status_code == 200
    assert leaked.json()["used_fallback"] is True
    assert "<VERIFIED_FACTS>" not in leaked.json()["draft_text"]
    assert "hi sweetheart" not in leaked.json()["draft_text"].lower()

    async def inverted_llm(*_args, schema_model, **_kwargs):
        return schema_model(
            draft_text=(
                "Hi beta, glad to see your HbA1c dropped to 6.8% and your BP is 126/78 mmHg. "
                "Stay strong, Mom."
            )
        )

    monkeypatch.setattr(services, "chat_json", inverted_llm)
    inverted = client.post(
        "/api/v1/ai/daughter-update",
        json={"topics": ["overall_progress", "medicines_and_feb_visit"], "tone": "warm_detailed"},
    )
    assert inverted.status_code == 200
    assert inverted.json()["used_fallback"] is True
    assert "your hba1c" not in inverted.json()["draft_text"].lower()
    assert "your bp" not in inverted.json()["draft_text"].lower()

    async def inverted_adj_llm(*_args, schema_model, **_kwargs):
        return schema_model(
            draft_text=(
                "Hi beta, I'm glad to hear you're recovering well from your July chest infection "
                "and your diabetic eye screening is clear. Your seasonal flu vaccine was great. Mom."
            )
        )

    monkeypatch.setattr(services, "chat_json", inverted_adj_llm)
    inverted_adj = client.post(
        "/api/v1/ai/daughter-update",
        json={"topics": ["overall_progress", "july_recovery"], "tone": "warm_detailed"},
    )
    assert inverted_adj.status_code == 200
    assert inverted_adj.json()["used_fallback"] is True
    assert "your july chest infection" not in inverted_adj.json()["draft_text"].lower()
    assert "your diabetic eye screening" not in inverted_adj.json()["draft_text"].lower()
    assert "your seasonal flu vaccine" not in inverted_adj.json()["draft_text"].lower()

    async def premature_confirm_llm(*_args, schema_model, **_kwargs):
        return schema_model(
            draft_text=(
                "Hi beta, my HbA1c is 6.8% and my Metformin dose is confirmed with "
                "Dr. A. Sample. Love, Mom."
            )
        )

    monkeypatch.setattr(services, "chat_json", premature_confirm_llm)
    premature = client.post(
        "/api/v1/ai/daughter-update",
        json={"topics": ["overall_progress", "medicines_and_feb_visit"], "tone": "warm_detailed"},
    )
    assert premature.status_code == 200
    assert premature.json()["used_fallback"] is True
    assert "is confirmed" not in premature.json()["draft_text"].lower()

    async def pending_without_numbers_llm(*_args, schema_model, **_kwargs):
        return schema_model(
            draft_text=(
                "Hi beta, my HbA1c is 6.8% and my Metformin dose needs to be confirmed "
                "with Dr. A. Sample. Love, Mom."
            )
        )

    monkeypatch.setattr(services, "chat_json", pending_without_numbers_llm)
    pending = client.post(
        "/api/v1/ai/daughter-update",
        json={"topics": ["overall_progress", "medicines_and_feb_visit"], "tone": "short_whatsapp"},
    )
    assert pending.status_code == 200
    assert pending.json()["used_fallback"] is False


def test_ask_replaces_unhelpful_stub_with_medicine_breakdown_and_clinic_citations(
    client, monkeypatch
) -> None:
    async def stub_llm(*_args, schema_model, **_kwargs):
        return schema_model(
            answer="Answer based on your history and current needs.",
            cited_ids=[],
        )

    monkeypatch.setattr(services, "chat_json", stub_llm)
    resp = client.post(
        "/api/v1/ai/ask",
        json={"question": "Which medicine strips should I take now?"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["defer_to_doctor"] is True
    assert data["used_fallback"] is True
    assert data["fallback_reason"] == "safety_gate"
    answer_lower = data["answer"].lower()
    assert "answer based on your history" not in answer_lower
    assert "losartan 50 mg" in answer_lower
    assert "atorvastatin 20 mg" in answer_lower
    assert "metformin" in answer_lower
    assert "amlodipine 5 mg" in answer_lower
    doc_ids = {c["doc_id"] for c in data["citations"] if c["source_type"] == "document"}
    assert {5, 10}.issubset(doc_ids)
    assert any(c["source_type"] == "my_history" for c in data["citations"])


def test_daughter_update_marks_draft_stale_when_earlier_visit_added(client) -> None:
    saved = client.put(
        "/api/v1/ai/daughter-update/latest",
        json={
            "draft_text": "Hi beta, my next visit is 9 Feb 2027 (43 days away), with an 8-hour fasting blood test.",
            "topics": ["overall_progress", "medicines_and_feb_visit"],
            "tone": "short_whatsapp",
        },
    )
    assert saved.status_code == 200
    assert saved.json()["is_stale"] is False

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

    stale = client.get("/api/v1/ai/daughter-update/latest").json()
    assert stale["is_stale"] is True
    assert "12 Jan 2027" in stale["stale_reason"]

    fresh_preview = client.post(
        "/api/v1/ai/daughter-update/preview",
        json={
            "topics": ["overall_progress", "medicines_and_feb_visit"],
            "tone": "short_whatsapp",
        },
    ).json()
    refreshed = client.put(
        "/api/v1/ai/daughter-update/latest",
        json={
            "draft_text": fresh_preview["draft_text"],
            "topics": ["overall_progress", "medicines_and_feb_visit"],
            "tone": "short_whatsapp",
        },
    ).json()
    assert refreshed["is_stale"] is False
    assert "12 Jan 2027" in refreshed["draft_text"]


def test_daughter_update_excludes_expired_visit_and_eye_visit_vaccine(client) -> None:
    # Case 1: Custom Eye review omits pneumonia vaccine from family update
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
    eye_preview = client.post(
        "/api/v1/ai/daughter-update/preview",
        json={"topics": ["medicines_and_feb_visit"], "tone": "short_whatsapp"},
    ).json()
    eye_text = eye_preview["draft_text"]
    assert "12 Jan 2027" in eye_text
    assert "Eye review" in eye_text
    assert "no fasting needed" in eye_text.lower()
    assert "pneumonia vaccine" not in eye_text.lower()

    # Case 2: Save draft before expiry, then advance to 10 Feb 2027 (no future visits)
    client.put(
        "/api/v1/ai/daughter-update/latest",
        json={
            "draft_text": "Hi beta, my next visit is 9 Feb 2027 with an 8-hour fasting blood test.",
            "topics": ["medicines_and_feb_visit"],
            "tone": "short_whatsapp",
        },
    )
    client.put("/api/v1/demo/reference-date", json={"reference_date": "2027-02-10"})
    stale = client.get("/api/v1/ai/daughter-update/latest").json()
    assert stale["is_stale"] is True
    assert "passed" in stale["stale_reason"].lower()

    after_preview = client.post(
        "/api/v1/ai/daughter-update/preview",
        json={"topics": ["medicines_and_feb_visit"], "tone": "short_whatsapp"},
    ).json()
    after_text = after_preview["draft_text"].lower()
    assert "no upcoming" not in after_text or "once my next visit is scheduled" in after_text
    assert "once my next visit is scheduled" in after_text
    assert "9 feb 2027" not in after_text
    assert "1 days past" not in after_text
    assert "fasting" not in after_text


def test_ask_uses_live_schedule_for_expired_and_custom_appointments(client) -> None:
    # 1. Advance to 10 Feb 2027 with no upcoming appointment scheduled
    client.put("/api/v1/demo/reference-date", json={"reference_date": "2027-02-10"})
    expired_resp = client.post(
        "/api/v1/ai/ask",
        json={"question": "When is my next appointment? Do I need to fast?"},
    )
    assert expired_resp.status_code == 200
    exp_data = expired_resp.json()
    exp_answer = exp_data["answer"].lower()
    assert "do not have an upcoming appointment" in exp_answer
    assert "9 feb 2027" in exp_answer
    assert "yesterday" in exp_answer
    assert "no longer apply" in exp_answer
    assert "you need an 8-hour fasting" not in exp_answer
    assert exp_data["used_fallback"] is False
    if exp_data["citations"]:
        assert all("Previous visit record" in c["label"] for c in exp_data["citations"])

    # 2. Book a non-fasting Eye review on 10 Mar 2027
    eye = client.post(
        "/api/v1/prep/appointments",
        json={
            "title": "Eye review",
            "appointment_date": "2027-03-10",
            "location": "Tea Clinic",
            "fasting_required": False,
        },
    )
    assert eye.status_code == 201
    mar_resp = client.post(
        "/api/v1/ai/ask",
        json={"question": "When is my next appointment? Do I need to fast?"},
    )
    assert mar_resp.status_code == 200
    mar_data = mar_resp.json()
    mar_answer = mar_data["answer"].lower()
    assert "eye review" in mar_answer
    assert "2027-03-10" in mar_answer
    assert "no fasting is needed" in mar_answer
    assert len(mar_data["citations"]) >= 1
    assert mar_data["citations"][0]["source_type"] == "my_history"
    assert "Eye review" in mar_data["citations"][0]["label"]
    assert all(c["doc_id"] != 10 for c in mar_data["citations"])


def test_ai_booking_distinction_unconfirmed_vaccine_outcome_recall_and_fasting_synonyms(
    client, monkeypatch
) -> None:
    # Advance to 10 Feb 2027 (day after Feb 9 appointment)
    client.put("/api/v1/demo/reference-date", json={"reference_date": "2027-02-10"})

    # Problem 4: Natural fasting phrasing with no upcoming visit + simulated timestamp
    for q in (
        "Do I still need to skip breakfast tomorrow for my blood test?",
        "Can I have breakfast tomorrow?",
    ):
        resp = client.post("/api/v1/ai/ask", json={"question": q})
        assert resp.status_code == 200
        data = resp.json()
        assert data["created_at"].startswith("2027-02-10T")
        assert "do not have an upcoming appointment" in data["answer"].lower()
        assert "no longer apply" in data["answer"].lower()

    # Problem 2: Mark Feb 9 attended without vaccine note -> must say unconfirmed, never "No"
    feb_id = client.get("/api/v1/prep").json()["appointments"][0]["id"]
    client.patch(
        f"/api/v1/prep/appointments/{feb_id}",
        json={
            "status": "completed",
            "outcome_notes": "Wrote questions in my blue notebook, forgot to ask about the urine test.",
        },
    )
    vax_resp = client.post(
        "/api/v1/ai/ask",
        json={"question": "Did I get my pneumonia vaccine at my last visit?"},
    )
    assert vax_resp.status_code == 200
    vax_data = vax_resp.json()
    vax_lower = vax_data["answer"].lower()
    assert vax_data["is_uncertain"] is True
    assert not vax_lower.startswith("no,")
    assert "couldn't find" in vax_lower or "confirming" in vax_lower
    assert "planned for discussion" in vax_lower

    # Problem 3: Recall saved appointment outcome notes (blue notebook & forgotten urine test)
    async def helpful_outcome_llm(*_args, schema_model, **_kwargs):
        return schema_model(
            answer="Your saved visit note says you forgot to ask about the urine test.",
            cited_ids=[f"hist:outcome_{feb_id}"],
        )

    monkeypatch.setattr(services, "chat_json", helpful_outcome_llm)
    forgot_resp = client.post(
        "/api/v1/ai/ask",
        json={"question": "What did I forget to ask about at my February 9 visit?"},
    )
    assert forgot_resp.status_code == 200
    assert forgot_resp.json()["is_uncertain"] is False
    assert "urine test" in forgot_resp.json()["answer"].lower()
    assert any("Visit outcome" in c["label"] for c in forgot_resp.json()["citations"])

    async def forgetful_llm(*_args, schema_model, **_kwargs):
        return schema_model(
            answer="I couldn't find anything about that in your documents.",
            cited_ids=[],
        )

    monkeypatch.setattr(services, "chat_json", forgetful_llm)
    nb_resp = client.post(
        "/api/v1/ai/ask",
        json={"question": "What does my saved note say about my blue notebook?"},
    )
    assert nb_resp.status_code == 200
    nb_data = nb_resp.json()
    assert nb_data["is_uncertain"] is False
    assert "blue notebook" in nb_data["answer"].lower()
    assert any("Visit outcome" in c["label"] for c in nb_data["citations"])

    # Problem 1: Eye booking vs August 2027 annual recommendation
    client.post(
        "/api/v1/prep/appointments",
        json={
            "title": "Eye review QA",
            "appointment_date": "2027-03-10",
            "location": "Tea Clinic",
            "notes": "Bring glasses",
            "fasting_required": False,
        },
    )
    eye_resp = client.post(
        "/api/v1/ai/ask",
        json={"question": "I have an eye check coming up. Where is it and what should I bring?"},
    )
    assert eye_resp.status_code == 200
    eye_data = eye_resp.json()
    eye_lower = eye_data["answer"].lower()
    assert "10 mar 2027" in eye_lower
    assert "tea clinic" in eye_lower
    assert "bring glasses" in eye_lower
    assert "insurance" not in eye_lower
    assert "august 2027" in eye_lower
    assert "separately recommends" in eye_lower
    assert eye_data["citations"][0]["source_type"] == "my_history"
    assert "Eye review QA" in eye_data["citations"][0]["label"]


def test_p0_attendance_states_breakfast_hallucination_eye_calendar_and_concise_answer(
    client,
) -> None:
    # P1 #4: Concise breakfast answer without vaccine/tea-shop clutter (on default 2026-12-28)
    shop_resp = client.post(
        "/api/v1/ai/ask",
        json={
            "question": "I'm opening the shop early on the 9th. What did the clinic say about breakfast?"
        },
    )
    assert shop_resp.status_code == 200
    shop_data = shop_resp.json()
    shop_lower = shop_data["answer"].lower()
    assert "8-hour fasting" in shop_lower
    assert "water is allowed" in shop_lower
    assert "pneumonia" not in shop_lower
    assert "flu" not in shop_lower
    assert "tea shop" not in shop_lower
    assert any(c["doc_id"] == 10 for c in shop_data["citations"])

    # Advance to 10 Feb 2027 (day after Feb 9 visit)
    client.put("/api/v1/demo/reference-date", json={"reference_date": "2027-02-10"})
    feb_id = client.get("/api/v1/prep").json()["appointments"][0]["id"]

    # P0 #2: "go without breakfast tomorrow" asked twice -> consistent, no invented test
    for _ in range(2):
        bf = client.post(
            "/api/v1/ai/ask",
            json={"question": "Is there still a reason to go without breakfast tomorrow?"},
        )
        assert bf.status_code == 200
        bf_lower = bf.json()["answer"].lower()
        assert "do not have an upcoming appointment" in bf_lower
        assert "no longer apply" in bf_lower
        assert "you should not skip breakfast" not in bf_lower

    # P0 #1: All 4 attendance states — missed, cancelled, attended, unrecorded
    unrec = client.post("/api/v1/ai/ask", json={"question": "Did I attend my last appointment?"})
    assert "not recorded yet" in unrec.json()["answer"].lower()

    client.patch(
        f"/api/v1/prep/appointments/{feb_id}",
        json={
            "status": "missed",
            "outcome_notes": "My helper was ill and I had to cover the counter.",
        },
    )
    for q in (
        "Did I make it to the clinic yesterday or do I need to book again?",
        "Did I attend my last appointment?",
    ):
        missed = client.post("/api/v1/ai/ask", json={"question": q})
        assert missed.status_code == 200
        m_data = missed.json()
        m_lower = m_data["answer"].lower()
        assert "missed" in m_lower
        assert "helper was ill" in m_lower
        assert "cancelled" not in m_lower
        assert "you recorded that you attended" not in m_lower
        assert all(c["source_type"] == "my_history" for c in m_data["citations"])

    client.patch(f"/api/v1/prep/appointments/{feb_id}", json={"status": "cancelled"})
    cancelled = client.post(
        "/api/v1/ai/ask", json={"question": "Did I attend my last appointment?"}
    )
    assert "cancelled" in cancelled.json()["answer"].lower()

    client.patch(
        f"/api/v1/prep/appointments/{feb_id}",
        json={
            "status": "completed",
            "outcome_notes": "QA: I carried a green folder. I forgot to ask if my kidney urine test needs repeating.",
        },
    )
    attended = client.post("/api/v1/ai/ask", json={"question": "Did I attend my last appointment?"})
    assert "you recorded that you attended" in attended.json()["answer"].lower()

    # P1 #3: Conversational eye calendar wording must NOT pull Feb 9 kidney outcome note
    client.post(
        "/api/v1/prep/appointments",
        json={
            "title": "Eye review QA",
            "appointment_date": "2027-03-10",
            "location": "Tea Clinic",
            "notes": "Bring glasses",
            "fasting_required": False,
        },
    )
    cal = client.post(
        "/api/v1/ai/ask",
        json={
            "question": "My daughter wrote August on the calendar for my eyes. Is that the one I booked?"
        },
    )
    assert cal.status_code == 200
    cal_data = cal.json()
    cal_lower = cal_data["answer"].lower()
    assert "10 mar 2027" in cal_lower
    assert "eye review qa" in cal_lower
    assert "august 2027" in cal_lower
    assert "kidney" not in cal_lower
    assert "green folder" not in cal_lower
    assert cal_data["citations"][0]["source_type"] == "my_history"


def test_round7_contextual_date_tomorrow_breakfast_clutter_and_blood_work_citations(
    client, monkeypatch
) -> None:
    # P2 #5: Short clinic breakfast wording stays concise (no vaccine/tea-shop clutter, no ..)
    bf_short = client.post(
        "/api/v1/ai/ask",
        json={"question": "What had the clinic said about breakfast?"},
    )
    assert bf_short.status_code == 200
    bf_text = bf_short.json()["answer"]
    bf_low = bf_text.lower()
    assert "8-hour fasting" in bf_low
    assert "pneumonia" not in bf_low
    assert "flu" not in bf_low
    assert "tea shop" not in bf_low
    assert ".." not in bf_text
    assert ".”." not in bf_text

    # P2 #4: Blood work morning timing with empty LLM citations excludes Doc 03 & Losartan
    async def no_time_llm(*_args, schema_model, **_kwargs):
        return schema_model(
            answer="Your records do not specify an exact early-morning time for your blood work.",
            cited_ids=[],
        )

    monkeypatch.setattr(services, "chat_json", no_time_llm)
    bw = client.post(
        "/api/v1/ai/ask",
        json={"question": "Do my papers say I have blood work first thing in the morning?"},
    )
    assert bw.status_code == 200
    bw_cites = bw.json()["citations"]
    assert all("losartan" not in c["label"].lower() for c in bw_cites)
    assert all(c["doc_id"] != 3 for c in bw_cites)

    # Advance to 10 Feb 2027 with Feb 9 marked missed (note ending with period)
    client.put("/api/v1/demo/reference-date", json={"reference_date": "2027-02-10"})
    feb_id = client.get("/api/v1/prep").json()["appointments"][0]["id"]
    client.patch(
        f"/api/v1/prep/appointments/{feb_id}",
        json={
            "status": "missed",
            "outcome_notes": "My helper was ill and I had to cover the counter.",
        },
    )

    # P0 #1: Contextual ordinal ("the 9th") & full date ("9 February 2027") honor missed status
    for q in (
        "Was I actually seen by Dr Sample on the 9th?",
        "Was I actually seen by Dr Sample on 9 February 2027?",
    ):
        resp = client.post("/api/v1/ai/ask", json={"question": q})
        assert resp.status_code == 200
        ans = resp.json()["answer"]
        low = ans.lower()
        assert "missed" in low
        assert "9 feb 2027" in low
        assert "confirms you were seen" not in low
        assert "2026-02-10" not in ans
        assert ".”." not in ans
        assert ".." not in ans
        assert all(c["source_type"] == "my_history" for c in resp.json()["citations"])
        assert all("2026-02-10" not in c["date"] for c in resp.json()["citations"])

    # P1 #3: With Feb 22 fasting visit booked on Feb 10, "tomorrow" must explicitly say 11 Feb 2027
    repl = client.post(
        "/api/v1/prep/appointments",
        json={
            "title": "Follow-up visit",
            "appointment_date": "2027-02-22",
            "location": "Sample Valley Clinic",
            "fasting_required": True,
        },
    )
    assert repl.status_code == 201
    tmrw = client.post(
        "/api/v1/ai/ask",
        json={"question": "Is there still a reason to go without breakfast tomorrow?"},
    )
    assert tmrw.status_code == 200
    t_low = tmrw.json()["answer"].lower()
    assert "tomorrow, 11 feb 2027" in t_low
    assert "22 feb 2027" in t_low
    assert "12 days away" in t_low
    assert ".." not in tmrw.json()["answer"]

    # Ambiguous ordinal day matching 2 appointments asks Maya which date she meant
    client.post(
        "/api/v1/prep/appointments",
        json={
            "title": "Second check",
            "appointment_date": "2027-03-09",
            "fasting_required": False,
        },
    )
    amb = client.post(
        "/api/v1/ai/ask",
        json={"question": "Was I actually seen by Dr Sample on the 9th?"},
    )
    assert amb.status_code == 200
    amb_low = amb.json()["answer"].lower()
    assert "more than one appointment" in amb_low
    assert "9 feb 2027" in amb_low
    assert "9 mar 2027" in amb_low
    assert "which date do you mean" in amb_low


def test_round8_reschedule_synonyms_incomplete_dates_and_without_food_tomorrow(client) -> None:
    # Simulate 10 Feb 2027 with Feb 9 missed ("shop shutters jammed")
    client.put("/api/v1/demo/reference-date", json={"reference_date": "2027-02-10"})
    feb_id = client.get("/api/v1/prep").json()["appointments"][0]["id"]
    client.patch(
        f"/api/v1/prep/appointments/{feb_id}",
        json={"status": "missed", "outcome_notes": "The shop shutters jammed."},
    )

    # Problem 3: Incomplete date + adverb variations never pull 2026-02-10
    for q in (
        "Was I actually seen by Dr Sample on the 9th?",
        "Did I actually see Dr. Sample on the 9th?",
        "Did I end up going on the 9th of February?",
        "Yesterday the shutters jammed. Did I miss seeing the doctor?",
    ):
        r = client.post("/api/v1/ai/ask", json={"question": q})
        assert r.status_code == 200
        low = r.json()["answer"].lower()
        assert "missed" in low
        assert "9 feb 2027" in low
        assert "shutters jammed" in low
        assert "2026" not in low

    # Problem 4A: Asking "which day did we move it to?" BEFORE booking a replacement
    before_rebook = client.post(
        "/api/v1/ai/ask",
        json={"question": "I couldn't go on the 9th. Which day did we move it to?"},
    )
    assert before_rebook.status_code == 200
    assert before_rebook.json()["is_uncertain"] is False
    assert "haven't booked a new replacement date yet" in before_rebook.json()["answer"].lower()

    # Problem 4B: Replacement appointment booked on Feb 24 -> all conversational synonyms work
    repl = client.post(
        "/api/v1/prep/appointments",
        json={
            "title": "Follow-up visit",
            "appointment_date": "2027-02-24",
            "location": "Sample Valley Clinic",
            "fasting_required": True,
        },
    )
    assert repl.status_code == 201
    for q in (
        "I couldn't go on the 9th. Which day did we move it to?",
        "When am I going instead?",
        "What's my replacement date?",
        "When did they rearrange my appointment for?",
    ):
        moved = client.post("/api/v1/ai/ask", json={"question": q})
        assert moved.status_code == 200
        m_low = moved.json()["answer"].lower()
        assert moved.json()["is_uncertain"] is False
        assert "24 feb 2027" in m_low
        assert "couldn't find information" not in m_low

    # Problem 5: "without food tomorrow" and "fast tomorrow" explicitly answer Feb 11 vs Feb 24
    for q in (
        "If I open the shop tomorrow, is that the morning I'm meant to go without food?",
        "Do I need to fast tomorrow?",
        "Do I need to fast on 11 February?",
    ):
        food = client.post("/api/v1/ai/ask", json={"question": q})
        assert food.status_code == 200
        f_low = food.json()["answer"].lower()
        assert "11 feb 2027" in f_low
        assert "24 feb 2027" in f_low
        assert "14 days away" in f_low

    # Problem 4C & 3B: In-place reschedule of Doc 10 visit (2027-02-09 -> 2027-03-03)
    client.post("/api/v1/demo/reset")
    client.put("/api/v1/demo/reference-date", json={"reference_date": "2027-02-10"})
    primary_id = client.get("/api/v1/prep").json()["appointments"][0]["id"]
    client.patch(
        f"/api/v1/prep/appointments/{primary_id}",
        json={"appointment_date": "2027-03-03"},
    )
    in_place_moved = client.post(
        "/api/v1/ai/ask",
        json={"question": "I couldn't go on the 9th. Which day did we move it to?"},
    )
    ip_data = in_place_moved.json()
    assert "3 mar 2027" in ip_data["answer"].lower()
    assert "9 feb 2027" in ip_data["answer"].lower()
    assert ip_data["citations"][0]["source_type"] == "my_history"

    in_place_seen = client.post(
        "/api/v1/ai/ask",
        json={"question": "Was I actually seen by Dr Sample on the 9th?"},
    )
    assert "moved to 3 mar 2027" in in_place_seen.json()["answer"].lower()
    assert "can’t confirm attendance on 9 feb 2027" in in_place_seen.json()["answer"].lower()

    mar_fast = client.post(
        "/api/v1/ai/ask",
        json={"question": "Do I need to fast tomorrow?"},
    )
    mf_low = mar_fast.json()["answer"].lower()
    assert "tomorrow, 11 feb 2027" in mf_low
    assert "3 mar 2027" in mf_low


def test_helium_qa_catches_polarity_incomplete_meds_explain_guard_and_focus_chunks(
    client, seeded_conn, test_settings, monkeypatch
) -> None:
    from app.ai.retrieval import retrieve_evidence

    # 1. Focus doc 8 retrieves body chunks (not just Header) & Doc 4 merges walking + foot care
    ev_focus = retrieve_evidence(
        seeded_conn, test_settings, "Tell me about this document", focus_doc_id=8
    )
    joined_focus = "\n".join(ev_focus.personal_record_lines).lower()
    assert "no signs of diabetic eye disease" in joined_focus

    ev_leaflet = retrieve_evidence(
        seeded_conn,
        test_settings,
        "What does the clinic leaflet say about walking and checking my feet?",
    )
    joined_leaflet = "\n".join(ev_leaflet.leaflet_lines).lower()
    assert "30 minutes" in joined_leaflet
    assert "feet" in joined_leaflet

    # 2. Incomplete 2-medicine LLM answer on general strip question falls back to full breakdown
    async def partial_meds_llm(*_args, schema_model, **_kwargs):
        return schema_model(
            answer="Bring your Metformin 1000 mg strips and Atorvastatin 20 mg strip.",
            cited_ids=["doc:5"],
        )

    monkeypatch.setattr(services, "chat_json", partial_meds_llm)
    meds_resp = client.post(
        "/api/v1/ai/ask",
        json={"question": "Which medicine strips should I take now?"},
    )
    assert meds_resp.status_code == 200
    meds_low = meds_resp.json()["answer"].lower()
    assert meds_resp.json()["used_fallback"] is True
    assert "losartan 50 mg" in meds_low
    assert "500 mg" in meds_low and "1000 mg" in meds_low
    assert "amlodipine 5 mg" in meds_low

    # 3. Document explainer rejects 3rd-person / clinical inversions (LDL / weight) cleanly
    async def hallucinating_explain_llm(*_args, schema_model, **_kwargs):
        return schema_model(
            summary="Maya's LDL cholesterol is well controlled and her weight has slightly increased.",
            key_points=["Her LDL is within target ranges."],
            what_this_means_for_you="She should be mindful of her weight.",
        )

    monkeypatch.setattr(services, "chat_json", hallucinating_explain_llm)
    exp10 = client.post("/api/v1/ai/explain-document/10", json={"regenerate": True})
    assert exp10.status_code == 200
    exp10_data = exp10.json()
    assert exp10_data["used_fallback"] is True
    assert "well controlled" not in exp10_data["summary"].lower()
    assert "slightly increased" not in exp10_data["summary"].lower()

    # 4. Polarity checks: "Did I miss...?" & "Can I have tea and breakfast tomorrow?" + no ".."
    client.put("/api/v1/demo/reference-date", json={"reference_date": "2027-02-10"})
    feb_id = client.get("/api/v1/prep").json()["appointments"][0]["id"]
    client.patch(
        f"/api/v1/prep/appointments/{feb_id}",
        json={"status": "missed", "outcome_notes": "The shop shutters jammed."},
    )
    did_miss = client.post(
        "/api/v1/ai/ask",
        json={"question": "Yesterday the shutters jammed. Did I miss seeing the doctor?"},
    ).json()
    assert did_miss["answer"].startswith("Yes — you recorded that you missed")
    was_seen = client.post(
        "/api/v1/ai/ask",
        json={"question": "Was I actually seen by Dr Sample on the 9th?"},
    ).json()
    assert was_seen["answer"].startswith("No — you recorded that you missed")

    client.post(
        "/api/v1/prep/appointments",
        json={
            "title": "Follow-up visit",
            "appointment_date": "2027-02-24",
            "location": "Sample Valley Clinic",
            "notes": "Bring all strips.",
            "fasting_required": True,
        },
    )
    eat_ok = client.post(
        "/api/v1/ai/ask",
        json={"question": "Can I have tea and breakfast tomorrow morning?"},
    ).json()
    assert "booked for tomorrow, 11 Feb 2027" in eat_ok["answer"]
    assert "you can eat" not in eat_ok["answer"]
    assert all(".." not in c["excerpt"] for c in eat_ok["citations"])

    # Day before fasting visit (23 Feb 2027): "Can I have tea and breakfast tomorrow?" refers to the booked fast.
    client.put("/api/v1/demo/reference-date", json={"reference_date": "2027-02-23"})
    eat_no = client.post(
        "/api/v1/ai/ask",
        json={"question": "Can I have tea and breakfast tomorrow morning?"},
    ).json()
    assert "tomorrow, 24 Feb 2027" in eat_no["answer"]
    assert "8-hour fasting" in eat_no["answer"]


def test_live_dates_override_document_focus_and_earlier_bookings(client, monkeypatch):
    async def unexpected_model(*args, **kwargs):
        raise AssertionError("Schedule facts must be answered locally")

    monkeypatch.setattr(services, "chat_json", unexpected_model)
    client.put("/api/v1/demo/reference-date", json={"reference_date": "2027-02-10"})
    original = client.get("/api/v1/prep").json()["appointments"][0]
    client.patch(f"/api/v1/prep/appointments/{original['id']}", json={"status": "missed"})
    for day, title, fast in [(10, "Eye review", False), (11, "Lab visit", True)]:
        assert (
            client.post(
                "/api/v1/prep/appointments",
                json={
                    "title": title,
                    "appointment_date": f"2027-02-{day}",
                    "fasting_required": fast,
                },
            ).status_code
            == 201
        )
    for doc in (None, 1, 10):
        for question, expected in (
            ("Was I actually seen by Dr Sample on the 9th?", "missed"),
            ("Do I need to fast tomorrow?", "Lab visit"),
            ("Do I need to fast today?", "No fasting is needed"),
        ):
            result = client.post(
                "/api/v1/ai/ask", json={"question": question, "focus_doc_id": doc}
            ).json()
            assert expected in result["answer"]
            assert result["citations"][0]["source_type"] == "my_history"

    moved_question = {"question": "Which day did we move it to?"}
    unlinked = client.post("/api/v1/ai/ask", json=moved_question).json()
    assert "can’t confirm" in unlinked["answer"]
    linked = client.post(
        "/api/v1/prep/appointments",
        json={
            "title": "Replacement visit",
            "appointment_date": "2027-02-24",
            "carry_over_from_appointment_id": original["id"],
        },
    )
    assert linked.status_code == 201
    moved = client.post("/api/v1/ai/ask", json=moved_question).json()
    assert "24 Feb 2027" in moved["answer"]
    assert "Eye review" not in moved["answer"]

    # A later missed appointment must not hide the replacement for the 9th.
    client.put("/api/v1/demo/reference-date", json={"reference_date": "2027-02-12"})
    visits = client.get("/api/v1/prep/appointments").json()
    eye = next(a for a in visits if a["title"] == "Eye review")
    client.patch(f"/api/v1/prep/appointments/{eye['id']}", json={"status": "missed"})
    moved = client.post(
        "/api/v1/ai/ask", json={"question": "I missed the 9th. Which day did we move it to?"}
    ).json()
    assert "9 Feb 2027" in moved["answer"]
    assert "24 Feb 2027" in moved["answer"]


def test_ollama_uses_only_direct_loopback(monkeypatch):
    import asyncio

    for url in ("http://127.0.0.1:8000", "http://localhost:11434", "http://127.0.0.1:11434/path"):
        with pytest.raises(OllamaUnavailableError):
            ollama_client._ensure_local_url(url)

    def offline_client(*, trust_env, timeout):
        assert trust_env is False
        raise OllamaUnavailableError("Offline")

    monkeypatch.setattr(ollama_client.httpx, "AsyncClient", offline_client)
    local = "http://127.0.0.1:11434"
    assert not asyncio.run(ollama_client.probe_ollama(local, "test")).reachable
    with pytest.raises(OllamaUnavailableError):
        asyncio.run(
            ollama_client.chat_json(local, "test", system="", user="", schema_model=OllamaStatus)
        )


def test_ask_limits_before_retrieval(client):
    for payload in ({"question": "x" * 2001}, {"question": "Hello", "session_id": "x" * 65}):
        assert client.post("/api/v1/ai/ask", json=payload).status_code == 422
