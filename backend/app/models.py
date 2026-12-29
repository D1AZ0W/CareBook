from datetime import date
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator

LEAFLET_DISCLAIMER = "General info — Dr. A. Sample's instructions come first."

ProvenanceLane = Literal["medical_record", "general_leaflet", "my_history"]
QuestionSourceLane = Literal["medical_record", "general_leaflet", "my_history", "custom"]
DocType = Literal[
    "visit_note",
    "lab_report",
    "prescription",
    "leaflet",
    "discharge_summary",
    "eye_screening",
    "vaccination",
]
HistoryCategory = Literal[
    "medicine",
    "allergy",
    "condition",
    "past_illness",
    "family_history",
    "symptom",
    "habit",
    "bp_reading",
]
Severity = Literal["urgent", "amber", "info"]
NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ProvenanceCitation(BaseModel):
    lane: ProvenanceLane
    doc_id: int | None = None
    doc_title: str | None = None
    doc_date: str | None = None
    history_item_id: int | None = None
    quote: str
    disclaimer: str | None = None


class PlainSummary(BaseModel):
    lines: list[str]
    takeaways: list[str]
    disclaimer: str | None = None


class DocumentChunk(BaseModel):
    id: int
    document_id: int
    page_number: int
    section_title: str
    content: str
    chunk_order: int


class ObservationOut(BaseModel):
    id: int
    document_id: int
    doc_title: str | None = None
    observed_date: str
    metric_key: str
    metric_label: str
    value_num: float | None = None
    value_text: str
    unit: str | None = None
    flag: str | None = None
    reference_range: str | None = None
    is_embedded_in_note: bool = False
    context: str
    source_quote: str


class MedicationEventOut(BaseModel):
    id: int
    document_id: int
    doc_title: str | None = None
    event_date: str
    medicine_name: str
    dose: str | None = None
    frequency: str | None = None
    timing_note: str | None = None
    action: str
    authority: str
    source_quote: str


class DocumentSummary(BaseModel):
    id: int
    doc_number: int
    filename: str
    title: str
    doc_type: DocType
    doc_date: str
    provenance_lane: Literal["medical_record", "general_leaflet"]
    is_general_info: bool
    clinician: str | None = None
    facility: str | None = None
    plain_summary: PlainSummary
    match_snippet: str | None = None
    match_section: str | None = None
    has_ai_explanation: bool = False


class DocumentDetail(DocumentSummary):
    raw_text: str
    chunks: list[DocumentChunk]
    observations: list[ObservationOut]
    medication_events: list[MedicationEventOut]


class DocumentSearchResponse(BaseModel):
    query: str | None = None
    total: int
    items: list[DocumentSummary]


class ObservationPoint(BaseModel):
    date: str
    value_num: float
    secondary_num: float | None = None
    display_value: str
    unit: str | None = None
    flag: str | None = None
    document_id: int
    doc_title: str
    is_embedded_in_note: bool = False
    context: str = "outpatient"
    source_quote: str


class MetricTrajectory(BaseModel):
    metric_key: str
    metric_label: str
    unit: str | None = None
    reference_range: str | None = None
    first_value: str | None = None
    latest_value: str | None = None
    absolute_delta: float | None = None
    secondary_delta: float | None = None
    percent_change: float | None = None
    direction: Literal["improving", "stable", "worsening", "insufficient_data"]
    status_label: str
    includes_embedded_visit_note: bool = False
    points: list[ObservationPoint]
    inpatient_notes: list[ObservationOut] = Field(default_factory=list)


class TrendsResponse(BaseModel):
    reference_date: str
    metrics: list[MetricTrajectory]


class MedicineStripItem(BaseModel):
    medicine_name: str
    dose: str | None = None
    frequency: str | None = None
    timing_note: str | None = None
    group: Literal[
        "active_confirmed",
        "needs_doctor_confirmation",
        "stopped_or_old_strips",
        "inpatient_history",
    ]
    status_code: str
    status_label: str
    plain_note: str
    action_label: str
    citations: list[ProvenanceCitation]


class VaccineInfo(BaseModel):
    item_key: str
    label: str
    last_done_date: str | None = None
    next_due_date: str | None = None
    status: str
    details: str
    citation: ProvenanceCitation


class MedicineSummaryResponse(BaseModel):
    reference_date: str
    active_confirmed: list[MedicineStripItem]
    needs_doctor_confirmation: list[MedicineStripItem]
    stopped_or_old_strips: list[MedicineStripItem]
    inpatient_history: list[MedicineStripItem]
    vaccines: list[VaccineInfo]
    events: list[MedicationEventOut]


class ConflictItem(BaseModel):
    rule_code: str
    category: Literal["doc_vs_doc", "doc_vs_history", "preventive"]
    severity: Severity
    title: str
    message: str
    patient_action: str
    suggested_question: str | None = None
    already_in_questions: bool = False
    citations: list[ProvenanceCitation]


class ConflictsResponse(BaseModel):
    reference_date: str
    followup_date: str
    urgent_count: int
    amber_count: int
    info_count: int
    items: list[ConflictItem]


class HistoryItemCreate(BaseModel):
    category: HistoryCategory
    label: NonEmptyStr
    structured_data: dict[str, Any] = Field(default_factory=dict)
    notes: str = ""
    is_active: bool = True
    recorded_date: str | None = None


class HistoryItemUpdate(BaseModel):
    label: NonEmptyStr | None = None
    structured_data: dict[str, Any] | None = None
    notes: str | None = None
    is_active: bool | None = None
    recorded_date: str | None = None


class HistoryItemOut(BaseModel):
    id: int
    category: HistoryCategory
    label: str
    structured_data: dict[str, Any]
    notes: str
    is_active: bool
    recorded_date: str | None = None
    created_at: str
    updated_at: str


class QuickPreset(BaseModel):
    category: HistoryCategory
    label: str
    structured_data: dict[str, Any] = Field(default_factory=dict)
    notes: str = ""


class HistoryListResponse(BaseModel):
    items: list[HistoryItemOut]
    quick_presets: list[QuickPreset]
    conflicts: ConflictsResponse


class HistoryMutationResponse(BaseModel):
    item: HistoryItemOut
    conflicts: ConflictsResponse


class HistoryDeleteResponse(BaseModel):
    deleted_id: int
    conflicts: ConflictsResponse


class PrepChecklistItemOut(BaseModel):
    id: int
    appointment_id: int | None = None
    item_key: str
    label: str
    category: Literal["fasting", "strips", "discuss"]
    source_doc_id: int | None = None
    source_quote: str | None = None
    is_completed: bool
    updated_at: str


class PrepChecklistUpdate(BaseModel):
    is_completed: bool


AppointmentSourceType = Literal["document", "my_history"]
AppointmentStatus = Literal["upcoming", "completed", "missed", "cancelled"]


def _validate_iso_date(value: str) -> str:
    return date.fromisoformat(value.strip()).isoformat()


class AppointmentOut(BaseModel):
    id: int
    title: str
    appointment_date: str
    location: str
    notes: str
    outcome_notes: str = ""
    fasting_required: bool
    source_type: AppointmentSourceType
    source_doc_id: int | None = None
    source_doc_title: str | None = None
    source_doc_date: str | None = None
    original_doc_date: str | None = None
    is_primary: bool
    status: AppointmentStatus
    unanswered_question_count: int = 0
    created_at: str
    updated_at: str


class AppointmentCreate(BaseModel):
    title: NonEmptyStr
    appointment_date: str
    location: str = ""
    notes: str = ""
    fasting_required: bool = False
    carry_over_from_appointment_id: int | None = None

    @field_validator("appointment_date")
    @classmethod
    def _check_date(cls, value: str) -> str:
        return _validate_iso_date(value)


class AppointmentUpdate(BaseModel):
    title: NonEmptyStr | None = None
    appointment_date: str | None = None
    location: str | None = None
    notes: str | None = None
    outcome_notes: str | None = None
    fasting_required: bool | None = None
    status: AppointmentStatus | None = None

    @field_validator("appointment_date")
    @classmethod
    def _check_date(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_iso_date(value)


class DoctorQuestionCreate(BaseModel):
    appointment_id: int | None = None
    question_text: NonEmptyStr
    reason_text: str = ""
    source_lane: QuestionSourceLane = "custom"
    source_doc_id: int | None = None
    source_rule_code: str | None = None
    source_quote: str | None = None


class DoctorQuestionUpdate(BaseModel):
    question_text: NonEmptyStr | None = None
    reason_text: str | None = None
    is_checked: bool | None = None


class DoctorQuestionOut(BaseModel):
    id: int
    appointment_id: int | None = None
    question_text: str
    reason_text: str
    source_lane: QuestionSourceLane
    source_doc_id: int | None = None
    source_doc_title: str | None = None
    source_doc_date: str | None = None
    source_rule_code: str | None = None
    source_quote: str | None = None
    is_checked: bool
    created_at: str
    updated_at: str


class FollowupActionOut(BaseModel):
    id: int
    action_key: str
    document_id: int
    doc_title: str
    doc_date: str
    target_date: str
    category: str
    title: str
    details: str
    source_quote: str


class PrepResponse(BaseModel):
    reference_date: str
    followup_date: str
    days_until_visit: int
    days_until_next_visit: int
    next_appointment: AppointmentOut | None = None
    selected_appointment: AppointmentOut | None = None
    appointments: list[AppointmentOut] = Field(default_factory=list)
    fasting_note: str
    followup_actions: list[FollowupActionOut]
    checklist: list[PrepChecklistItemOut]
    questions: list[DoctorQuestionOut]
    suggested_questions: list[ConflictItem]


class PatientProfile(BaseModel):
    name: str
    age: int
    sex: str
    patient_no: str
    height_cm: int
    conditions: list[str]
    allergy_banner: str
    allergy_doc_count: int
    family_history: list[str]


class AllergySummaryOut(BaseModel):
    allergen: str
    reaction: str | None = None
    documented_in_count: int
    doc_ids: list[int]
    sample_quote: str


class TimelineEventOut(BaseModel):
    id: int
    document_id: int
    doc_title: str
    event_date: str
    chapter_title: str
    headline: str
    plain_detail: str
    mood: str
    provenance_lane: Literal["medical_record", "general_leaflet"]
    source_quote: str


class PreventiveItemOut(BaseModel):
    id: int
    item_key: str
    label: str
    last_done_date: str | None = None
    next_due_date: str | None = None
    status: str
    details: str
    source_doc_id: int
    source_doc_title: str
    source_doc_date: str
    provenance_lane: Literal["medical_record", "general_leaflet"]
    source_quote: str


class StoryResponse(BaseModel):
    reference_date: str
    followup_date: str
    days_until_visit: int
    days_until_next_visit: int
    next_appointment: AppointmentOut | None = None
    patient: PatientProfile
    allergies: list[AllergySummaryOut]
    my_history_allergies: list[str] = Field(default_factory=list)
    headline_metrics: list[MetricTrajectory]
    timeline: list[TimelineEventOut]
    preventive_items: list[PreventiveItemOut]
    top_conflicts: list[ConflictItem]


class OllamaStatus(BaseModel):
    reachable: bool
    base_url: str
    model: str
    model_available: bool


class HealthResponse(BaseModel):
    status: Literal["ok"]
    reference_date: str
    default_reference_date: str | None = None
    is_custom_reference_date: bool = False
    followup_date: str
    documents_count: int
    chunks_count: int
    fts_count: int
    ollama: OllamaStatus


class DemoReferenceDateUpdate(BaseModel):
    reference_date: str | None = None

    @field_validator("reference_date")
    @classmethod
    def _check_date(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _validate_iso_date(value)


class DemoReferenceDateResponse(BaseModel):
    reference_date: str
    default_reference_date: str
    is_custom: bool


class DemoResetResponse(BaseModel):
    reset: bool
    history_count: int
    questions_count: int
    checklist_count: int
    conflicts: ConflictsResponse


AiSourceType = Literal["document", "leaflet", "my_history"]
AskFallbackReason = Literal["safety_gate", "offline_fallback", "validation_fallback"]
DaughterTopic = Literal[
    "overall_progress",
    "lifestyle_wins",
    "july_recovery",
    "medicines_and_feb_visit",
]
DaughterTone = Literal["warm_detailed", "short_whatsapp"]


class AiCitation(BaseModel):
    source_type: AiSourceType
    label: str
    date: str | None = None
    excerpt: str
    doc_id: int | None = None
    history_item_id: int | None = None
    disclaimer: str | None = None


class AskRequest(BaseModel):
    question: NonEmptyStr = Field(max_length=2000)
    focus_doc_id: int | None = None
    session_id: str = Field(default="default", max_length=64)


class AskResponse(BaseModel):
    id: int | None = None
    answer: str
    citations: list[AiCitation]
    is_uncertain: bool
    defer_to_doctor: bool
    suggested_doctor_question: str | None = None
    source_rule_code: str | None = None
    used_fallback: bool
    fallback_reason: AskFallbackReason | None = None
    created_at: str


class ChatMessageOut(BaseModel):
    id: int
    role: Literal["user", "assistant"]
    content: str
    citations: list[AiCitation] = Field(default_factory=list)
    is_uncertain: bool = False
    defer_to_doctor: bool = False
    suggested_doctor_question: str | None = None
    source_rule_code: str | None = None
    used_fallback: bool = False
    fallback_reason: AskFallbackReason | None = None
    created_at: str


class ChatHistoryResponse(BaseModel):
    session_id: str
    items: list[ChatMessageOut]


class ChatClearResponse(BaseModel):
    cleared: bool
    deleted_count: int


class ExplainDocumentRequest(BaseModel):
    regenerate: bool = False


class DocumentExplanationResponse(BaseModel):
    document_id: int
    doc_title: str
    doc_date: str
    source_type: Literal["document", "leaflet"]
    summary: str
    key_points: list[str]
    what_this_means_for_you: str
    disclaimer: str | None = None
    cached: bool
    used_fallback: bool
    model: str | None = None
    generated_at: str


class DaughterUpdateGenerateRequest(BaseModel):
    topics: list[DaughterTopic] = Field(min_length=1)
    tone: DaughterTone = "warm_detailed"


class DaughterUpdateSaveRequest(BaseModel):
    draft_text: NonEmptyStr
    topics: list[DaughterTopic] = Field(
        default_factory=lambda: [
            "overall_progress",
            "lifestyle_wins",
            "july_recovery",
            "medicines_and_feb_visit",
        ]
    )
    tone: DaughterTone = "warm_detailed"


class DaughterUpdateDraftOut(BaseModel):
    id: int | None = None
    tone: DaughterTone
    topics: list[DaughterTopic]
    draft_text: str
    citations: list[AiCitation]
    used_fallback: bool
    verified_numbers_ok: bool = True
    is_stale: bool = False
    stale_reason: str | None = None
    model: str | None = None
    updated_at: str
