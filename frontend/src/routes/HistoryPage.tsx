import { useState, type FormEvent } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useNavigate, useSearch } from '@tanstack/react-router';
import {
  AlertTriangle,
  Archive,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Hospital,
  Pencil,
  Plus,
  Syringe,
  Trash2,
} from 'lucide-react';
import {
  conflictsQueryOptions,
  historyQueryOptions,
  medicinesQueryOptions,
  useAddDoctorQuestion,
  useCreateHistoryItem,
  useDeleteHistoryItem,
  useUpdateHistoryItem,
} from '@/api/queries';
import type {
  HistoryCategory,
  HistoryItemOut,
  MedicineStripItem,
  QuickPreset,
} from '@/api/types';
import { useToast } from '@/components/layout/ToastContext';
import { CitationQuoteRow, ProvenanceBadge } from '@/components/provenance/ProvenanceBadge';
import { ConflictCard } from '@/components/safety/ConflictCard';
import { formatClinicalDate } from '@/lib/format';

const CATEGORY_LABELS: Record<HistoryCategory, string> = {
  medicine: 'Home medicine strip',
  symptom: 'Symptom',
  bp_reading: 'Home blood pressure',
  allergy: 'Allergy',
  condition: 'Health condition',
  past_illness: 'Past illness',
  family_history: 'Family history',
  habit: 'Daily habit',
};

function StripCard({
  item,
  tone,
  onAddMetforminQuestion,
  alreadyInQuestions,
  isAdding,
}: {
  item: MedicineStripItem;
  tone: 'active' | 'confirm' | 'stopped' | 'inpatient';
  onAddMetforminQuestion?: () => void;
  alreadyInQuestions?: boolean;
  isAdding?: boolean;
}) {
  const styles = {
    active: 'border-teal-brand/25 bg-mint-tint/70',
    confirm: 'border-amber-notice/45 bg-amber-soft/75',
    stopped: 'border-border-soft bg-paper-surface',
    inpatient: 'border-border-soft bg-paper',
  }[tone];

  const pillStyle = {
    active: 'bg-teal-brand text-white',
    confirm: 'bg-amber-notice text-white',
    stopped: 'bg-ink/10 text-ink',
    inpatient: 'bg-leaflet-soft text-leaflet-ink',
  }[tone];

  return (
    <article className={`rounded-2xl border p-4 sm:p-5 ${styles}`}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="text-lg font-semibold text-ink">
            {item.medicine_name}{' '}
            {item.dose ? <span className="tabular-nums font-normal text-muted">({item.dose})</span> : null}
          </h3>
          <p className="mt-0.5 text-sm text-muted">
            {[item.frequency, item.timing_note].filter(Boolean).join(' · ')}
          </p>
        </div>
        <span className={`shrink-0 rounded-full px-2.5 py-1 text-xs font-semibold ${pillStyle}`}>
          {item.status_label}
        </span>
      </div>

      <p className="mt-3 text-sm leading-relaxed text-ink/90 sm:text-base">{item.plain_note}</p>
      <p className="mt-2 text-sm font-semibold text-ink">{item.action_label}</p>

      {item.citations.length > 0 ? (
        <div className="mt-3 space-y-2">
          {tone === 'confirm' ? (
            <div className="grid gap-2 sm:grid-cols-3">
              {item.citations.map((cite, idx) => (
                <CitationQuoteRow key={`${item.medicine_name}-${idx}`} citation={cite} />
              ))}
            </div>
          ) : (
            <div className="flex flex-wrap gap-1.5">
              {item.citations.map((cite, idx) => (
                <ProvenanceBadge
                  key={`${item.medicine_name}-b-${idx}`}
                  lane={cite.lane}
                  docId={cite.doc_id}
                  docTitle={cite.doc_title}
                  docDate={cite.doc_date}
                  compact
                />
              ))}
            </div>
          )}
        </div>
      ) : null}

      {onAddMetforminQuestion ? (
        <div className="mt-4">
          {alreadyInQuestions ? (
            <span className="inline-flex min-h-11 items-center gap-1.5 rounded-xl border border-teal-brand/25 bg-white/90 px-4 py-2 text-sm font-medium text-teal-brand">
              <Check className="h-4 w-4" aria-hidden="true" />
              In your 9 Feb questions
            </span>
          ) : (
            <button
              type="button"
              onClick={onAddMetforminQuestion}
              disabled={isAdding}
              className="pressable inline-flex min-h-11 items-center gap-2 rounded-xl bg-teal-brand px-4 py-2.5 text-sm font-semibold text-white hover:bg-teal-brand-hover disabled:opacity-60"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              {isAdding ? 'Adding…' : 'Add to 9 Feb questions'}
            </button>
          )}
        </div>
      ) : null}
    </article>
  );
}

export function HistoryPage() {
  const navigate = useNavigate({ from: '/history' });
  const search = useSearch({ from: '/history' });
  const activeTab = search.tab;

  const medicinesQuery = useQuery(medicinesQueryOptions());
  const historyQuery = useQuery(historyQueryOptions());
  const conflictsQuery = useQuery(conflictsQueryOptions());
  const createItem = useCreateHistoryItem();
  const updateItem = useUpdateHistoryItem();
  const deleteItem = useDeleteHistoryItem();
  const addQuestion = useAddDoctorQuestion();
  const { notify } = useToast();

  const [category, setCategory] = useState<HistoryCategory>('medicine');
  const [label, setLabel] = useState('');
  const [doseMg, setDoseMg] = useState('');
  const [systolic, setSystolic] = useState('');
  const [diastolic, setDiastolic] = useState('');
  const [notes, setNotes] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  const [editingId, setEditingId] = useState<number | null>(null);
  const [editLabel, setEditLabel] = useState('');
  const [editNotes, setEditNotes] = useState('');
  const [checksCollapsed, setChecksCollapsed] = useState(false);
  const [showAllChecks, setShowAllChecks] = useState(false);

  const severityOrder = { urgent: 0, amber: 1, info: 2 } as const;
  const conflicts = conflictsQuery.data?.items ?? historyQuery.data?.conflicts.items ?? [];
  const docConflict = conflicts.find((c) => c.rule_code === 'DOC_METFORMIN_DOSE_CONFLICT');
  const safetyConflicts = conflicts
    .filter((c) => c.category !== 'preventive')
    .sort((a, b) => severityOrder[a.severity] - severityOrder[b.severity]);
  const urgentCount = safetyConflicts.filter((c) => c.severity === 'urgent').length;
  const amberCount = safetyConflicts.filter((c) => c.severity === 'amber').length;
  const displayedChecks = showAllChecks ? safetyConflicts : safetyConflicts.slice(0, 2);
  const hiddenChecksCount = Math.max(0, safetyConflicts.length - displayedChecks.length);

  function setTab(tab: 'all' | 'medicines' | 'history') {
    navigate({ search: { tab }, replace: true });
  }

  function handleQuickAdd(preset: QuickPreset) {
    createItem.mutate(
      {
        category: preset.category,
        label: preset.label,
        structured_data: preset.structured_data,
        notes: preset.notes,
        is_active: true,
      },
      {
        onSuccess: (res) => {
          const flagged = res.conflicts.items.filter(
            (c) => c.severity === 'urgent' || c.severity === 'amber'
          ).length;
          notify(
            flagged > 0
              ? `Saved "${preset.label}" — check ${flagged} safety note${flagged > 1 ? 's' : ''} below.`
              : `Saved "${preset.label}" to My History.`
          );
        },
      }
    );
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setFormError(null);

    if (category === 'bp_reading') {
      const sysNum = Number(systolic);
      const diaNum = Number(diastolic);
      if (!systolic || !diastolic || Number.isNaN(sysNum) || Number.isNaN(diaNum)) {
        setFormError('Enter both top (systolic) and bottom (diastolic) blood pressure numbers.');
        return;
      }
      const computedLabel = label.trim() || `Home BP ${sysNum}/${diaNum} mmHg`;
      createItem.mutate(
        {
          category,
          label: computedLabel,
          structured_data: { systolic: sysNum, diastolic: diaNum },
          notes: notes.trim(),
          is_active: true,
        },
        {
          onSuccess: () => {
            setLabel('');
            setSystolic('');
            setDiastolic('');
            setNotes('');
            notify('Home blood pressure saved to My History.');
          },
        }
      );
      return;
    }

    if (!label.trim()) {
      setFormError('Please enter a name or short note before saving.');
      return;
    }

    const structured: Record<string, unknown> = {};
    if (category === 'medicine') {
      structured.medicine_name = label.trim().split(/\s+/)[0];
      if (doseMg.trim() && !Number.isNaN(Number(doseMg))) {
        structured.dose_mg = Number(doseMg);
      }
    }

    createItem.mutate(
      {
        category,
        label: label.trim(),
        structured_data: structured,
        notes: notes.trim(),
        is_active: true,
      },
      {
        onSuccess: () => {
          setLabel('');
          setDoseMg('');
          setNotes('');
          notify('Saved to My History — safety checks refreshed.');
        },
      }
    );
  }

  function startEdit(item: HistoryItemOut) {
    setEditingId(item.id);
    setEditLabel(item.label);
    setEditNotes(item.notes);
  }

  function saveEdit(item: HistoryItemOut) {
    if (!editLabel.trim()) return;
    updateItem.mutate(
      {
        id: item.id,
        payload: { label: editLabel.trim(), notes: editNotes.trim() },
      },
      {
        onSuccess: () => {
          setEditingId(null);
          notify('Updated your My History entry.');
        },
      }
    );
  }

  function handleAddMetforminQuestion() {
    if (!docConflict?.suggested_question || docConflict.already_in_questions) return;
    addQuestion.mutate(
      {
        question_text: docConflict.suggested_question,
        reason_text: docConflict.message,
        source_lane: 'medical_record',
        source_doc_id: 7,
        source_rule_code: docConflict.rule_code,
        source_quote: docConflict.citations[1]?.quote ?? null,
      },
      {
        onSuccess: () => notify('Metformin dose question added to your 9 Feb list.'),
      }
    );
  }

  const meds = medicinesQuery.data;
  const historyItems = historyQuery.data?.items ?? [];
  const quickPresets = historyQuery.data?.quick_presets ?? [];

  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <h1 className="text-3xl font-bold tracking-tight text-ink">Meds &amp; My History</h1>
        <p className="max-w-2xl text-base text-muted">
          Your clinic prescriptions stay separate from your own notes. Whenever you add or update
          an entry in <strong className="font-semibold text-history-ink">My History</strong>,
          CareBook checks it against your clinic records right away.
        </p>
      </header>

      {/* Collapsible Shared Live Checks Block */}
      {safetyConflicts.length > 0 ? (
        <section
          aria-labelledby="live-checks-heading"
          className="rounded-2xl border border-border-soft bg-paper-surface p-4 sm:p-5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <h2
                id="live-checks-heading"
                className="flex items-center gap-2 text-lg font-semibold text-ink sm:text-xl"
              >
                <AlertTriangle className="h-5 w-5 shrink-0 text-amber-notice" aria-hidden="true" />
                Live checks against your 10 records ({safetyConflicts.length})
              </h2>
              {urgentCount > 0 ? (
                <span className="tabular-nums rounded-full bg-urgent-ink px-2.5 py-0.5 text-xs font-semibold text-white">
                  {urgentCount} urgent
                </span>
              ) : null}
              {amberCount > 0 ? (
                <span className="tabular-nums rounded-full bg-amber-soft px-2.5 py-0.5 text-xs font-semibold text-amber-ink">
                  {amberCount} to check
                </span>
              ) : null}
            </div>

            <button
              type="button"
              aria-expanded={!checksCollapsed}
              onClick={() => setChecksCollapsed((prev) => !prev)}
              className="pressable inline-flex min-h-10 items-center gap-1.5 rounded-xl border border-border-soft bg-paper px-3 py-1.5 text-sm font-medium text-ink hover:bg-mint-tint"
            >
              {checksCollapsed ? (
                <>
                  Show checks
                  <ChevronDown className="h-4 w-4 shrink-0" aria-hidden="true" />
                </>
              ) : (
                <>
                  Collapse
                  <ChevronUp className="h-4 w-4 shrink-0" aria-hidden="true" />
                </>
              )}
            </button>
          </div>

          {!checksCollapsed ? (
            <div className="mt-4 space-y-3">
              {displayedChecks.map((c) => (
                <ConflictCard key={c.rule_code} conflict={c} />
              ))}

              {safetyConflicts.length > 2 ? (
                <div className="pt-1">
                  <button
                    type="button"
                    aria-expanded={showAllChecks}
                    onClick={() => setShowAllChecks((prev) => !prev)}
                    className="pressable inline-flex min-h-10 items-center gap-1.5 rounded-xl border border-border-soft bg-paper px-3.5 py-1.5 text-sm font-medium text-teal-brand hover:border-teal-brand/40 hover:bg-mint-tint"
                  >
                    {showAllChecks
                      ? 'Show fewer'
                      : `Show all ${safetyConflicts.length} checks (${hiddenChecksCount} more)`}
                    {showAllChecks ? (
                      <ChevronUp className="h-4 w-4 shrink-0" aria-hidden="true" />
                    ) : (
                      <ChevronDown className="h-4 w-4 shrink-0" aria-hidden="true" />
                    )}
                  </button>
                </div>
              ) : null}
            </div>
          ) : null}
        </section>
      ) : null}

      {/* Segmented filter tabs — directly above the content they switch */}
      <div
        role="tablist"
        aria-label="View filter"
        className="inline-flex max-w-full rounded-2xl border border-border-soft bg-paper-surface p-1"
      >
        {(
          [
            ['all', 'Everything'],
            ['medicines', 'Medicines & Strips'],
            ['history', 'My History'],
          ] as const
        ).map(([key, text]) => (
          <button
            key={key}
            type="button"
            role="tab"
            aria-selected={activeTab === key}
            onClick={() => setTab(key)}
            className={`pressable min-h-11 rounded-xl px-3.5 py-2 text-sm font-semibold sm:px-4 ${
              activeTab === key ? 'bg-teal-brand text-white' : 'text-muted hover:text-ink'
            }`}
          >
            {text}
          </button>
        ))}
      </div>

      {/* Medicine Strip Organizer */}
      {(activeTab === 'all' || activeTab === 'medicines') && meds ? (
        <section aria-labelledby="strips-heading" className="space-y-6">
          <div>
            <h2 id="strips-heading" className="text-2xl font-semibold text-ink">
              Medicine Strip Organizer
            </h2>
            <p className="mt-1 text-sm text-muted">
              Clear separation between confirmed strips, dose questions for Dr. A. Sample, and old
              strips to return to the pharmacy.
            </p>
          </div>

          <div className="space-y-3">
            <h3 className="flex items-center gap-2 text-base font-semibold text-teal-brand">
              <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
              Currently expected ({meds.active_confirmed.length})
            </h3>
            <div className="grid gap-3 sm:grid-cols-2">
              {meds.active_confirmed.map((item) => (
                <StripCard key={`${item.medicine_name}-${item.dose}`} item={item} tone="active" />
              ))}
            </div>
          </div>

          <div className="space-y-3">
            <h3 className="flex items-center gap-2 text-base font-semibold text-amber-ink">
              <AlertTriangle className="h-5 w-5 text-amber-notice" aria-hidden="true" />
              Ask Dr. A. Sample to confirm ({meds.needs_doctor_confirmation.length})
            </h3>
            {meds.needs_doctor_confirmation.map((item) => (
              <StripCard
                key={`${item.medicine_name}-${item.status_code}`}
                item={item}
                tone="confirm"
                alreadyInQuestions={docConflict?.already_in_questions}
                isAdding={addQuestion.isPending}
                onAddMetforminQuestion={handleAddMetforminQuestion}
              />
            ))}
          </div>

          <div className="space-y-3">
            <h3 className="flex items-center gap-2 text-base font-semibold text-ink">
              <Archive className="h-5 w-5 text-muted" aria-hidden="true" />
              Old / stopped strips to return ({meds.stopped_or_old_strips.length})
            </h3>
            <div className="grid gap-3 sm:grid-cols-2">
              {meds.stopped_or_old_strips.map((item) => (
                <StripCard
                  key={`${item.medicine_name}-${item.dose}-${item.status_code}`}
                  item={item}
                  tone="stopped"
                />
              ))}
            </div>
          </div>

          <details className="rounded-2xl border border-border-soft bg-paper-surface p-4 sm:p-5">
            <summary className="cursor-pointer select-none text-base font-semibold text-ink">
              Hospital-only antibiotic &amp; vaccinations ({meds.inpatient_history.length + meds.vaccines.length})
            </summary>
            <div className="mt-4 space-y-4">
              {meds.inpatient_history.map((item) => (
                <div key={item.medicine_name} className="space-y-2">
                  <p className="flex items-center gap-1.5 text-sm font-semibold text-muted">
                    <Hospital className="h-4 w-4" aria-hidden="true" />
                    Inpatient record
                  </p>
                  <StripCard item={item} tone="inpatient" />
                </div>
              ))}
              <div className="grid gap-3 sm:grid-cols-2">
                {meds.vaccines.map((v) => (
                  <article key={v.item_key} className="rounded-2xl border border-border-soft bg-paper p-4">
                    <div className="flex items-center gap-2">
                      <Syringe className="h-4 w-4 text-teal-brand" aria-hidden="true" />
                      <h4 className="font-semibold text-ink">{v.label}</h4>
                    </div>
                    <p className="mt-1.5 text-sm text-muted">{v.details}</p>
                    <div className="mt-3">
                      <ProvenanceBadge
                        lane={v.citation.lane}
                        docId={v.citation.doc_id}
                        docTitle={v.citation.doc_title}
                        docDate={v.citation.doc_date}
                        compact
                      />
                    </div>
                  </article>
                ))}
              </div>
            </div>
          </details>
        </section>
      ) : null}

      {/* Editable Lane 2 — My History */}
      {activeTab === 'all' || activeTab === 'history' ? (
        <section aria-labelledby="my-history-heading" className="space-y-5">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 id="my-history-heading" className="text-2xl font-semibold text-ink">
                My History
              </h2>
              <ProvenanceBadge lane="my_history" compact />
            </div>
            <p className="mt-1 text-sm text-muted">
              Your own list of strips at home, symptoms, allergies, home BP readings, and daily
              habits. Editing here never changes your original clinic records.
            </p>
          </div>

          {/* 1-tap quick chips for fast mobile entry */}
          {quickPresets.length > 0 ? (
            <div className="space-y-2">
              <p className="text-sm font-medium text-ink">Quick add</p>
              <div className="chip-rail pb-1">
                {quickPresets.map((preset) => (
                  <button
                    key={`${preset.category}-${preset.label}`}
                    type="button"
                    onClick={() => handleQuickAdd(preset)}
                    disabled={createItem.isPending}
                    className="pressable inline-flex min-h-11 items-center gap-1.5 rounded-full border border-history-ink/25 bg-history-soft px-3.5 py-2 text-sm font-medium text-history-ink hover:border-history-ink/45"
                  >
                    <Plus className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    {preset.label}
                  </button>
                ))}
              </div>
            </div>
          ) : null}

          {/* Add Entry Form */}
          <form
            onSubmit={handleSubmit}
            className="rounded-2xl border border-border-soft bg-paper-surface p-4 sm:p-5"
          >
            <h3 className="text-base font-semibold text-ink">Add to My History</h3>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="history-category" className="mb-1 block text-sm font-medium text-ink">
                  Category
                </label>
                <select
                  id="history-category"
                  name="category"
                  value={category}
                  onChange={(e) => {
                    setCategory(e.target.value as HistoryCategory);
                    setFormError(null);
                  }}
                  className="min-h-11 w-full rounded-xl border border-border-soft bg-paper px-3 py-2 text-ink"
                >
                  {(Object.entries(CATEGORY_LABELS) as [HistoryCategory, string][]).map(
                    ([value, text]) => (
                      <option key={value} value={value}>
                        {text}
                      </option>
                    )
                  )}
                </select>
              </div>

              {category === 'bp_reading' ? (
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label htmlFor="bp-sys" className="mb-1 block text-sm font-medium text-ink">
                      Top (systolic)
                    </label>
                    <input
                      id="bp-sys"
                      name="systolic"
                      type="number"
                      inputMode="numeric"
                      placeholder="132…"
                      value={systolic}
                      onChange={(e) => setSystolic(e.target.value)}
                      className="min-h-11 w-full rounded-xl border border-border-soft bg-paper px-3 py-2 text-ink"
                    />
                  </div>
                  <div>
                    <label htmlFor="bp-dia" className="mb-1 block text-sm font-medium text-ink">
                      Bottom (diastolic)
                    </label>
                    <input
                      id="bp-dia"
                      name="diastolic"
                      type="number"
                      inputMode="numeric"
                      placeholder="84…"
                      value={diastolic}
                      onChange={(e) => setDiastolic(e.target.value)}
                      className="min-h-11 w-full rounded-xl border border-border-soft bg-paper px-3 py-2 text-ink"
                    />
                  </div>
                </div>
              ) : (
                <div>
                  <label htmlFor="history-label" className="mb-1 block text-sm font-medium text-ink">
                    {category === 'medicine' ? 'Medicine name & strength' : 'Entry'}
                  </label>
                  <input
                    id="history-label"
                    name="label"
                    type="text"
                    autoComplete="off"
                    placeholder={
                      category === 'medicine'
                        ? 'e.g., Amlodipine 5 mg…'
                        : category === 'symptom'
                          ? 'e.g., Unexplained muscle pain…'
                          : 'Short name…'
                    }
                    value={label}
                    onChange={(e) => setLabel(e.target.value)}
                    className="min-h-11 w-full rounded-xl border border-border-soft bg-paper px-3 py-2 text-ink"
                  />
                </div>
              )}

              {category === 'medicine' ? (
                <div>
                  <label htmlFor="history-dose" className="mb-1 block text-sm font-medium text-ink">
                    Dose in mg (optional)
                  </label>
                  <input
                    id="history-dose"
                    name="dose_mg"
                    type="number"
                    inputMode="numeric"
                    placeholder="e.g., 500…"
                    value={doseMg}
                    onChange={(e) => setDoseMg(e.target.value)}
                    className="min-h-11 w-full rounded-xl border border-border-soft bg-paper px-3 py-2 text-ink"
                  />
                </div>
              ) : null}

              <div className={category === 'medicine' ? '' : 'sm:col-span-2'}>
                <label htmlFor="history-notes" className="mb-1 block text-sm font-medium text-ink">
                  Notes (optional)
                </label>
                <input
                  id="history-notes"
                  name="notes"
                  type="text"
                  autoComplete="off"
                  placeholder="Where you found it or how you feel…"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  className="min-h-11 w-full rounded-xl border border-border-soft bg-paper px-3 py-2 text-ink"
                />
              </div>
            </div>

            {formError ? (
              <p role="alert" className="mt-3 text-sm font-medium text-urgent-ink">
                {formError}
              </p>
            ) : null}

            <div className="mt-4">
              <button
                type="submit"
                disabled={createItem.isPending}
                className="pressable inline-flex min-h-11 items-center gap-2 rounded-xl bg-teal-brand px-5 py-2.5 text-sm font-semibold text-white hover:bg-teal-brand-hover disabled:opacity-60"
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
                {createItem.isPending ? 'Saving…' : 'Save to My History'}
              </button>
            </div>
          </form>

          {/* Saved Entries List */}
          {historyItems.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-border-soft bg-paper-surface p-6 text-center text-sm text-muted">
              No entries in My History yet. Add a medicine strip, symptom, or daily habit above.
            </div>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              {historyItems.map((item) => {
                const isEditing = editingId === item.id;
                return (
                  <article
                    key={item.id}
                    className={`rounded-2xl border p-4 ${
                      item.is_active
                        ? 'border-history-ink/20 bg-paper-surface'
                        : 'border-border-soft bg-paper opacity-75'
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-history-ink">
                        {CATEGORY_LABELS[item.category]}
                      </span>
                      <ProvenanceBadge
                        lane="my_history"
                        docDate={item.updated_at}
                        compact
                      />
                    </div>

                    {isEditing ? (
                      <div className="mt-3 space-y-2">
                        <label htmlFor={`edit-label-${item.id}`} className="sr-only">
                          Entry label
                        </label>
                        <input
                          id={`edit-label-${item.id}`}
                          type="text"
                          value={editLabel}
                          onChange={(e) => setEditLabel(e.target.value)}
                          className="min-h-10 w-full rounded-xl border border-border-soft bg-paper px-3 py-1.5 text-sm text-ink"
                        />
                        <label htmlFor={`edit-notes-${item.id}`} className="sr-only">
                          Entry notes
                        </label>
                        <input
                          id={`edit-notes-${item.id}`}
                          type="text"
                          value={editNotes}
                          onChange={(e) => setEditNotes(e.target.value)}
                          placeholder="Notes…"
                          className="min-h-10 w-full rounded-xl border border-border-soft bg-paper px-3 py-1.5 text-sm text-ink"
                        />
                        <div className="flex gap-2">
                          <button
                            type="button"
                            onClick={() => saveEdit(item)}
                            className="pressable min-h-10 rounded-xl bg-teal-brand px-3.5 py-1.5 text-sm font-semibold text-white"
                          >
                            Save
                          </button>
                          <button
                            type="button"
                            onClick={() => setEditingId(null)}
                            className="pressable min-h-10 rounded-xl border border-border-soft px-3.5 py-1.5 text-sm font-medium text-ink"
                          >
                            Cancel
                          </button>
                        </div>
                      </div>
                    ) : (
                      <>
                        <h3 className="mt-2 text-base font-semibold text-ink">{item.label}</h3>
                        {item.notes ? (
                          <p className="mt-1 text-sm text-muted">{item.notes}</p>
                        ) : null}
                        <p className="tabular-nums mt-2 text-xs text-muted">
                          {item.recorded_date ? `Recorded ${formatClinicalDate(item.recorded_date)}` : ''}
                          {!item.is_active ? ' · Marked inactive' : ''}
                        </p>

                        <div className="mt-3 flex flex-wrap items-center gap-2">
                          <button
                            type="button"
                            onClick={() =>
                              updateItem.mutate(
                                { id: item.id, payload: { is_active: !item.is_active } },
                                {
                                  onSuccess: () =>
                                    notify(
                                      item.is_active
                                        ? 'Marked entry inactive — safety checks refreshed.'
                                        : 'Marked entry active — safety checks refreshed.'
                                    ),
                                }
                              )
                            }
                            className="pressable min-h-10 rounded-xl border border-border-soft bg-paper px-3 py-1.5 text-xs font-medium text-ink hover:bg-mint-tint"
                          >
                            {item.is_active ? 'Mark inactive' : 'Mark active'}
                          </button>
                          <button
                            type="button"
                            onClick={() => startEdit(item)}
                            aria-label={`Edit ${item.label}`}
                            className="pressable inline-flex min-h-10 items-center gap-1 rounded-xl border border-border-soft bg-paper px-3 py-1.5 text-xs font-medium text-ink hover:bg-mint-tint"
                          >
                            <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                            Edit
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              deleteItem.mutate(item.id, {
                                onSuccess: () => notify(`Removed "${item.label}" from My History.`),
                              })
                            }
                            aria-label={`Delete ${item.label}`}
                            className="pressable inline-flex min-h-10 items-center gap-1 rounded-xl border border-border-soft bg-paper px-3 py-1.5 text-xs font-medium text-urgent-ink hover:bg-urgent-soft"
                          >
                            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                            Remove
                          </button>
                        </div>
                      </>
                    )}
                  </article>
                );
              })}
            </div>
          )}
        </section>
      ) : null}
    </div>
  );
}
