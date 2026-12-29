import json
import re
import sqlite3
from datetime import date

from app.models import (
    LEAFLET_DISCLAIMER,
    ConflictItem,
    ConflictsResponse,
    ProvenanceCitation,
)

PENICILLIN_CLASS_TERMS = (
    "penicillin",
    "amoxicillin",
    "ampicillin",
    "augmentin",
    "co-amoxiclav",
    "amoxiclav",
    "piperacillin",
    "cloxacillin",
    "flucloxacillin",
    "dicloxacillin",
    "nafcillin",
)

SEVERITY_RANK = {"urgent": 0, "amber": 1, "info": 2}


def _doc_cite(documents: dict[int, sqlite3.Row], doc_id: int, quote: str) -> ProvenanceCitation:
    row = documents.get(doc_id)
    if not row:
        return ProvenanceCitation(lane="medical_record", doc_id=doc_id, quote=quote)
    lane = str(row["provenance_lane"])
    return ProvenanceCitation(
        lane=lane,
        doc_id=int(row["id"]),
        doc_title=str(row["title"]),
        doc_date=str(row["doc_date"]),
        quote=quote,
        disclaimer=LEAFLET_DISCLAIMER if lane == "general_leaflet" else None,
    )


def _hist_cite(row: sqlite3.Row) -> ProvenanceCitation:
    notes = str(row["notes"] or "").strip()
    quote = f"{row['label']}" + (f" — {notes}" if notes else "")
    rec_date = (
        str(row["recorded_date"] or "") if "recorded_date" in row.keys() else ""  # noqa: SIM118
    )
    return ProvenanceCitation(
        lane="my_history",
        history_item_id=int(row["id"]),
        doc_date=rec_date or str(row["updated_at"])[:10],
        quote=quote,
    )


def _parse_structured(row: sqlite3.Row) -> dict:
    try:
        data = json.loads(str(row["structured_json"] or "{}"))
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def _item_text(row: sqlite3.Row) -> str:
    return f"{row['label']} {row['notes']}".lower()


def _extract_dose_mg(row: sqlite3.Row, structured: dict) -> int | None:
    raw = structured.get("dose_mg")
    if isinstance(raw, (int, float)):
        return int(raw)
    if isinstance(raw, str) and raw.strip().isdigit():
        return int(raw.strip())
    match = re.search(r"(\d+)\s*mg", f"{row['label']} {row['notes']}", re.IGNORECASE)
    return int(match.group(1)) if match else None


def evaluate_conflicts(
    conn: sqlite3.Connection,
    reference_date: date,
    followup_date: date,
    *,
    fasting_required: bool = True,
    has_upcoming_visit: bool = True,
) -> ConflictsResponse:
    documents = {
        row["id"]: row
        for row in conn.execute(
            "SELECT id, title, doc_date, provenance_lane, "
            "CASE WHEN id = 7 THEN raw_text END AS raw_text FROM documents"
        )
    }
    existing_rules = {
        str(r["source_rule_code"])
        for r in conn.execute(
            "SELECT source_rule_code FROM doctor_questions WHERE source_rule_code IS NOT NULL"
        ).fetchall()
    }
    history_rows = conn.execute(
        "SELECT * FROM patient_history_items WHERE is_active = 1 ORDER BY id ASC"
    ).fetchall()

    active_meds = [r for r in history_rows if r["category"] == "medicine"]
    active_allergies = [r for r in history_rows if r["category"] == "allergy"]
    active_symptoms = [r for r in history_rows if r["category"] == "symptom"]
    active_bp = [r for r in history_rows if r["category"] == "bp_reading"]

    items: list[ConflictItem] = []

    def add_item(
        *,
        rule_code: str,
        category: str,
        severity: str,
        title: str,
        message: str,
        patient_action: str,
        suggested_question: str | None,
        citations: list[ProvenanceCitation],
    ) -> None:
        if rule_code == "HIST_METFORMIN_500MG_DISCREPANCY":
            already_added = (
                rule_code in existing_rules or "DOC_METFORMIN_DOSE_CONFLICT" in existing_rules
            )
        else:
            already_added = rule_code in existing_rules
        items.append(
            ConflictItem(
                rule_code=rule_code,
                category=category,
                severity=severity,
                title=title,
                message=message,
                patient_action=patient_action,
                suggested_question=suggested_question,
                already_in_questions=already_added,
                citations=citations,
            )
        )

    # ── A. Document-vs-Document (Lane 1 vs Lane 1) ─────────────────────────────
    doc5_met = conn.execute(
        """
        SELECT dose, frequency, source_quote FROM medication_events
        WHERE document_id = 5 AND lower(medicine_name) = 'metformin' LIMIT 1
        """
    ).fetchone()
    doc7_met = conn.execute(
        """
        SELECT dose, frequency, source_quote FROM medication_events
        WHERE document_id = 7 AND lower(medicine_name) = 'metformin' LIMIT 1
        """
    ).fetchone()
    if doc5_met and doc7_met and doc5_met["dose"] != doc7_met["dose"]:
        add_item(
            rule_code="DOC_METFORMIN_DOSE_CONFLICT",
            category="doc_vs_doc",
            severity="amber",
            title="Check your Metformin dose across clinic & hospital notes",
            message=(
                "Your 12 May clinic note raised Metformin to 1000 mg twice daily, and your "
                "10 November note continued 'the doses set on 2026-05-12' without printing the "
                "number. Your 19 July hospital summary wrote 500 mg twice daily based on "
                "unverified recall. Please confirm with Dr. A. Sample rather than guessing."
            ),
            patient_action="Bring all Metformin strips to your next visit so Dr. A. Sample can confirm.",
            suggested_question=(
                "Can you confirm my exact Metformin dose? My May clinic note says 1000 mg twice "
                "daily, but my July hospital summary wrote 500 mg twice daily."
            ),
            citations=[
                _doc_cite(documents, 5, str(doc5_met["source_quote"])),
                _doc_cite(documents, 7, str(doc7_met["source_quote"])),
                _doc_cite(
                    documents,
                    10,
                    "Continue all other regular medicines at the doses set on 2026-05-12.",
                ),
            ],
        )

    doc7_text = documents.get(7)
    doc7_has_atorv = conn.execute(
        "SELECT 1 FROM medication_events WHERE document_id = 7 AND lower(medicine_name) = 'atorvastatin'"
    ).fetchone()
    if (
        doc7_text
        and doc7_has_atorv
        and "high cholesterol" not in str(doc7_text["raw_text"]).lower()
    ):
        add_item(
            rule_code="DOC_DISCHARGE_OMITTED_CHOLESTEROL",
            category="doc_vs_doc",
            severity="info",
            title="July hospital summary omitted 'high cholesterol' from conditions",
            message=(
                "Your 19 July discharge summary listed Atorvastatin under regular medicines, "
                "but 'Other conditions' only mentioned type 2 diabetes and high blood pressure."
            ),
            patient_action="Helpful to mention high cholesterol alongside diabetes and blood pressure at hospital visits.",
            suggested_question=(
                "Can we make sure high cholesterol is listed clearly on my main clinic summary "
                "for any future hospital visits?"
            ),
            citations=[
                _doc_cite(
                    documents,
                    3,
                    "LDL cholesterol 148 mg/dL. Atorvastatin 10 mg once daily, at night.",
                ),
                _doc_cite(documents, 7, "Other conditions: Type 2 diabetes. High blood pressure."),
            ],
        )

    # ── B. Document-vs-My-History (Lane 1 vs Lane 2) ───────────────────────────
    has_losartan = False
    has_atorvastatin = False
    has_metformin = False

    for med in active_meds:
        text = _item_text(med)
        structured = _parse_structured(med)
        dose_mg = _extract_dose_mg(med, structured)
        med_name = str(structured.get("medicine_name") or "").lower()
        haystack = f"{med_name} {text}"

        if "amlodipine" in haystack:
            add_item(
                rule_code="HIST_STOPPED_MED_ACTIVE",
                category="doc_vs_history",
                severity="amber",
                title="Amlodipine was stopped in May 2026",
                message=(
                    f"You listed '{med['label']}' in My History, but Dr. A. Sample stopped "
                    "Amlodipine on 12 May 2026 ('Do not take') because of ankle swelling and "
                    "switched you to Losartan 50 mg."
                ),
                patient_action="Check your tablet strip and ask Dr. A. Sample or your pharmacist before taking it.",
                suggested_question=(
                    "I still have Amlodipine 5 mg listed in my home strips — can you confirm I "
                    "should return it to the pharmacy?"
                ),
                citations=[
                    _hist_cite(med),
                    _doc_cite(documents, 5, "Amlodipine — Stopped: Do not take"),
                ],
            )

        if "azithromycin" in haystack:
            add_item(
                rule_code="HIST_COMPLETED_SHORT_COURSE_ACTIVE",
                category="doc_vs_history",
                severity="amber",
                title="Azithromycin was a 3-day hospital course",
                message=(
                    f"You listed '{med['label']}' in My History, but your 19 July hospital "
                    "discharge summary ordered Azithromycin 500 mg 'For 3 days, then stop'."
                ),
                patient_action="Check with your doctor if you still have leftover tablets before taking any.",
                suggested_question=(
                    "I still have Azithromycin 500 mg in my home medicines — should I return any "
                    "leftover tablets?"
                ),
                citations=[
                    _hist_cite(med),
                    _doc_cite(
                        documents, 7, "Azithromycin 500 mg Once daily — For 3 days, then stop"
                    ),
                ],
            )

        if "atorvastatin" in haystack:
            has_atorvastatin = True
            if dose_mg == 10:
                add_item(
                    rule_code="HIST_SUPERSEDED_ATORVASTATIN_10MG",
                    category="doc_vs_history",
                    severity="amber",
                    title="Atorvastatin 10 mg is an older strength",
                    message=(
                        f"Your My History shows '{med['label']}', but on 10 November 2026 "
                        "Dr. A. Sample increased Atorvastatin to 20 mg once daily at night."
                    ),
                    patient_action="Bring both strips to check with your doctor or pharmacist so you don't confuse them.",
                    suggested_question=(
                        "I still have Atorvastatin 10 mg strips at home — should I return them and "
                        "only keep the 20 mg strips?"
                    ),
                    citations=[
                        _hist_cite(med),
                        _doc_cite(
                            documents, 10, "Atorvastatin increased to 20 mg once daily, at night."
                        ),
                    ],
                )

        if "metformin" in haystack:
            has_metformin = True
            if dose_mg == 500:
                add_item(
                    rule_code="HIST_METFORMIN_500MG_DISCREPANCY",
                    category="doc_vs_history",
                    severity="amber",
                    title="Your Metformin 500 mg entry disagrees with May clinic note",
                    message=(
                        f"You entered '{med['label']}' in My History (which matches the unverified "
                        "19 July hospital summary), while your 12 May clinic note raised Metformin "
                        "to 1000 mg twice daily and 10 November referred back to 12 May. "
                        "Please confirm the right strength with Dr. A. Sample — never adjust on your own."
                    ),
                    patient_action="Keep your Metformin strip handy and confirm the exact dose at your next visit.",
                    suggested_question=(
                        "I have Metformin 500 mg in my drawer and my July discharge says 500 mg "
                        "twice daily, while May says 1000 mg twice daily. Which dose should I be taking?"
                    ),
                    citations=[
                        _hist_cite(med),
                        _doc_cite(
                            documents, 5, "Metformin — Increased: 1000 mg twice daily, with meals"
                        ),
                        _doc_cite(
                            documents,
                            7,
                            "Regular medicines (as told by the patient, not checked against records): "
                            "Metformin 500 mg twice daily",
                        ),
                    ],
                )

        if "losartan" in haystack:
            has_losartan = True

        if any(term in haystack for term in PENICILLIN_CLASS_TERMS):
            add_item(
                rule_code="HIST_PENICILLIN_EXPOSURE",
                category="doc_vs_history",
                severity="urgent",
                title="Urgent allergy check: Penicillin-class medicine entered",
                message=(
                    f"You added '{med['label']}', which looks related to Penicillin. "
                    "Six of your medical records document a Penicillin allergy (skin rash)."
                ),
                patient_action="Do not take this medicine until a doctor or pharmacist checks your Penicillin allergy right away.",
                suggested_question=(
                    f"I saw '{med['label']}' listed in my medicines, and I have a Penicillin allergy — "
                    "is this safe for me?"
                ),
                citations=[_hist_cite(med), _doc_cite(documents, 1, "Penicillin (skin rash).")],
            )

    missing_meds: list[str] = []
    if not has_losartan:
        missing_meds.append("Losartan 50 mg")
    if not has_atorvastatin:
        missing_meds.append("Atorvastatin 20 mg")
    if not has_metformin:
        missing_meds.append("Metformin")
    if missing_meds:
        joined = ", ".join(missing_meds)
        add_item(
            rule_code="HIST_MISSING_ACTIVE_MED",
            category="doc_vs_history",
            severity="info",
            title="Clinic medicine not listed in My History",
            message=(
                f"Your clinic records list {joined} as active regular medicines, but they are "
                "not currently listed in your active My History medicines."
            ),
            patient_action="Add any strips you are taking, or mark them to discuss with Dr. A. Sample.",
            suggested_question=f"Can we review whether I should still be taking {joined}?",
            citations=[
                _doc_cite(
                    documents,
                    10,
                    "Atorvastatin increased to 20 mg once daily, at night. Continue all other "
                    "regular medicines at the doses set on 2026-05-12.",
                )
            ],
        )

    # Rule 8a: Penicillin missing from My History allergies
    allergy_doc_count = int(
        conn.execute(
            "SELECT COUNT(DISTINCT document_id) FROM allergies WHERE lower(allergen) = 'penicillin'"
        ).fetchone()[0]
    )
    has_penicillin_allergy = any("penicillin" in _item_text(a) for a in active_allergies)
    if allergy_doc_count > 0 and not has_penicillin_allergy:
        add_item(
            rule_code="HIST_PENICILLIN_ALLERGY_GAP",
            category="doc_vs_history",
            severity="amber",
            title="Penicillin allergy is missing from My History",
            message=(
                f"Penicillin allergy (skin rash) appears in {allergy_doc_count} of your medical "
                "records, but it is not currently active in your My History allergy list."
            ),
            patient_action="Add Penicillin back to My History so your allergy stays visible to every doctor.",
            suggested_question="Can we confirm my Penicillin allergy (skin rash) is flagged across all records?",
            citations=[_doc_cite(documents, 1, "Penicillin (skin rash).")],
        )

    # Rule 9 & 10: Symptom safety watches
    for sym in active_symptoms:
        text = _item_text(sym)

        is_unilateral_leg = any(k in text for k in ("one leg", "single leg", "unilateral")) and any(
            k in text for k in ("swell", "swollen", "pain")
        )
        has_muscle_site = any(k in text for k in ("muscle", "calf", "calves", "thigh", "legs"))
        has_muscle_ache = any(k in text for k in ("pain", "ache", "sore", "weakness", "cramp"))
        if any(
            k in text
            for k in ("muscle pain", "muscle ache", "muscle weakness", "myalgia", "sore muscle")
        ) or (has_muscle_site and has_muscle_ache and not is_unilateral_leg):
            add_item(
                rule_code="HIST_STATIN_MUSCLE_SYMPTOM",
                category="doc_vs_history",
                severity="amber",
                title="Check muscle pain or weakness with your clinic",
                message=(
                    f"You logged '{sym['label']}'. Both your February prescription and your "
                    "10 November visit note (when Atorvastatin increased to 20 mg at night) "
                    "advise reporting unexplained muscle pain or weakness."
                ),
                patient_action="Let Sample Valley Clinic know promptly; do not stop Atorvastatin without asking your doctor.",
                suggested_question=(
                    f"I have noticed '{sym['label']}' since Atorvastatin was increased to 20 mg — "
                    "could this be related and what should I check?"
                ),
                citations=[
                    _hist_cite(sym),
                    _doc_cite(
                        documents,
                        10,
                        "Atorvastatin increased to 20 mg once daily, at night. Report any muscle "
                        "pain or weakness that has no clear cause.",
                    ),
                ],
            )

        if any(k in text for k in ("one leg", "single leg", "unilateral")) and any(
            k in text for k in ("swell", "swollen", "pain")
        ):
            add_item(
                rule_code="HIST_SYMPTOM_UNILATERAL_LEG_SWELLING",
                category="doc_vs_history",
                severity="urgent",
                title="Urgent check: one leg painful or more swollen",
                message=(
                    f"You logged '{sym['label']}'. Your 12 May visit note says to contact the "
                    "clinic promptly if one leg becomes painful or more swollen."
                ),
                patient_action="Contact Sample Valley Clinic or seek prompt medical evaluation today.",
                suggested_question=(
                    f"One leg feels painful or more swollen ('{sym['label']}') — could you examine it?"
                ),
                citations=[
                    _hist_cite(sym),
                    _doc_cite(
                        documents,
                        5,
                        "Contact the clinic if it does not, or if one leg becomes painful or more swollen.",
                    ),
                ],
            )
        elif "ankle" in text and "swell" in text:
            add_item(
                rule_code="HIST_SYMPTOM_ANKLE_SWELLING",
                category="doc_vs_history",
                severity="amber",
                title="Ankle swelling noted — tell your clinic",
                message=(
                    f"You logged '{sym['label']}'. Ankle swelling had cleared by November after "
                    "stopping Amlodipine in May."
                ),
                patient_action="Tell Sample Valley Clinic so they can check why swelling has returned.",
                suggested_question=(
                    f"My ankle swelling came back ('{sym['label']}') — should we check this?"
                ),
                citations=[
                    _hist_cite(sym),
                    _doc_cite(
                        documents,
                        5,
                        "Swelling should ease over the next few weeks. Contact the clinic if it does not, "
                        "or if one leg becomes painful or more swollen.",
                    ),
                ],
            )

        if any(k in text for k in ("dizz", "lightheaded", "faint")):
            add_item(
                rule_code="HIST_SYMPTOM_DIZZINESS",
                category="doc_vs_history",
                severity="amber",
                title="Dizziness logged — Losartan precaution",
                message=(
                    f"You logged '{sym['label']}'. Your 12 May note advised standing up slowly "
                    "at first because Losartan can cause dizziness."
                ),
                patient_action="Stand up slowly and tell your doctor if dizziness keeps happening.",
                suggested_question=(
                    f"I have been feeling dizzy ('{sym['label']}') — could it be related to Losartan "
                    "or my blood pressure?"
                ),
                citations=[
                    _hist_cite(sym),
                    _doc_cite(
                        documents, 5, "Stand up slowly at first, as losartan can cause dizziness."
                    ),
                ],
            )

        if any(
            k in text
            for k in (
                "vision loss",
                "sudden loss of vision",
                "lost my vision",
                "lost vision",
                "floater",
                "flash",
            )
        ):
            add_item(
                rule_code="HIST_SYMPTOM_VISION_RED_FLAG",
                category="doc_vs_history",
                severity="urgent",
                title="Urgent eye warning: vision change, floaters, or flashes",
                message=(
                    f"You logged '{sym['label']}'. Your August eye screening advises seeking "
                    "help sooner for sudden loss of vision, new floaters, or flashes of light."
                ),
                patient_action="Seek prompt eye unit or urgent medical assessment rather than waiting for your next visit.",
                suggested_question=f"I noticed '{sym['label']}' — should I repeat my eye screening sooner?",
                citations=[
                    _hist_cite(sym),
                    _doc_cite(
                        documents,
                        8,
                        "Seek help sooner for sudden loss of vision, new floaters or flashes of light.",
                    ),
                ],
            )

        if "foot" in text and any(
            k in text for k in ("cut", "sore", "wound", "blister", "redness")
        ):
            add_item(
                rule_code="HIST_SYMPTOM_FOOT_WOUND",
                category="doc_vs_history",
                severity="amber",
                title="Foot cut or sore — general diabetes guidance",
                message=(
                    f"You logged '{sym['label']}'. The general clinic leaflet advises telling "
                    "the clinic about any foot cut, blister, redness, or wound that is not healing."
                ),
                patient_action="Have the clinic check your foot early, and keep wearing comfortable shoes.",
                suggested_question=f"Can you check a sore or cut on my foot ('{sym['label']}')?",
                citations=[
                    _hist_cite(sym),
                    _doc_cite(
                        documents,
                        4,
                        "Check both feet every day for cuts, blisters or redness. Tell the clinic "
                        "about any wound that is not healing.",
                    ),
                ],
            )

        if any(
            k in text
            for k in (
                "trouble breathing",
                "difficulty breathing",
                "short of breath",
                "shortness of breath",
                "breathless",
                "can't breathe",
                "cannot breathe",
                "chest pain",
                "pain in my chest",
                "confusion",
                "fever",
            )
        ):
            add_item(
                rule_code="HIST_SYMPTOM_URGENT_CHEST_RETURN",
                category="doc_vs_history",
                severity="urgent",
                title="Urgent return sign from your July hospital stay",
                message=(
                    f"You logged '{sym['label']}'. Your July discharge summary says to come "
                    "back urgently for trouble breathing, chest pain, confusion, or returning fever."
                ),
                patient_action="Seek urgent medical attention today rather than waiting for your clinic visit.",
                suggested_question=f"I have had '{sym['label']}' — do I need an urgent chest check?",
                citations=[
                    _hist_cite(sym),
                    _doc_cite(
                        documents,
                        7,
                        "Come back urgently if: You have trouble breathing, chest pain, confusion, "
                        "or a fever that returns.",
                    ),
                ],
            )

        if any(k in text for k in ("shaking", "sweating", "confusion")):
            add_item(
                rule_code="HIST_SYMPTOM_LOW_BLOOD_SUGAR",
                category="doc_vs_history",
                severity="amber",
                title="Possible low blood sugar warning signs (general leaflet)",
                message=(
                    f"You logged '{sym['label']}'. The general diabetes leaflet notes shaking, "
                    "sweating, and confusion can be signs of low blood sugar."
                ),
                patient_action=(
                    "Follow your leaflet guidance (take something sugary and get medical help if "
                    "you do not feel better). Mention episodes to Dr. A. Sample."
                ),
                suggested_question=(
                    f"I experienced '{sym['label']}' — could these be low blood sugar episodes?"
                ),
                citations=[
                    _hist_cite(sym),
                    _doc_cite(
                        documents,
                        4,
                        "Shaking, sweating and confusion can be signs of low blood sugar. Take "
                        "something sugary and get medical help if you do not feel better.",
                    ),
                ],
            )

    # Rule 11: Home BP trend watch (newest active reading first)
    for bp in reversed(active_bp):
        structured = _parse_structured(bp)
        sys_val = structured.get("systolic")
        dia_val = structured.get("diastolic")
        if sys_val is None or dia_val is None:
            pair_match = re.search(r"(\d{2,3})\s*/\s*(\d{2,3})", _item_text(bp))
            if pair_match:
                sys_val, dia_val = int(pair_match.group(1)), int(pair_match.group(2))
        if sys_val is None or dia_val is None:
            continue
        try:
            sys_num, dia_num = int(sys_val), int(dia_val)
        except (TypeError, ValueError):
            continue
        if sys_num >= 140 or dia_num >= 90:
            add_item(
                rule_code="HIST_BP_TREND_WATCH",
                category="doc_vs_history",
                severity="amber",
                title=f"Home blood pressure {sys_num}/{dia_num} is higher than November",
                message=(
                    f"Your saved home reading ({sys_num}/{dia_num} mmHg) is higher than your "
                    "well-controlled 10 November clinic reading (126/78 mmHg)."
                ),
                patient_action="Rest quietly and re-check, and share home readings with Dr. A. Sample.",
                suggested_question=(
                    f"My home blood pressure was {sys_num}/{dia_num} mmHg compared with 126/78 in "
                    "November — should we review my readings?"
                ),
                citations=[_hist_cite(bp), _doc_cite(documents, 10, "Blood pressure: 126/78 mmHg")],
            )
            break
        if sys_num < 95 or dia_num < 60:
            add_item(
                rule_code="HIST_BP_TREND_WATCH",
                category="doc_vs_history",
                severity="amber",
                title=f"Home blood pressure {sys_num}/{dia_num} looks low",
                message=(
                    f"Your saved home reading ({sys_num}/{dia_num} mmHg) is lower than usual "
                    "compared with 126/78 mmHg on 10 November. Watch for dizziness when standing."
                ),
                patient_action="Stand up slowly and contact Sample Valley Clinic if you feel dizzy or faint.",
                suggested_question=(
                    f"My home blood pressure dropped to {sys_num}/{dia_num} mmHg — should we review "
                    "my blood pressure medicine?"
                ),
                citations=[
                    _hist_cite(bp),
                    _doc_cite(
                        documents, 5, "Stand up slowly at first, as losartan can cause dizziness."
                    ),
                ],
            )
            break

    # ── C. Preventive Care & Visit Readiness (anchored to REFERENCE_DATE) ──────
    days_until = (followup_date - reference_date).days
    visit_label = f"{followup_date.day} {followup_date.strftime('%B')}"
    if not has_upcoming_visit or days_until < 0:
        past_phrase = "yesterday" if days_until == -1 else f"{abs(days_until)} days ago"
        visit_title = "No upcoming visit scheduled"
        latest_appt = conn.execute(
            "SELECT status, outcome_notes FROM appointments "
            "ORDER BY appointment_date DESC, id DESC LIMIT 1"
        ).fetchone()
        already_recorded = bool(
            latest_appt
            and (
                str(latest_appt["status"]) != "upcoming"
                or str(latest_appt["outcome_notes"] or "").strip()
            )
        )
        if already_recorded:
            visit_message = (
                f"Your {visit_label} visit date passed ({past_phrase}), and no new appointment "
                "is scheduled yet. Add your next appointment in Visit Prep whenever it is booked."
            )
        else:
            visit_message = (
                f"Your {visit_label} visit date passed ({past_phrase}). Record what happened "
                "if you went, or add your next appointment in Visit Prep."
            )
        visit_action = "Add your next appointment in Visit Prep once scheduled."
    else:
        countdown_phrase = (
            f"{days_until} days away"
            if days_until > 1
            else ("1 day away" if days_until == 1 else "today")
        )
        if fasting_required:
            visit_title = f"{visit_label} visit is {countdown_phrase} (fasting test)"
            visit_message = (
                f"Your upcoming visit on {followup_date.isoformat()} includes a fasting blood test: "
                "do not eat for 8 hours before the test (water is allowed), bring all current medicine "
                "strips, and return unused old strips to the pharmacy."
            )
        else:
            visit_title = f"{visit_label} visit is {countdown_phrase}"
            visit_message = (
                f"No fasting is marked for your {visit_label} visit. Your clinic note's fasting blood "
                "test (8 hours, water allowed) remains recorded for 2027-02-09."
            )
        visit_action = (
            "Review your Visit Prep checklist and questions a day before your appointment."
        )
    add_item(
        rule_code="PREP_FEB9_COUNTDOWN_AND_FASTING",
        category="preventive",
        severity="info",
        title=visit_title,
        message=visit_message,
        patient_action=visit_action,
        suggested_question=None,
        citations=[
            _doc_cite(
                documents,
                10,
                "Next visit 2027-02-09, with a fasting blood test. Do not eat for 8 hours before "
                "the test. Water is allowed.",
            )
        ],
    )

    add_item(
        rule_code="PREP_PNEUMONIA_VACCINE_PENDING",
        category="preventive",
        severity="info",
        title="Pneumonia vaccine left to discuss at your next visit",
        message=(
            "Your seasonal flu shot is up to date (given 15 Sep 2026), but the pneumonia vaccine "
            "was mentioned and not given — deferred to your next clinic visit."
        ),
        patient_action="Keep this question on your visit list.",
        suggested_question="Should I get the pneumonia vaccine at this visit?",
        citations=[
            _doc_cite(
                documents,
                9,
                "Pneumonia vaccine was mentioned but not given. To be discussed with her doctor.",
            ),
            _doc_cite(documents, 10, "Pneumonia vaccine to be discussed at that visit."),
        ],
    )

    acr_row = conn.execute(
        """
        SELECT observed_date, source_quote FROM clinical_observations
        WHERE metric_key = 'urine_acr'
        ORDER BY observed_date DESC LIMIT 1
        """
    ).fetchone()
    if acr_row:
        last_acr = date.fromisoformat(str(acr_row["observed_date"]))
        months_since = (reference_date - last_acr).days / 30.4375
        if months_since >= 10:
            acr_title = (
                "Annual kidney urine test (ACR) due for review"
                if months_since >= 12
                else "Annual kidney urine test (ACR) coming due"
            )
            add_item(
                rule_code="PREP_ANNUAL_URINE_ACR_DUE",
                category="preventive",
                severity="info",
                title=acr_title,
                message=(
                    f"Your last Urine ACR kidney test was on {last_acr.isoformat()} "
                    f"(~{months_since:.1f} months ago, normal). Blood kidney tests were repeated "
                    "in May and November, and your foot exam (Nov), eye scan (Aug), and flu shot "
                    "(Sep) are up to date."
                ),
                patient_action="Ask at your next visit whether a yearly Urine ACR should be added to your blood test.",
                suggested_question=(
                    "My last Urine ACR kidney test was on 10 February 2026 — should we repeat it "
                    "at my next visit?"
                ),
                citations=[
                    _doc_cite(documents, 2, str(acr_row["source_quote"])),
                    _doc_cite(documents, 4, "Kidneys (blood and urine) — Once a year"),
                ],
            )

    items.sort(key=lambda item: (SEVERITY_RANK[item.severity], item.rule_code))
    return ConflictsResponse(
        reference_date=reference_date.isoformat(),
        followup_date=followup_date.isoformat(),
        urgent_count=sum(1 for i in items if i.severity == "urgent"),
        amber_count=sum(1 for i in items if i.severity == "amber"),
        info_count=sum(1 for i in items if i.severity == "info"),
        items=items,
    )
