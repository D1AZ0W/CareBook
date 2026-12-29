import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  AlertTriangle,
  Check,
  CheckSquare,
  ClipboardCopy,
  Loader2,
  Plus,
  RefreshCw,
  Save,
  Sparkles,
  Square,
  Trash2,
} from 'lucide-react';
import {
  latestDaughterUpdateQueryOptions,
  prepQueryOptions,
  useAddDoctorQuestion,
  useDeleteDoctorQuestion,
  useGenerateDaughterUpdate,
  usePreviewDaughterUpdate,
  useSaveDaughterUpdate,
  useTogglePrepChecklist,
  useUpdateDoctorQuestion,
} from '@/api/queries';
import type { DaughterTone, DaughterTopic } from '@/api/types';
import { useToast } from '@/components/layout/ToastContext';
import { VisitScheduleCard } from '@/components/prep/VisitScheduleCard';
import { ProvenanceBadge } from '@/components/provenance/ProvenanceBadge';
import { getConflictKey } from '@/components/safety/ConflictCard';
import { formatClinicalDate } from '@/lib/format';

function sameSelection(
  aTopics: DaughterTopic[],
  bTopics: DaughterTopic[],
  aTone: DaughterTone,
  bTone: DaughterTone
): boolean {
  if (aTone !== bTone || aTopics.length !== bTopics.length) return false;
  const setA = new Set(aTopics);
  return bTopics.every((t) => setA.has(t));
}

const DAUGHTER_TOPICS: { key: DaughterTopic; label: string }[] = [
  { key: 'overall_progress', label: 'Overall progress & lab numbers' },
  { key: 'lifestyle_wins', label: 'Daily habits & wellbeing' },
  { key: 'july_recovery', label: 'July recovery, eyes & flu shot' },
  { key: 'medicines_and_feb_visit', label: 'Medicines & next visit' },
];

const DAUGHTER_TONES: { key: DaughterTone; label: string }[] = [
  { key: 'warm_detailed', label: 'Warm & detailed' },
  { key: 'short_whatsapp', label: 'Short WhatsApp' },
];

export function PrepPage() {
  const [selectedAppointmentId, setSelectedAppointmentId] = useState<number | null>(null);
  const prepQuery = useQuery(prepQueryOptions(selectedAppointmentId));
  const latestDraftQuery = useQuery(latestDaughterUpdateQueryOptions());
  const toggleChecklist = useTogglePrepChecklist();
  const addQuestion = useAddDoctorQuestion();
  const updateQuestion = useUpdateDoctorQuestion();
  const deleteQuestion = useDeleteDoctorQuestion();
  const previewDraft = usePreviewDaughterUpdate();
  const generateDraft = useGenerateDaughterUpdate();
  const saveDraft = useSaveDaughterUpdate();
  const { notify } = useToast();

  const [newQuestion, setNewQuestion] = useState('');
  const [tone, setTone] = useState<DaughterTone>('warm_detailed');
  const [topics, setTopics] = useState<DaughterTopic[]>([
    'overall_progress',
    'lifestyle_wins',
    'july_recovery',
    'medicines_and_feb_visit',
  ]);
  const [appliedTone, setAppliedTone] = useState<DaughterTone>('warm_detailed');
  const [appliedTopics, setAppliedTopics] = useState<DaughterTopic[]>([
    'overall_progress',
    'lifestyle_wins',
    'july_recovery',
    'medicines_and_feb_visit',
  ]);
  const [customDraft, setCustomDraft] = useState('');
  const [draftDirty, setDraftDirty] = useState(false);
  const [dismissedStaleReason, setDismissedStaleReason] = useState<string | null>(null);

  const prep = prepQuery.data;
  const activeAppt = prep?.selected_appointment ?? prep?.next_appointment ?? null;
  const latestDraft = latestDraftQuery.data;
  const lastDraftIdRef = useRef<number | null | undefined>(undefined);
  const lastDraftUpdatedRef = useRef<string | null | undefined>(undefined);

  useEffect(() => {
    if (!latestDraft) return;
    const draftChanged =
      latestDraft.id !== null &&
      ((lastDraftIdRef.current !== undefined && lastDraftIdRef.current !== latestDraft.id) ||
        (lastDraftUpdatedRef.current !== undefined &&
          lastDraftUpdatedRef.current !== latestDraft.updated_at));
    if (draftChanged || !draftDirty) {
      setTone(latestDraft.tone);
      setTopics(latestDraft.topics);
      setAppliedTone(latestDraft.tone);
      setAppliedTopics(latestDraft.topics);
      setCustomDraft(latestDraft.draft_text);
      if (draftChanged) {
        setDraftDirty(false);
      }
      if (latestDraft.id !== null) {
        lastDraftIdRef.current = latestDraft.id;
        lastDraftUpdatedRef.current = latestDraft.updated_at;
      }
    }
  }, [latestDraft, draftDirty]);

  useEffect(() => {
    if (
      selectedAppointmentId !== null &&
      prep?.appointments &&
      !prep.appointments.some((a) => a.id === selectedAppointmentId)
    ) {
      setSelectedAppointmentId(null);
    }
  }, [selectedAppointmentId, prep?.appointments]);

  const isDraftOutOfSync = !sameSelection(topics, appliedTopics, tone, appliedTone);
  const isDraftStale = Boolean(
    latestDraft?.is_stale &&
      dismissedStaleReason !== latestDraft.stale_reason &&
      !draftDirty
  );

  function refreshTemplatePreview(
    nextTopics: DaughterTopic[],
    nextTone: DaughterTone,
    { persist = false }: { persist?: boolean } = {}
  ) {
    previewDraft.mutate(
      { topics: nextTopics, tone: nextTone },
      {
        onSuccess: (res) => {
          setCustomDraft(res.draft_text);
          setAppliedTopics(nextTopics);
          setAppliedTone(nextTone);
          setDraftDirty(false);
          if (persist) {
            setDismissedStaleReason(null);
            saveDraft.mutate(
              { draft_text: res.draft_text, topics: nextTopics, tone: nextTone },
              {
                onSuccess: () => notify('Draft updated with your latest visit details.'),
              }
            );
          }
        },
      }
    );
  }

  function handleToneChange(nextTone: DaughterTone) {
    setTone(nextTone);
    if (!draftDirty) {
      refreshTemplatePreview(topics, nextTone);
    }
  }

  function toggleTopic(key: DaughterTopic) {
    const nextTopics = topics.includes(key)
      ? topics.length > 1
        ? topics.filter((t) => t !== key)
        : topics
      : [...topics, key];
    if (nextTopics === topics) return;
    setTopics(nextTopics);
    if (!draftDirty) {
      refreshTemplatePreview(nextTopics, tone);
    }
  }

  function handleGenerateDraft() {
    if (topics.length === 0 || generateDraft.isPending) return;
    generateDraft.mutate(
      { topics, tone },
      {
        onSuccess: (res) => {
          setCustomDraft(res.draft_text);
          setAppliedTopics(res.topics);
          setAppliedTone(res.tone);
          setDraftDirty(false);
          notify(
            res.used_fallback
              ? 'Drafted from your verified records (offline fallback).'
              : 'New calm update drafted with Local AI.'
          );
        },
      }
    );
  }

  function handleSaveEdits() {
    if (!customDraft.trim() || saveDraft.isPending) return;
    saveDraft.mutate(
      { draft_text: customDraft.trim(), topics, tone },
      {
        onSuccess: () => {
          setAppliedTopics(topics);
          setAppliedTone(tone);
          setDraftDirty(false);
          notify('Saved your edits.');
        },
      }
    );
  }

  function handleAddCustomQuestion(e: FormEvent) {
    e.preventDefault();
    const trimmed = newQuestion.trim();
    if (!trimmed) return;
    addQuestion.mutate(
      {
        appointment_id: activeAppt?.id ?? null,
        question_text: trimmed,
        reason_text: 'Added by Maya for upcoming visit',
        source_lane: 'custom',
      },
      {
        onSuccess: () => {
          setNewQuestion('');
          notify('Added your question to your visit list.');
        },
      }
    );
  }

  async function handleCopyUpdate() {
    if (isDraftOutOfSync || isDraftStale || !customDraft.trim()) return;
    try {
      await navigator.clipboard.writeText(customDraft);
      notify('Copied update — ready to paste into WhatsApp or SMS.');
    } catch {
      notify('Select the text box below and copy manually.', 'info');
    }
  }

  if (prepQuery.isError) {
    return (
      <div className="rounded-2xl border border-urgent-ink/25 bg-urgent-soft p-6 text-ink">
        <h1 className="text-xl font-semibold text-urgent-ink">Could not load your visit prep sheet</h1>
        <p className="mt-2 text-sm text-ink/85">
          Make sure CareBook is running on this computer, then refresh this page.
        </p>
      </div>
    );
  }

  if (prepQuery.isLoading || !prep) {
    return (
      <div className="space-y-4">
        <div className="h-32 animate-pulse rounded-3xl bg-border-soft/50" />
        <div className="h-48 animate-pulse rounded-2xl bg-border-soft/40" />
      </div>
    );
  }

  const completedCount = prep.checklist.filter((c) => c.is_completed).length;
  const activeIsPast = Boolean(
    activeAppt && (activeAppt.appointment_date < prep.reference_date || activeAppt.status !== 'upcoming')
  );

  return (
    <div className="space-y-8">
      <VisitScheduleCard
        prep={prep}
        selectedAppointmentId={selectedAppointmentId}
        onSelectAppointment={setSelectedAppointmentId}
      />

      {activeAppt || prep.questions.length > 0 ? (
        <>
          {activeAppt && activeAppt.status !== 'missed' && activeAppt.status !== 'cancelled' ? (
          <>
          {/* Interactive Checklist */}
          <section aria-labelledby="checklist-heading" className="print-card space-y-3 rounded-2xl border border-border-soft bg-paper-surface p-5">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 id="checklist-heading" className="text-xl font-semibold text-ink">
                {activeIsPast ? 'Saved checklist from this visit' : 'Before you go checklist'}
              </h2>
          <span className="tabular-nums text-sm font-medium text-teal-brand">
            {completedCount} of {prep.checklist.length} ready
          </span>
        </div>

        <ul className="divide-y divide-border-soft/70">
          {prep.checklist.map((item) => (
            <li key={item.id}>
              <label className="pressable flex min-h-13 cursor-pointer items-start gap-3 py-3">
                <input
                  type="checkbox"
                  checked={item.is_completed}
                  onChange={(e) =>
                    toggleChecklist.mutate({ id: item.id, isCompleted: e.target.checked })
                  }
                  className="sr-only"
                />
                {item.is_completed ? (
                  <CheckSquare
                    className="mt-0.5 h-5 w-5 shrink-0 text-teal-brand"
                    aria-hidden="true"
                  />
                ) : (
                  <Square
                    className="mt-0.5 h-5 w-5 shrink-0 text-muted"
                    aria-hidden="true"
                  />
                )}
                <div className="min-w-0 flex-1">
                  <span
                    className={`block text-base ${
                      item.is_completed ? 'text-muted line-through' : 'text-ink'
                    }`}
                  >
                    {item.label}
                  </span>
                  {item.source_quote ? (
                    <span className="mt-0.5 block text-xs text-muted">
                      Record note: “{item.source_quote}”
                    </span>
                  ) : null}
                </div>
              </label>
            </li>
          ))}
        </ul>
      </section>
          </>
          ) : null}

      {/* Doctor Questions List */}
      <section aria-labelledby="questions-heading" className="print-card space-y-4 rounded-2xl border border-border-soft bg-paper-surface p-5">
        <div className="print-only border-b border-border-soft pb-2 text-xs font-medium text-muted">
          Maya Example · {activeAppt?.title ?? 'Saved questions for next visit'}
          {activeAppt ? ` · ${formatClinicalDate(activeAppt.appointment_date)}` : ''}
          {activeAppt?.location ? ` · ${activeAppt.location}` : ''}
        </div>
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 id="questions-heading" className="text-xl font-semibold text-ink">
            {activeAppt
              ? `Questions for ${activeAppt.title} (${prep.questions.length})`
              : `Saved questions for your next visit (${prep.questions.length})`}
          </h2>
          {!activeAppt ? (
            <p className="text-xs text-muted">
              These stay saved and attach automatically when you add your next appointment.
            </p>
          ) : null}
        </div>

        {activeAppt ? (
        <form onSubmit={handleAddCustomQuestion} className="no-print flex flex-col gap-2 sm:flex-row">
          <label htmlFor="new-question" className="sr-only">
            Add a question for {activeAppt?.title ?? 'this visit'}
          </label>
          <input
            id="new-question"
            type="text"
            autoComplete="off"
            value={newQuestion}
            onChange={(e) => setNewQuestion(e.target.value)}
            placeholder="Add a question for this visit…"
            className="min-h-12 flex-1 rounded-xl border border-border-soft bg-paper px-4 py-2 text-ink placeholder:text-muted"
          />
          <button
            type="submit"
            disabled={addQuestion.isPending || !newQuestion.trim()}
            className="pressable inline-flex min-h-12 items-center justify-center gap-2 rounded-xl bg-teal-brand px-5 py-2.5 text-sm font-semibold text-white hover:bg-teal-brand-hover disabled:opacity-50"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            Add question
          </button>
        </form>
        ) : null}

        <ul className="space-y-3">
          {prep.questions.map((q) => (
            <li
              key={q.id}
              className={`rounded-2xl border p-4 ${
                q.is_checked
                  ? 'border-border-soft bg-paper opacity-75'
                  : 'border-teal-brand/20 bg-paper'
              }`}
            >
              <div className="flex items-start gap-3">
                <button
                  type="button"
                  aria-label={q.is_checked ? 'Mark question as not asked yet' : 'Mark question asked'}
                  onClick={() =>
                    updateQuestion.mutate({
                      id: q.id,
                      payload: { is_checked: !q.is_checked },
                    })
                  }
                  className="pressable mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-border-soft bg-paper-surface text-teal-brand"
                >
                  {q.is_checked ? (
                    <Check className="h-4 w-4" aria-hidden="true" />
                  ) : null}
                </button>
                <div className="min-w-0 flex-1">
                  <p
                    className={`text-base font-medium leading-snug ${
                      q.is_checked ? 'text-muted line-through' : 'text-ink'
                    }`}
                  >
                    {q.question_text}
                  </p>
                  {q.reason_text ? (
                    <p className="mt-1 text-sm text-muted">{q.reason_text}</p>
                  ) : null}
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    {q.source_lane === 'custom' ? (
                      <ProvenanceBadge lane="my_history" labelOverride="Your question" compact />
                    ) : (
                      <ProvenanceBadge
                        lane={q.source_lane}
                        docId={q.source_doc_id}
                        docTitle={q.source_doc_title}
                        docDate={q.source_doc_date}
                        compact
                      />
                    )}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() =>
                    deleteQuestion.mutate(q.id, {
                      onSuccess: () =>
                        notify('Question removed.', 'success', {
                          label: 'Undo',
                          onClick: () => {
                            addQuestion.mutate({
                              appointment_id: q.appointment_id ?? activeAppt?.id ?? null,
                              question_text: q.question_text,
                              reason_text: q.reason_text,
                              source_lane: q.source_lane,
                              source_doc_id: q.source_doc_id,
                              source_rule_code: q.source_rule_code,
                              source_quote: q.source_quote,
                            });
                          },
                        }),
                    })
                  }
                  aria-label="Delete question"
                  className="no-print pressable inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-border-soft bg-paper-surface text-muted hover:bg-urgent-soft hover:text-urgent-ink"
                >
                  <Trash2 className="h-4 w-4" aria-hidden="true" />
                </button>
              </div>
            </li>
          ))}
        </ul>

        {activeAppt && prep.suggested_questions.length > 0 ? (
          <div className="no-print border-t border-border-soft pt-4">
            <h3 className="text-sm font-semibold text-ink">
              Suggested from your records &amp; history
            </h3>
            <div className="mt-2 space-y-2">
              {prep.suggested_questions.map((item, idx) => (
                <div
                  key={getConflictKey(item, idx)}
                  className="flex flex-col gap-2 rounded-xl border border-amber-notice/25 bg-amber-soft/50 p-3 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-ink">{item.suggested_question}</p>
                    <p className="text-xs text-muted">{item.title}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      const primary = item.citations[0];
                      addQuestion.mutate(
                        {
                          appointment_id: activeAppt?.id ?? null,
                          question_text: item.suggested_question ?? item.title,
                          reason_text: item.message,
                          source_lane: primary?.lane ?? 'medical_record',
                          source_doc_id: primary?.doc_id ?? null,
                          source_rule_code: item.rule_code,
                          source_quote: primary?.quote ?? null,
                        },
                        {
                          onSuccess: () => notify('Added to your visit questions.'),
                        }
                      );
                    }}
                    className="pressable inline-flex min-h-10 shrink-0 items-center gap-1.5 rounded-xl bg-teal-brand px-3.5 py-1.5 text-sm font-semibold text-white hover:bg-teal-brand-hover"
                  >
                    <Plus className="h-4 w-4" aria-hidden="true" />
                    Add
                  </button>
                </div>
              ))}
            </div>
          </div>
        ) : null}
      </section>
        </>
      ) : null}

      {/* Update for My Daughter */}
      <section
        aria-labelledby="daughter-heading"
        className="no-print space-y-4 rounded-3xl border border-teal-brand/20 bg-paper-surface p-5 sm:p-6"
      >
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 id="daughter-heading" className="text-xl font-semibold text-ink">
                Update for My Daughter
              </h2>
              {latestDraft ? (
                <span
                  className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ${
                    latestDraft.used_fallback
                      ? 'bg-paper text-muted'
                      : 'bg-mint-tint text-teal-brand'
                  }`}
                >
                  <Sparkles className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  {latestDraft.used_fallback
                    ? 'Verified template (offline fallback)'
                    : latestDraft.model
                      ? `Drafted by Local AI`
                      : 'Saved draft'}
                </span>
              ) : null}
            </div>
            <p className="mt-1 text-sm text-muted">
              Choose topics and tone, draft a calm message from your verified facts, edit freely,
              and copy straight into WhatsApp.
            </p>
          </div>

          <div className="inline-flex rounded-xl border border-border-soft bg-paper p-1">
            {DAUGHTER_TONES.map(({ key, label }) => (
              <button
                key={key}
                type="button"
                aria-pressed={tone === key}
                onClick={() => handleToneChange(key)}
                className={`pressable min-h-9 rounded-lg px-3 py-1 text-sm font-medium ${
                  tone === key ? 'bg-teal-brand text-white' : 'text-muted hover:text-ink'
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {/* Include / exclude topic toggles */}
        <div className="flex flex-wrap gap-2">
          {DAUGHTER_TOPICS.map(({ key, label }) => {
            const active = topics.includes(key);
            return (
              <button
                key={key}
                type="button"
                aria-pressed={active}
                onClick={() => toggleTopic(key)}
                className={`pressable inline-flex min-h-10 items-center gap-1.5 rounded-full border px-3.5 py-1.5 text-sm font-medium ${
                  active
                    ? 'border-teal-brand bg-mint-tint text-teal-brand'
                    : 'border-border-soft bg-paper text-muted'
                }`}
              >
                {active ? <Check className="h-3.5 w-3.5" aria-hidden="true" /> : null}
                {label}
              </button>
            );
          })}
        </div>

        {isDraftStale || isDraftOutOfSync ? (
          <div
            role="status"
            className="flex flex-col gap-3 rounded-2xl border border-amber-notice/35 bg-amber-soft/75 p-4 text-sm text-ink sm:flex-row sm:items-center sm:justify-between"
          >
            <div className="flex items-start gap-2">
              <AlertTriangle
                className="mt-0.5 h-4 w-4 shrink-0 text-amber-ink"
                aria-hidden="true"
              />
              <p>
                {isDraftStale
                  ? latestDraft?.stale_reason ??
                    'Your upcoming visit or demo date changed. Refresh this draft before copying.'
                  : 'Your topic or tone buttons changed, so this message may still contain sections you turned off. Update the preview before copying.'}
              </p>
            </div>
            <div className="flex shrink-0 flex-wrap gap-2">
              <button
                type="button"
                disabled={previewDraft.isPending || saveDraft.isPending}
                onClick={() => refreshTemplatePreview(topics, tone, { persist: isDraftStale })}
                className="pressable inline-flex min-h-9 items-center gap-1.5 rounded-lg bg-teal-brand px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-brand-hover disabled:opacity-60"
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                {isDraftStale ? 'Refresh draft' : 'Update preview'}
              </button>
              <button
                type="button"
                onClick={() => {
                  if (isDraftStale) {
                    setDismissedStaleReason(latestDraft?.stale_reason ?? null);
                  }
                  setAppliedTopics(topics);
                  setAppliedTone(tone);
                }}
                className="pressable min-h-9 rounded-lg border border-amber-notice/40 bg-paper-surface px-3 py-1.5 text-xs font-medium text-ink hover:bg-white"
              >
                {isDraftStale ? 'Keep saved wording' : 'Keep my edits'}
              </button>
            </div>
          </div>
        ) : null}

        {generateDraft.isPending ? (
          <p className="flex items-center gap-2 rounded-xl bg-mint-tint px-3.5 py-2.5 text-xs font-medium text-teal-brand">
            <Loader2 className="h-4 w-4 shrink-0 animate-spin" aria-hidden="true" />
            Polishing with Local AI — safe to wait, or use the verified preview right away.
          </p>
        ) : null}

        <div>
          <label htmlFor="daughter-draft" className="sr-only">
            Editable message for your daughter
          </label>
          <textarea
            id="daughter-draft"
            rows={8}
            value={customDraft}
            onChange={(e) => {
              setDraftDirty(true);
              setCustomDraft(e.target.value);
            }}
            className="w-full rounded-2xl border border-border-soft bg-paper p-4 text-sm leading-relaxed text-ink sm:text-base"
          />
          {latestDraft?.updated_at ? (
            <p className="tabular-nums mt-1.5 text-xs text-muted">
              {previewDraft.isPending
                ? 'Refreshing preview…'
                : draftDirty
                  ? 'Unsaved edits — tap Save edits to keep them.'
                  : `Last updated ${formatClinicalDate(latestDraft.updated_at)}`}
            </p>
          ) : null}
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            disabled={generateDraft.isPending}
            onClick={handleGenerateDraft}
            className="pressable inline-flex min-h-11 items-center gap-2 rounded-xl bg-teal-brand px-5 py-2.5 text-sm font-semibold text-white hover:bg-teal-brand-hover disabled:opacity-60"
          >
            {generateDraft.isPending ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <Sparkles className="h-4 w-4" aria-hidden="true" />
            )}
            {generateDraft.isPending ? 'Drafting calmly…' : 'Polish with Local AI'}
          </button>
          <button
            type="button"
            disabled={!draftDirty || !customDraft.trim() || saveDraft.isPending}
            onClick={handleSaveEdits}
            className="pressable inline-flex min-h-11 items-center gap-2 rounded-xl border border-border-soft bg-paper px-4 py-2 text-sm font-semibold text-ink hover:bg-mint-tint disabled:opacity-50"
          >
            <Save className="h-4 w-4" aria-hidden="true" />
            {saveDraft.isPending ? 'Saving…' : 'Save edits'}
          </button>
          <button
            type="button"
            disabled={!customDraft.trim() || isDraftOutOfSync || isDraftStale}
            onClick={() => void handleCopyUpdate()}
            className="pressable inline-flex min-h-11 items-center gap-2 rounded-xl border border-teal-brand/30 bg-mint-tint px-4 py-2 text-sm font-semibold text-teal-brand hover:bg-teal-brand/10 disabled:opacity-50"
          >
            <ClipboardCopy className="h-4 w-4" aria-hidden="true" />
            Copy message
          </button>
        </div>
      </section>
    </div>
  );
}
