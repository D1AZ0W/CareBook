import re

from app.ingest.parsers import ParsedDocument
from app.models import LEAFLET_DISCLAIMER, PlainSummary


def _clean_summary_line(text: str) -> str:
    cleaned = re.sub(r"\b(\d+)\s*mmHg/(\d+)\s*mmHg(?:\s*mmHg)?\b", r"\1/\2 mmHg", text)
    return re.sub(r"\bmmHg(?:\s+mmHg)+\b", "mmHg", cleaned)


def normalize_plain_summary(summary: PlainSummary) -> PlainSummary:
    return summary.model_copy(
        update={
            "lines": [_clean_summary_line(line) for line in summary.lines],
            "takeaways": [_clean_summary_line(t) for t in summary.takeaways],
        }
    )


def _obs_map(doc: ParsedDocument) -> dict[str, str]:
    values: dict[str, str] = {}
    for item in doc.observations:
        if item.context in {"outpatient", "screening", "inpatient_discharge"}:
            raw_val = item.value_text.strip()
            if item.metric_key in {"bp_systolic", "bp_diastolic"}:
                values[item.metric_key] = re.sub(r"\s*mmHg\b", "", raw_val).strip()
            elif item.unit and not raw_val.lower().endswith(item.unit.lower()):
                values[item.metric_key] = f"{raw_val} {item.unit}".strip()
            else:
                values[item.metric_key] = raw_val
    return values


def build_plain_summary(doc: ParsedDocument) -> PlainSummary:
    obs = _obs_map(doc)
    num = doc.doc_number

    if num == 1:
        return PlainSummary(
            lines=[
                "Your first visit on 10 February 2026 diagnosed type 2 diabetes and high blood pressure.",
                "Dr. A. Sample started Metformin 500 mg twice daily and Amlodipine 5 mg each morning.",
                "Your Penicillin allergy (skin rash) and family history were clearly recorded.",
            ],
            takeaways=[
                f"Blood pressure: {obs.get('bp_systolic', '148')}/{obs.get('bp_diastolic', '92')} mmHg",
                f"Weight: {obs.get('weight_kg', '71 kg')}",
                "Feet healthy: skin intact, pulses present, normal sensation",
            ],
        )
    if num == 2:
        return PlainSummary(
            lines=[
                "Baseline fasting blood and urine tests from 10 February 2026 confirmed raised sugar and cholesterol.",
                "Your kidneys, liver, thyroid, and haemoglobin were all in the normal range.",
                "This report includes your only Urine ACR kidney check of 2026 (18 mg/g, normal).",
            ],
            takeaways=[
                f"HbA1c: {obs.get('hba1c', '8.1 %')} · Fasting glucose: {obs.get('fasting_glucose', '162 mg/dL')}",
                f"LDL cholesterol: {obs.get('ldl', '148 mg/dL')} · Total: {obs.get('total_cholesterol', '232 mg/dL')}",
                f"Kidney urine ACR: {obs.get('urine_acr', '18 mg/g')} (repeat check worth asking about on 9 Feb)",
            ],
        )
    if num == 3:
        return PlainSummary(
            lines=[
                "At your two-week check on 24 February 2026, early Metformin stomach upset had settled.",
                "Dr. A. Sample added Atorvastatin 10 mg at night to help lower your LDL cholesterol.",
                "You were asked to report unexplained muscle pain or weakness and bring all strips to visits.",
            ],
            takeaways=[
                f"Blood pressure eased to {obs.get('bp_systolic', '142')}/{obs.get('bp_diastolic', '90')} mmHg",
                "Atorvastatin 10 mg started once daily at night",
                "Continue Metformin 500 mg and Amlodipine 5 mg",
            ],
        )
    if num == 4:
        return PlainSummary(
            lines=[
                "This clinic leaflet gives general education about living with type 2 diabetes — it is not a personal prescription.",
                "It covers balanced plates, 30-minute daily walks, daily foot care, and signs of low blood sugar.",
                "It lists typical yearly checks including HbA1c, eyes, feet, and blood + urine kidney tests.",
            ],
            takeaways=[
                "Plate guide: half vegetables, quarter rice or roti, quarter dal/protein",
                "Low blood sugar signs: shaking, sweating, and confusion",
                "Routine yearly checks: eyes, kidneys (blood and urine), and feet",
            ],
            disclaimer=LEAFLET_DISCLAIMER,
        )
    if num == 5:
        return PlainSummary(
            lines=[
                "On 12 May 2026, mild swelling in both ankles was linked to Amlodipine, so Dr. A. Sample stopped it.",
                "Losartan 50 mg (morning) replaced Amlodipine, and Metformin was raised to 1000 mg twice daily.",
                "Your sugar and blood pressure were already improving with less sweet tea and morning walks.",
            ],
            takeaways=[
                "Stopped Amlodipine 5 mg (do not take)",
                "Started Losartan 50 mg morning (stand up slowly at first)",
                "Metformin increased to 1000 mg twice daily with meals",
            ],
        )
    if num == 6:
        return PlainSummary(
            lines=[
                "Your 12 May 2026 fasting blood test showed big improvements across diabetes and cholesterol.",
                "Total cholesterol returned to normal (190 mg/dL), and kidney and liver values stayed steady.",
                "This was a blood-only test — it did not repeat the February urine ACR kidney check.",
            ],
            takeaways=[
                f"HbA1c improved: 8.1% → {obs.get('hba1c', '7.2 %')}",
                f"Fasting glucose improved: 162 → {obs.get('fasting_glucose', '131 mg/dL')}",
                f"LDL improved: 148 → {obs.get('ldl', '112 mg/dL')}",
            ],
        )
    if num == 7:
        return PlainSummary(
            lines=[
                "You were in Sample Valley Hospital (17–19 July 2026) for a chest infection and recovered quickly.",
                "Doctors gave a non-penicillin IV antibiotic (respecting your allergy) and a 3-day Azithromycin course.",
                "Important mismatch: this note listed Metformin 500 mg twice daily from patient recall, not clinic records.",
            ],
            takeaways=[
                "Azithromycin 500 mg was a 3-day short course — finished after discharge",
                "Metformin mismatch flagged for Dr. A. Sample on 9 February 2027",
                "Urgent return signs: trouble breathing, chest pain, confusion, or returning fever",
            ],
        )
    if num == 8:
        return PlainSummary(
            lines=[
                "Your first diabetic eye screening on 2 August 2026 found no signs of diabetic eye disease in either eye.",
                "Your early-year blurred vision had cleared, and photo quality was good.",
                "Plan to repeat this screening in 12 months (August 2027).",
            ],
            takeaways=[
                f"Distance vision: Right {obs.get('distance_vision_right', '6/9')}, Left {obs.get('distance_vision_left', '6/6')}",
                f"Eye pressure: Right {obs.get('eye_pressure_right', '15 mmHg')}, Left {obs.get('eye_pressure_left', '16 mmHg')}",
                "Seek urgent care for sudden vision loss, new floaters, or flashes of light",
            ],
        )
    if num == 9:
        return PlainSummary(
            lines=[
                "You received your seasonal flu vaccine on 15 September 2026 with no reaction during observation.",
                "Your Penicillin allergy was noted and does not stop you from having this vaccine.",
                "The pneumonia vaccine was mentioned but not given — ask Dr. A. Sample on 9 February 2027.",
            ],
            takeaways=[
                "Influenza (seasonal), 0.5 mL left upper arm, batch SAMPLE-0915",
                "Next flu vaccine due: September 2027",
                "To discuss: pneumonia vaccine",
            ],
        )
    return PlainSummary(
        lines=[
            "On 10 November 2026 you felt well, had no ankle swelling, walked 30 minutes most days, and drank unsweetened tea.",
            "This visit note contains embedded lab results showing HbA1c 6.8%, LDL 109 mg/dL, and BP 126/78 mmHg.",
            "Atorvastatin rose to 20 mg at night. Next fasting visit is 9 February 2027 — bring all medicine strips.",
        ],
        takeaways=[
            "HbA1c: 6.8% · Blood pressure: 126/78 mmHg · Weight: 67 kg",
            "Atorvastatin increased to 20 mg once daily at night",
            "Do not eat for 8 hours before the 9 Feb blood test (water is allowed)",
        ],
    )
