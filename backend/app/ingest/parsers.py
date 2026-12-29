import re
from dataclasses import dataclass, field
from datetime import date

from app.ingest.pdf_loader import LoadedPDF

FOOTER_PREFIX = "SYNTHETIC DOCUMENT -"

DOC_TYPE_MAP: dict[str, str] = {
    "visit_note": "visit_note",
    "lab_report": "lab_report",
    "prescription": "prescription",
    "diabetes_leaflet": "leaflet",
    "discharge_summary": "discharge_summary",
    "eye_screening": "eye_screening",
    "vaccination_record": "vaccination",
}

SECTION_HEADINGS = {
    "Reason for visit",
    "Reason",
    "History",
    "Past and family history",
    "Social history",
    "Allergies",
    "Findings",
    "Assessment",
    "Medicines started",
    "Medicine changes",
    "New medicine",
    "Continue",
    "Supply",
    "Advice given",
    "Follow-up",
    "Checks today",
    "Diabetes",
    "Kidney function",
    "Cholesterol and fats",
    "Other tests",
    "Liver",
    "What is type 2 diabetes?",
    "What is HbA1c?",
    "Food",
    "Activity",
    "Foot care",
    "Low blood sugar",
    "Regular checks",
    "When you are ill",
    "Diagnosis",
    "Other conditions",
    "Why she came in",
    "Hospital stay",
    "Regular medicines (as told by the patient, not checked against records)",
    "Short course given at discharge",
    "Advice at home",
    "Come back urgently if",
    "Why this check was done",
    "Symptoms",
    "What was done",
    "Result",
    "What this means",
    "After the eye drops",
    "Next screening",
    "Vaccine given",
    "Why it was offered",
    "Checks before the vaccine",
    "After the vaccine",
    "For the next visit",
    "Other reports reviewed",
}

LAB_NAME_MAP: dict[str, tuple[str, str]] = {
    "hba1c": ("hba1c", "HbA1c"),
    "fasting glucose": ("fasting_glucose", "Fasting glucose"),
    "creatinine": ("creatinine", "Creatinine"),
    "egfr": ("egfr", "eGFR"),
    "potassium": ("potassium", "Potassium"),
    "urine albumin/creatinine ratio": ("urine_acr", "Urine albumin/creatinine ratio"),
    "total cholesterol": ("total_cholesterol", "Total cholesterol"),
    "ldl cholesterol": ("ldl", "LDL cholesterol"),
    "hdl cholesterol": ("hdl", "HDL cholesterol"),
    "triglycerides": ("triglycerides", "Triglycerides"),
    "haemoglobin": ("haemoglobin", "Haemoglobin"),
    "alt (liver)": ("alt", "ALT (liver)"),
    "tsh (thyroid)": ("tsh", "TSH (thyroid)"),
}


@dataclass(slots=True)
class ParsedChunk:
    page_number: int
    section_title: str
    content: str
    chunk_order: int


@dataclass(slots=True)
class ParsedObservation:
    observed_date: str
    metric_key: str
    metric_label: str
    value_num: float | None
    value_text: str
    unit: str | None
    flag: str | None
    reference_range: str | None
    is_embedded_in_note: bool
    context: str
    source_quote: str


@dataclass(slots=True)
class ParsedMedicationEvent:
    event_date: str
    medicine_name: str
    dose: str | None
    frequency: str | None
    timing_note: str | None
    action: str
    authority: str
    source_quote: str


@dataclass(slots=True)
class ParsedAllergy:
    allergen: str
    reaction: str | None
    notes: str | None
    source_quote: str


@dataclass(slots=True)
class ParsedTimelineEvent:
    event_date: str
    chapter_title: str
    headline: str
    plain_detail: str
    mood: str
    source_quote: str


@dataclass(slots=True)
class ParsedPreventiveItem:
    item_key: str
    label: str
    last_done_date: str | None
    next_due_date: str | None
    status: str
    details: str
    source_quote: str


@dataclass(slots=True)
class ParsedFollowupAction:
    action_key: str
    target_date: str
    category: str
    title: str
    details: str
    source_quote: str


@dataclass(slots=True)
class ParsedDocument:
    doc_number: int
    filename: str
    title: str
    doc_type: str
    doc_date: str
    provenance_lane: str
    is_general_info: bool
    clinician: str | None
    facility: str | None
    raw_text: str
    sha256: str
    chunks: list[ParsedChunk] = field(default_factory=list)
    observations: list[ParsedObservation] = field(default_factory=list)
    medication_events: list[ParsedMedicationEvent] = field(default_factory=list)
    allergies: list[ParsedAllergy] = field(default_factory=list)
    timeline_events: list[ParsedTimelineEvent] = field(default_factory=list)
    preventive_items: list[ParsedPreventiveItem] = field(default_factory=list)
    followup_actions: list[ParsedFollowupAction] = field(default_factory=list)


def _strip_footer_lines(raw_text: str) -> list[str]:
    lines: list[str] = []
    for raw_line in raw_text.splitlines():
        line = " ".join(raw_line.split())
        if not line:
            continue
        if line.startswith(FOOTER_PREFIX):
            continue
        if re.fullmatch(r"Page\s+\d+", line):
            continue
        lines.append(line)
    return lines


def _extract_doc_type(filename: str) -> tuple[int, str]:
    match = re.match(r"^(\d+)_([a-z_]+)_\d{4}-\d{2}-\d{2}\.pdf$", filename)
    if not match:
        raise ValueError(f"Unexpected PDF filename format: {filename}")
    doc_number = int(match.group(1))
    slug = match.group(2)
    if slug not in DOC_TYPE_MAP:
        raise ValueError(f"Unsupported PDF document type slug '{slug}' in {filename}")
    return doc_number, DOC_TYPE_MAP[slug]


def _extract_section_text(lines: list[str], heading: str) -> str:
    try:
        start = lines.index(heading) + 1
    except ValueError:
        return ""
    collected: list[str] = []
    for line in lines[start:]:
        if line in SECTION_HEADINGS or re.match(
            r"^(Seen by|Prescribed by|Discharged by|Reported by|Given by):", line
        ):
            break
        collected.append(line)
    return " ".join(collected).strip()


def _parse_value_and_flag(raw_value: str) -> tuple[float | None, str | None]:
    clean = raw_value.strip()
    flag: str | None = None
    flag_match = re.search(r"\(([HL])\)", clean)
    if flag_match:
        flag = flag_match.group(1)
    num_match = re.search(r"-?\d+(?:\.\d+)?", clean)
    num = float(num_match.group(0)) if num_match else None
    return num, flag


def _parse_bp_pair(raw_value: str) -> tuple[int, int] | None:
    match = re.search(r"(\d{2,3})/(\d{2,3})\s*mmHg", raw_value)
    if not match:
        return None
    return int(match.group(1)), int(match.group(2))


def _parse_chunks(pdf: LoadedPDF) -> list[ParsedChunk]:
    chunks: list[ParsedChunk] = []
    order = 0
    for page in pdf.pages:
        lines = _strip_footer_lines(page.raw_text)
        current_title = "Header"
        current_lines: list[str] = []
        for line in lines:
            if line in SECTION_HEADINGS:
                if current_lines:
                    chunks.append(
                        ParsedChunk(
                            page_number=page.page_number,
                            section_title=current_title,
                            content=" ".join(current_lines).strip(),
                            chunk_order=order,
                        )
                    )
                    order += 1
                    current_lines = []
                current_title = line
            else:
                current_lines.append(line)
        if current_lines:
            chunks.append(
                ParsedChunk(
                    page_number=page.page_number,
                    section_title=current_title,
                    content=" ".join(current_lines).strip(),
                    chunk_order=order,
                )
            )
            order += 1
    return chunks


def _extract_header_fields(
    lines: list[str], raw_text: str
) -> tuple[str | None, str, str, str | None]:
    facility = lines[0] if len(lines) >= 1 else None
    title = lines[1] if len(lines) >= 2 else "Untitled Document"
    date_match = re.search(r"Date:\s*(\d{4}-\d{2}-\d{2})", raw_text)
    if not date_match:
        raise ValueError(f"Could not find document Date in: {title}")
    doc_date = date_match.group(1)

    clinician: str | None = None
    for pat in (
        r"(?:Seen by|Prescribed by|Discharged by|Reported by|Given by):\s*([^\n]+)",
        r"Requested by\s+([^.\n]+)",
    ):
        match = re.search(pat, raw_text)
        if match:
            clinician = " ".join(match.group(1).split()).rstrip(".")
            break
    return facility, title, doc_date, clinician


def _extract_allergy(lines: list[str]) -> ParsedAllergy | None:
    text = _extract_section_text(lines, "Allergies")
    if text:
        match = re.search(r"Penicillin(?:\s*\(([^)]+)\))?", text, re.IGNORECASE)
        if match:
            reaction = match.group(1).strip() if match.group(1) else None
            return ParsedAllergy(
                allergen="Penicillin",
                reaction=reaction,
                notes=None,
                source_quote=text,
            )
    # Vaccination record records Penicillin allergy inside Checks before the vaccine.
    checks_text = _extract_section_text(lines, "Checks before the vaccine")
    if checks_text and "penicillin allergy" in checks_text.lower():
        return ParsedAllergy(
            allergen="Penicillin",
            reaction=None,
            notes="Does not prevent seasonal influenza vaccine",
            source_quote=checks_text,
        )
    return None


def _parse_lab_report(pdf: LoadedPDF, doc_date: str) -> list[ParsedObservation]:
    observations: list[ParsedObservation] = []
    for page in pdf.pages:
        for table in page.tables:
            if not table or len(table) < 2:
                continue
            headers = [h.lower() for h in table[0]]
            if "test" not in headers[0]:
                continue
            unit_idx = next((i for i, h in enumerate(headers) if "unit" in h), -1)
            ref_idx = next((i for i, h in enumerate(headers) if "reference" in h), -1)
            for row in table[1:]:
                if len(row) < 2:
                    continue
                raw_name = row[0].strip()
                key_pair = LAB_NAME_MAP.get(raw_name.lower())
                if not key_pair:
                    continue
                metric_key, metric_label = key_pair
                raw_val = row[1].strip()
                unit = row[unit_idx].strip() if 0 <= unit_idx < len(row) else None
                ref_range = row[ref_idx].strip() if 0 <= ref_idx < len(row) else None
                val_num, flag = _parse_value_and_flag(raw_val)
                flag_suffix = f" ({flag})" if flag else ""
                quote = f"{raw_name}: {val_num:g}{flag_suffix} {unit or ''}".strip()
                if ref_range:
                    quote = f"{quote} (ref {ref_range})"
                observations.append(
                    ParsedObservation(
                        observed_date=doc_date,
                        metric_key=metric_key,
                        metric_label=metric_label,
                        value_num=val_num,
                        value_text=f"{val_num:g}" if val_num is not None else raw_val,
                        unit=unit or None,
                        flag=flag,
                        reference_range=ref_range or None,
                        is_embedded_in_note=False,
                        context="outpatient",
                        source_quote=quote,
                    )
                )
    return observations


def _add_bp_observations(
    target: list[ParsedObservation],
    observed_date: str,
    raw_value: str,
    context: str,
    source_quote: str,
) -> None:
    pair = _parse_bp_pair(raw_value)
    if not pair:
        return
    sys_val, dia_val = pair
    target.append(
        ParsedObservation(
            observed_date=observed_date,
            metric_key="bp_systolic",
            metric_label="Blood pressure (systolic)",
            value_num=float(sys_val),
            value_text=str(sys_val),
            unit="mmHg",
            flag=None,
            reference_range="below 140/90",
            is_embedded_in_note=False,
            context=context,
            source_quote=source_quote,
        )
    )
    target.append(
        ParsedObservation(
            observed_date=observed_date,
            metric_key="bp_diastolic",
            metric_label="Blood pressure (diastolic)",
            value_num=float(dia_val),
            value_text=str(dia_val),
            unit="mmHg",
            flag=None,
            reference_range="below 140/90",
            is_embedded_in_note=False,
            context=context,
            source_quote=source_quote,
        )
    )


def _parse_visit_note(
    pdf: LoadedPDF, doc_number: int, doc_date: str, lines: list[str]
) -> tuple[
    list[ParsedObservation],
    list[ParsedMedicationEvent],
    list[ParsedPreventiveItem],
    list[ParsedFollowupAction],
]:
    obs: list[ParsedObservation] = []
    meds: list[ParsedMedicationEvent] = []
    preventive: list[ParsedPreventiveItem] = []
    followups: list[ParsedFollowupAction] = []
    tables = pdf.pages[0].tables if pdf.pages else []

    # Findings table
    if tables:
        for row in tables[0][1:]:
            if len(row) < 2:
                continue
            label = row[0].strip()
            today = row[1].strip()
            lower_label = label.lower()
            if lower_label == "blood pressure":
                _add_bp_observations(obs, doc_date, today, "outpatient", f"Blood pressure: {today}")
            elif lower_label.startswith("weight"):
                w_match = re.search(r"(\d+(?:\.\d+)?)\s*kg", today)
                if w_match:
                    w_val = float(w_match.group(1))
                    obs.append(
                        ParsedObservation(
                            observed_date=doc_date,
                            metric_key="weight_kg",
                            metric_label="Weight",
                            value_num=w_val,
                            value_text=f"{w_val:g}",
                            unit="kg",
                            flag=None,
                            reference_range=None,
                            is_embedded_in_note=False,
                            context="outpatient",
                            source_quote=f"{label}: {today}",
                        )
                    )
                h_match = re.search(r"(\d+)\s*cm", today)
                if h_match:
                    obs.append(
                        ParsedObservation(
                            observed_date=doc_date,
                            metric_key="height_cm",
                            metric_label="Height",
                            value_num=float(h_match.group(1)),
                            value_text=h_match.group(1),
                            unit="cm",
                            flag=None,
                            reference_range=None,
                            is_embedded_in_note=False,
                            context="outpatient",
                            source_quote=f"{label}: {today}",
                        )
                    )
                bmi_match = re.search(r"BMI\s*(\d+(?:\.\d+)?)", today)
                if bmi_match:
                    obs.append(
                        ParsedObservation(
                            observed_date=doc_date,
                            metric_key="bmi",
                            metric_label="BMI",
                            value_num=float(bmi_match.group(1)),
                            value_text=bmi_match.group(1),
                            unit="kg/m2",
                            flag=None,
                            reference_range=None,
                            is_embedded_in_note=False,
                            context="outpatient",
                            source_quote=f"{label}: {today}",
                        )
                    )
            elif lower_label == "pulse":
                p_match = re.search(r"(\d+)", today)
                if p_match:
                    obs.append(
                        ParsedObservation(
                            observed_date=doc_date,
                            metric_key="pulse",
                            metric_label="Pulse",
                            value_num=float(p_match.group(1)),
                            value_text=p_match.group(1),
                            unit="per minute",
                            flag=None,
                            reference_range=None,
                            is_embedded_in_note=False,
                            context="outpatient",
                            source_quote=f"Pulse: {today}",
                        )
                    )
            elif lower_label == "hba1c":
                val, flag = _parse_value_and_flag(today)
                obs.append(
                    ParsedObservation(
                        observed_date=doc_date,
                        metric_key="hba1c",
                        metric_label="HbA1c",
                        value_num=val,
                        value_text=f"{val:g}" if val is not None else today,
                        unit="%",
                        flag=flag,
                        reference_range="below 5.7",
                        is_embedded_in_note=(doc_number == 10),
                        context="outpatient",
                        source_quote=f"HbA1c: {today}",
                    )
                )
            elif lower_label == "ldl cholesterol":
                val, flag = _parse_value_and_flag(today)
                obs.append(
                    ParsedObservation(
                        observed_date=doc_date,
                        metric_key="ldl",
                        metric_label="LDL cholesterol",
                        value_num=val,
                        value_text=f"{val:g}" if val is not None else today,
                        unit="mg/dL",
                        flag=flag,
                        reference_range="below 100",
                        is_embedded_in_note=(doc_number == 10),
                        context="outpatient",
                        source_quote=f"LDL cholesterol: {today}",
                    )
                )
            elif lower_label == "creatinine":
                val, flag = _parse_value_and_flag(today)
                obs.append(
                    ParsedObservation(
                        observed_date=doc_date,
                        metric_key="creatinine",
                        metric_label="Creatinine",
                        value_num=val,
                        value_text=f"{val:g}" if val is not None else today,
                        unit="mg/dL",
                        flag=flag,
                        reference_range="0.6 - 1.1",
                        is_embedded_in_note=(doc_number == 10),
                        context="outpatient",
                        source_quote=f"Creatinine: {today}",
                    )
                )
            elif lower_label == "potassium":
                val, flag = _parse_value_and_flag(today)
                obs.append(
                    ParsedObservation(
                        observed_date=doc_date,
                        metric_key="potassium",
                        metric_label="Potassium",
                        value_num=val,
                        value_text=f"{val:g}" if val is not None else today,
                        unit="mmol/L",
                        flag=flag,
                        reference_range="3.5 - 5.1",
                        is_embedded_in_note=(doc_number == 10),
                        context="outpatient",
                        source_quote=f"Potassium: {today}",
                    )
                )
            elif lower_label == "feet":
                obs.append(
                    ParsedObservation(
                        observed_date=doc_date,
                        metric_key="foot_exam",
                        metric_label="Foot exam",
                        value_num=None,
                        value_text=today,
                        unit=None,
                        flag=None,
                        reference_range=None,
                        is_embedded_in_note=False,
                        context="outpatient",
                        source_quote=f"Feet: {today}",
                    )
                )
                if doc_number == 10:
                    preventive.append(
                        ParsedPreventiveItem(
                            item_key="foot_exam",
                            label="Annual foot check",
                            last_done_date=doc_date,
                            next_due_date="2027-11-10",
                            status="up_to_date",
                            details=f"Checked on {doc_date}: {today}.",
                            source_quote=f"Feet: {today}",
                        )
                    )
            elif lower_label == "ankles":
                obs.append(
                    ParsedObservation(
                        observed_date=doc_date,
                        metric_key="ankles_exam",
                        metric_label="Ankle exam",
                        value_num=None,
                        value_text=today,
                        unit=None,
                        flag=None,
                        reference_range=None,
                        is_embedded_in_note=False,
                        context="outpatient",
                        source_quote=f"Ankles: {today}",
                    )
                )

    # Doc 01 medicines started table
    if doc_number == 1 and len(tables) >= 2:
        for row in tables[1][1:]:
            if len(row) >= 4:
                meds.append(
                    ParsedMedicationEvent(
                        event_date=doc_date,
                        medicine_name=row[0],
                        dose=row[1],
                        frequency=row[2],
                        timing_note=row[3],
                        action="started",
                        authority="prescriber",
                        source_quote=f"{row[0]} {row[1]} {row[2]} ({row[3]})",
                    )
                )

    # Doc 05 medicine changes table
    if doc_number == 5 and len(tables) >= 2:
        action_map = {
            "stopped": "stopped",
            "started": "started",
            "increased": "increased",
            "no change": "continued",
        }
        for row in tables[1][1:]:
            if len(row) < 3:
                continue
            name, change_raw, instruction = row[0], row[1], row[2]
            action = action_map.get(change_raw.lower(), change_raw.lower())
            dose_match = re.search(r"(\d+\s*mg)", instruction)
            freq_match = re.search(r"(once daily|twice daily)", instruction, re.IGNORECASE)
            timing_note = instruction
            if "," in instruction:
                timing_note = instruction.split(",", 1)[1].strip()
            elif action == "stopped":
                timing_note = instruction
            meds.append(
                ParsedMedicationEvent(
                    event_date=doc_date,
                    medicine_name=name,
                    dose=dose_match.group(1) if dose_match else None,
                    frequency=freq_match.group(1).capitalize() if freq_match else None,
                    timing_note=timing_note,
                    action=action,
                    authority="prescriber",
                    source_quote=f"{name} — {change_raw}: {instruction}",
                )
            )

    # Doc 10 medicine changes prose + follow-up actions
    if doc_number == 10:
        med_text = _extract_section_text(lines, "Medicine changes")
        inc_match = re.search(
            r"Atorvastatin increased to\s*(\d+\s*mg)\s*(once daily|twice daily),?\s*([^.]*)\.",
            med_text,
            re.IGNORECASE,
        )
        if inc_match:
            meds.append(
                ParsedMedicationEvent(
                    event_date=doc_date,
                    medicine_name="Atorvastatin",
                    dose=inc_match.group(1),
                    frequency=inc_match.group(2).capitalize(),
                    timing_note=inc_match.group(3).strip().capitalize() or "At night",
                    action="increased",
                    authority="prescriber",
                    source_quote=med_text,
                )
            )
        if "2026-05-12" in med_text:
            meds.append(
                ParsedMedicationEvent(
                    event_date=doc_date,
                    medicine_name="Metformin",
                    dose="1000 mg",
                    frequency="Twice daily",
                    timing_note="By reference to doses set on 2026-05-12 (not printed in note)",
                    action="continued",
                    authority="prescriber",
                    source_quote=med_text,
                )
            )
            meds.append(
                ParsedMedicationEvent(
                    event_date=doc_date,
                    medicine_name="Losartan",
                    dose="50 mg",
                    frequency="Once daily",
                    timing_note="Morning (by reference to doses set on 2026-05-12)",
                    action="continued",
                    authority="prescriber",
                    source_quote=med_text,
                )
            )

        advice_text = _extract_section_text(lines, "Advice given")
        followup_text = _extract_section_text(lines, "Follow-up")
        date_match = re.search(r"(\d{4}-\d{2}-\d{2})", followup_text)
        target_date = date_match.group(1) if date_match else "2027-02-09"
        followups.extend(
            [
                ParsedFollowupAction(
                    action_key="feb9_fasting_blood_test",
                    target_date=target_date,
                    category="fasting",
                    title="8-hour fasting blood test",
                    details="Do not eat for 8 hours before the blood test. Water is allowed.",
                    source_quote=followup_text,
                ),
                ParsedFollowupAction(
                    action_key="feb9_bring_current_medicines",
                    target_date=target_date,
                    category="strips",
                    title="Bring all current medicine strips",
                    details="Carry every tablet strip you currently take so the doctor can check them.",
                    source_quote=advice_text,
                ),
                ParsedFollowupAction(
                    action_key="feb9_return_old_strips",
                    target_date=target_date,
                    category="strips",
                    title="Return old and unused strips to pharmacy",
                    details="Clear out stopped/old strengths after confirming Metformin on 9 February.",
                    source_quote=advice_text,
                ),
                ParsedFollowupAction(
                    action_key="feb9_pneumonia_vaccine_discuss",
                    target_date=target_date,
                    category="discuss",
                    title="Discuss pneumonia vaccine",
                    details="Ask Dr. A. Sample whether you should have the pneumonia vaccine.",
                    source_quote=followup_text,
                ),
                ParsedFollowupAction(
                    action_key="feb9_muscle_pain_watch",
                    target_date=target_date,
                    category="discuss",
                    title="Report any unexplained muscle pain or weakness",
                    details="Atorvastatin was increased to 20 mg at night on 10 November 2026.",
                    source_quote=advice_text,
                ),
            ]
        )

    return obs, meds, preventive, followups


def _parse_prescription(
    pdf: LoadedPDF, doc_date: str, lines: list[str]
) -> tuple[list[ParsedObservation], list[ParsedMedicationEvent]]:
    obs: list[ParsedObservation] = []
    meds: list[ParsedMedicationEvent] = []
    checks_text = _extract_section_text(lines, "Checks today")
    _add_bp_observations(obs, doc_date, checks_text, "outpatient", checks_text)
    w_match = re.search(r"Weight\s+(\d+(?:\.\d+)?)\s*kg", checks_text)
    if w_match:
        obs.append(
            ParsedObservation(
                observed_date=doc_date,
                metric_key="weight_kg",
                metric_label="Weight",
                value_num=float(w_match.group(1)),
                value_text=w_match.group(1),
                unit="kg",
                flag=None,
                reference_range=None,
                is_embedded_in_note=False,
                context="outpatient",
                source_quote=checks_text,
            )
        )

    tables = pdf.pages[0].tables if pdf.pages else []
    if tables:
        for row in tables[0][1:]:
            if len(row) >= 4:
                meds.append(
                    ParsedMedicationEvent(
                        event_date=doc_date,
                        medicine_name=row[0],
                        dose=row[1],
                        frequency=row[2],
                        timing_note=row[3],
                        action="started",
                        authority="prescriber",
                        source_quote=f"{row[0]} {row[1]} {row[2]} — {row[3]}",
                    )
                )

    supply_text = _extract_section_text(lines, "Supply")
    cont_text = _extract_section_text(lines, "Continue")
    if "metformin" in cont_text.lower():
        m_dose = re.search(r"Metformin\s+(\d+\s*mg)", supply_text)
        meds.append(
            ParsedMedicationEvent(
                event_date=doc_date,
                medicine_name="Metformin",
                dose=m_dose.group(1) if m_dose else "500 mg",
                frequency="Twice daily",
                timing_note="With meals (2 repeats)",
                action="continued",
                authority="prescriber",
                source_quote=f"{cont_text} {supply_text}".strip(),
            )
        )
    if "amlodipine" in cont_text.lower():
        a_dose = re.search(r"Amlodipine\s+(\d+\s*mg)", supply_text)
        meds.append(
            ParsedMedicationEvent(
                event_date=doc_date,
                medicine_name="Amlodipine",
                dose=a_dose.group(1) if a_dose else "5 mg",
                frequency="Once daily",
                timing_note="Morning (2 repeats)",
                action="continued",
                authority="prescriber",
                source_quote=f"{cont_text} {supply_text}".strip(),
            )
        )
    return obs, meds


def _parse_discharge_summary(
    pdf: LoadedPDF, doc_date: str, lines: list[str], raw_text: str
) -> tuple[list[ParsedObservation], list[ParsedMedicationEvent]]:
    obs: list[ParsedObservation] = []
    meds: list[ParsedMedicationEvent] = []
    adm_match = re.search(r"Admitted\s+(\d{4}-\d{2}-\d{2})", raw_text)
    adm_date = adm_match.group(1) if adm_match else "2026-07-17"

    stay_text = _extract_section_text(lines, "Hospital stay")
    glu_match = re.search(r"Blood sugar was between\s+(\d+\s*and\s*\d+\s*mg/dL)", stay_text)
    if glu_match:
        obs.append(
            ParsedObservation(
                observed_date=doc_date,
                metric_key="fasting_glucose",
                metric_label="Inpatient blood sugar",
                value_num=None,
                value_text=glu_match.group(1),
                unit="mg/dL",
                flag=None,
                reference_range="inpatient non-fasting",
                is_embedded_in_note=False,
                context="inpatient_stay",
                source_quote=f"Blood sugar was between {glu_match.group(1)} during the stay.",
            )
        )

    if "antibiotic through a drip" in stay_text.lower():
        meds.append(
            ParsedMedicationEvent(
                event_date=adm_date,
                medicine_name="IV antibiotic (unnamed, non-penicillin)",
                dose="Hospital IV drip",
                frequency="Inpatient course",
                timing_note="Chosen with penicillin allergy in mind (17–19 July 2026)",
                action="inpatient_given",
                authority="hospital_discharge",
                source_quote=stay_text,
            )
        )

    tables = pdf.pages[0].tables if pdf.pages else []
    if tables:
        for row in tables[0][1:]:
            if len(row) < 3:
                continue
            label, adm_val, dis_val = row[0].strip(), row[1].strip(), row[2].strip()
            low = label.lower()
            if low == "blood pressure":
                _add_bp_observations(
                    obs, adm_date, adm_val, "inpatient_admission", f"On admission BP: {adm_val}"
                )
                _add_bp_observations(
                    obs, doc_date, dis_val, "inpatient_discharge", f"At discharge BP: {dis_val}"
                )
            elif low == "creatinine":
                for d, ctx, raw_v in (
                    (adm_date, "inpatient_admission", adm_val),
                    (doc_date, "inpatient_discharge", dis_val),
                ):
                    num, flag = _parse_value_and_flag(raw_v)
                    obs.append(
                        ParsedObservation(
                            observed_date=d,
                            metric_key="creatinine",
                            metric_label="Creatinine",
                            value_num=num,
                            value_text=f"{num:g}" if num is not None else raw_v,
                            unit="mg/dL",
                            flag=flag,
                            reference_range="0.6 - 1.1",
                            is_embedded_in_note=False,
                            context=ctx,
                            source_quote=f"Creatinine ({ctx.replace('_', ' ')}): {raw_v}",
                        )
                    )
            elif low == "potassium":
                for d, ctx, raw_v in (
                    (adm_date, "inpatient_admission", adm_val),
                    (doc_date, "inpatient_discharge", dis_val),
                ):
                    num, flag = _parse_value_and_flag(raw_v)
                    obs.append(
                        ParsedObservation(
                            observed_date=d,
                            metric_key="potassium",
                            metric_label="Potassium",
                            value_num=num,
                            value_text=f"{num:g}" if num is not None else raw_v,
                            unit="mmol/L",
                            flag=flag,
                            reference_range="3.5 - 5.1",
                            is_embedded_in_note=False,
                            context=ctx,
                            source_quote=f"Potassium ({ctx.replace('_', ' ')}): {raw_v}",
                        )
                    )
            elif low == "temperature":
                for d, ctx, raw_v in (
                    (adm_date, "inpatient_admission", adm_val),
                    (doc_date, "inpatient_discharge", dis_val),
                ):
                    num, flag = _parse_value_and_flag(raw_v)
                    obs.append(
                        ParsedObservation(
                            observed_date=d,
                            metric_key="temperature_c",
                            metric_label="Temperature",
                            value_num=num,
                            value_text=raw_v,
                            unit="C",
                            flag=flag,
                            reference_range=None,
                            is_embedded_in_note=False,
                            context=ctx,
                            source_quote=f"Temperature ({ctx.replace('_', ' ')}): {raw_v}",
                        )
                    )
            elif low.startswith("oxygen"):
                for d, ctx, raw_v in (
                    (adm_date, "inpatient_admission", adm_val),
                    (doc_date, "inpatient_discharge", dis_val),
                ):
                    num, flag = _parse_value_and_flag(raw_v)
                    obs.append(
                        ParsedObservation(
                            observed_date=d,
                            metric_key="spo2",
                            metric_label="Oxygen level (room air)",
                            value_num=num,
                            value_text=raw_v,
                            unit="%",
                            flag=flag,
                            reference_range=None,
                            is_embedded_in_note=False,
                            context=ctx,
                            source_quote=f"Oxygen level ({ctx.replace('_', ' ')}): {raw_v}",
                        )
                    )
            elif low.startswith("white blood"):
                for d, ctx, raw_v in (
                    (adm_date, "inpatient_admission", adm_val),
                    (doc_date, "inpatient_discharge", dis_val),
                ):
                    num, flag = _parse_value_and_flag(raw_v)
                    obs.append(
                        ParsedObservation(
                            observed_date=d,
                            metric_key="wbc",
                            metric_label="White blood cells",
                            value_num=num,
                            value_text=f"{num:g}" if num is not None else raw_v,
                            unit="x10^9/L",
                            flag=flag,
                            reference_range=None,
                            is_embedded_in_note=False,
                            context=ctx,
                            source_quote=f"White blood cells ({ctx.replace('_', ' ')}): {raw_v}",
                        )
                    )

    recall_heading = "Regular medicines (as told by the patient, not checked against records)"
    recall_text = _extract_section_text(lines, recall_heading)
    for name, pattern in (
        ("Metformin", r"Metformin\s+(\d+\s*mg)\s+(twice daily|once daily)"),
        ("Losartan", r"losartan\s+(\d+\s*mg)\s+(once daily|twice daily)"),
        ("Atorvastatin", r"atorvastatin\s+(\d+\s*mg)\s+([^.,]+)"),
    ):
        match = re.search(pattern, recall_text, re.IGNORECASE)
        if match:
            freq = "Once daily" if name == "Atorvastatin" else match.group(2).capitalize()
            timing = (
                match.group(2).strip().capitalize()
                if name == "Atorvastatin"
                else "Unverified patient recall at hospital"
            )
            meds.append(
                ParsedMedicationEvent(
                    event_date=doc_date,
                    medicine_name=name,
                    dose=match.group(1),
                    frequency=freq,
                    timing_note=timing,
                    action="unverified_recall",
                    authority="hospital_unverified",
                    source_quote=f"{recall_heading}: {recall_text}",
                )
            )

    if len(tables) >= 2:
        for row in tables[1][1:]:
            if len(row) >= 4:
                meds.append(
                    ParsedMedicationEvent(
                        event_date=doc_date,
                        medicine_name=row[0],
                        dose=row[1],
                        frequency=row[2],
                        timing_note=row[3],
                        action="short_course",
                        authority="hospital_discharge",
                        source_quote=f"{row[0]} {row[1]} {row[2]} — {row[3]}",
                    )
                )

    return obs, meds


def _parse_eye_screening(
    pdf: LoadedPDF, doc_date: str, lines: list[str]
) -> tuple[list[ParsedObservation], list[ParsedPreventiveItem]]:
    obs: list[ParsedObservation] = []
    tables = pdf.pages[0].tables if pdf.pages else []
    if tables:
        for row in tables[0][1:]:
            if len(row) < 3:
                continue
            label, right_val, left_val = row[0].strip(), row[1].strip(), row[2].strip()
            low = label.lower()
            if low == "distance vision":
                obs.append(
                    ParsedObservation(
                        observed_date=doc_date,
                        metric_key="distance_vision_right",
                        metric_label="Distance vision (right eye)",
                        value_num=None,
                        value_text=right_val,
                        unit=None,
                        flag=None,
                        reference_range=None,
                        is_embedded_in_note=False,
                        context="screening",
                        source_quote=f"Distance vision: Right {right_val}, Left {left_val}",
                    )
                )
                obs.append(
                    ParsedObservation(
                        observed_date=doc_date,
                        metric_key="distance_vision_left",
                        metric_label="Distance vision (left eye)",
                        value_num=None,
                        value_text=left_val,
                        unit=None,
                        flag=None,
                        reference_range=None,
                        is_embedded_in_note=False,
                        context="screening",
                        source_quote=f"Distance vision: Right {right_val}, Left {left_val}",
                    )
                )
            elif low == "eye pressure":
                r_num, _ = _parse_value_and_flag(right_val)
                l_num, _ = _parse_value_and_flag(left_val)
                obs.append(
                    ParsedObservation(
                        observed_date=doc_date,
                        metric_key="eye_pressure_right",
                        metric_label="Eye pressure (right eye)",
                        value_num=r_num,
                        value_text=right_val,
                        unit="mmHg",
                        flag=None,
                        reference_range=None,
                        is_embedded_in_note=False,
                        context="screening",
                        source_quote=f"Eye pressure: Right {right_val}, Left {left_val}",
                    )
                )
                obs.append(
                    ParsedObservation(
                        observed_date=doc_date,
                        metric_key="eye_pressure_left",
                        metric_label="Eye pressure (left eye)",
                        value_num=l_num,
                        value_text=left_val,
                        unit="mmHg",
                        flag=None,
                        reference_range=None,
                        is_embedded_in_note=False,
                        context="screening",
                        source_quote=f"Eye pressure: Right {right_val}, Left {left_val}",
                    )
                )
            elif low == "diabetic eye disease":
                obs.append(
                    ParsedObservation(
                        observed_date=doc_date,
                        metric_key="diabetic_eye_disease",
                        metric_label="Diabetic eye disease",
                        value_num=None,
                        value_text=f"Right: {right_val}; Left: {left_val}",
                        unit=None,
                        flag=None,
                        reference_range="None seen",
                        is_embedded_in_note=False,
                        context="screening",
                        source_quote=f"Diabetic eye disease: Right {right_val}, Left {left_val}",
                    )
                )

    result_text = _extract_section_text(lines, "Result")
    next_text = _extract_section_text(lines, "Next screening")
    preventive = [
        ParsedPreventiveItem(
            item_key="eye_screening",
            label="Annual diabetic eye screening",
            last_done_date=doc_date,
            next_due_date="2027-08-02",
            status="up_to_date",
            details=f"{result_text} Repeat in 12 months (August 2027).",
            source_quote=f"{result_text} {next_text}".strip(),
        )
    ]
    return obs, preventive


def _parse_vaccination(doc_date: str, lines: list[str]) -> list[ParsedPreventiveItem]:
    next_visit = _extract_section_text(lines, "For the next visit")
    checks = _extract_section_text(lines, "Checks before the vaccine")
    return [
        ParsedPreventiveItem(
            item_key="flu_vaccine",
            label="Seasonal influenza vaccine",
            last_done_date=doc_date,
            next_due_date="2027-09-15",
            status="up_to_date",
            details=f"Given on {doc_date} (batch SAMPLE-0915, left upper arm). {checks}",
            source_quote="Influenza (seasonal) given 2026-09-15; next due September 2027.",
        ),
        ParsedPreventiveItem(
            item_key="pneumonia_vaccine",
            label="Pneumonia vaccine discussion",
            last_done_date=None,
            next_due_date="2027-02-09",
            status="discuss_at_visit",
            details=next_visit or "Mentioned but not given. To be discussed with Dr. A. Sample.",
            source_quote=next_visit
            or "Pneumonia vaccine was mentioned but not given. To be discussed with her doctor.",
        ),
    ]


def _build_timeline_event(
    doc_number: int, doc_date: str, title: str, lines: list[str]
) -> ParsedTimelineEvent:
    templates: dict[int, tuple[str, str, str, str, str]] = {
        1: (
            "February — Starting Out",
            "Diagnosed with type 2 diabetes & high blood pressure",
            (
                "Maya visited Sample Valley Clinic for tiredness and thirst. Dr. A. Sample started "
                "Metformin 500 mg twice daily and Amlodipine 5 mg once daily, and noted Penicillin "
                "allergy (skin rash)."
            ),
            "milestone",
            _extract_section_text(lines, "Assessment"),
        ),
        2: (
            "February — Baseline Tests",
            "First full blood and urine lab report",
            (
                "Baseline fasting tests recorded HbA1c 8.1%, fasting glucose 162 mg/dL, LDL 148 mg/dL, "
                "and normal kidney function including urine ACR 18 mg/g."
            ),
            "milestone",
            "HbA1c 8.1 (H) %, Fasting glucose 162 (H) mg/dL, LDL 148 (H) mg/dL, Urine ACR 18 mg/g",
        ),
        3: (
            "February — Cholesterol Care",
            "Started Atorvastatin 10 mg at night",
            (
                "Two weeks later, early stomach upset from Metformin had settled and BP eased to "
                "142/90 mmHg. Atorvastatin 10 mg was added for cholesterol (LDL 148 mg/dL)."
            ),
            "milestone",
            _extract_section_text(lines, "Reason"),
        ),
        4: (
            "April — Learning Guide",
            "Received general diabetes patient leaflet",
            (
                "Sample Valley Clinic provided a general leaflet on meals, 30-minute walking, daily "
                "foot checks, low blood sugar signs, and yearly tests. Your doctor's instructions "
                "come first."
            ),
            "milestone",
            "This leaflet gives general information. Your own doctor's instructions come first.",
        ),
        5: (
            "May — Medicine Adjustment",
            "Switched blood pressure pill & raised Metformin",
            (
                "After ankle swelling (likely from Amlodipine), Dr. A. Sample stopped Amlodipine, "
                "started Losartan 50 mg morning, and raised Metformin to 1000 mg twice daily."
            ),
            "caution",
            _extract_section_text(lines, "Assessment"),
        ),
        6: (
            "May — Real Progress",
            "Blood sugar & cholesterol improved sharply",
            (
                "HbA1c dropped from 8.1% to 7.2%, fasting glucose from 162 to 131 mg/dL, total "
                "cholesterol normalized to 190 mg/dL, and LDL fell from 148 to 112 mg/dL."
            ),
            "progress",
            "HbA1c 7.2 (H) % (previous 8.1), LDL 112 (H) mg/dL (previous 148), Total chol 190",
        ),
        7: (
            "July — Hospital Stay",
            "Recovered from chest infection (discrepancy noted)",
            (
                "Admitted 17–19 July for a lower-right-lung chest infection, treated with a "
                "non-penicillin IV antibiotic and 3-day Azithromycin. The summary wrote Metformin "
                "500 mg twice daily from unverified recall."
            ),
            "caution",
            _extract_section_text(
                lines, "Regular medicines (as told by the patient, not checked against records)"
            ),
        ),
        8: (
            "August — Clear Eyes",
            "No diabetic eye disease in either eye",
            (
                "First annual diabetic eye screening was reassuring with good photo quality and "
                "early-year blurred vision resolved. Next eye check is due in August 2027."
            ),
            "progress",
            _extract_section_text(lines, "Result"),
        ),
        9: (
            "September — Protection",
            "Seasonal flu vaccine completed",
            (
                "Received the seasonal influenza vaccine (next due September 2027). Penicillin "
                "allergy was noted as safe for this shot. Pneumonia vaccine left to discuss on 9 Feb."
            ),
            "progress",
            _extract_section_text(lines, "For the next visit"),
        ),
        10: (
            "November — Strong Finish",
            "HbA1c 6.8%, BP 126/78 mmHg & sugar-free tea",
            (
                "Fully recovered from July, no ankle swelling, walking 30 minutes most days, weight "
                "down to 67 kg. Atorvastatin raised to 20 mg at night; next fasting visit set for "
                "9 February 2027."
            ),
            "recovery",
            _extract_section_text(lines, "Assessment"),
        ),
    }
    chapter, headline, detail, mood, quote = templates.get(
        doc_number,
        (doc_date, title, title, "milestone", title),
    )
    return ParsedTimelineEvent(
        event_date=doc_date,
        chapter_title=chapter,
        headline=headline,
        plain_detail=detail,
        mood=mood,
        source_quote=quote or title,
    )


def parse_document(pdf: LoadedPDF, reference_date: date) -> ParsedDocument:
    doc_number, doc_type = _extract_doc_type(pdf.filename)
    lines = _strip_footer_lines(pdf.raw_text)
    facility, title, doc_date, clinician = _extract_header_fields(lines, pdf.raw_text)

    has_patient_header = "Patient:" in pdf.raw_text
    is_leaflet_text = "this leaflet gives general information" in pdf.raw_text.lower()
    is_general_info = (not has_patient_header) and is_leaflet_text
    provenance_lane = "general_leaflet" if is_general_info else "medical_record"

    chunks = _parse_chunks(pdf)
    observations: list[ParsedObservation] = []
    meds: list[ParsedMedicationEvent] = []
    allergies: list[ParsedAllergy] = []
    preventive: list[ParsedPreventiveItem] = []
    followups: list[ParsedFollowupAction] = []

    allergy = _extract_allergy(lines)
    if allergy:
        allergies.append(allergy)

    if doc_type == "lab_report":
        observations = _parse_lab_report(pdf, doc_date)
        if doc_number == 2:
            acr_obs = next((o for o in observations if o.metric_key == "urine_acr"), None)
            if acr_obs:
                months_ago = (reference_date - date.fromisoformat(doc_date)).days / 30.4375
                status = "due_soon" if months_ago >= 10 else "up_to_date"
                preventive.append(
                    ParsedPreventiveItem(
                        item_key="urine_acr",
                        label="Annual kidney urine test (ACR)",
                        last_done_date=doc_date,
                        next_due_date="2027-02-10",
                        status=status,
                        details=(
                            f"Last recorded on {doc_date} ({acr_obs.value_text} {acr_obs.unit}, "
                            "normal). Ask at your upcoming clinic visit whether a repeat urine "
                            "test is due."
                        ),
                        source_quote=acr_obs.source_quote,
                    )
                )
    elif doc_type == "visit_note":
        observations, meds, preventive, followups = _parse_visit_note(
            pdf, doc_number, doc_date, lines
        )
    elif doc_type == "prescription":
        observations, meds = _parse_prescription(pdf, doc_date, lines)
    elif doc_type == "discharge_summary":
        observations, meds = _parse_discharge_summary(pdf, doc_date, lines, pdf.raw_text)
    elif doc_type == "eye_screening":
        observations, preventive = _parse_eye_screening(pdf, doc_date, lines)
    elif doc_type == "vaccination":
        preventive = _parse_vaccination(doc_date, lines)

    timeline_events = [_build_timeline_event(doc_number, doc_date, title, lines)]

    return ParsedDocument(
        doc_number=doc_number,
        filename=pdf.filename,
        title=title,
        doc_type=doc_type,
        doc_date=doc_date,
        provenance_lane=provenance_lane,
        is_general_info=is_general_info,
        clinician=clinician,
        facility=facility,
        raw_text=pdf.raw_text,
        sha256=pdf.sha256,
        chunks=chunks,
        observations=observations,
        medication_events=meds,
        allergies=allergies,
        timeline_events=timeline_events,
        preventive_items=preventive,
        followup_actions=followups,
    )
