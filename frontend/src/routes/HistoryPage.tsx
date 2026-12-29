import { useEffect, useMemo, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useNavigate, useSearch } from '@tanstack/react-router';
import {
  AlertTriangle,
  Archive,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  Footprints,
  HeartPulse,
  Hospital,
  LayoutGrid,
  MoreHorizontal,
  Pencil,
  Pill,
  Plus,
  Stethoscope,
  Syringe,
  Thermometer,
  Trash2,
  Users,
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
} from '@/api/types';
import { AddHistoryDrawer } from '@/components/history/AddHistoryDrawer';
import { useToast } from '@/components/layout/ToastContext';
import { CitationQuoteRow, ProvenanceBadge } from '@/components/provenance/ProvenanceBadge';
import { ConflictCard, getConflictKey } from '@/components/safety/ConflictCard';
import { useLiveChecks } from '@/components/safety/LiveChecksContext';
import { formatClinicalDate } from '@/lib/format';
import type { HistoryFilterKey } from '@/router';

const CATEGORY_LABELS: Record<HistoryCategory, string> = {
  medicine: 'Strip',
  symptom: 'Symptom',
  bp_reading: 'Blood pressure',
  allergy: 'Allergy',
  condition: 'Condition',
  past_illness: 'Past illness',
  family_history: 'Family',
  habit: 'Habit',
};

const CATEGORY_ICONS: Record<HistoryCategory, typeof Pill> = {
  medicine: Pill,
  symptom: Thermometer,
  bp_reading: HeartPulse,
  allergy: AlertTriangle,
  condition: Stethoscope,
  past_illness: Hospital,
  family_history: Users,
  habit: Footprints,
};

const FILTER_CHIPS: {
  key: HistoryFilterKey;
  label: string;
  icon: typeof Pill;
  categories?: HistoryCategory[];
  defaultAddCategory: HistoryCategory;
}[] = [
  { key: 'all', label: 'All', icon: LayoutGrid, defaultAddCategory: 'medicine' },
  {
    key: 'strips',
    label: 'Strips',
    icon: Pill,
    categories: ['medicine'],
    defaultAddCategory: 'medicine',
  },
  {
    key: 'conditions',
    label: 'Conditions',
    icon: Stethoscope,
    categories: ['condition', 'past_illness'],
    defaultAddCategory: 'condition',
  },
  {
    key: 'symptoms',
    label: 'Symptoms',
    icon: Thermometer,
    categories: ['symptom'],
    defaultAddCategory: 'symptom',
  },
  {
    key: 'allergies',
    label: 'Allergies',
    icon: AlertTriangle,
    categories: ['allergy'],
    defaultAddCategory: 'allergy',
  },
  {
    key: 'bp',
    label: 'BP',
    icon: HeartPulse,
    categories: ['bp_reading'],
    defaultAddCategory: 'bp_reading',
  },
  {
    key: 'habits',
    label: 'Habits',
    icon: Footprints,
    categories: ['habit'],
    defaultAddCategory: 'habit',
  },
  {
    key: 'family',
    label: 'Family',
    icon: Users,
    categories: ['family_history'],
    defaultAddCategory: 'family_history',
  },
];

function ActiveStripCard({ item }: { item: MedicineStripItem }) {
  return (
    <article className="flex flex-col rounded-2xl border border-teal-brand/25 bg-mint-tint/70 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h4 className="text-base font-semibold text-ink">
            {item.medicine_name}{' '}
            {item.dose ? <span className="tabular-nums font-normal text-muted">{item.dose}</span> : null}
          </h4>
          <p className="mt-0.5 text-sm text-muted">
            {[item.frequency, item.timing_note].filter(Boolean).join(' · ')}
          </p>
        </div>
        <span className="shrink-0 rounded-full bg-teal-brand px-2.5 py-0.5 text-xs font-semibold text-white">
          {item.status_label}
        </span>
      </div>
      <p className="mt-2.5 text-sm font-medium text-ink">{item.action_label}</p>
      <div className="mt-2.5 flex flex-wrap gap-1.5">
        {item.citations.map((cite, idx) => (
          <ProvenanceBadge
            key={`${item.medicine_name}-${idx}`}
            lane={cite.lane}
            docId={cite.doc_id}
            docTitle={cite.doc_title}
            docDate={cite.doc_date}
            compact
          />
        ))}
      </div>
    </article>
  );
}

function MetforminConfirmCard({
  item,
  alreadyInQuestions,
  isAdding,
  disabled,
  onAddQuestion,
}: {
  item: MedicineStripItem;
  alreadyInQuestions: boolean;
  isAdding: boolean;
  disabled?: boolean;
  onAddQuestion: () => void;
}) {
  const [showQuotes, setShowQuotes] = useState(false);

  return (
    <article className="rounded-2xl border border-amber-notice/45 bg-amber-soft/75 p-4 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h4 className="text-base font-semibold text-ink sm:text-lg">
            {item.medicine_name}{' '}
            <span className="tabular-nums font-normal text-amber-ink">({item.dose})</span>
          </h4>
          <p className="mt-0.5 text-sm text-ink/80">
            {item.frequency} · {item.timing_note}
          </p>
        </div>
        <span className="shrink-0 rounded-full bg-amber-notice px-2.5 py-1 text-xs font-semibold text-white">
          {item.status_label}
        </span>
      </div>

      <p className="mt-2.5 text-sm leading-relaxed text-ink/90 sm:text-base">{item.plain_note}</p>

      <div className="mt-3.5 flex flex-wrap items-center gap-2">
        {alreadyInQuestions ? (
          <span className="inline-flex min-h-11 items-center gap-1.5 rounded-xl border border-teal-brand/25 bg-white/90 px-4 py-2 text-sm font-medium text-teal-brand">
            <Check className="h-4 w-4 shrink-0" aria-hidden="true" />
            In your visit questions
          </span>
        ) : (
          <button
            type="button"
            onClick={onAddQuestion}
            disabled={isAdding || disabled}
            className="pressable inline-flex min-h-11 items-center gap-2 rounded-xl bg-teal-brand px-4 py-2.5 text-sm font-semibold text-white hover:bg-teal-brand-hover disabled:opacity-60"
          >
            <Plus className="h-4 w-4 shrink-0" aria-hidden="true" />
            {isAdding ? 'Adding…' : 'Add to visit questions'}
          </button>
        )}

        <button
          type="button"
          aria-expanded={showQuotes}
          onClick={() => setShowQuotes((prev) => !prev)}
          className="pressable inline-flex min-h-11 items-center gap-1.5 rounded-xl border border-amber-notice/30 bg-white/80 px-3.5 py-2 text-sm font-medium text-ink hover:bg-white"
        >
          {showQuotes ? 'Hide record quotes' : `Show ${item.citations.length} record quotes`}
          {showQuotes ? (
            <ChevronUp className="h-4 w-4 shrink-0" aria-hidden="true" />
          ) : (
            <ChevronDown className="h-4 w-4 shrink-0" aria-hidden="true" />
          )}
        </button>
      </div>

      {showQuotes ? (
        <div className="mt-3 grid gap-2 sm:grid-cols-3">
          {item.citations.map((cite, idx) => (
            <CitationQuoteRow key={`met-${idx}`} citation={cite} />
          ))}
        </div>
      ) : null}
    </article>
  );
}

function HistoryRow({
  item,
  flagSeverity,
  isSaving,
  onOpenChecks,
  onEditSave,
  onToggleActive,
  onRemove,
}: {
  item: HistoryItemOut;
  flagSeverity: 'urgent' | 'amber' | null;
  isSaving: boolean;
  onOpenChecks: () => void;
  onEditSave: (id: number, label: string, notes: string, onSaved: () => void) => void;
  onToggleActive: (item: HistoryItemOut) => void;
  onRemove: (item: HistoryItemOut) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [editLabel, setEditLabel] = useState(item.label);
  const [editNotes, setEditNotes] = useState(item.notes);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!menuOpen) return;
    function onPointerDown(e: PointerEvent) {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    }
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') setMenuOpen(false);
    }
    document.addEventListener('pointerdown', onPointerDown);
    window.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('pointerdown', onPointerDown);
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [menuOpen]);

  const Icon = CATEGORY_ICONS[item.category];

  if (editing) {
    return (
      <li className="p-4">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!editLabel.trim() || isSaving) return;
            onEditSave(item.id, editLabel.trim(), editNotes.trim(), () => setEditing(false));
          }}
          className="space-y-2.5"
        >
          <div className="grid gap-2 sm:grid-cols-2">
            <div>
              <label htmlFor={`edit-label-${item.id}`} className="sr-only">
                Entry title
              </label>
              <input
                id={`edit-label-${item.id}`}
                type="text"
                value={editLabel}
                onChange={(e) => setEditLabel(e.target.value)}
                className="min-h-11 w-full rounded-xl border border-border-soft bg-paper px-3 py-2 text-ink"
              />
            </div>
            <div>
              <label htmlFor={`edit-notes-${item.id}`} className="sr-only">
                Entry note
              </label>
              <input
                id={`edit-notes-${item.id}`}
                type="text"
                value={editNotes}
                onChange={(e) => setEditNotes(e.target.value)}
                placeholder="Optional note…"
                className="min-h-11 w-full rounded-xl border border-border-soft bg-paper px-3 py-2 text-ink"
              />
            </div>
          </div>
          <div className="flex gap-2">
            <button
              type="submit"
              disabled={isSaving || !editLabel.trim()}
              className="pressable min-h-10 rounded-xl bg-teal-brand px-4 py-1.5 text-sm font-semibold text-white disabled:opacity-60"
            >
              {isSaving ? 'Saving…' : 'Save'}
            </button>
            <button
              type="button"
              onClick={() => {
                setEditLabel(item.label);
                setEditNotes(item.notes);
                setEditing(false);
              }}
              className="pressable min-h-10 rounded-xl border border-border-soft bg-paper px-4 py-1.5 text-sm font-medium text-ink"
            >
              Cancel
            </button>
          </div>
        </form>
      </li>
    );
  }

  return (
    <li className={`px-4 py-3.5 ${item.is_active ? '' : 'bg-paper/70 opacity-70'}`}>
      <div className="flex items-start gap-3">
        <span
          aria-hidden="true"
          className={`mt-0.5 inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${
            flagSeverity === 'urgent'
              ? 'bg-urgent-soft text-urgent-ink'
              : flagSeverity === 'amber'
                ? 'bg-amber-soft text-amber-ink'
                : 'bg-history-soft text-history-ink'
          }`}
        >
          <Icon className="h-4.5 w-4.5" />
        </span>

        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <p
              className={`text-base font-semibold leading-snug text-ink ${
                item.is_active ? '' : 'line-through'
              }`}
            >
              {item.label}
            </p>
            {flagSeverity ? (
              <button
                type="button"
                onClick={onOpenChecks}
                className={`pressable inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-semibold ${
                  flagSeverity === 'urgent'
                    ? 'bg-urgent-soft text-urgent-ink'
                    : 'bg-amber-soft text-amber-ink'
                }`}
              >
                <span
                  aria-hidden="true"
                  className={`h-2 w-2 rounded-full ${
                    flagSeverity === 'urgent' ? 'bg-urgent-ink' : 'bg-amber-notice'
                  }`}
                />
                {flagSeverity === 'urgent' ? 'Urgent check' : 'Check note'}
              </button>
            ) : null}
          </div>

          {item.notes ? (
            <p className="mt-0.5 line-clamp-1 text-sm text-muted">{item.notes}</p>
          ) : null}

          <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted">
            <span className="inline-flex items-center rounded-full bg-history-soft px-2 py-0.5 font-medium text-history-ink">
              My History · {CATEGORY_LABELS[item.category]}
            </span>
            {item.recorded_date ? (
              <span className="tabular-nums">{formatClinicalDate(item.recorded_date)}</span>
            ) : null}
            {!item.is_active ? <span className="font-medium text-muted">Inactive</span> : null}
          </div>
        </div>

        <div className="relative flex shrink-0 items-center gap-1" ref={menuRef}>
          <button
            type="button"
            onClick={() => {
              setEditLabel(item.label);
              setEditNotes(item.notes);
              setEditing(true);
            }}
            aria-label={`Edit ${item.label}`}
            className="pressable hidden min-h-10 items-center gap-1 rounded-xl border border-border-soft bg-paper px-3 py-1.5 text-xs font-medium text-ink hover:bg-mint-tint sm:inline-flex"
          >
            <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
            Edit
          </button>

          <button
            type="button"
            aria-label={`More actions for ${item.label}`}
            aria-expanded={menuOpen}
            aria-haspopup="menu"
            onClick={() => setMenuOpen((prev) => !prev)}
            className="pressable inline-flex h-10 w-10 items-center justify-center rounded-xl border border-border-soft bg-paper text-ink hover:bg-mint-tint"
          >
            <MoreHorizontal className="h-4.5 w-4.5" aria-hidden="true" />
          </button>

          {menuOpen ? (
            <div
              role="menu"
              className="absolute top-11 right-0 z-20 w-44 rounded-xl border border-border-soft bg-paper-surface p-1 shadow-lg"
            >
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setMenuOpen(false);
                  setEditLabel(item.label);
                  setEditNotes(item.notes);
                  setEditing(true);
                }}
                className="flex min-h-10 w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm text-ink hover:bg-mint-tint"
              >
                <Pencil className="h-4 w-4 text-muted" aria-hidden="true" />
                Edit
              </button>
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setMenuOpen(false);
                  onToggleActive(item);
                }}
                className="flex min-h-10 w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm text-ink hover:bg-mint-tint"
              >
                <CheckCircle2 className="h-4 w-4 text-muted" aria-hidden="true" />
                {item.is_active ? 'Mark inactive' : 'Mark active'}
              </button>
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setMenuOpen(false);
                  onRemove(item);
                }}
                className="flex min-h-10 w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm text-urgent-ink hover:bg-urgent-soft"
              >
                <Trash2 className="h-4 w-4" aria-hidden="true" />
                Remove
              </button>
            </div>
          ) : null}
        </div>
      </div>
    </li>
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
  const { openChecks } = useLiveChecks();

  const historyFilter: HistoryFilterKey = search.filter ?? 'all';
  const [addDrawerOpen, setAddDrawerOpen] = useState(false);
  const [showOldStrips, setShowOldStrips] = useState(false);
  const [showHospitalVaccines, setShowHospitalVaccines] = useState(false);

  useEffect(() => {
    if (!search.add) return;
    setAddDrawerOpen(true);
    navigate({
      search: { tab: activeTab, filter: search.filter },
      replace: true,
    });
  }, [search.add, search.filter, activeTab, navigate]);

  const conflicts = conflictsQuery.data?.items ?? historyQuery.data?.conflicts.items ?? [];
  const safetyConflicts = conflicts.filter((c) => c.category !== 'preventive');
  const urgentChecks = safetyConflicts.filter((c) => c.severity === 'urgent');
  const amberCount = safetyConflicts.filter((c) => c.severity === 'amber').length;
  const infoCount = safetyConflicts.filter((c) => c.severity === 'info').length;
  const docConflict = conflicts.find((c) => c.rule_code === 'DOC_METFORMIN_DOSE_CONFLICT');

  const historyItems = historyQuery.data?.items ?? [];
  const quickPresets = historyQuery.data?.quick_presets ?? [];

  const flaggedSeverityById = useMemo(() => {
    const map = new Map<number, 'urgent' | 'amber'>();
    for (const conflict of safetyConflicts) {
      if (conflict.severity !== 'urgent' && conflict.severity !== 'amber') continue;
      for (const cite of conflict.citations) {
        if (cite.lane !== 'my_history' || !cite.history_item_id) continue;
        const current = map.get(cite.history_item_id);
        if (conflict.severity === 'urgent' || !current) {
          map.set(cite.history_item_id, conflict.severity);
        }
      }
    }
    return map;
  }, [safetyConflicts]);

  const filterCounts = useMemo(() => {
    const counts = {} as Record<HistoryFilterKey, number>;
    for (const chip of FILTER_CHIPS) {
      counts[chip.key] = chip.categories
        ? historyItems.filter((i) => chip.categories!.includes(i.category)).length
        : historyItems.length;
    }
    return counts;
  }, [historyItems]);

  const activeFilterMeta =
    FILTER_CHIPS.find((c) => c.key === historyFilter) ?? FILTER_CHIPS[0];
  const filteredHistoryItems = activeFilterMeta.categories
    ? historyItems.filter((i) => activeFilterMeta.categories!.includes(i.category))
    : historyItems;

  function setTab(tab: 'medicines' | 'history') {
    navigate({
      search: { tab, filter: tab === 'history' ? search.filter : undefined },
      replace: true,
    });
  }

  function handleAddMetforminQuestion() {
    if (!docConflict?.suggested_question || docConflict.already_in_questions) return;
    const cite = docConflict.citations.find((c) => c.doc_id === 7) ?? docConflict.citations[0];
    addQuestion.mutate(
      {
        question_text: docConflict.suggested_question,
        reason_text: docConflict.message,
        source_lane: 'medical_record',
        source_doc_id: cite?.doc_id ?? 7,
        source_rule_code: docConflict.rule_code,
        source_quote: cite?.quote ?? null,
      },
      {
        onSuccess: () => notify('Metformin dose question added to your visit list.'),
      }
    );
  }

  const summaryParts: string[] = [];
  if (amberCount > 0) {
    summaryParts.push(
      `${amberCount} ${amberCount === 1 ? 'item' : 'items'} to check with Dr. A. Sample`
    );
  }
  if (infoCount > 0) {
    summaryParts.push(`${infoCount} helpful ${infoCount === 1 ? 'reminder' : 'reminders'}`);
  }
  const summaryText =
    urgentChecks.length > 0 && summaryParts.length === 0
      ? 'Review urgent safety alert above and view all record checks'
      : summaryParts.length > 0
        ? summaryParts.join(' · ')
        : 'Your My History entries match your 10 clinic records';

  const meds = medicinesQuery.data;

  return (
    <div className="space-y-5">
      <header className="space-y-1.5">
        <h1 className="text-3xl font-bold tracking-tight text-ink">Meds &amp; My History</h1>
        <p className="max-w-2xl text-base text-muted">
          Clinic prescriptions stay separate from your own notes and update your checks right away.
        </p>
      </header>

      {/* Safety exception: urgent red alerts always render inline immediately */}
      {urgentChecks.length > 0 ? (
        <section aria-label="Urgent safety alerts" className="space-y-3">
          {urgentChecks.map((check, idx) => (
            <ConflictCard key={getConflictKey(check, idx)} conflict={check} showQuotesByDefault />
          ))}
        </section>
      ) : null}

      {/* Compact Live Checks Summary Bar */}
      <div
        className={`flex flex-wrap items-center justify-between gap-3 rounded-2xl border px-4 py-3 ${
          amberCount > 0
            ? 'border-amber-notice/35 bg-amber-soft/75'
            : 'border-teal-brand/20 bg-mint-tint'
        }`}
      >
        <div className="flex min-w-0 items-center gap-2.5">
          {amberCount > 0 ? (
            <AlertTriangle className="h-5 w-5 shrink-0 text-amber-notice" aria-hidden="true" />
          ) : (
            <CheckCircle2 className="h-5 w-5 shrink-0 text-teal-brand" aria-hidden="true" />
          )}
          <p className="text-sm font-medium text-ink sm:text-[15px]">{summaryText}</p>
        </div>

        <button
          type="button"
          onClick={openChecks}
          className="pressable inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-xl bg-paper-surface px-4 py-2 text-sm font-semibold text-teal-brand border border-teal-brand/25 hover:bg-mint-tint"
        >
          Review
          <ChevronRight className="h-4 w-4 shrink-0" aria-hidden="true" />
        </button>
      </div>

      {/* Clean 2-Tab Split directly beneath Live Checks bar */}
      <div
        role="tablist"
        aria-label="Medicines and My History sections"
        className="grid w-full grid-cols-2 rounded-2xl border border-border-soft bg-paper-surface p-1 sm:inline-grid sm:w-auto"
      >
        {(
          [
            ['medicines', 'Medicines & Strips'],
            ['history', `My History (${historyItems.length})`],
          ] as const
        ).map(([key, text]) => (
          <button
            key={key}
            type="button"
            role="tab"
            aria-selected={activeTab === key}
            onClick={() => setTab(key)}
            className={`pressable tabular-nums min-h-11 rounded-xl px-4 py-2 text-sm font-semibold sm:px-5 ${
              activeTab === key ? 'bg-teal-brand text-white' : 'text-muted hover:text-ink'
            }`}
          >
            {text}
          </button>
        ))}
      </div>

      {/* Tab 1: Compact Medicines & Strips */}
      {activeTab === 'medicines' ? (
        medicinesQuery.isError ? (
          <div className="rounded-2xl border border-urgent-ink/25 bg-urgent-soft p-6 text-ink">
            <h2 className="text-lg font-semibold text-urgent-ink">Could not load your medicines</h2>
            <p className="mt-1.5 text-sm text-ink/85">
              Make sure CareBook is running on this computer, then refresh this page.
            </p>
          </div>
        ) : meds ? (
          <section aria-label="Medicines and strips" className="space-y-5">
            <div className="space-y-2.5">
              <h2 className="flex items-center gap-2 text-base font-semibold text-teal-brand">
                <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
                Currently expected ({meds.active_confirmed.length})
              </h2>
              <div className="grid gap-3 sm:grid-cols-2">
                {meds.active_confirmed.map((item) => (
                  <ActiveStripCard key={`${item.medicine_name}-${item.dose}`} item={item} />
                ))}
              </div>
            </div>

            <div className="space-y-2.5">
              <h2 className="flex items-center gap-2 text-base font-semibold text-amber-ink">
                <AlertTriangle className="h-5 w-5 text-amber-notice" aria-hidden="true" />
                Ask Dr. A. Sample to confirm ({meds.needs_doctor_confirmation.length})
              </h2>
              {meds.needs_doctor_confirmation.map((item) => (
                <MetforminConfirmCard
                  key={`${item.medicine_name}-${item.status_code}`}
                  item={item}
                  alreadyInQuestions={Boolean(docConflict?.already_in_questions)}
                  isAdding={addQuestion.isPending}
                  disabled={!docConflict}
                  onAddQuestion={handleAddMetforminQuestion}
                />
              ))}
            </div>

            {/* Collapsed expandable row: Old / stopped strips */}
            <div className="overflow-hidden rounded-2xl border border-border-soft bg-paper-surface">
              <button
                type="button"
                aria-expanded={showOldStrips}
                onClick={() => setShowOldStrips((prev) => !prev)}
                className="pressable flex min-h-14 w-full items-center justify-between gap-3 px-4 py-3.5 text-left hover:bg-paper"
              >
                <span className="flex min-w-0 items-center gap-3">
                  <span
                    aria-hidden="true"
                    className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-paper text-muted"
                  >
                    <Archive className="h-5 w-5" />
                  </span>
                  <span className="min-w-0">
                    <span className="block text-base font-semibold text-ink">
                      Old / stopped strips to return ({meds.stopped_or_old_strips.length})
                    </span>
                    <span className="block truncate text-sm text-muted">
                      {meds.stopped_or_old_strips
                        .map((m) => [m.medicine_name, m.dose].filter(Boolean).join(' '))
                        .join(' · ')}
                    </span>
                  </span>
                </span>
                {showOldStrips ? (
                  <ChevronUp className="h-5 w-5 shrink-0 text-muted" aria-hidden="true" />
                ) : (
                  <ChevronDown className="h-5 w-5 shrink-0 text-muted" aria-hidden="true" />
                )}
              </button>

              {showOldStrips ? (
                <ul className="divide-y divide-border-soft border-t border-border-soft">
                  {meds.stopped_or_old_strips.map((item) => (
                    <li
                      key={`${item.medicine_name}-${item.dose}-${item.status_code}`}
                      className="space-y-1.5 px-4 py-3.5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <p className="text-base font-semibold text-ink">
                          {item.medicine_name}{' '}
                          {item.dose ? (
                            <span className="tabular-nums font-normal text-muted">{item.dose}</span>
                          ) : null}
                        </p>
                        <span className="rounded-full bg-ink/10 px-2.5 py-0.5 text-xs font-semibold text-ink">
                          {item.status_label}
                        </span>
                      </div>
                      <p className="text-sm text-muted">{item.action_label}</p>
                      <div className="flex flex-wrap gap-1.5 pt-0.5">
                        {item.citations.map((cite, idx) => (
                          <ProvenanceBadge
                            key={`old-${item.medicine_name}-${idx}`}
                            lane={cite.lane}
                            docId={cite.doc_id}
                            docTitle={cite.doc_title}
                            docDate={cite.doc_date}
                            compact
                          />
                        ))}
                      </div>
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>

            {/* Collapsed expandable row: Hospital & vaccination record */}
            <div className="overflow-hidden rounded-2xl border border-border-soft bg-paper-surface">
              <button
                type="button"
                aria-expanded={showHospitalVaccines}
                onClick={() => setShowHospitalVaccines((prev) => !prev)}
                className="pressable flex min-h-14 w-full items-center justify-between gap-3 px-4 py-3.5 text-left hover:bg-paper"
              >
                <span className="flex min-w-0 items-center gap-3">
                  <span
                    aria-hidden="true"
                    className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-leaflet-soft text-leaflet-ink"
                  >
                    <Hospital className="h-5 w-5" />
                  </span>
                  <span className="min-w-0">
                    <span className="block text-base font-semibold text-ink">
                      Hospital &amp; vaccination record (
                      {meds.inpatient_history.length + meds.vaccines.length})
                    </span>
                    <span className="block truncate text-sm text-muted">
                      {[
                        ...meds.inpatient_history.map((m) => m.medicine_name),
                        ...meds.vaccines.map((v) => v.label),
                      ].join(' · ')}
                    </span>
                  </span>
                </span>
                {showHospitalVaccines ? (
                  <ChevronUp className="h-5 w-5 shrink-0 text-muted" aria-hidden="true" />
                ) : (
                  <ChevronDown className="h-5 w-5 shrink-0 text-muted" aria-hidden="true" />
                )}
              </button>

              {showHospitalVaccines ? (
                <div className="space-y-3 border-t border-border-soft p-4">
                  {meds.inpatient_history.map((item) => (
                    <article
                      key={item.medicine_name}
                      className="rounded-xl border border-border-soft bg-paper p-3.5"
                    >
                      <div className="flex items-center gap-2">
                        <Hospital className="h-4 w-4 text-leaflet-ink" aria-hidden="true" />
                        <h3 className="text-sm font-semibold text-ink">{item.medicine_name}</h3>
                      </div>
                      <p className="mt-1 text-sm text-muted">{item.plain_note}</p>
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {item.citations.map((cite, idx) => (
                          <ProvenanceBadge
                            key={`inp-${idx}`}
                            lane={cite.lane}
                            docId={cite.doc_id}
                            docTitle={cite.doc_title}
                            docDate={cite.doc_date}
                            compact
                          />
                        ))}
                      </div>
                    </article>
                  ))}

                  <div className="grid gap-3 sm:grid-cols-2">
                    {meds.vaccines.map((v) => (
                      <article
                        key={v.item_key}
                        className="rounded-xl border border-border-soft bg-paper p-3.5"
                      >
                        <div className="flex items-center gap-2">
                          <Syringe className="h-4 w-4 text-teal-brand" aria-hidden="true" />
                          <h3 className="text-sm font-semibold text-ink">{v.label}</h3>
                        </div>
                        <p className="mt-1 text-sm text-muted">{v.details}</p>
                        <div className="mt-2">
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
              ) : null}
            </div>
          </section>
        ) : (
          <div className="space-y-3">
            <div className="h-32 animate-pulse rounded-2xl bg-border-soft/50" />
            <div className="h-36 animate-pulse rounded-2xl bg-border-soft/40" />
          </div>
        )
      ) : null}

      {/* Tab 2: Icon-Filtered My History + Slim Rows + Add Drawer */}
      {activeTab === 'history' ? (
        <section aria-label="My History entries" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-xl font-semibold text-ink">My History</h2>
              <ProvenanceBadge lane="my_history" compact />
            </div>

            <button
              type="button"
              onClick={() => setAddDrawerOpen(true)}
              className="pressable inline-flex min-h-11 items-center gap-2 rounded-xl bg-teal-brand px-4 py-2.5 text-sm font-semibold text-white hover:bg-teal-brand-hover"
            >
              <Plus className="h-4 w-4 shrink-0" aria-hidden="true" />
              Add to My History
            </button>
          </div>

          {/* Wrapping icon category chips with counts */}
          <div className="flex flex-wrap gap-2" role="group" aria-label="Filter My History">
            {FILTER_CHIPS.map(({ key, label, icon: Icon }) => {
              const count = filterCounts[key];
              const selected = historyFilter === key;
              return (
                <button
                  key={key}
                  type="button"
                  aria-pressed={selected}
                  onClick={() =>
                    navigate({
                      search: { tab: 'history', filter: key === 'all' ? undefined : key },
                      replace: true,
                    })
                  }
                  className={`pressable inline-flex min-h-10 items-center gap-1.5 rounded-full border px-3 py-1.5 text-sm font-medium ${
                    selected
                      ? 'border-teal-brand bg-teal-brand text-white'
                      : 'border-border-soft bg-paper-surface text-ink hover:border-teal-brand/35 hover:bg-mint-tint'
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>{label}</span>
                  <span
                    className={`tabular-nums rounded-full px-1.5 py-0.5 text-xs font-semibold leading-none ${
                      selected ? 'bg-white/20 text-white' : 'bg-paper text-muted'
                    }`}
                  >
                    {count}
                  </span>
                </button>
              );
            })}
          </div>

          {historyQuery.isError ? (
            <div className="rounded-2xl border border-urgent-ink/25 bg-urgent-soft p-6 text-ink">
              <h3 className="text-lg font-semibold text-urgent-ink">
                Could not load your My History notes
              </h3>
              <p className="mt-1.5 text-sm text-ink/85">
                Make sure CareBook is running on this computer, then refresh this page.
              </p>
            </div>
          ) : historyQuery.isLoading ? (
            <div className="space-y-3">
              <div className="h-20 animate-pulse rounded-2xl bg-border-soft/50" />
              <div className="h-20 animate-pulse rounded-2xl bg-border-soft/40" />
            </div>
          ) : filteredHistoryItems.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-border-soft bg-paper-surface p-6 text-center">
              <p className="text-base font-medium text-ink">
                {historyFilter === 'all'
                  ? 'No My History entries yet.'
                  : `No ${activeFilterMeta.label.toLowerCase()} entries yet.`}
              </p>
              <p className="mt-1 text-sm text-muted">
                Tap below to add one to your My History notes.
              </p>
              <button
                type="button"
                onClick={() => setAddDrawerOpen(true)}
                className="pressable mt-4 inline-flex min-h-11 items-center gap-1.5 rounded-xl bg-teal-brand px-4 py-2 text-sm font-semibold text-white"
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
                Add to My History
              </button>
            </div>
          ) : (
            <ul className="divide-y divide-border-soft rounded-2xl border border-border-soft bg-paper-surface">
              {filteredHistoryItems.map((item) => (
                <HistoryRow
                  key={item.id}
                  item={item}
                  flagSeverity={flaggedSeverityById.get(item.id) ?? null}
                  isSaving={updateItem.isPending}
                  onOpenChecks={openChecks}
                  onEditSave={(id, nextLabel, nextNotes, onSaved) =>
                    updateItem.mutate(
                      { id, payload: { label: nextLabel, notes: nextNotes } },
                      {
                        onSuccess: () => {
                          notify('Updated your My History entry.');
                          onSaved();
                        },
                      }
                    )
                  }
                  onToggleActive={(row) =>
                    updateItem.mutate(
                      { id: row.id, payload: { is_active: !row.is_active } },
                      {
                        onSuccess: () =>
                          notify(
                            row.is_active
                              ? 'Marked inactive — checks refreshed.'
                              : 'Marked active — checks refreshed.'
                          ),
                      }
                    )
                  }
                  onRemove={(row) =>
                    deleteItem.mutate(row.id, {
                      onSuccess: () =>
                        notify(`Removed “${row.label}” from My History.`, 'success', {
                          label: 'Undo',
                          onClick: () => {
                            createItem.mutate({
                              category: row.category,
                              label: row.label,
                              structured_data: row.structured_data,
                              notes: row.notes,
                              is_active: row.is_active,
                              recorded_date: row.recorded_date,
                            });
                          },
                        }),
                    })
                  }
                />
              ))}
            </ul>
          )}

          <p className="text-xs text-muted">
            Editing here never changes your 10 original clinic records. Stored locally on this
            computer for this single-patient demo.
          </p>
        </section>
      ) : null}

      <AddHistoryDrawer
        isOpen={addDrawerOpen}
        onClose={() => setAddDrawerOpen(false)}
        quickPresets={quickPresets}
        existingItems={historyItems}
        defaultCategory={activeFilterMeta.defaultAddCategory}
      />
    </div>
  );
}
