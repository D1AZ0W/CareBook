export type ProvenanceLane = 'medical_record' | 'general_leaflet' | 'my_history';
export type QuestionSourceLane = ProvenanceLane | 'custom';
export type DocType =
  | 'visit_note'
  | 'lab_report'
  | 'prescription'
  | 'leaflet'
  | 'discharge_summary'
  | 'eye_screening'
  | 'vaccination';

export type HistoryCategory =
  | 'medicine'
  | 'allergy'
  | 'condition'
  | 'past_illness'
  | 'family_history'
  | 'symptom'
  | 'habit'
  | 'bp_reading';

export type Severity = 'urgent' | 'amber' | 'info';

export interface ProvenanceCitation {
  lane: ProvenanceLane;
  doc_id: number | null;
  doc_title: string | null;
  doc_date: string | null;
  history_item_id: number | null;
  quote: string;
  disclaimer: string | null;
}

export interface PlainSummary {
  lines: string[];
  takeaways: string[];
  disclaimer: string | null;
}

export interface DocumentChunk {
  id: number;
  document_id: number;
  page_number: number;
  section_title: string;
  content: string;
  chunk_order: number;
}

export interface ObservationOut {
  id: number;
  document_id: number;
  doc_title: string | null;
  observed_date: string;
  metric_key: string;
  metric_label: string;
  value_num: number | null;
  value_text: string;
  unit: string | null;
  flag: string | null;
  reference_range: string | null;
  is_embedded_in_note: boolean;
  context: string;
  source_quote: string;
}

export interface MedicationEventOut {
  id: number;
  document_id: number;
  doc_title: string | null;
  event_date: string;
  medicine_name: string;
  dose: string | null;
  frequency: string | null;
  timing_note: string | null;
  action: string;
  authority: string;
  source_quote: string;
}

export interface DocumentSummary {
  id: number;
  doc_number: number;
  filename: string;
  title: string;
  doc_type: DocType;
  doc_date: string;
  provenance_lane: 'medical_record' | 'general_leaflet';
  is_general_info: boolean;
  clinician: string | null;
  facility: string | null;
  plain_summary: PlainSummary;
  match_snippet: string | null;
  match_section: string | null;
  has_ai_explanation: boolean;
}

export interface DocumentDetail extends DocumentSummary {
  raw_text: string;
  chunks: DocumentChunk[];
  observations: ObservationOut[];
  medication_events: MedicationEventOut[];
}

export interface DocumentSearchResponse {
  query: string | null;
  total: number;
  items: DocumentSummary[];
}

export interface ObservationPoint {
  date: string;
  value_num: number;
  secondary_num: number | null;
  display_value: string;
  unit: string | null;
  flag: string | null;
  document_id: number;
  doc_title: string;
  is_embedded_in_note: boolean;
  context: string;
  source_quote: string;
}

export interface MetricTrajectory {
  metric_key: string;
  metric_label: string;
  unit: string | null;
  reference_range: string | null;
  first_value: string | null;
  latest_value: string | null;
  absolute_delta: number | null;
  secondary_delta: number | null;
  percent_change: number | null;
  direction: 'improving' | 'stable' | 'worsening' | 'insufficient_data';
  status_label: string;
  includes_embedded_visit_note: boolean;
  points: ObservationPoint[];
  inpatient_notes: ObservationOut[];
}

export interface TrendsResponse {
  reference_date: string;
  metrics: MetricTrajectory[];
}

export interface MedicineStripItem {
  medicine_name: string;
  dose: string | null;
  frequency: string | null;
  timing_note: string | null;
  group:
    | 'active_confirmed'
    | 'needs_doctor_confirmation'
    | 'stopped_or_old_strips'
    | 'inpatient_history';
  status_code: string;
  status_label: string;
  plain_note: string;
  action_label: string;
  citations: ProvenanceCitation[];
}

export interface VaccineInfo {
  item_key: string;
  label: string;
  last_done_date: string | null;
  next_due_date: string | null;
  status: string;
  details: string;
  citation: ProvenanceCitation;
}

export interface MedicineSummaryResponse {
  reference_date: string;
  active_confirmed: MedicineStripItem[];
  needs_doctor_confirmation: MedicineStripItem[];
  stopped_or_old_strips: MedicineStripItem[];
  inpatient_history: MedicineStripItem[];
  vaccines: VaccineInfo[];
  events: MedicationEventOut[];
}

export interface ConflictItem {
  rule_code: string;
  category: 'doc_vs_doc' | 'doc_vs_history' | 'preventive';
  severity: Severity;
  title: string;
  message: string;
  patient_action: string;
  suggested_question: string | null;
  already_in_questions: boolean;
  citations: ProvenanceCitation[];
}

export interface ConflictsResponse {
  reference_date: string;
  followup_date: string;
  urgent_count: number;
  amber_count: number;
  info_count: number;
  items: ConflictItem[];
}

export interface HistoryItemCreate {
  category: HistoryCategory;
  label: string;
  structured_data?: Record<string, unknown>;
  notes?: string;
  is_active?: boolean;
  recorded_date?: string | null;
}

export interface HistoryItemUpdate {
  label?: string;
  structured_data?: Record<string, unknown>;
  notes?: string;
  is_active?: boolean;
  recorded_date?: string | null;
}

export interface HistoryItemOut {
  id: number;
  category: HistoryCategory;
  label: string;
  structured_data: Record<string, unknown>;
  notes: string;
  is_active: boolean;
  recorded_date: string | null;
  created_at: string;
  updated_at: string;
}

export interface QuickPreset {
  category: HistoryCategory;
  label: string;
  structured_data: Record<string, unknown>;
  notes: string;
}

export interface HistoryListResponse {
  items: HistoryItemOut[];
  quick_presets: QuickPreset[];
  conflicts: ConflictsResponse;
}

export interface HistoryMutationResponse {
  item: HistoryItemOut;
  conflicts: ConflictsResponse;
}

export interface HistoryDeleteResponse {
  deleted_id: number;
  conflicts: ConflictsResponse;
}

export interface PrepChecklistItemOut {
  id: number;
  appointment_id?: number | null;
  item_key: string;
  label: string;
  category: 'fasting' | 'strips' | 'discuss';
  source_doc_id: number | null;
  source_quote: string | null;
  is_completed: boolean;
  updated_at: string;
}

export interface DoctorQuestionCreate {
  appointment_id?: number | null;
  question_text: string;
  reason_text?: string;
  source_lane?: QuestionSourceLane;
  source_doc_id?: number | null;
  source_rule_code?: string | null;
  source_quote?: string | null;
}

export interface DoctorQuestionUpdate {
  question_text?: string;
  reason_text?: string;
  is_checked?: boolean;
}

export interface DoctorQuestionOut {
  id: number;
  appointment_id?: number | null;
  question_text: string;
  reason_text: string;
  source_lane: QuestionSourceLane;
  source_doc_id: number | null;
  source_doc_title: string | null;
  source_doc_date: string | null;
  source_rule_code: string | null;
  source_quote: string | null;
  is_checked: boolean;
  created_at: string;
  updated_at: string;
}

export interface FollowupActionOut {
  id: number;
  action_key: string;
  document_id: number;
  doc_title: string;
  doc_date: string;
  target_date: string;
  category: string;
  title: string;
  details: string;
  source_quote: string;
}

export type AppointmentSourceType = 'document' | 'my_history';
export type AppointmentStatus = 'upcoming' | 'completed' | 'missed' | 'cancelled';

export interface AppointmentOut {
  id: number;
  title: string;
  appointment_date: string;
  location: string;
  notes: string;
  outcome_notes?: string;
  fasting_required: boolean;
  source_type: AppointmentSourceType;
  source_doc_id: number | null;
  source_doc_title: string | null;
  source_doc_date: string | null;
  original_doc_date: string | null;
  is_primary: boolean;
  status: AppointmentStatus;
  unanswered_question_count?: number;
  created_at: string;
  updated_at: string;
}

export interface AppointmentCreate {
  title: string;
  appointment_date: string;
  location?: string;
  notes?: string;
  fasting_required?: boolean;
  carry_over_from_appointment_id?: number | null;
}

export interface AppointmentUpdate {
  title?: string;
  appointment_date?: string;
  location?: string;
  notes?: string;
  outcome_notes?: string;
  fasting_required?: boolean;
  status?: AppointmentStatus;
}

export interface PrepResponse {
  reference_date: string;
  followup_date: string;
  days_until_visit: number;
  days_until_next_visit: number;
  next_appointment: AppointmentOut | null;
  selected_appointment?: AppointmentOut | null;
  appointments: AppointmentOut[];
  fasting_note: string;
  followup_actions: FollowupActionOut[];
  checklist: PrepChecklistItemOut[];
  questions: DoctorQuestionOut[];
  suggested_questions: ConflictItem[];
}

export interface PatientProfile {
  name: string;
  age: number;
  sex: string;
  patient_no: string;
  height_cm: number;
  conditions: string[];
  allergy_banner: string;
  allergy_doc_count: number;
  family_history: string[];
}

export interface AllergySummaryOut {
  allergen: string;
  reaction: string | null;
  documented_in_count: number;
  doc_ids: number[];
  sample_quote: string;
}

export interface TimelineEventOut {
  id: number;
  document_id: number;
  doc_title: string;
  event_date: string;
  chapter_title: string;
  headline: string;
  plain_detail: string;
  mood: string;
  provenance_lane: 'medical_record' | 'general_leaflet';
  source_quote: string;
}

export interface PreventiveItemOut {
  id: number;
  item_key: string;
  label: string;
  last_done_date: string | null;
  next_due_date: string | null;
  status: string;
  details: string;
  source_doc_id: number;
  source_doc_title: string;
  source_doc_date: string;
  provenance_lane: 'medical_record' | 'general_leaflet';
  source_quote: string;
}

export interface StoryResponse {
  reference_date: string;
  followup_date: string;
  days_until_visit: number;
  days_until_next_visit: number;
  next_appointment: AppointmentOut | null;
  patient: PatientProfile;
  allergies: AllergySummaryOut[];
  my_history_allergies?: string[];
  headline_metrics: MetricTrajectory[];
  timeline: TimelineEventOut[];
  preventive_items: PreventiveItemOut[];
  top_conflicts: ConflictItem[];
}

export interface OllamaStatus {
  reachable: boolean;
  base_url: string;
  model: string;
  model_available: boolean;
}

export interface HealthResponse {
  status: 'ok';
  reference_date: string;
  default_reference_date?: string | null;
  is_custom_reference_date?: boolean;
  followup_date: string;
  documents_count: number;
  chunks_count: number;
  fts_count: number;
  ollama: OllamaStatus;
}

export interface DemoReferenceDateResponse {
  reference_date: string;
  default_reference_date: string;
  is_custom: boolean;
}

export interface DemoResetResponse {
  reset: boolean;
  history_count: number;
  questions_count: number;
  checklist_count: number;
  conflicts: ConflictsResponse;
}

export type AiSourceType = 'document' | 'leaflet' | 'my_history';
export type AskFallbackReason = 'safety_gate' | 'offline_fallback' | 'validation_fallback';
export type DaughterTopic =
  | 'overall_progress'
  | 'lifestyle_wins'
  | 'july_recovery'
  | 'medicines_and_feb_visit';
export type DaughterTone = 'warm_detailed' | 'short_whatsapp';

export interface AiCitation {
  source_type: AiSourceType;
  label: string;
  date: string | null;
  excerpt: string;
  doc_id: number | null;
  history_item_id: number | null;
  disclaimer: string | null;
}

export interface AskRequest {
  question: string;
  focus_doc_id?: number | null;
  session_id?: string;
}

export interface AskResponse {
  id: number | null;
  answer: string;
  citations: AiCitation[];
  is_uncertain: boolean;
  defer_to_doctor: boolean;
  suggested_doctor_question: string | null;
  source_rule_code: string | null;
  used_fallback: boolean;
  fallback_reason?: AskFallbackReason | null;
  created_at: string;
}

export interface ChatMessageOut {
  id: number;
  role: 'user' | 'assistant';
  content: string;
  citations: AiCitation[];
  is_uncertain: boolean;
  defer_to_doctor: boolean;
  suggested_doctor_question: string | null;
  source_rule_code: string | null;
  used_fallback: boolean;
  fallback_reason?: AskFallbackReason | null;
  created_at: string;
}

export interface ChatHistoryResponse {
  session_id: string;
  items: ChatMessageOut[];
}

export interface ChatClearResponse {
  cleared: boolean;
  deleted_count: number;
}

export interface DocumentExplanationResponse {
  document_id: number;
  doc_title: string;
  doc_date: string;
  source_type: 'document' | 'leaflet';
  summary: string;
  key_points: string[];
  what_this_means_for_you: string;
  disclaimer: string | null;
  cached: boolean;
  used_fallback: boolean;
  model: string | null;
  generated_at: string;
}

export interface DaughterUpdateGenerateRequest {
  topics: DaughterTopic[];
  tone: DaughterTone;
}

export interface DaughterUpdateSaveRequest {
  draft_text: string;
  topics: DaughterTopic[];
  tone: DaughterTone;
}

export interface DaughterUpdateDraftOut {
  id: number | null;
  tone: DaughterTone;
  topics: DaughterTopic[];
  draft_text: string;
  citations: AiCitation[];
  used_fallback: boolean;
  verified_numbers_ok: boolean;
  is_stale?: boolean;
  stale_reason?: string | null;
  model: string | null;
  updated_at: string;
}
