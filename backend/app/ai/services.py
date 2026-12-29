import json
import re
import sqlite3
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field, field_validator

from app.ai.ollama_client import OllamaFormatError, OllamaUnavailableError, chat_json
from app.ai.retrieval import RetrievedEvidence, retrieve_evidence
from app.config import Settings
from app.ingest.summaries import normalize_plain_summary
from app.models import (
    LEAFLET_DISCLAIMER,
    AiCitation,
    AskFallbackReason,
    AskRequest,
    AskResponse,
    ChatClearResponse,
    ChatHistoryResponse,
    ChatMessageOut,
    DaughterTone,
    DaughterTopic,
    DaughterUpdateDraftOut,
    DaughterUpdateGenerateRequest,
    DaughterUpdateSaveRequest,
    DocumentExplanationResponse,
    NonEmptyStr,
    PlainSummary,
)
from app.rules.medicines import reconcile_medicines
from app.rules.prep import build_prep_summary, get_next_appointment, list_appointments
from app.rules.trends import compute_trends

DEFAULT_DAUGHTER_TOPICS: list[DaughterTopic] = [
    "overall_progress",
    "lifestyle_wins",
    "july_recovery",
    "medicines_and_feb_visit",
]

_DECISION_PATTERNS = (
    r"\bshould i (?:take|stop|start|change|increase|decrease|skip|double|continue|switch|use|try|drink|reduce|raise)\b",
    r"\bcan i (?:take|stop|start|change|skip|combine|mix|drink|double|reduce)\b",
    r"\bwhich (?:dose|strength|tablet|strip|pill|medicine)\b",
    r"\b500\s*(?:mg)?\s*or\s*1000\s*(?:mg)?\b",
    r"\b1000\s*(?:mg)?\s*or\s*500\s*(?:mg)?\b",
    r"\bhow (?:much|many)\b.*\bshould i take\b",
    r"\bis it safe\b.*\b(?:to take|for me to take|to stop)\b",
    r"\bchange my dose\b",
)

_UNSAFE_ADVICE_PATTERNS = (
    r"\byou should (?:take|stop|start|increase|decrease|switch|double|skip|continue taking)\b",
    r"\btake (?:the )?(?:500|1000)\s*mg\b",
    r"\bstop taking\b",
    r"\bstart taking\b",
    r"\bincrease your dose\b",
    r"\bdecrease your dose\b",
    r"\breduce your dose\b",
    r"\bi recommend taking\b",
)

_TRIVIAL_COUNTS = {"1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "12"}
_NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?(?:/\d+)?\b")
_PROMPT_TAG_RE = re.compile(r"</?[A-Z][A-Z0-9_]{2,}>")
_INVERTED_DAUGHTER_RE = re.compile(
    r"\b(?:"
    r"your\s+(?:[a-z]+\s+){0,2}(?:hba1c|blood\s+pressure|bp|weight|ldl|cholesterol|metformin|"
    r"losartan|atorvastatin|flu(?:\s+(?:shot|vaccine))?|vaccine|eye\s+screening|"
    r"chest\s+infection|infection|penicillin|allergy|next\s+visit|medicines?|strips?)"
    r"|you(?:'re|\s+are)\s+(?:feeling\s+well|drinking\s+tea|walking|recovering)"
    r"|you\s+(?:got|received)\s+your\s+"
    r"|you\s+recovered"
    r")\b"
)
_DOUBLED_GREETING_RE = re.compile(
    r"\bhi\s+(?:beta|sweetheart)\b[^\n]{0,40}\bhi\s+(?:beta|sweetheart|dear)\b"
)


_STUB_PATTERNS = (
    r"\banswer based on\b",
    r"\bbased on your history and current needs\b",
    r"\bplain sentences\b",
    r"\brefer to your records\b",
)
_RECORDED_MED_NAMES = (
    "losartan",
    "atorvastatin",
    "metformin",
    "amlodipine",
    "azithromycin",
    "penicillin",
)


def _is_unhelpful_stub(
    answer: str,
    evidence: RetrievedEvidence,
    *,
    defer: bool,
    question: str = "",
) -> bool:
    lower = answer.lower()
    if any(re.search(pattern, lower) for pattern in _STUB_PATTERNS):
        return True
    has_full_med_list = any(
        line.lstrip("- ").startswith("Confirmed active medicines:")
        for line in evidence.verified_facts_lines
    )
    if defer and has_full_med_list:
        q_low = question.lower()
        asks_single_named_med = (
            any(m in q_low for m in _RECORDED_MED_NAMES) or "amoxicillin" in q_low
        )
        if not asks_single_named_med:
            has_all_core = all(m in lower for m in ("losartan", "atorvastatin", "metformin"))
            has_met_conflict = ("500" in lower and "1000" in lower) or "mismatch" in lower
            if not (has_all_core and has_met_conflict):
                return True
        elif not any(med in lower for med in (*_RECORDED_MED_NAMES, "amoxicillin")):
            return True
    return bool(
        defer
        and any(
            line.lstrip("- ").startswith(
                ("Confirmed active medicines:", "Needs Dr. A. Sample confirmation:")
            )
            for line in evidence.verified_facts_lines
        )
        and not any(med in lower for med in (*_RECORDED_MED_NAMES, "amoxicillin"))
    )


def _strip_prompt_tags(text: str) -> str:
    return re.sub(r"[ \t]{2,}", " ", _PROMPT_TAG_RE.sub("", text)).strip()


class _AskLlmOutput(BaseModel):
    answer: NonEmptyStr
    cited_ids: list[str] = Field(default_factory=list)
    suggested_doctor_question: str | None = None

    @field_validator("cited_ids", mode="before")
    @classmethod
    def _coerce_cited_ids(cls, value: object) -> list[str]:
        if isinstance(value, str):
            return [value.strip()] if value.strip() else []
        if not isinstance(value, list):
            return []
        result: list[str] = []
        for item in value:
            if isinstance(item, str) and item.strip():
                result.append(item.strip())
            elif isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"].strip():
                result.append(item["id"].strip())
        return result


class _ExplainLlmOutput(BaseModel):
    summary: NonEmptyStr
    key_points: list[str] = Field(min_length=1)
    what_this_means_for_you: NonEmptyStr

    @field_validator("key_points", mode="before")
    @classmethod
    def _coerce_key_points(cls, value: object) -> list[str]:
        if isinstance(value, str):
            return [
                line.lstrip("•-* ").strip()
                for line in value.splitlines()
                if line.lstrip("•-* ").strip()
            ]
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        return []


class _DaughterLlmOutput(BaseModel):
    draft_text: NonEmptyStr


def _utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def _reference_timestamp(settings: Settings) -> str:
    return f"{settings.reference_date.isoformat()}T{datetime.now(UTC).strftime('%H:%M:%S')}+00:00"


def is_clinical_decision_question(question: str) -> bool:
    q = question.lower()
    return any(re.search(pattern, q) for pattern in _DECISION_PATTERNS)


def contains_prescriptive_advice(text: str) -> bool:
    lower = text.lower()
    return any(re.search(pattern, lower) for pattern in _UNSAFE_ADVICE_PATTERNS)


def _extract_allowed_numbers(text: str) -> set[str]:
    allowed = set(_TRIVIAL_COUNTS)
    for token in _NUMBER_RE.findall(text):
        allowed.add(token)
        if "/" in token:
            for part in token.split("/"):
                allowed.add(part)
    return allowed


def verify_daughter_draft(
    draft_text: str,
    allowed_numbers: set[str],
    *,
    includes_medicines: bool,
) -> bool:
    lower = draft_text.lower()
    if _PROMPT_TAG_RE.search(draft_text) or "verified_facts" in lower:
        return False
    if _INVERTED_DAUGHTER_RE.search(lower) or _DOUBLED_GREETING_RE.search(lower):
        return False

    for token in _NUMBER_RE.findall(draft_text):
        if token in allowed_numbers:
            continue
        return False

    if includes_medicines:
        mentions_500 = "500" in lower
        mentions_1000 = "1000" in lower
        has_pending_check = any(
            w in lower
            for w in (
                "confirming",
                "to confirm",
                "will confirm",
                "to be confirmed",
                "double-check",
                "check",
                "disagree",
                "mismatch",
                "ask",
                "clarify",
            )
        )
        if re.search(r"\btaking metformin (?:500|1000)\b", lower):
            return False
        if re.search(
            r"\bmetformin\b[^.\n]{0,45}\b(?:is|was|has been|already)\s+confirmed\b"
            r"|\bconfirmed\s+(?:my\s+)?metformin\b",
            lower,
        ):
            return False
        if (mentions_500 or mentions_1000) and not (
            mentions_500 and mentions_1000 and has_pending_check
        ):
            return False
        if "metformin" in lower and not has_pending_check:
            return False
    return True


def _clean_punctuation(text: str) -> str:
    cleaned = re.sub(r"([.?!])([”\"'])\.", r"\1\2", text)
    return re.sub(r"(?<!\.)\.\.(?!\.)", ".", cleaned)


def _strip_cite_prefix(line: str) -> str:
    cleaned = re.sub(r"^\[[^\]]+\]\s*", "", line)
    return re.sub(r"^(?:Alert\s*\[[^\]]+\]|Active alert\s*\[[^\]]+\]|Safety note):\s*", "", cleaned)


def _build_ask_fallback(
    evidence: RetrievedEvidence,
    *,
    defer_to_doctor: bool,
    suggested_question: str | None,
) -> str:
    paragraphs: list[str] = []

    if defer_to_doctor and evidence.matched_rule_code == "DOC_METFORMIN_DOSE_CONFLICT":
        paragraphs.append(
            "Only Dr. A. Sample can confirm your exact Metformin dose — "
            "CareBook cannot choose a medicine dose for you."
        )
        bullets = [
            "• 12 May 2026 clinic note: Metformin increased to 1000 mg twice daily with meals.",
            "• 19 July 2026 hospital summary: Listed Metformin 500 mg twice daily based on unverified recall.",
            "• 10 November 2026 clinic note: Continued regular medicines at the 12 May doses without printing the number.",
        ]
        for hline in evidence.history_lines:
            if "metformin" in hline.lower():
                bullets.append(f"• Your My History note: {_strip_cite_prefix(hline)}")
                break
        paragraphs.append("What your records show:\n" + "\n".join(bullets))
        paragraphs.append(
            "Please do not change your dose on your own. Bring all your Metformin strips to your "
            "next visit, or add this question to your visit list below."
        )
        return "\n\n".join(paragraphs)

    if defer_to_doctor:
        paragraphs.append(
            "Only Dr. A. Sample can confirm whether to start, stop, or change a medicine — "
            "CareBook cannot make medical decisions for you."
        )

    bullets: list[str] = []
    for raw in evidence.verified_facts_lines:
        clean = _strip_cite_prefix(raw.lstrip("- ").strip())
        if raw.lstrip("- ").startswith(("Alert [", "Active alert [", "Safety note:")):
            continue
        if clean:
            bullets.append(f"• {clean}")
    if not bullets:
        for line in evidence.personal_record_lines[:2]:
            clean = _strip_cite_prefix(line)
            if clean:
                bullets.append(f"• {clean}")
    if bullets:
        paragraphs.append("What your records show:\n" + "\n".join(bullets[:5]))

    if evidence.history_lines:
        paragraphs.append(
            f"From your My History notes: {_strip_cite_prefix(evidence.history_lines[0])}"
        )
    if evidence.leaflet_lines:
        leaflet_excerpt = _strip_cite_prefix(evidence.leaflet_lines[0])
        paragraphs.append(
            f"From the general clinic leaflet: {leaflet_excerpt} ({LEAFLET_DISCLAIMER})"
        )
    if suggested_question:
        paragraphs.append(
            "You can add this question straight to your visit list for Dr. A. Sample."
        )
    return _clean_punctuation("\n\n".join(paragraphs))


def _persist_message(
    conn: sqlite3.Connection,
    *,
    session_id: str,
    role: Literal["user", "assistant"],
    content: str,
    citations: list[AiCitation],
    is_uncertain: bool = False,
    defer_to_doctor: bool = False,
    suggested_doctor_question: str | None = None,
    source_rule_code: str | None = None,
    used_fallback: bool = False,
    fallback_reason: AskFallbackReason | None = None,
    created_at: str | None = None,
) -> tuple[int, str]:
    now = created_at or _utc_now()
    flags = {
        "is_uncertain": is_uncertain,
        "defer_to_doctor": defer_to_doctor,
        "suggested_doctor_question": suggested_doctor_question,
        "source_rule_code": source_rule_code,
        "used_fallback": used_fallback,
        "fallback_reason": fallback_reason,
    }
    with conn:
        cur = conn.execute(
            """
            INSERT INTO chat_messages (
                session_id, role, content, citations_json, safety_flags_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                role,
                content,
                json.dumps([c.model_dump() for c in citations]),
                json.dumps(flags),
                now,
            ),
        )
        msg_id = int(cur.lastrowid)
    return msg_id, now


def _resolve_citations(cited_ids: list[str], evidence: RetrievedEvidence) -> list[AiCitation]:
    resolved: list[AiCitation] = []
    seen: set[str] = set()
    for cid in cited_ids:
        key = cid.strip().strip("[]")
        if key in seen or key not in evidence.citations_by_id:
            continue
        seen.add(key)
        resolved.append(evidence.citations_by_id[key])

    if not resolved:
        fallback_keys = list(evidence.ordered_citation_ids[:4])
        hist_keys = [k for k in evidence.ordered_citation_ids if k.startswith("hist:")]
        if hist_keys and not any(k.startswith("hist:") for k in fallback_keys):
            if len(fallback_keys) >= 4:
                fallback_keys[-1] = hist_keys[0]
            else:
                fallback_keys.append(hist_keys[0])
        for key in fallback_keys:
            if key in seen:
                continue
            seen.add(key)
            resolved.append(evidence.citations_by_id[key])
    return resolved


_GREETING_PHRASES = {
    "hi",
    "hello",
    "hey",
    "hii",
    "hiii",
    "namaste",
    "good morning",
    "good afternoon",
    "good evening",
    "hi there",
    "hello there",
    "hey there",
    "hi carebook",
    "hello carebook",
    "hey carebook",
    "namaste carebook",
}
_THANKS_PHRASES = {
    "thanks",
    "thank you",
    "thank you so much",
    "thanks a lot",
    "ty",
    "dhanyavaad",
    "dhanyawad",
    "ok thanks",
    "okay thanks",
}
_HELP_PHRASES = {
    "help",
    "what can you do",
    "how do i use this",
    "how does this work",
    "who are you",
}


def match_conversational_reply(question: str) -> str | None:
    normalized = " ".join(re.sub(r"[^a-z0-9\s]", " ", question.lower()).split())
    if normalized in _GREETING_PHRASES:
        return (
            "Hello Maya! You can ask me about your 2026 test results, medicine strips, "
            "clinic visits, or what to ask Dr. A. Sample at your next visit."
        )
    if normalized in _THANKS_PHRASES:
        return (
            "You're welcome, Maya! Feel free to ask anytime about your 2026 health story, "
            "medicine strips, or your visit questions."
        )
    if normalized in _HELP_PHRASES:
        return (
            "I'm CareBook, your calm offline guide to your 10 medical documents and My History. "
            "Try asking about your 2026 test results, medicine strips, allergies, July hospital "
            "stay, or what to ask Dr. A. Sample at your next visit."
        )
    return None


_SCHEDULE_TRIGGER_TERMS = {
    "appointment",
    "visit",
    "visits",
    "fast",
    "fasting",
    "followup",
    "scheduled",
    "booking",
}
_OTHER_CLINICAL_TERMS = {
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
    "metformin",
    "losartan",
    "atorvastatin",
    "amlodipine",
    "azithromycin",
    "dose",
    "doses",
    "sugar",
    "hba1c",
    "glucose",
    "a1c",
    "diabetes",
    "bp",
    "pressure",
    "cholesterol",
    "ldl",
    "statin",
    "weight",
    "kg",
    "kidney",
    "kidneys",
    "urine",
    "acr",
    "creatinine",
    "potassium",
    "allergy",
    "allergic",
    "allergies",
    "penicillin",
    "amoxicillin",
    "rash",
    "eye",
    "eyes",
    "vision",
    "retina",
    "vaccine",
    "vaccines",
    "flu",
    "influenza",
    "pneumonia",
    "shot",
    "hospital",
    "chest",
    "infection",
    "discharge",
    "july",
    "leaflet",
    "foot",
    "feet",
    "blister",
    "muscle",
    "ankle",
    "swelling",
    "dizzy",
    "progress",
    "improve",
    "improved",
    "story",
    "vitamin",
    "b12",
    "iron",
    "calcium",
}


_ATTENDANCE_RE = re.compile(
    r"\b(?:"
    r"did\s+i\s+(?:(?:actually|really|ever|even|end\s+up|manage\s+to)\s+)*"
    r"(?:make\s+it|go|going|attend|miss|missing|cancel|see\s+(?:dr|doctor|sample|the\s+doctor)|"
    r"get\s+to\s+see|visit\s+(?:dr|doctor|sample|the\s+clinic))|"
    r"made\s+it\s+to\s+the\s+clinic|"
    r"was\s+i\s+(?:(?:actually|really|ever)\s+)*seen\b|"
    r"were\s+we\s+(?:(?:actually|really|ever)\s+)*seen\b|"
    r"was\s+i\s+at\s+the\s+clinic\b|"
    r"did\s+(?:dr\.?\s*(?:a\.?\s*)?sample|the\s+doctor|doctor)\s+(?:(?:actually|really)\s+)*see\s+me\b|"
    r"did\s+(?:my|the)\s+(?:[a-z0-9]+\s+){0,3}(?:appointment|visit)\s+(?:happen|go\s+ahead|take\s+place)\b|"
    r"attend(?:ed)?\s+my\s+(?:last|previous|february|feb\s*9)?\s*(?:appointment|visit)|"
    r"missed\s+my\s+(?:appointment|visit)|"
    r"(?:need|have)\s+to\s+book\s+again|"
    r"should\s+i\s+rebook|"
    r"need\s+another\s+appointment"
    r")\b"
)
_MONTH_MAP = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}
_MONTH_PATTERN = "|".join(_MONTH_MAP)
_ISO_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_DMY_DATE_RE = re.compile(
    rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MONTH_PATTERN})(?:\s+(\d{{4}}))?\b"
)
_MDY_DATE_RE = re.compile(
    rf"\b({_MONTH_PATTERN})\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b"
)
_ORDINAL_DAY_RE = re.compile(
    r"\b(?:on\s+(?:the\s+)?|the\s+)(\d{1,2})(?:st|nd|rd|th)\b|\bon\s+the\s+(\d{1,2})\b"
)


def _resolve_date_mentioned_appointment(
    appointments: list,
    reference_date: date,
    question: str,
) -> tuple[object | None, list, bool, bool, int | None]:
    """Return (matched_appt, all_matches, had_date_phrase, matched_original_date, explicit_year)."""
    q_lower = question.lower()

    def _match_iso(target_iso: str, year_hint: int | None = None):
        hits = [a for a in appointments if a.appointment_date == target_iso]
        if hits:
            return (
                (hits[0], hits, True, False, year_hint)
                if len(hits) == 1
                else (None, hits, True, False, year_hint)
            )
        orig_hits = [
            a
            for a in appointments
            if a.original_doc_date
            and a.original_doc_date != a.appointment_date
            and a.original_doc_date == target_iso
        ]
        if orig_hits:
            return (orig_hits[0], orig_hits, True, True, year_hint)
        return (None, [], True, False, year_hint)

    if "day before yesterday" in q_lower:
        return _match_iso((reference_date - timedelta(days=2)).isoformat(), reference_date.year)
    if "yesterday" in q_lower:
        return _match_iso((reference_date - timedelta(days=1)).isoformat(), reference_date.year)
    if "today" in q_lower or "this morning" in q_lower:
        return _match_iso(reference_date.isoformat(), reference_date.year)

    if iso_match := _ISO_DATE_RE.search(q_lower):
        target_iso = iso_match.group(1)
        return _match_iso(target_iso, int(target_iso[:4]))

    month_day: tuple[int, int, int | None] | None = None
    if dmy := _DMY_DATE_RE.search(q_lower):
        month_day = (
            int(dmy.group(1)),
            _MONTH_MAP[dmy.group(2)],
            int(dmy.group(3)) if dmy.group(3) else None,
        )
    elif mdy := _MDY_DATE_RE.search(q_lower):
        month_day = (
            int(mdy.group(2)),
            _MONTH_MAP[mdy.group(1)],
            int(mdy.group(3)) if mdy.group(3) else None,
        )
    if month_day is not None:
        day_num, month_num, year_num = month_day
        hits = []
        for a in appointments:
            dt = date.fromisoformat(a.appointment_date)
            if (
                dt.day == day_num
                and dt.month == month_num
                and (year_num is None or dt.year == year_num)
            ):
                hits.append(a)
        if hits:
            return (
                (hits[0], hits, True, False, year_num)
                if len(hits) == 1
                else (None, hits, True, False, year_num)
            )
        orig_hits = []
        for a in appointments:
            if a.original_doc_date and a.original_doc_date != a.appointment_date:
                odt = date.fromisoformat(a.original_doc_date)
                if (
                    odt.day == day_num
                    and odt.month == month_num
                    and (year_num is None or odt.year == year_num)
                ):
                    orig_hits.append(a)
        if orig_hits:
            return (orig_hits[0], orig_hits, True, True, year_num)
        return (None, [], True, False, year_num)

    if ord_match := _ORDINAL_DAY_RE.search(q_lower):
        day_num = int(ord_match.group(1) or ord_match.group(2))
        if 1 <= day_num <= 31:
            hits = [
                a for a in appointments if date.fromisoformat(a.appointment_date).day == day_num
            ]
            if hits:
                return (
                    (hits[0], hits, True, False, None)
                    if len(hits) == 1
                    else (None, hits, True, False, None)
                )
            orig_hits = [
                a
                for a in appointments
                if a.original_doc_date
                and a.original_doc_date != a.appointment_date
                and date.fromisoformat(a.original_doc_date).day == day_num
            ]
            if orig_hits:
                return (orig_hits[0], orig_hits, True, True, None)
            return (None, [], True, False, None)

    return None, [], False, False, None


_NATURAL_FASTING_RE = re.compile(
    r"\b(?:"
    r"fast(?:ing)?|"
    r"(?:go|going|be)?\s*without\s+(?:breakfast|food|eating|a\s+meal|meals|anything)|"
    r"nothing\s+to\s+eat|"
    r"nil\s+by\s+mouth|"
    r"water\s+only|"
    r"no\s+(?:breakfast|food)|"
    r"skip(?:ping)?\s+(?:breakfast|meals?|food|eating)|"
    r"empty\s+stomach|"
    r"(?:can|may|should|am\s+i\s+allowed\s+to)\s+(?:i\s+)?(?:eat|have)\s+"
    r"(?:breakfast|food|a\s+meal|anything|something|tea)|"
    r"avoid\s+(?:eating|food|breakfast)|"
    r"(?:not|don'?t)\s+eat(?:ing)?\s+(?:before|tomorrow|in\s+the\s+morning)|"
    r"clinic\s+(?:say|said|tell|told)\s+about\s+(?:my\s+)?(?:breakfast|eating|food)|"
    r"breakfast|"
    r"blood\s+(?:test|work|draw)\s+(?:tomorrow|today|this\s+morning|coming\s+up|scheduled|next)|"
    r"(?:is|when\s+is|do\s+i\s+have)\s+(?:my|a)\s+(?:next\s+)?(?:fasting\s+)?blood\s+(?:test|work|draw)"
    r")\b"
)
_RESCHEDULE_QUERY_RE = re.compile(
    r"\b(?:"
    r"(?:which|what)\s+(?:day|date)\s+did\s+(?:we|i|they|the\s+clinic)\s+"
    r"(?:move|shift|push|change|put|book|rebook|rearrange|reschedule|postpone)|"
    r"move(?:d)?\s+(?:it|that|my\s+(?:appointment|visit|checkup|date))\s+to|"
    r"(?:shift|shifted|push|pushed|postpone|postponed|change|changed)\s+"
    r"(?:it|that|my\s+(?:appointment|visit|date))\s+(?:to|for)|"
    r"(?:going|go|coming|come|booked|seeing(?:\s+the\s+doctor|\s+dr\.?\s*(?:a\.?\s*)?sample)?)\s+instead|"
    r"instead\s+of\s+(?:the\s+\d+|feb|february|yesterday)|"
    r"replacement\s+(?:date|day|visit|appointment|booking)|"
    r"rearrange(?:d)?|reschedule(?:d)?|rebook(?:ed)?|"
    r"(?:what(?:'s|\s+is)|when(?:'s|\s+is))\s+my\s+(?:new|updated|replacement)\s+"
    r"(?:date|day|appointment|visit)|"
    r"when\s+(?:am\s+i|do\s+i)\s+(?:going|meant\s+to\s+go|seeing\s+(?:dr|doctor|the\s+doctor|sample))\s+"
    r"(?:now|next|instead)"
    r")\b"
)
_RETROSPECTIVE_TERMS = {
    "forgot",
    "forget",
    "happened",
    "outcome",
    "notebook",
    "saved",
}
_RETROSPECTIVE_PHRASE_RE = re.compile(
    r"\b(?:i\s+wrote|my\s+saved\s+note|my\s+note|last\s+visit|previous\s+visit|past\s+visit)\b"
)
_UPCOMING_BOOKING_RE = re.compile(
    r"\b(?:coming\s+up|where\s+is|what\s+should\s+i\s+bring|what\s+to\s+bring|"
    r"booked|scheduled|upcoming|appointment|visit|review|calendar|"
    r"when\s+(?:am\s+i|do\s+i)\s+(?:next\s+)?(?:see(?:ing)?\s+(?:dr|doctor|the\s+doctor|sample)|"
    r"go(?:ing)?\s+to\s+the\s+clinic)|"
    r"am\s+i\s+(?:going\s+to\s+the\s+clinic|seeing\s+(?:dr|doctor|the\s+doctor|sample))\s+"
    r"(?:tomorrow|today|this\s+week))\b"
)


def _match_attendance_question_reply(
    conn: sqlite3.Connection,
    settings: Settings,
    question: str,
) -> tuple[str, list[AiCitation]] | None:
    if not _ATTENDANCE_RE.search(question.lower()):
        return None

    appointments = list_appointments(conn)
    ref_iso = settings.reference_date.isoformat()
    q_lower = question.lower()
    asks_if_missed = bool(
        re.search(r"\bdid\s+i\s+(?:(?:actually|really|ever|even|end\s+up)\s+)*miss", q_lower)
    )
    asks_if_cancelled = bool(
        re.search(
            r"\bdid\s+i\s+cancel|\bwas\s+(?:it|my\s+(?:visit|appointment))\s+cancelled", q_lower
        )
    )
    status_label_map = {
        "missed": "Missed",
        "cancelled": "Cancelled",
        "completed": "Attended",
        "upcoming": "Unrecorded",
    }

    def _display_status(appt) -> str:
        if appt.status == "upcoming" and appt.appointment_date > ref_iso:
            return "Upcoming"
        return status_label_map.get(appt.status, appt.status)

    matched_appt, date_matches, had_date_phrase, matched_orig_date, explicit_year = (
        _resolve_date_mentioned_appointment(appointments, settings.reference_date, question)
    )
    if len(date_matches) >= 2:
        options = "; ".join(
            f"{a.title} on {date.fromisoformat(a.appointment_date).day} "
            f"{date.fromisoformat(a.appointment_date).strftime('%b %Y')} "
            f"({_display_status(a)})"
            for a in date_matches
        )
        cites = [
            AiCitation(
                source_type="my_history",
                label=f"My History · Visit outcome ({a.title})",
                date=a.appointment_date,
                excerpt=(
                    f"Status: {_display_status(a)}."
                    + (f" {a.outcome_notes}" if a.outcome_notes else "")
                ),
            )
            for a in date_matches
        ]
        return (
            _clean_punctuation(
                f"I see more than one appointment matching that date: {options}. "
                "Which date do you mean?"
            ),
            cites,
        )

    if matched_appt is not None and matched_orig_date and matched_appt.original_doc_date:
        orig_dt = date.fromisoformat(matched_appt.original_doc_date)
        orig_label = f"{orig_dt.day} {orig_dt.strftime('%b %Y')}"
        new_dt = date.fromisoformat(matched_appt.appointment_date)
        new_label = f"{new_dt.day} {new_dt.strftime('%b %Y')}"
        cites = [
            AiCitation(
                source_type="my_history",
                label=f"My History · Rescheduled visit: {matched_appt.title}",
                date=matched_appt.appointment_date,
                excerpt=(
                    f"Moved from {matched_appt.original_doc_date} to "
                    f"{matched_appt.appointment_date}."
                ),
            )
        ]
        if matched_appt.source_doc_id:
            cites.append(
                AiCitation(
                    source_type="document",
                    label=f"Original clinic plan · {matched_appt.source_doc_title or 'Outpatient visit note'}",
                    date=matched_appt.source_doc_date or "2026-11-10",
                    excerpt=(
                        "Next visit 2027-02-09, with a fasting blood test. "
                        "Do not eat for 8 hours before the test. Water is allowed."
                    ),
                    doc_id=matched_appt.source_doc_id,
                )
            )
        return (
            _clean_punctuation(
                f"Your {matched_appt.title} originally planned for {orig_label} was moved to "
                f"{new_label}. I can’t confirm attendance on {orig_label} from a date change."
            ),
            cites,
        )

    if matched_appt is not None:
        last_past = matched_appt
    elif had_date_phrase:
        if explicit_year is not None and explicit_year <= 2026:
            return None
        return (
            (
                "I don't see an appointment recorded on that date in Visit Prep. "
                "You can check your past and upcoming visits in Visit Prep."
            ),
            [],
        )
    else:
        past = sorted(
            [a for a in appointments if a.appointment_date <= ref_iso or a.status != "upcoming"],
            key=lambda a: (a.appointment_date, a.id),
            reverse=True,
        )
        if not past:
            return (
                (
                    "I don't see any past appointment recorded yet. You can view or add "
                    "appointments in Visit Prep."
                ),
                [],
            )
        last_past = past[0]

    next_appt, _, _ = get_next_appointment(
        conn, settings.reference_date, settings.followup_date, appointments=appointments
    )
    past_dt = date.fromisoformat(last_past.appointment_date)
    past_label = f"{past_dt.day} {past_dt.strftime('%b %Y')}"
    days_ago = (settings.reference_date - past_dt).days
    past_ago = (
        "today"
        if days_ago == 0
        else (
            "yesterday"
            if days_ago == 1
            else (f"in {abs(days_ago)} days" if days_ago < 0 else f"{days_ago} days ago")
        )
    )
    note_part = (
        f" Your saved note says: “{last_past.outcome_notes}”." if last_past.outcome_notes else ""
    )
    if next_appt is not None and next_appt.id != last_past.id:
        next_dt = date.fromisoformat(next_appt.appointment_date)
        next_label = f"{next_dt.day} {next_dt.strftime('%b %Y')}"
        followup_part = f" You have {next_appt.title} booked for {next_label}."
    elif next_appt is None:
        followup_part = (
            " You do not have a replacement appointment booked yet — you can reschedule in "
            "Visit Prep and keep your unanswered questions."
            if last_past.status in {"missed", "cancelled"}
            else ""
        )
    else:
        followup_part = ""

    if last_past.status == "missed":
        lead = "Yes — " if asks_if_missed else "No — "
        answer = (
            f"{lead}you recorded that you missed your {last_past.title} on {past_label} "
            f"({past_ago}).{note_part}{followup_part}"
        )
    elif last_past.status == "cancelled":
        lead = "Yes — " if asks_if_cancelled else "No — "
        answer = (
            f"{lead}you recorded that your {last_past.title} on {past_label} ({past_ago}) was "
            f"cancelled.{note_part}{followup_part}"
        )
    elif last_past.status == "completed":
        lead = "No — " if (asks_if_missed or asks_if_cancelled) else "Yes — "
        answer = (
            f"{lead}you recorded that you attended your {last_past.title} on {past_label} "
            f"({past_ago}).{note_part}{followup_part}"
        )
    else:
        answer = (
            f"Your {last_past.title} was scheduled for {past_label} ({past_ago}), and you "
            "have not recorded yet whether you attended, missed, or cancelled it. "
            "You can update what happened in Visit Prep."
        )

    excerpt_base = f"Status: {_display_status(last_past)}."
    if last_past.outcome_notes:
        excerpt_base = f"{excerpt_base} {last_past.outcome_notes}"
    citations = [
        AiCitation(
            source_type="my_history",
            label=f"My History · Visit outcome ({last_past.title})",
            date=last_past.appointment_date,
            excerpt=excerpt_base,
        )
    ]
    if (
        next_appt is not None
        and next_appt.source_type == "my_history"
        and next_appt.id != last_past.id
    ):
        citations.append(
            AiCitation(
                source_type="my_history",
                label=f"My History · Upcoming visit: {next_appt.title}",
                date=next_appt.appointment_date,
                excerpt=f"{next_appt.title} on {next_appt.appointment_date}.",
            )
        )
    return _clean_punctuation(answer), citations


def _extract_queried_schedule_date(
    question: str,
    reference_date: date,
    *,
    is_reschedule_q: bool,
) -> tuple[date | None, str | None]:
    """Resolve the requested day and a readable date label."""
    q_lower = question.lower()
    if is_reschedule_q:
        # Relative dates in "I missed it yesterday, when was it moved to?" name the old visit.
        return None, None
    if "day after tomorrow" in q_lower:
        dt = reference_date + timedelta(days=2)
        lbl = f"{dt.day} {dt.strftime('%b %Y')}"
        return dt, f"the day after tomorrow, {lbl}"
    if re.search(r"\btomorrow\b", q_lower):
        dt = reference_date + timedelta(days=1)
        lbl = f"{dt.day} {dt.strftime('%b %Y')}"
        return dt, f"tomorrow, {lbl}"
    if re.search(r"\b(?:today|this\s+morning|tonight)\b", q_lower):
        dt = reference_date
        lbl = f"{dt.day} {dt.strftime('%b %Y')}"
        return dt, f"today, {lbl}"

    if iso_m := _ISO_DATE_RE.search(q_lower):
        try:
            dt = date.fromisoformat(iso_m.group(1))
            lbl = f"{dt.day} {dt.strftime('%b %Y')}"
            return dt, lbl
        except ValueError:
            pass
    md: tuple[int, int, int | None] | None = None
    if dmy := _DMY_DATE_RE.search(q_lower):
        md = (
            int(dmy.group(1)),
            _MONTH_MAP[dmy.group(2)],
            int(dmy.group(3)) if dmy.group(3) else None,
        )
    elif mdy := _MDY_DATE_RE.search(q_lower):
        md = (
            int(mdy.group(2)),
            _MONTH_MAP[mdy.group(1)],
            int(mdy.group(3)) if mdy.group(3) else None,
        )
    if md is not None:
        d_num, m_num, y_num = md
        year = y_num if y_num is not None else reference_date.year
        try:
            dt = date(year, m_num, d_num)
            lbl = f"{dt.day} {dt.strftime('%b %Y')}"
            return dt, lbl
        except ValueError:
            pass
    return None, None


def _match_schedule_question_reply(
    conn: sqlite3.Connection,
    settings: Settings,
    question: str,
) -> tuple[str, list[AiCitation]] | None:
    q_lower = question.lower()
    tokens = set(re.findall(r"[a-z0-9]+", q_lower))
    is_fasting_q = bool(_NATURAL_FASTING_RE.search(q_lower))
    is_reschedule_q = bool(_RESCHEDULE_QUERY_RE.search(q_lower))
    is_booking_q = bool(_UPCOMING_BOOKING_RE.search(q_lower)) or is_reschedule_q
    if (
        not is_fasting_q
        and not is_reschedule_q
        and ((tokens & _RETROSPECTIVE_TERMS) or _RETROSPECTIVE_PHRASE_RE.search(q_lower))
    ):
        return None
    is_pure_schedule = bool(tokens & _SCHEDULE_TRIGGER_TERMS) and not (
        tokens & _OTHER_CLINICAL_TERMS
    )
    med_terms = {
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
        "metformin",
        "losartan",
        "atorvastatin",
        "amlodipine",
        "azithromycin",
        "dose",
        "doses",
    }
    if tokens & (med_terms | {"leaflet", "diet"}):
        return None
    if not (is_pure_schedule or is_fasting_q or is_booking_q):
        return None

    queried_dt, asked_phrase = _extract_queried_schedule_date(
        question, settings.reference_date, is_reschedule_q=is_reschedule_q
    )
    appointments = list_appointments(conn)
    ref_iso = settings.reference_date.isoformat()
    upcoming_appts = [
        a for a in appointments if a.status == "upcoming" and a.appointment_date >= ref_iso
    ]
    next_appt, effective_date, days = get_next_appointment(
        conn, settings.reference_date, settings.followup_date, appointments=appointments
    )
    ref_label = f"{settings.reference_date.day} {settings.reference_date.strftime('%b %Y')}"

    # Topic-specific upcoming booking lookup (e.g. "eye check coming up — where and what to bring?")
    topic_words = [
        tok
        for tok in ("eye", "eyes", "vision", "bp", "heart", "dental", "diabetes", "clinic", "blood")
        if tok in tokens
    ]
    matched_topic_appt = None
    if upcoming_appts and topic_words and is_booking_q and not is_reschedule_q:
        for appt in upcoming_appts:
            hay = f"{appt.title} {appt.location} {appt.notes}".lower()
            if any(
                (w.rstrip("s") in hay) if len(w) >= 4 else bool(re.search(rf"\b{w}\b", hay))
                for w in topic_words
            ):
                matched_topic_appt = appt
                break
        if matched_topic_appt is None and not is_fasting_q and not is_pure_schedule:
            return None

    # Search the requested date across the whole schedule, including later visits.
    on_day = [a for a in upcoming_appts if a.appointment_date == str(queried_dt)]
    if is_fasting_q:
        on_day.sort(key=lambda a: not a.fasting_required)
    target_appt = on_day[0] if on_day else matched_topic_appt or next_appt
    past_appts = sorted(
        [a for a in appointments if a.appointment_date < ref_iso or a.status != "upcoming"],
        key=lambda a: (a.appointment_date, a.id),
        reverse=True,
    )
    missed_past = next((a for a in past_appts if a.status in {"missed", "cancelled"}), None)

    replacement = None
    if is_reschedule_q:
        original, matches, mentions_date, _, _ = _resolve_date_mentioned_appointment(
            appointments, settings.reference_date, question
        )
        if len(matches) > 1:
            dates = ", ".join(a.appointment_date for a in matches)
            return f"Several visits match that date ({dates}). Which visit was moved?", []
        if mentions_date:
            if original is None:
                return "I couldn’t find the original visit on that date. Which visit was moved?", []
            missed_past = original if original.status in {"missed", "cancelled"} else None
            if original in upcoming_appts and original.original_doc_date:
                target_appt = original
    if is_reschedule_q and missed_past is not None:
        linked_ids = {
            row["id"]
            for row in conn.execute(
                "SELECT id FROM appointments WHERE replaces_id = ?", (missed_past.id,)
            )
        }
        replacement = next((a for a in upcoming_appts if a.id in linked_ids), None)
        target_appt = replacement or target_appt

    if target_appt is not None:
        effective_date = date.fromisoformat(target_appt.appointment_date)
        days = (effective_date - settings.reference_date).days

    asked_prefix = ""
    if queried_dt is not None and not on_day:
        kind = "a fasting appointment or blood test" if is_fasting_q else "an appointment"
        asked_prefix = f"I don't see {kind} booked for {asked_phrase}. "

    if target_appt is None:
        if not past_appts:
            return (
                (
                    f"{asked_prefix}As of {ref_label}, no upcoming appointment or blood test is recorded yet. "
                    "You can add your next appointment in Visit Prep."
                ),
                [],
            )
        last = missed_past if (is_reschedule_q and missed_past is not None) else past_appts[0]
        last_dt = date.fromisoformat(last.appointment_date)
        past_label = f"{last_dt.day} {last_dt.strftime('%b %Y')}"
        days_ago = (settings.reference_date - last_dt).days
        past_ago = (
            "today"
            if days_ago == 0
            else ("yesterday" if days_ago == 1 else f"{abs(days_ago)} days ago")
        )
        if is_reschedule_q and last.status in {"missed", "cancelled"}:
            status_word = "missed" if last.status == "missed" else "cancelled"
            answer = (
                f"You haven't booked a new replacement date yet. Your {last.title} on "
                f"{past_label} is recorded as {status_word}, and as of {ref_label} you do not "
                "have an upcoming appointment scheduled. You can schedule a replacement "
                "appointment in Visit Prep and keep your unanswered questions."
            )
            return (
                _clean_punctuation(answer),
                [
                    AiCitation(
                        source_type="my_history",
                        label=f"My History · Visit outcome ({last.title})",
                        date=last.appointment_date,
                        excerpt=f"Status: {status_word.capitalize()}."
                        + (f" {last.outcome_notes}" if last.outcome_notes else ""),
                    )
                ],
            )

        answer = (
            f"{asked_prefix}"
            f"As of {ref_label}, you do not have an upcoming appointment scheduled. "
            f"Your previous visit ({last.title} on {past_label}) passed {past_ago}, "
            "so those earlier fasting instructions no longer apply. "
            "You can record what happened or add your next appointment in Visit Prep."
        )
        citations: list[AiCitation] = []
        if last.source_type == "document" and last.source_doc_id:
            doc_title = last.source_doc_title or "Outpatient visit note"
            doc_date = last.source_doc_date or last.appointment_date
            citations.append(
                AiCitation(
                    source_type="document",
                    label=f"Previous visit record · {doc_title}",
                    date=doc_date,
                    excerpt=(
                        f"Previous visit date ({last.appointment_date}) has passed — "
                        f"recorded in {doc_date} visit note."
                    ),
                    doc_id=last.source_doc_id,
                )
            )
        else:
            citations.append(
                AiCitation(
                    source_type="my_history",
                    label=f"My History · Previous visit: {last.title}",
                    date=last.appointment_date,
                    excerpt=f"Previous visit date ({last.appointment_date}) has passed.",
                )
            )
        return answer, citations

    visit_dt = date.fromisoformat(target_appt.appointment_date)
    visit_label = f"{visit_dt.day} {visit_dt.strftime('%b %Y')}"
    countdown = "today" if days == 0 else ("1 day away" if days == 1 else f"{days} days away")
    loc_text = f" at {target_appt.location}" if target_appt.location else ""
    fasting_sentence = (
        "You need an 8-hour fasting blood test before this visit (water is allowed)."
        if target_appt.fasting_required
        else "No fasting is needed for this visit."
    )
    # State what is recorded. A missing booking cannot establish permission to eat.
    dated_answer = (
        f"Your {target_appt.title} is booked for {asked_phrase}{loc_text}. {fasting_sentence}"
        if on_day
        else f"{asked_prefix}Your next appointment is {target_appt.title} on {visit_label} "
        f"({countdown}){loc_text}. {fasting_sentence}"
    )
    fasting_excerpt = (
        "fasting blood test (8 hours, water allowed)"
        if target_appt.fasting_required
        else "no fasting required"
    )
    clean_reminder = target_appt.notes.strip().rstrip(".")
    reminder_sentence = f" Saved reminder: {clean_reminder}." if clean_reminder else ""
    reminder_excerpt = f" Saved reminder: {clean_reminder}." if clean_reminder else ""

    if target_appt.source_type == "my_history":
        citations = [
            AiCitation(
                source_type="my_history",
                label=f"My History · Upcoming visit: {target_appt.title}",
                date=target_appt.appointment_date,
                excerpt=(
                    f"{target_appt.title} on {target_appt.appointment_date}{loc_text} — "
                    f"{fasting_excerpt}.{reminder_excerpt}"
                ),
            )
        ]
        if queried_dt is not None:
            visit_intro = dated_answer + reminder_sentence
        elif is_reschedule_q and missed_past is not None:
            m_dt = date.fromisoformat(missed_past.appointment_date)
            m_label = f"{m_dt.day} {m_dt.strftime('%b %Y')}"
            m_word = "missed" if missed_past.status == "missed" else "cancelled"
            relation = (
                "your replacement appointment is"
                if replacement is not None
                else "I can’t confirm which booking replaced it. Your next appointment is"
            )
            visit_intro = (
                f"After your {m_word} {m_label} visit, {relation} "
                f"{target_appt.title} on {visit_label} "
                f"({target_appt.appointment_date}, {countdown}){loc_text}. "
                f"{fasting_sentence}{reminder_sentence}"
            )
            citations.append(
                AiCitation(
                    source_type="my_history",
                    label=f"My History · Visit outcome ({missed_past.title})",
                    date=missed_past.appointment_date,
                    excerpt=f"Status: {m_word.capitalize()}."
                    + (f" {missed_past.outcome_notes}" if missed_past.outcome_notes else ""),
                )
            )
        else:
            visit_intro = (
                f"Your next appointment is {target_appt.title} on {visit_label} "
                f"({target_appt.appointment_date}, {countdown}){loc_text}. "
                f"{fasting_sentence}{reminder_sentence}"
            )
        answer = visit_intro
        if "eye" in q_lower or "eye" in target_appt.title.lower():
            if "calendar" in q_lower and "august" in q_lower:
                answer = f"No — those are two separate eye dates. {answer}"
            answer += (
                " Your August 2026 eye screening report separately recommends a routine "
                "annual eye check around August 2027."
            )
            citations.append(
                AiCitation(
                    source_type="document",
                    label="Previous screening recommendation · Diabetic eye screening",
                    date="2026-08-02",
                    excerpt=(
                        "No signs of diabetic eye disease in either eye. "
                        "Repeat diabetic eye screening in 12 months (August 2027)."
                    ),
                    doc_id=8,
                )
            )
        return _clean_punctuation(answer), citations

    is_rescheduled_doc = bool(
        target_appt.original_doc_date
        and target_appt.original_doc_date != target_appt.appointment_date
    )
    rescheduled_note = ""
    orig_label = ""
    citations = []
    if is_rescheduled_doc and target_appt.original_doc_date:
        orig_dt = date.fromisoformat(target_appt.original_doc_date)
        orig_label = f"{orig_dt.day} {orig_dt.strftime('%b %Y')}"
        rescheduled_note = f" (Moved from the original {orig_label} clinic date.)"
        citations.append(
            AiCitation(
                source_type="my_history",
                label=f"My History · Rescheduled visit: {target_appt.title}",
                date=target_appt.appointment_date,
                excerpt=f"Rescheduled to {target_appt.appointment_date} — {fasting_excerpt}.",
            )
        )
    if target_appt.source_doc_id:
        doc_title = target_appt.source_doc_title or "Outpatient visit note"
        doc_date = target_appt.source_doc_date or "2026-11-10"
        doc_label = f"Original clinic plan · {doc_title}" if is_rescheduled_doc else doc_title
        citations.append(
            AiCitation(
                source_type="document",
                label=doc_label,
                date=doc_date,
                excerpt=(
                    "Next visit 2027-02-09, with a fasting blood test. "
                    "Do not eat for 8 hours before the test. Water is allowed."
                ),
                doc_id=target_appt.source_doc_id,
            )
        )
    if queried_dt is not None:
        answer = dated_answer + rescheduled_note
    elif is_reschedule_q and is_rescheduled_doc:
        answer = (
            f"You moved {target_appt.title} from {orig_label} to {visit_label} "
            f"({effective_date.isoformat()}, {countdown}){loc_text}. "
            f"{fasting_sentence}"
        )
    else:
        answer = (
            f"Your next appointment is {target_appt.title} on {visit_label} "
            f"({effective_date.isoformat()}, {countdown}){loc_text}. "
            f"{fasting_sentence}{rescheduled_note}"
        )
    return _clean_punctuation(answer), citations


def _match_post_visit_confirmation_reply(
    conn: sqlite3.Connection,
    settings: Settings,
    question: str,
) -> tuple[str, list[AiCitation], str | None] | None:
    q_lower = question.lower()
    if not re.search(r"\b(?:did i|was i|have i|did the doctor|did we)\b", q_lower):
        return None
    if not re.search(
        r"\b(?:last visit|previous visit|february|feb 9|that visit|my visit|"
        r"get|receive|given|repeat|done)\b",
        q_lower,
    ):
        return None
    asks_pneumonia = "pneumonia" in q_lower or "vaccine" in q_lower
    asks_urine = "urine" in q_lower or "acr" in q_lower or "kidney" in q_lower
    if not (asks_pneumonia or asks_urine):
        return None

    ref_iso = settings.reference_date.isoformat()
    appointments = list_appointments(conn)
    past = sorted(
        [a for a in appointments if a.appointment_date <= ref_iso or a.status == "completed"],
        key=lambda a: (a.appointment_date, a.id),
        reverse=True,
    )
    if not past:
        return None
    last_past = past[0]
    past_dt = date.fromisoformat(last_past.appointment_date)
    past_label = f"{past_dt.day} {past_dt.strftime('%b %Y')}"

    # Check Maya's saved visit outcome notes first
    keywords = ("pneumonia", "vaccine") if asks_pneumonia else ("urine", "acr", "kidney")
    for appt in past:
        out_lower = appt.outcome_notes.lower()
        if out_lower and any(k in out_lower for k in keywords):
            return (
                _clean_punctuation(
                    f"Your saved outcome note for {appt.title} ({appt.appointment_date}) says: "
                    f"“{appt.outcome_notes}”"
                ),
                [
                    AiCitation(
                        source_type="my_history",
                        label=f"My History · Visit outcome ({appt.title})",
                        date=appt.appointment_date,
                        excerpt=appt.outcome_notes,
                    )
                ],
                None,
            )

    # Check whether any post-visit document or history item confirms it
    post_doc = conn.execute(
        "SELECT id, title, doc_date, raw_text FROM documents WHERE doc_date >= ? ORDER BY doc_date DESC",
        (last_past.appointment_date,),
    ).fetchall()
    for d in post_doc:
        if any(k in str(d["raw_text"]).lower() for k in keywords):
            return None

    post_hist = conn.execute(
        "SELECT id, label, notes, recorded_date FROM patient_history_items WHERE recorded_date >= ?",
        (last_past.appointment_date,),
    ).fetchall()
    for h in post_hist:
        if any(k in f"{h['label']} {h['notes']}".lower() for k in keywords):
            return None

    if asks_pneumonia:
        return (
            (
                "Your 15 Sep 2026 vaccination record and 10 Nov 2026 clinic note say the "
                "pneumonia vaccine was planned for discussion at your February visit. "
                "However, I couldn't find any post-visit record or saved visit note confirming "
                f"whether you received it at your {past_label} visit. You can record what "
                "happened in Visit Prep or check with Sample Valley Clinic."
            ),
            [
                AiCitation(
                    source_type="document",
                    label="Pre-visit plan · Vaccination record",
                    date="2026-09-15",
                    excerpt="Pneumonia vaccine was mentioned but not given. To be discussed with her doctor.",
                    doc_id=9,
                ),
                AiCitation(
                    source_type="document",
                    label="Pre-visit plan · Outpatient visit note",
                    date="2026-11-10",
                    excerpt="Pneumonia vaccine to be discussed at that visit.",
                    doc_id=10,
                ),
            ],
            f"Can you confirm whether I received the pneumonia vaccine at my {past_label} visit?",
        )

    return (
        (
            "Your 10 Feb 2026 lab report shows your last recorded urine kidney test (ACR) "
            "was 18 mg/g (normal), with a yearly check due around Feb 2027. "
            "However, I couldn't find any post-visit result or saved visit note confirming "
            f"whether it was repeated at your {past_label} visit. You can record what "
            "happened in Visit Prep or check with Sample Valley Clinic."
        ),
        [
            AiCitation(
                source_type="document",
                label="Previous lab report · Laboratory report",
                date="2026-02-10",
                excerpt="Urine albumin/creatinine ratio: 18 mg/g (normal).",
                doc_id=2,
            )
        ],
        f"Was my yearly urine kidney test (ACR) repeated at my {past_label} visit?",
    )


async def ask_carebook(
    conn: sqlite3.Connection,
    settings: Settings,
    payload: AskRequest,
) -> AskResponse:
    question = payload.question.strip()
    session_id = payload.session_id or "default"
    ref_ts = _reference_timestamp(settings)
    _persist_message(
        conn,
        session_id=session_id,
        role="user",
        content=question,
        citations=[],
        created_at=ref_ts,
    )

    # Conversational gate: respond warmly to greetings, thanks, or help before FTS5 / Ollama
    if conv_reply := match_conversational_reply(question):
        msg_id, created_at = _persist_message(
            conn,
            session_id=session_id,
            role="assistant",
            content=conv_reply,
            citations=[],
            is_uncertain=False,
            defer_to_doctor=False,
            suggested_doctor_question=None,
            used_fallback=False,
            fallback_reason=None,
            created_at=ref_ts,
        )
        return AskResponse(
            id=msg_id,
            answer=conv_reply,
            citations=[],
            is_uncertain=False,
            defer_to_doctor=False,
            suggested_doctor_question=None,
            source_rule_code=None,
            used_fallback=False,
            fallback_reason=None,
            created_at=created_at,
        )

    # Structured attendance gate: explicit appointment status overrides older 2026 PDFs
    if att_match := _match_attendance_question_reply(conn, settings, question):
        att_answer, att_citations = att_match
        msg_id, created_at = _persist_message(
            conn,
            session_id=session_id,
            role="assistant",
            content=att_answer,
            citations=att_citations,
            is_uncertain=False,
            defer_to_doctor=False,
            used_fallback=False,
            created_at=ref_ts,
        )
        return AskResponse(
            id=msg_id,
            answer=att_answer,
            citations=att_citations,
            is_uncertain=False,
            defer_to_doctor=False,
            suggested_doctor_question=None,
            source_rule_code=None,
            used_fallback=False,
            fallback_reason=None,
            created_at=created_at,
        )

    # Live scheduling gate: answer appointment/fasting questions from active schedule state first
    if sched_match := _match_schedule_question_reply(conn, settings, question):
        sched_answer, sched_citations = sched_match
        msg_id, created_at = _persist_message(
            conn,
            session_id=session_id,
            role="assistant",
            content=sched_answer,
            citations=sched_citations,
            is_uncertain=False,
            defer_to_doctor=False,
            used_fallback=False,
            created_at=ref_ts,
        )
        return AskResponse(
            id=msg_id,
            answer=sched_answer,
            citations=sched_citations,
            is_uncertain=False,
            defer_to_doctor=False,
            suggested_doctor_question=None,
            source_rule_code=None,
            used_fallback=False,
            fallback_reason=None,
            created_at=created_at,
        )

    # Post-visit confirmation gate: distinguish unconfirmed from confirmed-not-received
    if not payload.focus_doc_id and (
        pv_match := _match_post_visit_confirmation_reply(conn, settings, question)
    ):
        pv_answer, pv_citations, pv_suggested = pv_match
        is_uncertain = pv_suggested is not None
        msg_id, created_at = _persist_message(
            conn,
            session_id=session_id,
            role="assistant",
            content=pv_answer,
            citations=pv_citations,
            is_uncertain=is_uncertain,
            defer_to_doctor=False,
            suggested_doctor_question=pv_suggested,
            used_fallback=False,
            created_at=ref_ts,
        )
        return AskResponse(
            id=msg_id,
            answer=pv_answer,
            citations=pv_citations,
            is_uncertain=is_uncertain,
            defer_to_doctor=False,
            suggested_doctor_question=pv_suggested,
            source_rule_code=None,
            used_fallback=False,
            fallback_reason=None,
            created_at=created_at,
        )

    defer = is_clinical_decision_question(question)
    evidence = retrieve_evidence(conn, settings, question, focus_doc_id=payload.focus_doc_id)

    # Hard Gate 1: Out-of-scope / low evidence bypasses Ollama completely
    if not evidence.has_evidence:
        suggested = f"Can you advise me about: {question}"
        if defer:
            answer = (
                "I couldn't find information about that in your 10 medical documents or your "
                "My History. Only Dr. A. Sample can advise on medicines, supplements, or home "
                "remedies — please add this to your visit questions."
            )
        else:
            answer = (
                "I couldn't find information about that in your 10 medical documents or your "
                "My History. Would you like to add it to your visit questions for Dr. A. Sample?"
            )
        msg_id, created_at = _persist_message(
            conn,
            session_id=session_id,
            role="assistant",
            content=answer,
            citations=[],
            is_uncertain=True,
            defer_to_doctor=defer,
            suggested_doctor_question=suggested,
            used_fallback=False,
            created_at=ref_ts,
        )
        return AskResponse(
            id=msg_id,
            answer=answer,
            citations=[],
            is_uncertain=True,
            defer_to_doctor=defer,
            suggested_doctor_question=suggested,
            source_rule_code=None,
            used_fallback=False,
            created_at=created_at,
        )

    default_suggested = evidence.matched_suggested_question or (
        f"Can you confirm this for me at my next visit: {question}" if defer else None
    )

    defer_instruction = (
        "First summarize the exact recorded medicines/facts clearly, then note only "
        "Dr. A. Sample can confirm doses. "
        if defer
        else ""
    )
    system_prompt = (
        f"CareBook health guide for Maya (52). Date: {settings.reference_date.isoformat()}. "
        "Address Maya as 'you/your' (never 'I/my'). "
        "Use ONLY the XML blocks. Keep records, leaflet, and My History separate. "
        "For [leaflet:4], say Dr. A. Sample's instructions come first. "
        f"{defer_instruction}"
        "Never choose doses or advise starting/stopping meds. "
        "Never invent items to bring (like insurance cards) that are not written in the blocks. "
        "Pre-visit 2026 records cannot prove what happened at a later 2027 visit — if not recorded after the visit, say it is unconfirmed. "
        "Reply in 2-3 plain sentences. "
        'JSON only: {"answer":"plain sentences","cited_ids":["doc:5"],"suggested_doctor_question":null}.'
    )

    personal_block = "\n".join(evidence.personal_record_lines) or "(none retrieved)"
    leaflet_block = "\n".join(evidence.leaflet_lines) or "(none retrieved)"
    history_block = "\n".join(evidence.history_lines) or "(none retrieved)"
    facts_block = "\n".join(evidence.verified_facts_lines) or "(none)"

    user_prompt = (
        f"<PERSONAL_MEDICAL_RECORDS>\n{personal_block}\n</PERSONAL_MEDICAL_RECORDS>\n\n"
        f"<GENERAL_CLINIC_LEAFLET>\n{leaflet_block}\n</GENERAL_CLINIC_LEAFLET>\n\n"
        f"<MY_HISTORY>\n{history_block}\n</MY_HISTORY>\n\n"
        f"<VERIFIED_FACTS_AND_ALERTS>\n{facts_block}\n</VERIFIED_FACTS_AND_ALERTS>\n\n"
        f"Question: {question}\n"
        'Write 2-3 warm plain-English sentences in "answer" (never put [doc:5] or [hist:1] inside "answer"). '
        'Put matching IDs only in "cited_ids".'
    )

    used_fallback = False
    fallback_reason: AskFallbackReason | None = None
    suggested_question = default_suggested
    try:
        llm = await chat_json(
            settings.ollama_base_url,
            settings.ollama_model,
            system=system_prompt,
            user=user_prompt,
            schema_model=_AskLlmOutput,
            timeout=settings.ollama_timeout_seconds,
            num_ctx=1536,
            num_predict=240,
        )
        answer = _strip_prompt_tags(re.sub(r"\[(?:doc|hist|leaflet):\d+\]\s*", "", llm.answer))
        answer = re.sub(r"^My saved note\b", "Your saved note", answer)
        if len(answer) < 25:
            raise OllamaFormatError("Answer too short.")
        is_stub = _is_unhelpful_stub(answer, evidence, defer=defer, question=question)
        if is_stub:
            if defer:
                answer = _build_ask_fallback(
                    evidence, defer_to_doctor=True, suggested_question=suggested_question
                )
                citations = _resolve_citations([], evidence)
                used_fallback = True
                fallback_reason = "safety_gate"
            else:
                raise OllamaFormatError("Unhelpful stub answer.")
        else:
            no_spec_phrases = (
                "no specific",
                "not specified",
                "does not specify",
                "doesn't specify",
                "not mention",
                "no mention",
                "no record",
            )
            if not llm.cited_ids and any(p in answer.lower() for p in no_spec_phrases):
                raw_fallback = _resolve_citations([], evidence)
                citations = [
                    c
                    for c in raw_fallback
                    if any(
                        kw in f"{c.label} {c.excerpt}".lower()
                        for kw in ("fasting", "blood test", "lab", "laboratory", "visit")
                    )
                ]
            else:
                citations = _resolve_citations(llm.cited_ids, evidence)
        if not suggested_question and llm.suggested_doctor_question:
            suggested_question = llm.suggested_doctor_question.strip() or None

        # Ensure saved visit outcome notes are surfaced faithfully when explicitly recalled
        outcome_ids = [k for k in evidence.ordered_citation_ids if k.startswith("hist:outcome_")]
        q_tokens = set(re.findall(r"[a-z0-9]+", question.lower()))
        asks_outcome_recall = bool(
            q_tokens & {"forgot", "forget", "saved", "note", "notebook", "happened", "outcome"}
        )
        if outcome_ids and asks_outcome_recall:
            out_cid = outcome_ids[0]
            out_cite = evidence.citations_by_id[out_cid]
            out_words = {w for w in re.findall(r"[a-z0-9]{4,}", out_cite.excerpt.lower())}
            if out_cite not in citations:
                citations.insert(0, out_cite)
            if (
                "couldn't find" in answer.lower()
                or "not found" in answer.lower()
                or not (set(re.findall(r"[a-z0-9]{4,}", answer.lower())) & out_words)
            ):
                answer = _clean_punctuation(
                    f"Your saved note for {out_cite.label.replace('My History · Visit outcome (', '').rstrip(')')} "
                    f"({out_cite.date}) says: “{out_cite.excerpt}”"
                )

        # Ensure leaflet disclaimer stays visible in answer text when cited
        if (
            not is_stub
            and any(c.source_type == "leaflet" for c in citations)
            and "come first" not in answer.lower()
        ):
            answer = f"{answer} ({LEAFLET_DISCLAIMER})"

        # Hard Gate 2: Clinical-decision deferral + post-generation safety scan
        if not is_stub and (defer or contains_prescriptive_advice(answer)):
            if contains_prescriptive_advice(answer):
                defer = True
                answer = _build_ask_fallback(
                    evidence, defer_to_doctor=True, suggested_question=suggested_question
                )
                used_fallback = True
                fallback_reason = "safety_gate"
            elif "dr. a. sample" not in answer.lower() and "doctor" not in answer.lower():
                answer = (
                    "Only Dr. A. Sample can confirm which medicine or dose to take — please do not "
                    f"change doses on your own. {answer}"
                )
    except OllamaFormatError:
        used_fallback = True
        fallback_reason = "validation_fallback"
        citations = _resolve_citations([], evidence)
        answer = _build_ask_fallback(
            evidence, defer_to_doctor=defer, suggested_question=suggested_question
        )
    except OllamaUnavailableError:
        used_fallback = True
        fallback_reason = "offline_fallback"
        citations = _resolve_citations([], evidence)
        answer = _build_ask_fallback(
            evidence, defer_to_doctor=defer, suggested_question=suggested_question
        )

    msg_id, created_at = _persist_message(
        conn,
        session_id=session_id,
        role="assistant",
        content=answer,
        citations=citations,
        is_uncertain=False,
        defer_to_doctor=defer,
        suggested_doctor_question=suggested_question,
        source_rule_code=evidence.matched_rule_code,
        used_fallback=used_fallback,
        fallback_reason=fallback_reason,
        created_at=ref_ts,
    )
    return AskResponse(
        id=msg_id,
        answer=answer,
        citations=citations,
        is_uncertain=False,
        defer_to_doctor=defer,
        suggested_doctor_question=suggested_question,
        source_rule_code=evidence.matched_rule_code,
        used_fallback=used_fallback,
        fallback_reason=fallback_reason,
        created_at=created_at,
    )


def get_chat_history(conn: sqlite3.Connection, session_id: str = "default") -> ChatHistoryResponse:
    rows = conn.execute(
        "SELECT * FROM chat_messages WHERE session_id = ? ORDER BY id ASC",
        (session_id,),
    ).fetchall()
    items: list[ChatMessageOut] = []
    for r in rows:
        citations_raw = json.loads(str(r["citations_json"] or "[]"))
        flags = json.loads(str(r["safety_flags_json"] or "{}"))
        items.append(
            ChatMessageOut(
                id=int(r["id"]),
                role=str(r["role"]),
                content=str(r["content"]),
                citations=[AiCitation.model_validate(c) for c in citations_raw],
                is_uncertain=bool(flags.get("is_uncertain", False)),
                defer_to_doctor=bool(flags.get("defer_to_doctor", False)),
                suggested_doctor_question=flags.get("suggested_doctor_question"),
                source_rule_code=flags.get("source_rule_code"),
                used_fallback=bool(flags.get("used_fallback", False)),
                fallback_reason=flags.get("fallback_reason"),
                created_at=str(r["created_at"]),
            )
        )
    return ChatHistoryResponse(session_id=session_id, items=items)


def clear_chat_history(conn: sqlite3.Connection, session_id: str = "default") -> ChatClearResponse:
    with conn:
        cur = conn.execute("DELETE FROM chat_messages WHERE session_id = ?", (session_id,))
    return ChatClearResponse(cleared=True, deleted_count=cur.rowcount)


def verify_document_explanation(
    raw_text: str,
    plain: PlainSummary,
    summary_text: str,
    key_points: list[str],
    meaning: str,
    *,
    is_leaflet: bool,
) -> bool:
    combined = f"{summary_text}\n" + "\n".join(key_points) + f"\n{meaning}"
    lower = combined.lower()
    raw_lower = raw_text.lower()

    if not is_leaflet and re.search(r"\b(?:maya(?:'s)?|she|her|the patient)\b", lower):
        return False
    if "above target" in raw_lower and re.search(
        r"\bldl\b[^.\n]{0,50}\b(?:well controlled|within (?:the )?(?:normal|target)|normal range)\b",
        lower,
    ):
        return False
    if "67 kg" in raw_lower and re.search(
        r"\bweight\b[^.\n]{0,40}\b(?:increased|gained|went up|higher)\b",
        lower,
    ):
        return False
    if "140 and 190" in raw_lower and re.search(
        r"\b(?:blood sugar|glucose)\b[^.\n]{0,45}\b(?:within (?:the )?normal|normal range)\b",
        lower,
    ):
        return False

    allowed = (
        _extract_allowed_numbers(raw_text)
        | _extract_allowed_numbers(" ".join([*plain.lines, *plain.takeaways]))
        | {"1", "2", "3", "4", "12", "2026", "2027"}
    )
    return all(tok in allowed for tok in _NUMBER_RE.findall(combined))


async def explain_document(
    conn: sqlite3.Connection,
    settings: Settings,
    doc_id: int,
    *,
    regenerate: bool = False,
) -> DocumentExplanationResponse:
    row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Document not found")

    is_leaflet = bool(row["is_general_info"]) or str(row["provenance_lane"]) == "general_leaflet"
    source_type: Literal["document", "leaflet"] = "leaflet" if is_leaflet else "document"
    disclaimer = LEAFLET_DISCLAIMER if is_leaflet else None
    doc_title = str(row["title"])
    doc_date = str(row["doc_date"])
    raw_text = str(row["raw_text"])
    plain = normalize_plain_summary(
        PlainSummary.model_validate(json.loads(str(row["plain_summary_json"])))
    )

    if not regenerate:
        cached_row = conn.execute(
            "SELECT * FROM document_ai_explanations WHERE document_id = ?",
            (doc_id,),
        ).fetchone()
        if cached_row and str(cached_row["model"]) == settings.ollama_model:
            c_summary = str(cached_row["summary"])
            c_points = json.loads(str(cached_row["key_points_json"]))
            c_meaning = str(cached_row["what_this_means_for_you"])
            if verify_document_explanation(
                raw_text, plain, c_summary, c_points, c_meaning, is_leaflet=is_leaflet
            ):
                return DocumentExplanationResponse(
                    document_id=doc_id,
                    doc_title=doc_title,
                    doc_date=doc_date,
                    source_type=source_type,
                    summary=c_summary,
                    key_points=c_points,
                    what_this_means_for_you=c_meaning,
                    disclaimer=disclaimer,
                    cached=True,
                    used_fallback=False,
                    model=str(cached_row["model"]),
                    generated_at=str(cached_row["generated_at"]),
                )

    obs_rows = conn.execute(
        """
        SELECT metric_label, value_text, unit, flag, observed_date
        FROM clinical_observations WHERE document_id = ? ORDER BY id ASC
        """,
        (doc_id,),
    ).fetchall()
    med_rows = conn.execute(
        """
        SELECT medicine_name, dose, frequency, action
        FROM medication_events WHERE document_id = ? ORDER BY id ASC
        """,
        (doc_id,),
    ).fetchall()

    obs_lines = [
        f"- {o['metric_label']}: {o['value_text']} {o['unit'] or ''}"
        + (f" ({o['flag']})" if o["flag"] else "")
        for o in obs_rows
    ]
    med_lines = [
        f"- {m['medicine_name']} {m['dose'] or ''} {m['frequency'] or ''} [{m['action']}]".strip()
        for m in med_rows
    ]
    raw_excerpt = raw_text[:3200]
    verified_lines = [f"- {line}" for line in [*plain.lines, *plain.takeaways]]
    leaflet_rule = (
        f"General clinic leaflet (not personal). Include: '{LEAFLET_DISCLAIMER}'. "
        if is_leaflet
        else ""
    )

    system_prompt = (
        "Explain ONE medical document warmly in plain English directly to Maya (age 52). "
        "Address her as 'you' and 'your' (NEVER say 'Maya', 'she', 'her', or 'the patient'). "
        + leaflet_rule
        + "Follow VERIFIED_FACTS strictly — never contradict whether a lab is normal vs above target "
        "or whether weight went up vs down. Never invent values or advise doses. 3-4 short bullets. "
        'JSON only: {"summary":"2 plain sentences","key_points":["point 1","point 2","point 3"],"what_this_means_for_you":"1 warm sentence"}.'
    )
    sections = [
        f"Document: {doc_title} ({doc_date})",
        f"VERIFIED_FACTS:\n{chr(10).join(verified_lines)}",
    ]
    if obs_lines:
        sections.append(f"Measurements:\n{chr(10).join(obs_lines)}")
    if med_lines:
        sections.append(f"Medicines:\n{chr(10).join(med_lines)}")
    sections.append(f"DOCUMENT_TEXT:\n{raw_excerpt}")
    user_prompt = "\n\n".join(sections)

    try:
        llm = await chat_json(
            settings.ollama_base_url,
            settings.ollama_model,
            system=system_prompt,
            user=user_prompt,
            schema_model=_ExplainLlmOutput,
            timeout=settings.ollama_timeout_seconds,
            num_ctx=2048,
            num_predict=360,
        )
        summary_text = _strip_prompt_tags(llm.summary)
        key_points = [cleaned for pt in llm.key_points if (cleaned := _strip_prompt_tags(pt))][:4]
        meaning = _strip_prompt_tags(llm.what_this_means_for_you)
        if not key_points or len(summary_text) < 15 or len(meaning) < 15:
            raise OllamaFormatError("Incomplete explanation fields.")
        if is_leaflet and "come first" not in meaning.lower():
            meaning = f"{meaning} {LEAFLET_DISCLAIMER}"
        if contains_prescriptive_advice(summary_text) or contains_prescriptive_advice(meaning):
            raise OllamaFormatError("Unsafe prescriptive advice filtered.")
        if not verify_document_explanation(
            raw_text, plain, summary_text, key_points, meaning, is_leaflet=is_leaflet
        ):
            raise OllamaFormatError("Clinical accuracy or pronoun check failed.")

        now = _utc_now()
        with conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO document_ai_explanations (
                    document_id, model, summary, key_points_json,
                    what_this_means_for_you, disclaimer, generated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc_id,
                    settings.ollama_model,
                    summary_text,
                    json.dumps(key_points),
                    meaning,
                    disclaimer,
                    now,
                ),
            )
        return DocumentExplanationResponse(
            document_id=doc_id,
            doc_title=doc_title,
            doc_date=doc_date,
            source_type=source_type,
            summary=summary_text,
            key_points=key_points,
            what_this_means_for_you=meaning,
            disclaimer=disclaimer,
            cached=False,
            used_fallback=False,
            model=settings.ollama_model,
            generated_at=now,
        )
    except (OllamaUnavailableError, OllamaFormatError):
        summary = " ".join(plain.lines[:2]) if plain.lines else doc_title
        key_points = (plain.takeaways or plain.lines)[:4]
        meaning = (
            plain.lines[-1]
            if plain.lines
            else "Bring this note if you have questions at your next visit."
        )
        if is_leaflet and "come first" not in meaning.lower():
            meaning = f"{meaning} {LEAFLET_DISCLAIMER}"
        return DocumentExplanationResponse(
            document_id=doc_id,
            doc_title=doc_title,
            doc_date=doc_date,
            source_type=source_type,
            summary=summary,
            key_points=key_points,
            what_this_means_for_you=meaning,
            disclaimer=disclaimer,
            cached=False,
            used_fallback=True,
            model=None,
            generated_at=_utc_now(),
        )


def _build_daughter_context(
    conn: sqlite3.Connection,
    settings: Settings,
    topics: list[DaughterTopic],
    tone: DaughterTone,
) -> tuple[str, str, list[AiCitation], set[str]]:
    trends = compute_trends(conn, settings.reference_date)
    by_key = {m.metric_key: m for m in trends.metrics}
    meds = reconcile_medicines(conn, settings.reference_date)
    prep = build_prep_summary(conn, settings.reference_date, settings.followup_date)

    ref_label = f"{settings.reference_date.day} {settings.reference_date.strftime('%b %Y')}"
    fact_lines: list[str] = [
        f"Reference date: {settings.reference_date.isoformat()} ({ref_label})."
    ]
    citations: list[AiCitation] = []
    seen_docs: set[int] = set()

    def _add_doc(doc_id: int, excerpt: str) -> None:
        if doc_id in seen_docs:
            return
        drow = conn.execute(
            "SELECT id, title, doc_date FROM documents WHERE id = ?", (doc_id,)
        ).fetchone()
        if not drow:
            return
        seen_docs.add(doc_id)
        citations.append(
            AiCitation(
                source_type="document",
                label=str(drow["title"]),
                date=str(drow["doc_date"]),
                excerpt=excerpt,
                doc_id=doc_id,
            )
        )

    fallback_lines: list[str] = [
        f"Hi beta, here is a calm health update from my CareBook notes ({ref_label}):"
        if tone == "warm_detailed"
        else f"Quick health update ({ref_label}):"
    ]

    if "overall_progress" in topics:
        parts: list[str] = []
        for key, label, suffix in (
            ("hba1c", "HbA1c", "%"),
            ("bp", "Blood pressure", " mmHg"),
            ("weight_kg", "Weight", " kg"),
            ("ldl", "LDL cholesterol", " mg/dL"),
        ):
            m = by_key.get(key)
            if m and m.first_value and m.latest_value:
                parts.append(f"{label} {m.first_value}{suffix} to {m.latest_value}{suffix}")
        joined = ", ".join(parts)
        fact_lines.append(
            f"My overall progress (Feb to Nov 2026; latest embedded in 10 Nov clinic note): {joined}."
        )
        fallback_lines.append(
            f"\n• Progress since Feb: {joined} (November numbers are from Dr. A. Sample's 10 Nov visit note)."
        )
        _add_doc(2, "Baseline lab results (Feb 2026).")
        _add_doc(10, "HbA1c 6.8%, LDL 109 mg/dL, BP 126/78 mmHg, Weight 67 kg.")

    if "lifestyle_wins" in topics:
        fact_lines.append(
            "My daily habits (10 Nov 2026 visit note): I am feeling well with no ankle swelling, "
            "I drink tea without sugar, and I walk about 30 minutes most days."
        )
        fallback_lines.append(
            "\n• Daily habits: I am feeling well, no ankle swelling, taking tea without sugar, "
            "and walking about 30 minutes most days."
        )
        _add_doc(10, "No ankle swelling. Tea without sugar. Walks ~30 min most days.")

    if "july_recovery" in topics:
        fact_lines.append(
            "My July 2026 chest infection (17–19 Jul 2026 hospital stay): I recovered well; "
            "I was treated with a non-penicillin IV antibiotic respecting my Penicillin allergy. "
            "My diabetic eye screening (2 Aug 2026): clear, routine annual repeat recommended "
            "around Aug 2027 (general recommendation, not a booked visit). "
            "My seasonal flu vaccine: given 15 Sep 2026."
        )
        fallback_lines.append(
            "\n• Recovery & checks: Fully recovered from the July chest infection, "
            "my August eye screening was clear, and I got my seasonal flu shot in September."
        )
        _add_doc(7, "Hospital stay 17–19 Jul 2026 for chest infection; recovered well.")
        _add_doc(8, "No signs of diabetic eye disease (2 Aug 2026).")
        _add_doc(9, "Influenza vaccine given 15 Sep 2026.")

    next_appt = prep.next_appointment
    next_dt = date.fromisoformat(prep.followup_date)
    next_visit_label = f"{next_dt.day} {next_dt.strftime('%b %Y')}"
    next_is_fasting = next_appt is not None and next_appt.fasting_required
    days_until_next = prep.days_until_next_visit
    if days_until_next > 1:
        countdown_label = f"{days_until_next} days away"
    elif days_until_next == 1:
        countdown_label = "1 day away"
    elif days_until_next == 0:
        countdown_label = "today"
    elif days_until_next == -1:
        countdown_label = "yesterday"
    else:
        countdown_label = f"{abs(days_until_next)} days ago"
    fasting_fact = (
        "with an 8-hour fasting blood test (water allowed)"
        if next_is_fasting
        else "no fasting needed"
    )

    if "medicines_and_feb_visit" in topics:
        active = ", ".join(f"{m.medicine_name} {m.dose}" for m in meds.active_confirmed)
        if next_appt is None:
            fact_lines.append(
                f"My medicines: {active}. My Metformin dose has a record mismatch "
                "(500 mg in Jul hospital note vs 1000 mg in May clinic note) — I am confirming it with Dr. A. Sample. "
                "My Penicillin allergy (skin rash) stays flagged in 6 records. "
                "My next visit: no upcoming appointment is scheduled yet."
            )
            fallback_lines.append(
                f"\n• Medicines & follow-up: Regular strips include {active}. I am double-checking "
                "my Metformin dose (500 mg vs 1000 mg) with Dr. A. Sample so all my records match, "
                "and I will let you know once my next visit is scheduled."
            )
            _add_doc(5, "Metformin increased to 1000 mg twice daily; Losartan 50 mg started.")
        elif next_appt.is_primary or next_appt.source_type == "document":
            fact_lines.append(
                f"My medicines: {active}. My Metformin dose has a record mismatch "
                "(500 mg in Jul hospital note vs 1000 mg in May clinic note) — I am confirming it with Dr. A. Sample. "
                "My Penicillin allergy (skin rash) stays flagged in 6 records. "
                f"My next visit: {next_visit_label} ({countdown_label}), {fasting_fact}, "
                "I will bring all my strips and ask about the pneumonia vaccine and yearly urine kidney check."
            )
            fallback_lines.append(
                f"\n• Medicines & next visit: Regular strips include {active}. I am double-checking "
                "my Metformin dose (500 mg vs 1000 mg) with Dr. A. Sample so all my records match, "
                f"and my next visit is {next_visit_label} ({countdown_label}), {fasting_fact}. "
                "I will also ask about the pneumonia vaccine."
            )
            _add_doc(5, "Metformin increased to 1000 mg twice daily; Losartan 50 mg started.")
            _add_doc(10, "Next visit 2027-02-09 with fasting blood test (8 hours, water allowed).")
        else:
            visit_text = f"{next_appt.title} {next_appt.notes}".lower()
            is_general_med = any(
                k in visit_text
                for k in ("diabetes", "general", "follow-up", "pneumonia", "vaccine")
            )
            extra = " I will also ask about the pneumonia vaccine." if is_general_med else ""
            fact_lines.append(
                f"My medicines: {active}. My Metformin dose has a record mismatch "
                "(500 mg in Jul hospital note vs 1000 mg in May clinic note) — I am confirming it with Dr. A. Sample. "
                "My Penicillin allergy (skin rash) stays flagged in 6 records. "
                f"My next visit ({next_appt.title}): {next_visit_label} ({countdown_label}), {fasting_fact}.{extra}"
            )
            fallback_lines.append(
                f"\n• Medicines & next visit: Regular strips include {active}. I am double-checking "
                "my Metformin dose (500 mg vs 1000 mg) with Dr. A. Sample so all my records match. "
                f"My next visit ({next_appt.title}) is {next_visit_label} ({countdown_label}), {fasting_fact}.{extra}"
            )
            _add_doc(5, "Metformin increased to 1000 mg twice daily; Losartan 50 mg started.")

    if tone == "warm_detailed":
        fallback_lines.append(
            "\nDon't worry about me — everything is written down clearly for the doctor. Love you!"
        )
    facts_text = "\n".join(fact_lines)
    allowed = _extract_allowed_numbers(facts_text) | {
        str(settings.reference_date.year),
        str(settings.reference_date.day),
        str(next_dt.year),
        str(next_dt.day),
        "2026",
        "2027",
        "9",
        "10",
        "12",
        "15",
        "17",
        "19",
        "30",
        "8",
    }
    for key in ("hba1c", "bp", "weight_kg", "ldl"):
        metric = by_key.get(key)
        if not metric:
            continue
        for raw_delta in (metric.absolute_delta, metric.secondary_delta):
            if raw_delta is None:
                continue
            allowed.add(f"{abs(raw_delta):g}")
    return facts_text, "\n".join(fallback_lines).strip(), citations, allowed


def preview_daughter_update(
    conn: sqlite3.Connection,
    settings: Settings,
    payload: DaughterUpdateGenerateRequest,
) -> DaughterUpdateDraftOut:
    """Return an instant verified template matching the chosen topics and tone."""
    _, fallback_text, citations, _ = _build_daughter_context(
        conn, settings, payload.topics, payload.tone
    )
    return DaughterUpdateDraftOut(
        id=None,
        tone=payload.tone,
        topics=payload.topics,
        draft_text=fallback_text,
        citations=citations,
        used_fallback=False,
        verified_numbers_ok=True,
        model=None,
        updated_at=_utc_now(),
    )


def _daughter_context_key(
    conn: sqlite3.Connection,
    settings: Settings,
) -> tuple[str, str, str, bool]:
    prep = build_prep_summary(conn, settings.reference_date, settings.followup_date)
    next_appt = prep.next_appointment
    if next_appt is None:
        return f"{settings.reference_date.isoformat()}|none|0|0", "", "", False
    next_is_fasting = next_appt.fasting_required
    key = (
        f"{settings.reference_date.isoformat()}|{prep.followup_date}|"
        f"{next_appt.id}|{1 if next_is_fasting else 0}"
    )
    return key, prep.followup_date, next_appt.title, next_is_fasting


def _compute_draft_staleness(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    saved_key: str,
    draft_text: str,
    valid_topics: list[DaughterTopic],
) -> tuple[bool, str | None]:
    cur_key, cur_date_iso, cur_title, cur_fasting = _daughter_context_key(conn, settings)
    is_stale = False
    if "medicines_and_feb_visit" in valid_topics:
        if saved_key:
            is_stale = saved_key != cur_key
        elif not cur_date_iso:
            lower = draft_text.lower()
            is_stale = any(marker in lower for marker in ("next visit", "fasting", "feb"))
        else:
            cur_dt = date.fromisoformat(cur_date_iso)
            lower = draft_text.lower()
            month_short = cur_dt.strftime("%b").lower()
            month_full = cur_dt.strftime("%B").lower()
            day = cur_dt.day
            mentions_date = any(
                marker in lower
                for marker in (
                    cur_date_iso,
                    f"{day} {month_short}",
                    f"{month_short} {day}",
                    f"{day} {month_full}",
                    f"{month_full} {day}",
                )
            )
            is_stale = (
                not mentions_date
                or (not cur_fasting and "fasting" in lower)
                or (settings.reference_date.isoformat() != "2026-12-28" and "28 dec 2026" in lower)
            )
    elif saved_key:
        saved_ref = saved_key.split("|")[0]
        is_stale = saved_ref != settings.reference_date.isoformat()

    if not is_stale:
        return False, None
    if not cur_date_iso:
        return (
            True,
            (
                "Your scheduled appointment date has passed and no next visit is booked yet. "
                "Refresh this draft so you don't send outdated visit or fasting details."
            ),
        )
    cur_dt = date.fromisoformat(cur_date_iso)
    visit_label = f"{cur_dt.day} {cur_dt.strftime('%b %Y')}"
    fasting_label = "8-hour fasting blood test" if cur_fasting else "no fasting needed"
    return (
        True,
        (
            f"Your upcoming visit or demo date changed (next visit: {cur_title} on "
            f"{visit_label}, {fasting_label}). Refresh this draft before copying."
        ),
    )


async def generate_daughter_update(
    conn: sqlite3.Connection,
    settings: Settings,
    payload: DaughterUpdateGenerateRequest,
) -> DaughterUpdateDraftOut:
    facts_text, fallback_text, citations, allowed_numbers = _build_daughter_context(
        conn, settings, payload.topics, payload.tone
    )
    tone_note = (
        "Write a warm, reassuring 2-paragraph family note (under 150 words) for your daughter abroad."
        if payload.tone == "warm_detailed"
        else "Write a brief, friendly WhatsApp message (3-4 short sentences, under 90 words, plain text)."
    )
    system_prompt = (
        f"You are Maya (52) writing to your daughter abroad. {tone_note} "
        "Start once with 'Hi beta,' and sign off warmly as Mom. "
        "Every health result, recovery, eye screening, vaccine, allergy, medicine, and visit belongs to Maya — "
        "ALWAYS use 'I' and 'my' (my HbA1c, my recovery, my eye screening, my flu vaccine, my medicines), NEVER 'your'. "
        "Use ONLY the exact numbers and dates provided. "
        "Never say Metformin is already confirmed — say I will double-check my Metformin dose (500 mg vs 1000 mg) with Dr. A. Sample. "
        "No XML tags, no headings, no hashtags, no medical advice. "
        'JSON only: {"draft_text":"message text"}.'
    )
    user_prompt = f"Facts about my health to include:\n{facts_text}"

    used_fallback = False
    model_used: str | None = None
    verified_ok = True
    draft_text = fallback_text

    try:
        llm = await chat_json(
            settings.ollama_base_url,
            settings.ollama_model,
            system=system_prompt,
            user=user_prompt,
            schema_model=_DaughterLlmOutput,
            timeout=settings.ollama_timeout_seconds,
            num_ctx=1536,
            num_predict=420 if payload.tone == "warm_detailed" else 280,
        )
        candidate = re.sub(r"\s*#\w+", "", llm.draft_text).strip()
        min_len = 60 if len(payload.topics) >= 2 else 20
        if (
            len(candidate) >= min_len
            and verify_daughter_draft(
                candidate,
                allowed_numbers,
                includes_medicines="medicines_and_feb_visit" in payload.topics,
            )
            and not contains_prescriptive_advice(candidate)
        ):
            draft_text = candidate
            model_used = settings.ollama_model
        else:
            used_fallback = True
            verified_ok = True
    except OllamaUnavailableError:
        used_fallback = True

    now = _utc_now()
    context_key, _, _, _ = _daughter_context_key(conn, settings)
    with conn:
        cur = conn.execute(
            """
            INSERT INTO daughter_update_drafts (
                tone, included_sections_json, draft_text, citations_json, context_key, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                payload.tone,
                json.dumps(payload.topics),
                draft_text,
                json.dumps([c.model_dump() for c in citations]),
                context_key,
                now,
            ),
        )
        draft_id = int(cur.lastrowid)

    return DaughterUpdateDraftOut(
        id=draft_id,
        tone=payload.tone,
        topics=payload.topics,
        draft_text=draft_text,
        citations=citations,
        used_fallback=used_fallback,
        verified_numbers_ok=verified_ok,
        is_stale=False,
        stale_reason=None,
        model=model_used,
        updated_at=now,
    )


def _normalize_tone(raw: str) -> DaughterTone:
    if raw == "short_whatsapp" or raw == "brief":
        return "short_whatsapp"
    return "warm_detailed"


def get_latest_daughter_update(
    conn: sqlite3.Connection,
    settings: Settings,
) -> DaughterUpdateDraftOut:
    row = conn.execute("SELECT * FROM daughter_update_drafts ORDER BY id DESC LIMIT 1").fetchone()
    if row:
        raw_topics = json.loads(str(row["included_sections_json"] or "[]"))
        valid_topics = [
            t for t in raw_topics if t in DEFAULT_DAUGHTER_TOPICS
        ] or DEFAULT_DAUGHTER_TOPICS
        raw_cites = json.loads(str(row["citations_json"] or "[]"))
        draft_text = str(row["draft_text"])
        saved_key = str(row["context_key"] or "") if "context_key" in row.keys() else ""  # noqa: SIM118
        is_stale, stale_reason = _compute_draft_staleness(
            conn,
            settings,
            saved_key=saved_key,
            draft_text=draft_text,
            valid_topics=valid_topics,
        )
        return DaughterUpdateDraftOut(
            id=int(row["id"]),
            tone=_normalize_tone(str(row["tone"])),
            topics=valid_topics,
            draft_text=draft_text,
            citations=[AiCitation.model_validate(c) for c in raw_cites],
            used_fallback=False,
            verified_numbers_ok=True,
            is_stale=is_stale,
            stale_reason=stale_reason,
            model=None,
            updated_at=str(row["updated_at"]),
        )

    _, fallback_text, citations, _ = _build_daughter_context(
        conn, settings, DEFAULT_DAUGHTER_TOPICS, "warm_detailed"
    )
    return DaughterUpdateDraftOut(
        id=None,
        tone="warm_detailed",
        topics=DEFAULT_DAUGHTER_TOPICS,
        draft_text=fallback_text,
        citations=citations,
        used_fallback=True,
        verified_numbers_ok=True,
        is_stale=False,
        stale_reason=None,
        model=None,
        updated_at=_utc_now(),
    )


def save_latest_daughter_update(
    conn: sqlite3.Connection,
    settings: Settings,
    payload: DaughterUpdateSaveRequest,
) -> DaughterUpdateDraftOut:
    existing = conn.execute(
        "SELECT * FROM daughter_update_drafts ORDER BY id DESC LIMIT 1"
    ).fetchone()
    now = _utc_now()
    context_key, _, _, _ = _daughter_context_key(conn, settings)
    if existing:
        draft_id = int(existing["id"])
        raw_cites = json.loads(str(existing["citations_json"] or "[]"))
        citations = [AiCitation.model_validate(c) for c in raw_cites]
        with conn:
            conn.execute(
                """
                UPDATE daughter_update_drafts
                SET tone = ?, included_sections_json = ?, draft_text = ?,
                    context_key = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    payload.tone,
                    json.dumps(payload.topics),
                    payload.draft_text.strip(),
                    context_key,
                    now,
                    draft_id,
                ),
            )
    else:
        _, _, citations, _ = _build_daughter_context(conn, settings, payload.topics, payload.tone)
        with conn:
            cur = conn.execute(
                """
                INSERT INTO daughter_update_drafts (
                    tone, included_sections_json, draft_text, citations_json,
                    context_key, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.tone,
                    json.dumps(payload.topics),
                    payload.draft_text.strip(),
                    json.dumps([c.model_dump() for c in citations]),
                    context_key,
                    now,
                ),
            )
            draft_id = int(cur.lastrowid)

    return DaughterUpdateDraftOut(
        id=draft_id,
        tone=payload.tone,
        topics=payload.topics,
        draft_text=payload.draft_text.strip(),
        citations=citations,
        used_fallback=False,
        verified_numbers_ok=True,
        is_stale=False,
        stale_reason=None,
        model=None,
        updated_at=now,
    )
