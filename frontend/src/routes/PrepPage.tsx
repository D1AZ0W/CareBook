import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  CalendarCheck,
  Check,
  CheckSquare,
  ClipboardCopy,
  Loader2,
  Plus,
  Printer,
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
  useSaveDaughterUpdate,
  useTogglePrepChecklist,
  useUpdateDoctorQuestion,
} from '@/api/queries';
import type { DaughterTone, DaughterTopic } from '@/api/types';
import { useToast } from '@/components/layout/ToastContext';
import { ProvenanceBadge } from '@/components/provenance/ProvenanceBadge';
import { getConflictKey } from '@/components/safety/ConflictCard';
import { formatClinicalDate } from '@/lib/format';

const DAUGHTER_TOPICS: { key: DaughterTopic; label: string }[] = [
  { key: 'overall_progress', label: 'Overall progress & lab numbers' },
  { key: 'lifestyle_wins', label: 'Daily habits & wellbeing' },
  { key: 'july_recovery', label: 'July recovery, eyes & flu shot' },
  { key: 'medicines_and_feb_visit', label: 'Medicines & 9 Feb visit' },
];

const DAUGHTER_TONES: { key: DaughterTone; label: string }[] = [
  { key: 'warm_detailed', label: 'Warm & detailed' },
  { key: 'short_whatsapp', label: 'Short WhatsApp' },
];

export function PrepPage() {
  const prepQuery = useQuery(prepQueryOptions());
  const latestDraftQuery = useQuery(latestDaughterUpdateQueryOptions());
  const toggleChecklist = useTogglePrepChecklist();
  const addQuestion = useAddDoctorQuestion();
  const updateQuestion = useUpdateDoctorQuestion();
  const deleteQuestion = useDeleteDoctorQuestion();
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
  const [customDraft, setCustomDraft] = useState('');
  const [draftDirty, setDraftDirty] = useState(false);

  const prep = prepQuery.data;
  const latestDraft = latestDraftQuery.data;
  const lastDraftIdRef = useRef<number | null | undefined>(undefined);

  useEffect(() => {
    if (!latestDraft) return;
    const draftChanged =
      lastDraftIdRef.current !== undefined && lastDraftIdRef.current !== latestDraft.id;
    if (draftChanged || !draftDirty) {
      setTone(latestDraft.tone);
      setTopics(latestDraft.topics);
      setCustomDraft(latestDraft.draft_text);
      if (draftChanged) {
        setDraftDirty(false);
      }
      lastDraftIdRef.current = latestDraft.id;
    }
  }, [latestDraft, draftDirty]);

  function toggleTopic(key: DaughterTopic) {
    setTopics((prev) => {
      if (prev.includes(key)) {
        return prev.length > 1 ? prev.filter((t) => t !== key) : prev;
      }
      return [...prev, key];
    });
  }

  function handleGenerateDraft() {
    if (topics.length === 0 || generateDraft.isPending) return;
    generateDraft.mutate(
      { topics, tone },
      {
        onSuccess: (res) => {
          setCustomDraft(res.draft_text);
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
        question_text: trimmed,
        reason_text: 'Added by Maya for 9 February visit',
        source_lane: 'custom',
      },
      {
        onSuccess: () => {
          setNewQuestion('');
          notify('Added your question to the 9 Feb list.');
        },
      }
    );
  }

  async function handleCopyUpdate() {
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
        <h1 className="text-xl font-semibold text-urgent-ink">Could not load your 9 Feb prep sheet</h1>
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

  return (
    <div className="space-y-8">
      {/* Header / Print Summary */}
      <header className="print-card rounded-3xl border border-teal-brand/20 bg-mint-tint p-5 sm:p-7">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <p className="inline-flex items-center gap-1.5 text-sm font-semibold text-teal-brand">
              <CalendarCheck className="h-4 w-4" aria-hidden="true" />
              Follow-up appointment · Dr. A. Sample
            </p>
            <h1 className="mt-1.5 text-3xl font-bold tracking-tight text-ink">
              9 February 2027 Prep Sheet
            </h1>
            <p className="tabular-nums mt-2 text-base text-ink/85">
              <strong className="font-semibold text-ink">{prep.days_until_visit} days away</strong>{' '}
              (from {formatClinicalDate(prep.reference_date)}). {prep.fasting_note}
            </p>
            <div className="mt-3">
              <ProvenanceBadge
                lane="medical_record"
                docId={10}
                docTitle="Outpatient visit note"
                docDate="2026-11-10"
              />
            </div>
          </div>

          <button
            type="button"
            onClick={() => window.print()}
            className="no-print pressable inline-flex min-h-11 shrink-0 items-center justify-center gap-2 rounded-xl bg-teal-brand px-4 py-2.5 text-sm font-semibold text-white hover:bg-teal-brand-hover"
          >
            <Printer className="h-4 w-4" aria-hidden="true" />
            Print prep sheet
          </button>
        </div>
      </header>

      {/* Interactive Checklist */}
      <section aria-labelledby="checklist-heading" className="print-card space-y-3 rounded-2xl border border-border-soft bg-paper-surface p-5">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 id="checklist-heading" className="text-xl font-semibold text-ink">
            Before you go checklist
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

      {/* Doctor Questions List */}
      <section aria-labelledby="questions-heading" className="print-card space-y-4 rounded-2xl border border-border-soft bg-paper-surface p-5">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 id="questions-heading" className="text-xl font-semibold text-ink">
            Questions for Dr. A. Sample ({prep.questions.length})
          </h2>
        </div>

        <form onSubmit={handleAddCustomQuestion} className="no-print flex flex-col gap-2 sm:flex-row">
          <label htmlFor="new-question" className="sr-only">
            Add your own question for Dr. A. Sample
          </label>
          <input
            id="new-question"
            type="text"
            autoComplete="off"
            value={newQuestion}
            onChange={(e) => setNewQuestion(e.target.value)}
            placeholder="Add your own question for 9 February…"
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
                      onSuccess: () => notify('Question removed.'),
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

        {prep.suggested_questions.length > 0 ? (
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
                          question_text: item.suggested_question ?? item.title,
                          reason_text: item.message,
                          source_lane: primary?.lane ?? 'medical_record',
                          source_doc_id: primary?.doc_id ?? null,
                          source_rule_code: item.rule_code,
                          source_quote: primary?.quote ?? null,
                        },
                        {
                          onSuccess: () => notify('Added to your 9 Feb doctor questions.'),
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
                onClick={() => setTone(key)}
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
              {draftDirty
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
            {generateDraft.isPending ? 'Drafting calmly…' : 'Draft with Local AI'}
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
            disabled={!customDraft.trim()}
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
