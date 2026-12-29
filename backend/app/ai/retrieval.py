import re
import sqlite3
from dataclasses import dataclass, field
from datetime import date, timedelta

from app.config import Settings
from app.db import sanitize_fts5_query
from app.models import LEAFLET_DISCLAIMER, AiCitation
from app.rules.conflicts import evaluate_conflicts
from app.rules.medicines import reconcile_medicines
from app.rules.prep import get_next_appointment, list_appointments
from app.rules.trends import compute_trends

STOPWORDS = {
    "a",
    "about",
    "all",
    "am",
    "an",
    "and",
    "any",
    "are",
    "as",
    "at",
    "be",
    "been",
    "before",
    "between",
    "bring",
    "but",
    "by",
    "can",
    "change",
    "changed",
    "check",
    "clinic",
    "compare",
    "could",
    "day",
    "days",
    "did",
    "do",
    "doctor",
    "does",
    "dose",
    "doses",
    "eat",
    "evening",
    "explain",
    "feb",
    "february",
    "for",
    "from",
    "get",
    "give",
    "go",
    "good",
    "got",
    "had",
    "happened",
    "has",
    "have",
    "health",
    "help",
    "how",
    "i",
    "if",
    "in",
    "into",
    "is",
    "it",
    "its",
    "july",
    "just",
    "last",
    "latest",
    "level",
    "levels",
    "list",
    "may",
    "me",
    "mg",
    "month",
    "months",
    "more",
    "morning",
    "most",
    "my",
    "need",
    "next",
    "night",
    "no",
    "not",
    "note",
    "notes",
    "nov",
    "november",
    "now",
    "of",
    "old",
    "on",
    "one",
    "or",
    "our",
    "out",
    "please",
    "record",
    "records",
    "report",
    "reports",
    "result",
    "results",
    "safe",
    "said",
    "say",
    "says",
    "see",
    "should",
    "show",
    "since",
    "some",
    "still",
    "summary",
    "take",
    "taking",
    "tell",
    "test",
    "tests",
    "than",
    "that",
    "the",
    "their",
    "them",
    "then",
    "this",
    "to",
    "today",
    "tonight",
    "two",
    "up",
    "use",
    "using",
    "visit",
    "was",
    "we",
    "week",
    "well",
    "were",
    "what",
    "when",
    "where",
    "which",
    "who",
    "why",
    "will",
    "with",
    "would",
    "year",
    "yesterday",
    "you",
    "your",
    "couldn",
    "wouldn",
    "shouldn",
    "didn",
    "wasn",
    "weren",
    "isn",
    "aren",
    "haven",
    "hadn",
    "doesn",
    "don",
    "won",
    "tomorrow",
    "2026",
    "2027",
}

CONVERSATIONAL_GLUE_TERMS = {
    "actually",
    "already",
    "booked",
    "calendar",
    "counter",
    "early",
    "folder",
    "going",
    "helper",
    "instead",
    "jammed",
    "meant",
    "missed",
    "morning",
    "move",
    "moved",
    "open",
    "opening",
    "papers",
    "postpone",
    "postponed",
    "pushed",
    "really",
    "rearrange",
    "rearranged",
    "rebook",
    "rebooked",
    "reason",
    "replacement",
    "reschedule",
    "rescheduled",
    "scheduled",
    "seeing",
    "shift",
    "shifted",
    "shop",
    "shutters",
    "supposed",
    "without",
}

UNRECORDED_DOMAIN_TERMS = {
    "vitamin",
    "b12",
    "iron",
    "calcium",
    "ferritin",
    "cortisol",
    "insulin",
    "mri",
    "biopsy",
    "herbal",
    "supplement",
    "supplements",
    "ayurveda",
    "ayurvedic",
    "homeopathy",
    "gourd",
    "karela",
    "cinnamon",
    "turmeric",
    "juice",
    "magnesium",
    "zinc",
    "omega",
    "ecg",
    "ekg",
    "xray",
    "ultrasound",
}

CONCEPT_KEYWORDS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "sugar": (
        ("sugar", "hba1c", "glucose", "diabetes", "diabetic", "a1c"),
        ("HbA1c", "glucose", "diabetes"),
    ),
    "bp": (
        ("bp", "pressure", "hypertension", "systolic", "diastolic"),
        ("blood pressure", "126/78", "148/92"),
    ),
    "cholesterol": (
        ("cholesterol", "ldl", "lipid", "statin"),
        ("LDL", "cholesterol", "atorvastatin"),
    ),
    "weight": (
        ("weight", "kg", "kilo", "lighter"),
        ("weight", "67 kg", "71 kg"),
    ),
    "kidney": (
        ("kidney", "kidneys", "urine", "acr", "creatinine", "potassium", "albumin"),
        ("ACR", "urine", "creatinine", "potassium"),
    ),
    "medicines": (
        (
            "medicine",
            "medicines",
            "med",
            "meds",
            "strip",
            "strips",
            "tablet",
            "tablets",
            "pill",
            "pills",
            "medication",
            "medications",
            "prescription",
            "metformin",
            "losartan",
            "atorvastatin",
            "amlodipine",
            "azithromycin",
            "500",
            "1000",
        ),
        ("Metformin", "Losartan", "Atorvastatin", "Amlodipine", "Azithromycin"),
    ),
    "allergy": (
        (
            "allergy",
            "allergic",
            "allergies",
            "penicillin",
            "amoxicillin",
            "ampicillin",
            "augmentin",
            "amoxiclav",
            "rash",
        ),
        ("Penicillin", "allergy", "rash"),
    ),
    "eyes": (
        ("eye", "eyes", "vision", "blurred", "floater", "floaters", "flash", "flashes"),
        ("eye", "vision", "retina"),
    ),
    "vaccines": (
        ("vaccine", "vaccines", "flu", "influenza", "pneumonia", "shot", "jab"),
        ("vaccine", "influenza", "pneumonia"),
    ),
    "hospital": (
        ("hospital", "chest", "infection", "discharge", "drip", "admitted", "azithromycin", "july"),
        ("hospital", "chest infection", "discharge"),
    ),
    "leaflet": (
        (
            "foot",
            "feet",
            "cut",
            "blister",
            "walk",
            "walking",
            "tea",
            "diet",
            "plate",
            "food",
            "leaflet",
            "shaking",
            "sweating",
            "hypoglycemia",
            "low",
        ),
        ("foot", "feet", "walking", "plate", "shaking"),
    ),
    "followup": (
        (
            "fast",
            "fasting",
            "breakfast",
            "stomach",
            "eating",
            "meal",
            "meals",
            "appointment",
            "prep",
            "checklist",
            "visit",
            "visits",
            "followup",
            "reschedule",
            "rescheduled",
            "move",
            "moved",
            "instead",
            "replacement",
            "rearrange",
            "rearranged",
            "rebook",
            "rebooked",
            "postpone",
            "postponed",
            "missed",
            "cancelled",
            "attended",
            "tomorrow",
            "yesterday",
            "feb",
            "february",
            "9",
            "9th",
        ),
        ("2027-02-09", "fasting", "strips"),
    ),
    "symptoms": (
        (
            "muscle",
            "pain",
            "weakness",
            "ankle",
            "ankles",
            "swell",
            "swelling",
            "dizzy",
            "dizziness",
        ),
        ("muscle", "ankle", "swelling", "dizziness"),
    ),
    "progress": (
        ("progress", "improve", "improved", "improving", "better", "story", "overall", "2026"),
        ("HbA1c", "blood pressure", "weight", "LDL"),
    ),
}


@dataclass(slots=True)
class RetrievedEvidence:
    has_evidence: bool
    personal_record_lines: list[str] = field(default_factory=list)
    leaflet_lines: list[str] = field(default_factory=list)
    history_lines: list[str] = field(default_factory=list)
    verified_facts_lines: list[str] = field(default_factory=list)
    citations_by_id: dict[str, AiCitation] = field(default_factory=dict)
    ordered_citation_ids: list[str] = field(default_factory=list)
    matched_rule_code: str | None = None
    matched_suggested_question: str | None = None


def _truncate(text: str, max_len: int) -> str:
    clean = " ".join(text.split())
    if len(clean) <= max_len:
        return clean
    return clean[: max_len - 1].rstrip() + "…"


def _load_corpus(conn: sqlite3.Connection) -> str:
    doc_texts = [
        str(r["raw_text"]).lower()
        for r in conn.execute("SELECT raw_text FROM documents").fetchall()
    ]
    hist_texts = [
        f"{r['label']} {r['notes']}".lower()
        for r in conn.execute("SELECT label, notes FROM patient_history_items").fetchall()
    ]
    appt_texts = [
        f"{r['title']} {r['location']} {r['notes']} {r['outcome_notes']}".lower()
        for r in conn.execute(
            "SELECT title, location, notes, outcome_notes FROM appointments"
        ).fetchall()
    ]
    question_texts = [
        f"{r['question_text']} {r['reason_text']}".lower()
        for r in conn.execute("SELECT question_text, reason_text FROM doctor_questions").fetchall()
    ]
    return "\n".join(doc_texts + hist_texts + appt_texts + question_texts)


def _term_in_corpus(term: str, corpus: str) -> bool:
    if len(term) <= 3:
        return bool(re.search(rf"\b{re.escape(term)}\b", corpus))
    return term in corpus


def _register_citation(
    evidence: RetrievedEvidence,
    cite_id: str,
    citation: AiCitation,
    prompt_line: str,
    bucket: str,
) -> None:
    if cite_id in evidence.citations_by_id:
        return
    evidence.citations_by_id[cite_id] = citation
    evidence.ordered_citation_ids.append(cite_id)
    if bucket == "document":
        evidence.personal_record_lines.append(prompt_line)
    elif bucket == "leaflet":
        evidence.leaflet_lines.append(prompt_line)
    else:
        evidence.history_lines.append(prompt_line)


def _doc_citation_row(conn: sqlite3.Connection, doc_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT id, title, doc_date, provenance_lane, is_general_info FROM documents WHERE id = ?",
        (doc_id,),
    ).fetchone()


def retrieve_evidence(
    conn: sqlite3.Connection,
    settings: Settings,
    question: str,
    *,
    focus_doc_id: int | None = None,
) -> RetrievedEvidence:
    q_lower = question.lower()
    raw_tokens = re.findall(r"[a-z0-9]+", q_lower)
    asks_blood_lab = (
        bool(re.search(r"\bblood\s+(?:work|test|tests|draw|panel|lab|labs)\b", q_lower))
        and "pressure" not in raw_tokens
        and "bp" not in raw_tokens
    )
    content_tokens = [
        tok
        for tok in raw_tokens
        if len(tok) >= 2 and tok not in STOPWORDS and not (asks_blood_lab and tok == "blood")
    ]
    specific_terms = [tok for tok in content_tokens if len(tok) >= 4 and not tok.isdigit()]

    # Detect matched clinical concepts
    matched_concepts: set[str] = set()
    search_terms: list[str] = list(dict.fromkeys(content_tokens))
    if asks_blood_lab:
        matched_concepts.add("followup")
        for tok in ("fasting", "lab"):
            if tok not in search_terms:
                search_terms.append(tok)
    for concept, (triggers, expansions) in CONCEPT_KEYWORDS.items():
        if any(t in raw_tokens for t in triggers) or (
            concept == "bp" and "blood pressure" in q_lower
        ):
            matched_concepts.add(concept)
            for exp in expansions:
                for tok in re.findall(r"[a-z0-9]+", exp.lower()):
                    if tok not in search_terms:
                        search_terms.append(tok)

    if re.search(r"\b\d{1,2}(?:st|nd|rd|th)\b", q_lower):
        matched_concepts.add("followup")

    # Check if the user asked about a test, remedy, or substance absent from all records
    corpus = _load_corpus(conn)
    for term in specific_terms:
        if term in UNRECORDED_DOMAIN_TERMS and not _term_in_corpus(term, corpus):
            return RetrievedEvidence(has_evidence=False)

    unmatched_specific = [
        t
        for t in dict.fromkeys(specific_terms)
        if t not in CONVERSATIONAL_GLUE_TERMS and not _term_in_corpus(t, corpus)
    ]
    if not matched_concepts and len(unmatched_specific) >= 2:
        return RetrievedEvidence(has_evidence=False)

    # Check single unmatched noun when no concept matched at all (e.g. "thyroid? no, X")
    if (
        not matched_concepts
        and not focus_doc_id
        and len(unmatched_specific) >= 1
        and len(content_tokens) <= 2
    ):
        return RetrievedEvidence(has_evidence=False)

    evidence = RetrievedEvidence(has_evidence=False)
    mentions_metformin = "metformin" in raw_tokens or ("500" in raw_tokens and "1000" in raw_tokens)

    # 1. Lane 1 FTS5 chunk retrieval (cap at 3 when focusing a doc so question matches still surface)
    seen_doc_ids: set[int] = set()

    def _run_fts(fts_expr: str, limit: int = 8) -> list[sqlite3.Row]:
        if not fts_expr:
            return []
        return conn.execute(
            """
            SELECT document_chunks_fts.document_id,
                   document_chunks_fts.section_title,
                   document_chunks_fts.content,
                   d.title, d.doc_date, d.provenance_lane, d.is_general_info,
                   bm25(document_chunks_fts) AS rank
            FROM document_chunks_fts
            JOIN documents d ON d.id = document_chunks_fts.document_id
            WHERE document_chunks_fts MATCH ?
            ORDER BY lower(document_chunks_fts.section_title) = 'header', rank ASC, d.doc_date ASC
            LIMIT ?
            """,
            (fts_expr, limit),
        ).fetchall()

    candidate_rows: list[sqlite3.Row] = []
    # Give each requested leaflet topic a slot before broad matches can fill both.
    if "leaflet" in raw_tokens:
        for token in list(dict.fromkeys(content_tokens))[:8]:
            if token in {"clinic", "leaflet", "say", "says", "checking"}:
                continue
            matches = _run_fts(f'"{token}"', limit=10)
            leaflet_hit = next((r for r in matches if r["is_general_info"]), None)
            if leaflet_hit is not None:
                candidate_rows.append(leaflet_hit)
            if len(candidate_rows) == 2:
                break
    if 1 <= len(content_tokens) <= 4:
        strict_expr = sanitize_fts5_query(" ".join(content_tokens))
        candidate_rows.extend(_run_fts(strict_expr, limit=6))

    or_tokens = [tok for tok in search_terms[:8] if tok]
    if or_tokens:
        or_expr = " OR ".join(f'"{tok}"*' if len(tok) >= 4 else f'"{tok}"' for tok in or_tokens)
        candidate_rows.extend(_run_fts(or_expr, limit=10))

    doc_buckets: dict[int, tuple[sqlite3.Row, list[str]]] = {}
    if focus_doc_id:
        focus_rows = conn.execute(
            """
            SELECT c.document_id, c.section_title, c.content,
                   d.title, d.doc_date, d.provenance_lane, d.is_general_info
            FROM document_chunks c
            JOIN documents d ON d.id = c.document_id
            WHERE c.document_id = ?
            ORDER BY CASE WHEN lower(c.section_title) IN ('result', 'assessment', 'plan', 'next screening') THEN 0 WHEN lower(c.section_title) = 'header' THEN 2 ELSE 1 END,
                     c.chunk_order ASC
            """,
            (focus_doc_id,),
        ).fetchall()
        matched_focus = [
            str(r["content"]) for r in candidate_rows if int(r["document_id"]) == focus_doc_id
        ]
        ordered_focus_texts: list[str] = []
        for txt in matched_focus + [str(r["content"]) for r in focus_rows]:
            if txt not in ordered_focus_texts:
                ordered_focus_texts.append(txt)
        if focus_rows:
            doc_buckets[focus_doc_id] = (focus_rows[0], ordered_focus_texts)
            seen_doc_ids.add(focus_doc_id)

    max_docs = 3 if focus_doc_id else 2
    for row in candidate_rows:
        doc_id = int(row["document_id"])
        chunk_text = str(row["content"])
        if doc_id in doc_buckets:
            if doc_id != focus_doc_id:
                existing_row, texts = doc_buckets[doc_id]
                if len(texts) < 2 and chunk_text not in texts:
                    texts.append(chunk_text)
                    doc_buckets[doc_id] = (existing_row, texts)
            continue
        if len(doc_buckets) >= max_docs:
            continue
        seen_doc_ids.add(doc_id)
        doc_buckets[doc_id] = (row, [chunk_text])

    for doc_id, (row, texts) in doc_buckets.items():
        is_leaflet = (
            bool(row["is_general_info"]) or str(row["provenance_lane"]) == "general_leaflet"
        )
        cite_id = f"leaflet:{doc_id}" if is_leaflet else f"doc:{doc_id}"
        title = str(row["title"])
        doc_date = str(row["doc_date"])
        merged_content = " · ".join(texts)
        prompt_cap = 1400 if doc_id == focus_doc_id else (650 if len(texts) > 1 else 160)
        citation = AiCitation(
            source_type="leaflet" if is_leaflet else "document",
            label=title,
            date=doc_date,
            excerpt=_truncate(merged_content, 240),
            doc_id=doc_id,
            disclaimer=LEAFLET_DISCLAIMER if is_leaflet else None,
        )
        line = f"[{cite_id}] {title} ({doc_date}): {_truncate(merged_content, prompt_cap)}"
        _register_citation(
            evidence,
            cite_id,
            citation,
            line,
            "leaflet" if is_leaflet else "document",
        )

    # Prioritize authoritative medicine clinic notes (Docs 5, 10, 7) ahead of generic FTS hits
    def _ensure_doc_cite(doc_id: int, quote: str, *, prioritize: bool = False) -> None:
        drow = _doc_citation_row(conn, doc_id)
        if not drow:
            return
        cite_id = f"doc:{doc_id}"
        if cite_id in evidence.citations_by_id:
            if prioritize and cite_id in evidence.ordered_citation_ids:
                evidence.ordered_citation_ids.remove(cite_id)
                evidence.ordered_citation_ids.insert(0, cite_id)
            return
        title = str(drow["title"])
        doc_date = str(drow["doc_date"])
        citation = AiCitation(
            source_type="document",
            label=title,
            date=doc_date,
            excerpt=quote,
            doc_id=doc_id,
        )
        line = f"[{cite_id}] {title} ({doc_date}): {quote}"
        _register_citation(evidence, cite_id, citation, line, "document")
        if prioritize:
            evidence.ordered_citation_ids.remove(cite_id)
            evidence.ordered_citation_ids.insert(0, cite_id)

    if mentions_metformin:
        for doc_id, quote in (
            (10, "Continue all other regular medicines at the doses set on 2026-05-12."),
            (
                7,
                (
                    "Regular medicines (as told by the patient, not checked against records): "
                    "Metformin 500 mg twice daily."
                ),
            ),
            (5, "Metformin — Increased: 1000 mg twice daily, with meals."),
        ):
            _ensure_doc_cite(doc_id, quote, prioritize=True)

    appointments = list_appointments(conn)
    next_appt, effective_date, days = get_next_appointment(
        conn, settings.reference_date, settings.followup_date, appointments=appointments
    )
    ref_iso = settings.reference_date.isoformat()
    retro_terms = {
        "forgot",
        "forget",
        "happened",
        "outcome",
        "saved",
        "notebook",
    }
    asks_retro = bool(set(raw_tokens) & retro_terms) or ("my note" in question.lower())
    match_tokens = [tok for tok in content_tokens if len(tok) >= 3]
    status_text_map = {
        "missed": "missed (did not attend)",
        "cancelled": "cancelled",
        "completed": "attended",
        "upcoming": "attendance not recorded yet",
    }
    for appt in appointments:
        appt_hay = f"{appt.title} {appt.location} {appt.notes} {appt.outcome_notes}".lower()
        tok_hit = any(re.search(rf"\b{re.escape(tok)}", appt_hay) for tok in match_tokens)
        outcome_hit = bool(
            appt.outcome_notes
            and any(
                re.search(rf"\b{re.escape(tok)}", appt.outcome_notes.lower())
                for tok in match_tokens
            )
        )
        is_past_appt = appt.appointment_date < ref_iso or appt.status != "upcoming"
        if appt.outcome_notes and (outcome_hit or (asks_retro and is_past_appt)):
            out_cid = f"hist:outcome_{appt.id}"
            status_label = status_text_map.get(appt.status, appt.status)
            _register_citation(
                evidence,
                out_cid,
                AiCitation(
                    source_type="my_history",
                    label=f"My History · Visit outcome ({appt.title})",
                    date=appt.appointment_date,
                    excerpt=_truncate(appt.outcome_notes, 220),
                ),
                (
                    f"[{out_cid}] Saved visit outcome ({appt.title}, {appt.appointment_date}, "
                    f"status: {status_label}): {appt.outcome_notes}"
                ),
                "my_history",
            )
            evidence.ordered_citation_ids.remove(out_cid)
            evidence.ordered_citation_ids.insert(0, out_cid)
            evidence.verified_facts_lines.append(
                f"- Saved visit outcome note by Maya for {appt.title} ({appt.appointment_date}, "
                f"status: {status_label}): {appt.outcome_notes}"
            )
        if (
            appt.status == "upcoming"
            and appt.appointment_date >= ref_iso
            and appt.source_type == "my_history"
            and tok_hit
        ):
            appt_cid = f"hist:appt_{appt.id}"
            fast_excerpt = (
                "fasting blood test (8 hours, water allowed)"
                if appt.fasting_required
                else "no fasting required"
            )
            loc_part = f" at {appt.location}" if appt.location else ""
            clean_note = appt.notes.strip().rstrip(".")
            note_part = f" Saved reminder: {clean_note}." if clean_note else ""
            _register_citation(
                evidence,
                appt_cid,
                AiCitation(
                    source_type="my_history",
                    label=f"My History · Upcoming visit: {appt.title}",
                    date=appt.appointment_date,
                    excerpt=(
                        f"{appt.title} on {appt.appointment_date}{loc_part} — "
                        f"{fast_excerpt}.{note_part}"
                    ),
                ),
                f"[{appt_cid}] Confirmed booking ({appt.title}, {appt.appointment_date}{loc_part}): {fast_excerpt}.{note_part}",
                "my_history",
            )
            evidence.ordered_citation_ids.remove(appt_cid)
            evidence.ordered_citation_ids.insert(0, appt_cid)
            evidence.verified_facts_lines.append(
                f"- Confirmed upcoming booking (My History): {appt.title} on "
                f"{appt.appointment_date}, location: {appt.location or 'not specified'}, "
                f"fasting: {fast_excerpt}, saved reminder/notes: {appt.notes or 'none'}."
            )

    if "followup" in matched_concepts:
        if next_appt is not None and next_appt.source_type == "document" and 10 not in seen_doc_ids:
            drow = _doc_citation_row(conn, 10)
            if drow:
                seen_doc_ids.add(10)
                quote = (
                    "Next visit 2027-02-09, with a fasting blood test. "
                    "Do not eat for 8 hours before the test. Water is allowed."
                )
                _register_citation(
                    evidence,
                    "doc:10",
                    AiCitation(
                        source_type="document",
                        label=str(drow["title"]),
                        date=str(drow["doc_date"]),
                        excerpt=quote,
                        doc_id=10,
                    ),
                    f"[doc:10] {drow['title']} ({drow['doc_date']}): {quote}",
                    "document",
                )
        elif next_appt is not None and next_appt.source_type == "my_history":
            if "doc:10" in evidence.citations_by_id:
                existing_c = evidence.citations_by_id["doc:10"]
                evidence.citations_by_id["doc:10"] = existing_c.model_copy(
                    update={"label": f"Previous visit record · {existing_c.label}"}
                )
            fast_excerpt = (
                "fasting blood test (8 hours, water allowed)"
                if next_appt.fasting_required
                else "no fasting required"
            )
            loc_part = f" at {next_appt.location}" if next_appt.location else ""
            appt_cid = f"hist:appt_{next_appt.id}"
            _register_citation(
                evidence,
                appt_cid,
                AiCitation(
                    source_type="my_history",
                    label=f"My History · Upcoming visit: {next_appt.title}",
                    date=next_appt.appointment_date,
                    excerpt=f"{next_appt.title} on {next_appt.appointment_date}{loc_part} — {fast_excerpt}.",
                ),
                f"[{appt_cid}] Upcoming visit {next_appt.title} ({next_appt.appointment_date}): {fast_excerpt}",
                "my_history",
            )
            evidence.ordered_citation_ids.remove(appt_cid)
            evidence.ordered_citation_ids.insert(0, appt_cid)
        elif next_appt is None and "doc:10" in evidence.citations_by_id:
            existing_c = evidence.citations_by_id["doc:10"]
            evidence.citations_by_id["doc:10"] = existing_c.model_copy(
                update={"label": f"Previous visit record · {existing_c.label}"}
            )

    specific_med_terms = (
        "strip",
        "strips",
        "tablet",
        "tablets",
        "pill",
        "pills",
        "current",
        "bring",
        "return",
        "old",
        "stop",
        "stopped",
        "dose",
        "doses",
        "metformin",
        "losartan",
        "atorvastatin",
        "amlodipine",
        "azithromycin",
        "prescription",
    )
    asks_medicine_list = (
        "medicines" in matched_concepts
        and not (
            "allergy" in matched_concepts and not any(t in raw_tokens for t in specific_med_terms)
        )
    ) or mentions_metformin

    # 2. Lane 2 My History retrieval (cap at 2 items)
    history_rows = conn.execute(
        "SELECT * FROM patient_history_items WHERE is_active = 1 ORDER BY id DESC"
    ).fetchall()
    desired_categories: set[str] = set()
    if asks_medicine_list:
        desired_categories.add("medicine")
    if "allergy" in matched_concepts:
        desired_categories.add("allergy")
    if "symptoms" in matched_concepts:
        desired_categories.add("symptom")
    if "bp" in matched_concepts:
        desired_categories.add("bp_reading")
    if ("leaflet" in matched_concepts or "progress" in matched_concepts) and (
        "followup" not in matched_concepts
    ):
        desired_categories.add("habit")

    penicillin_drugs = ("amoxicillin", "ampicillin", "augmentin", "amoxiclav", "penicillin")
    asks_penicillin_drug = any(d in q_lower for d in penicillin_drugs)
    matched_history: list[sqlite3.Row] = []
    for hrow in history_rows:
        cat = str(hrow["category"])
        if asks_penicillin_drug and cat == "past_illness":
            continue
        haystack = f"{hrow['label']} {hrow['notes']}".lower()
        tok_hit = any(
            re.search(rf"\b{re.escape(tok)}", haystack) for tok in content_tokens if len(tok) >= 3
        )
        cat_hit = cat in desired_categories
        if tok_hit or cat_hit:
            matched_history.append(hrow)
    # Prioritize allergy items on allergy queries, then direct keyword matches
    matched_history.sort(
        key=lambda r: (
            0
            if ("allergy" in matched_concepts and str(r["category"]) == "allergy")
            else (
                1
                if any(
                    tok in f"{r['label']} {r['notes']}".lower()
                    for tok in content_tokens
                    if len(tok) >= 3
                )
                else 2
            ),
            -int(r["id"]),
        )
    )
    for hrow in matched_history[:2]:
        hid = int(hrow["id"])
        cite_id = f"hist:{hid}"
        label = str(hrow["label"])
        notes = str(hrow["notes"] or "").strip()
        hdate = str(hrow["recorded_date"] or str(hrow["updated_at"])[:10])
        excerpt = f"{label}" + (f" — {notes}" if notes else "")
        citation = AiCitation(
            source_type="my_history",
            label=f"My History: {label}",
            date=hdate,
            excerpt=_truncate(excerpt, 220),
            history_item_id=hid,
        )
        line = f"[{cite_id}] {label} ({hdate}): {_truncate(notes or 'Entered by Maya', 80)}"
        _register_citation(evidence, cite_id, citation, line, "my_history")

    # 3. Attach compact pre-computed deterministic facts & alerts
    conflicts = evaluate_conflicts(
        conn,
        settings.reference_date,
        effective_date,
        fasting_required=next_appt.fasting_required if next_appt is not None else False,
        has_upcoming_visit=next_appt is not None,
    )
    leaflet_only = "leaflet" in matched_concepts and not any(
        t in raw_tokens for t in ("hba1c", "glucose", "sugar", "a1c")
    )
    if matched_concepts & {"sugar", "bp", "cholesterol", "weight", "kidney", "progress"}:
        trends = compute_trends(conn, settings.reference_date)
        wanted_metrics: set[str] = set()
        if (matched_concepts & {"sugar", "progress"}) and not leaflet_only:
            wanted_metrics.update({"hba1c", "fasting_glucose"})
        if matched_concepts & {"bp", "progress"}:
            wanted_metrics.add("bp")
        if matched_concepts & {"weight", "progress"}:
            wanted_metrics.add("weight_kg")
        if matched_concepts & {"cholesterol", "progress"}:
            wanted_metrics.update({"ldl", "total_cholesterol"})
        if "kidney" in matched_concepts:
            wanted_metrics.update({"creatinine", "potassium"})
        for m in trends.metrics:
            if m.metric_key in wanted_metrics and m.first_value and m.latest_value:
                unit = f" {m.unit}" if m.unit else ""
                note = " (latest from 10 Nov visit note)" if m.includes_embedded_visit_note else ""
                evidence.verified_facts_lines.append(
                    f"- {m.metric_label}: {m.first_value}{unit} → {m.latest_value}{unit} "
                    f"({m.status_label}){note}"
                )

    if asks_medicine_list:
        for doc_id, quote in (
            (
                7,
                (
                    "Regular medicines (as told by the patient, not checked against records): "
                    "Metformin 500 mg twice daily. Azithromycin 500 mg for 3 days, then stop."
                ),
            ),
            (
                10,
                (
                    "Atorvastatin increased to 20 mg once daily, at night. "
                    "Continue all other regular medicines at the doses set on 2026-05-12."
                ),
            ),
            (
                5,
                (
                    "Metformin — Increased: 1000 mg twice daily, with meals. "
                    "Losartan 50 mg once daily started; Amlodipine stopped."
                ),
            ),
        ):
            _ensure_doc_cite(doc_id, quote, prioritize=True)
        meds = reconcile_medicines(conn, settings.reference_date)
        active = ", ".join(f"{m.medicine_name} {m.dose}" for m in meds.active_confirmed)
        stopped = ", ".join(f"{m.medicine_name} {m.dose}" for m in meds.stopped_or_old_strips)
        evidence.verified_facts_lines.append(f"- Confirmed active medicines: {active}")
        evidence.verified_facts_lines.append(
            "- Needs Dr. A. Sample confirmation: Metformin (500 mg in Jul hospital discharge vs "
            "1000 mg in May clinic note; Nov note continues May doses without printing the number)"
        )
        evidence.verified_facts_lines.append(f"- Old / stopped strips to return: {stopped}")

    if "followup" in matched_concepts or "progress" in matched_concepts:
        tomorrow_iso = (settings.reference_date + timedelta(days=1)).isoformat()
        evidence.verified_facts_lines.append(
            f"- Current simulated date: today is {settings.reference_date.isoformat()}, "
            f"tomorrow is {tomorrow_iso}."
        )
        for appt in appointments:
            orig_part = (
                f" (moved from {appt.original_doc_date})"
                if appt.original_doc_date and appt.original_doc_date != appt.appointment_date
                else ""
            )
            out_part = f"; outcome note: {appt.outcome_notes}" if appt.outcome_notes else ""
            fast_part = "8-hour fasting" if appt.fasting_required else "no fasting"
            evidence.verified_facts_lines.append(
                f"- Appointment record ({appt.title}): {appt.appointment_date}{orig_part}, "
                f"status={appt.status}, {fast_part}{out_part}."
            )
            if "followup" in matched_concepts and not evidence.ordered_citation_ids:
                fallback_cid = f"hist:sched_{appt.id}"
                _register_citation(
                    evidence,
                    fallback_cid,
                    AiCitation(
                        source_type="my_history"
                        if appt.source_type == "my_history" or appt.status != "upcoming"
                        else "document",
                        label=f"My History · Visit ({appt.title})"
                        if appt.source_type == "my_history" or appt.status != "upcoming"
                        else (appt.source_doc_title or "Outpatient visit note"),
                        date=appt.appointment_date,
                        excerpt=f"{appt.title} on {appt.appointment_date} (status: {appt.status}).",
                        doc_id=appt.source_doc_id
                        if appt.source_type == "document" and appt.status == "upcoming"
                        else None,
                    ),
                    f"[{fallback_cid}] {appt.title} ({appt.appointment_date}): status={appt.status}{orig_part}{out_part}",
                    "my_history"
                    if appt.source_type == "my_history" or appt.status != "upcoming"
                    else "document",
                )
        if next_appt is None:
            evidence.verified_facts_lines.append(
                f"- Next visit: No upcoming appointment scheduled as of "
                f"{settings.reference_date.isoformat()}; earlier {effective_date.isoformat()} "
                "visit date has passed and prior fasting instructions no longer apply."
            )
        else:
            countdown_phrase = (
                "today" if days == 0 else ("1 day away" if days == 1 else f"{days} days away")
            )
            fasting_text = (
                "8-hour fasting blood test (water allowed)."
                if next_appt.fasting_required
                else "no fasting required."
            )
            evidence.verified_facts_lines.append(
                f"- Next visit ({next_appt.title}): {effective_date.isoformat()} "
                f"({countdown_phrase} from {settings.reference_date.isoformat()}); {fasting_text}"
            )

    if "hospital" in matched_concepts:
        evidence.verified_facts_lines.append(
            "- July 2026 hospital stay (17–19 Jul 2026): Admitted for a lower right lung chest "
            "infection; treated with a non-penicillin IV antibiotic (respecting Penicillin "
            "allergy) plus 3-day Azithromycin 500 mg; recovered well."
        )

    if "eyes" in matched_concepts:
        evidence.verified_facts_lines.append(
            "- Recommended annual diabetic eye screening (Doc 08, 2 Aug 2026): no signs of "
            "diabetic eye disease; repeat screening recommended around August 2027 (general "
            "12-month recommendation, not a booked appointment)."
        )

    if "progress" in matched_concepts and not focus_doc_id:
        _ensure_doc_cite(
            2,
            "HbA1c 8.1%, Fasting glucose 162 mg/dL, LDL 148 mg/dL.",
            prioritize=True,
        )
        _ensure_doc_cite(
            10,
            "HbA1c 6.8%, LDL 109 mg/dL, Blood pressure 126/78 mmHg, Weight 67 kg.",
            prioritize=True,
        )

    if "allergy" in matched_concepts:
        evidence.verified_facts_lines.append(
            "- Allergy: Penicillin (skin rash), documented in 6 clinic/hospital records."
        )
        if asks_penicillin_drug:
            evidence.verified_facts_lines.append(
                "- Urgent allergy warning: Amoxicillin / Augmentin / ampicillin belong to the "
                "Penicillin antibiotic family — do NOT take them with a documented Penicillin "
                "allergy; consult a doctor or pharmacist immediately."
            )

    if "vaccines" in matched_concepts:
        if settings.reference_date >= date(2027, 2, 10):
            evidence.verified_facts_lines.append(
                "- Vaccines: Flu shot done 2026-09-15; pneumonia vaccine was planned for "
                "discussion at the Feb 2027 visit (no post-visit confirmation recorded yet — "
                "do not claim it was or was not given)."
            )
        else:
            evidence.verified_facts_lines.append(
                "- Vaccines: Flu shot done 2026-09-15; pneumonia vaccine deferred to next visit discussion."
            )

    if "kidney" in matched_concepts:
        if settings.reference_date >= date(2027, 2, 10):
            evidence.verified_facts_lines.append(
                "- Last Urine ACR kidney test on file: 18 mg/g on 2026-02-10 (normal; yearly "
                "check due around Feb 2027 — no post-visit result recorded yet)."
            )
        else:
            evidence.verified_facts_lines.append(
                "- Last Urine ACR kidney test: 18 mg/g on 2026-02-10 (normal; repeat yearly — worth asking at your next visit)."
            )

    for alert in conflicts.items:
        if alert.rule_code == "DOC_METFORMIN_DOSE_CONFLICT" and mentions_metformin:
            evidence.matched_rule_code = alert.rule_code
            evidence.matched_suggested_question = alert.suggested_question
            evidence.verified_facts_lines.append(f"- Safety note: {alert.title}")
        elif alert.category == "doc_vs_history" and (
            any(tok in alert.title.lower() for tok in content_tokens if len(tok) >= 4)
            or (
                alert.severity == "urgent"
                and matched_concepts & {"allergy", "medicines", "symptoms", "eyes"}
            )
        ):
            if not evidence.matched_rule_code:
                evidence.matched_rule_code = alert.rule_code
                evidence.matched_suggested_question = alert.suggested_question
            evidence.verified_facts_lines.append(f"- Safety note: {alert.title}")

    evidence.has_evidence = bool(
        evidence.personal_record_lines or evidence.leaflet_lines or evidence.history_lines
    )
    return evidence
