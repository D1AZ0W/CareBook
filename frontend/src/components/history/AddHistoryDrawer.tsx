import { useEffect, useState, type FormEvent } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Check, Plus, X } from 'lucide-react';
import { healthQueryOptions, useCreateHistoryItem } from '@/api/queries';
import type { HistoryCategory, HistoryItemOut, QuickPreset } from '@/api/types';
import { useToast } from '@/components/layout/ToastContext';

const CATEGORY_OPTIONS: { value: HistoryCategory; label: string }[] = [
  { value: 'medicine', label: 'Home medicine strip' },
  { value: 'symptom', label: 'Symptom' },
  { value: 'bp_reading', label: 'Home blood pressure' },
  { value: 'allergy', label: 'Allergy' },
  { value: 'condition', label: 'Health condition' },
  { value: 'past_illness', label: 'Past illness' },
  { value: 'family_history', label: 'Family history' },
  { value: 'habit', label: 'Daily habit' },
];

interface AddHistoryDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  quickPresets: QuickPreset[];
  existingItems: HistoryItemOut[];
  defaultCategory?: HistoryCategory;
}

export function AddHistoryDrawer({
  isOpen,
  onClose,
  quickPresets,
  existingItems,
  defaultCategory = 'medicine',
}: AddHistoryDrawerProps) {
  const healthQuery = useQuery(healthQueryOptions());
  const createItem = useCreateHistoryItem();
  const { notify } = useToast();

  const defaultDate = healthQuery.data?.reference_date ?? '2026-12-28';
  const [category, setCategory] = useState<HistoryCategory>(defaultCategory);
  const [label, setLabel] = useState('');
  const [doseMg, setDoseMg] = useState('');
  const [systolic, setSystolic] = useState('');
  const [diastolic, setDiastolic] = useState('');
  const [measuredDate, setMeasuredDate] = useState(defaultDate);
  const [measuredTime, setMeasuredTime] = useState('');
  const [notes, setNotes] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen) {
      setCategory(defaultCategory);
      setLabel('');
      setDoseMg('');
      setSystolic('');
      setDiastolic('');
      setMeasuredDate(defaultDate);
      setMeasuredTime('');
      setNotes('');
      setFormError(null);
    }
  }, [isOpen, defaultCategory, defaultDate]);

  useEffect(() => {
    if (!isOpen) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') onClose();
    }
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const activeLabels = new Set(
    existingItems.filter((i) => i.is_active).map((i) => i.label.trim().toLowerCase())
  );

  function handleQuickAdd(preset: QuickPreset) {
    if (activeLabels.has(preset.label.trim().toLowerCase())) return;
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
            (c) =>
              c.category !== 'preventive' && (c.severity === 'urgent' || c.severity === 'amber')
          ).length;
          notify(
            flagged > 0
              ? `Saved “${preset.label}” — ${flagged} check${flagged > 1 ? 's' : ''} ready to review.`
              : `Saved “${preset.label}” to My History.`
          );
          onClose();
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
      if (
        !systolic ||
        !diastolic ||
        !Number.isInteger(sysNum) ||
        !Number.isInteger(diaNum) ||
        sysNum < 50 ||
        sysNum > 260 ||
        diaNum < 30 ||
        diaNum > 160 ||
        sysNum <= diaNum
      ) {
        setFormError(
          'Enter realistic whole blood pressure numbers (top 50–260, bottom 30–160, with top higher than bottom).'
        );
        return;
      }
      const timeNote = measuredTime ? `Measured at ${measuredTime}` : '';
      const combinedNotes = [timeNote, notes.trim()].filter(Boolean).join(' · ');
      createItem.mutate(
        {
          category,
          label: `Home BP ${sysNum}/${diaNum} mmHg`,
          structured_data: {
            systolic: sysNum,
            diastolic: diaNum,
            ...(measuredTime ? { measured_time: measuredTime } : {}),
          },
          notes: combinedNotes,
          recorded_date: measuredDate || defaultDate,
          is_active: true,
        },
        {
          onSuccess: () => {
            setLabel('');
            setSystolic('');
            setDiastolic('');
            setNotes('');
            notify('Home blood pressure saved to My History.');
            onClose();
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
      if (doseMg.trim()) {
        const parsedDose = Number(doseMg);
        if (!Number.isFinite(parsedDose) || parsedDose <= 0) {
          setFormError('Enter a positive dose in mg, or leave it blank.');
          return;
        }
        structured.dose_mg = parsedDose;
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
          notify('Saved to My History — checks refreshed.');
          onClose();
        },
      }
    );
  }

  return (
    <div
      className="no-print fixed inset-0 z-50 flex items-end justify-center sm:items-stretch sm:justify-end"
      role="dialog"
      aria-modal="true"
      aria-labelledby="add-history-title"
    >
      <button
        type="button"
        aria-label="Close add entry drawer"
        onClick={onClose}
        className="drawer-backdrop fixed inset-0 bg-ink/40 backdrop-blur-[1px]"
      />

      <div className="sheet-panel relative z-10 flex max-h-[90dvh] w-full flex-col rounded-t-3xl border-t border-border-soft bg-paper shadow-2xl sm:h-full sm:max-h-none sm:max-w-lg sm:rounded-none sm:border-t-0 sm:border-l">
        <div className="flex justify-center pt-2.5 sm:hidden" aria-hidden="true">
          <span className="h-1.5 w-10 rounded-full bg-border-soft" />
        </div>

        <header className="flex items-start justify-between gap-3 border-b border-border-soft bg-paper-surface px-5 py-4">
          <div className="min-w-0">
            <h2 id="add-history-title" className="text-lg font-semibold text-ink">
              Add to My History
            </h2>
            <p className="mt-0.5 text-sm text-muted">
              Saved as your own note. Never changes your clinic records.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="pressable inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-border-soft bg-paper text-ink hover:bg-mint-tint"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </header>

        <div className="flex-1 space-y-6 overflow-y-auto px-5 py-5 pb-[max(1.5rem,env(safe-area-inset-bottom))]">
          {quickPresets.length > 0 ? (
            <section className="space-y-2.5">
              <h3 className="text-sm font-semibold text-ink">Quick add a strip or symptom</h3>
              <div className="flex flex-wrap gap-2">
                {quickPresets.map((preset) => {
                  const alreadyAdded = activeLabels.has(preset.label.trim().toLowerCase());
                  return (
                    <button
                      key={`${preset.category}-${preset.label}`}
                      type="button"
                      disabled={alreadyAdded || createItem.isPending}
                      onClick={() => handleQuickAdd(preset)}
                      className={`pressable inline-flex min-h-11 items-center gap-1.5 rounded-full border px-3.5 py-2 text-sm font-medium ${
                        alreadyAdded
                          ? 'border-teal-brand/25 bg-mint-tint text-teal-brand opacity-80'
                          : 'border-history-ink/25 bg-history-soft text-history-ink hover:border-history-ink/45'
                      }`}
                    >
                      {alreadyAdded ? (
                        <Check className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                      ) : (
                        <Plus className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                      )}
                      <span>{preset.label}</span>
                      {alreadyAdded ? <span className="text-xs">(Added)</span> : null}
                    </button>
                  );
                })}
              </div>
            </section>
          ) : null}

          <form
            onSubmit={handleSubmit}
            className="space-y-4 rounded-2xl border border-border-soft bg-paper-surface p-4"
          >
            <h3 className="text-sm font-semibold text-ink">Or enter your own note</h3>

            <div>
              <label htmlFor="drawer-category" className="mb-1 block text-sm font-medium text-ink">
                Category
              </label>
              <select
                id="drawer-category"
                name="category"
                value={category}
                onChange={(e) => {
                  setCategory(e.target.value as HistoryCategory);
                  setFormError(null);
                }}
                className="min-h-11 w-full rounded-xl border border-border-soft bg-paper px-3 py-2 text-ink"
              >
                {CATEGORY_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            {category === 'bp_reading' ? (
              <div className="space-y-3">
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label
                      htmlFor="drawer-bp-sys"
                      className="mb-1 block text-sm font-medium text-ink"
                    >
                      Top (systolic)
                    </label>
                    <input
                      id="drawer-bp-sys"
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
                    <label
                      htmlFor="drawer-bp-dia"
                      className="mb-1 block text-sm font-medium text-ink"
                    >
                      Bottom (diastolic)
                    </label>
                    <input
                      id="drawer-bp-dia"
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
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label
                      htmlFor="drawer-bp-date"
                      className="mb-1 block text-sm font-medium text-ink"
                    >
                      Date measured
                    </label>
                    <input
                      id="drawer-bp-date"
                      name="recorded_date"
                      type="date"
                      value={measuredDate}
                      onChange={(e) => setMeasuredDate(e.target.value)}
                      className="tabular-nums min-h-11 w-full rounded-xl border border-border-soft bg-paper px-3 py-2 text-ink"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="drawer-bp-time"
                      className="mb-1 block text-sm font-medium text-ink"
                    >
                      Time (optional)
                    </label>
                    <input
                      id="drawer-bp-time"
                      name="measured_time"
                      type="time"
                      value={measuredTime}
                      onChange={(e) => setMeasuredTime(e.target.value)}
                      className="tabular-nums min-h-11 w-full rounded-xl border border-border-soft bg-paper px-3 py-2 text-ink"
                    />
                  </div>
                </div>
              </div>
            ) : (
              <div>
                <label htmlFor="drawer-label" className="mb-1 block text-sm font-medium text-ink">
                  {category === 'medicine' ? 'Medicine name & strength' : 'Entry'}
                </label>
                <input
                  id="drawer-label"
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
                <label htmlFor="drawer-dose" className="mb-1 block text-sm font-medium text-ink">
                  Dose in mg (optional)
                </label>
                <input
                  id="drawer-dose"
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

            <div>
              <label htmlFor="drawer-notes" className="mb-1 block text-sm font-medium text-ink">
                Notes (optional)
              </label>
              <input
                id="drawer-notes"
                name="notes"
                type="text"
                autoComplete="off"
                placeholder="Where you found it or how you feel…"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                className="min-h-11 w-full rounded-xl border border-border-soft bg-paper px-3 py-2 text-ink"
              />
            </div>

            {formError ? (
              <p role="alert" className="text-sm font-medium text-urgent-ink">
                {formError}
              </p>
            ) : null}

            <div className="flex flex-wrap gap-2 pt-1">
              <button
                type="submit"
                disabled={createItem.isPending}
                className="pressable inline-flex min-h-11 flex-1 items-center justify-center gap-2 rounded-xl bg-teal-brand px-5 py-2.5 text-sm font-semibold text-white hover:bg-teal-brand-hover disabled:opacity-60"
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
                {createItem.isPending ? 'Saving…' : 'Save to My History'}
              </button>
              <button
                type="button"
                onClick={onClose}
                className="pressable min-h-11 rounded-xl border border-border-soft bg-paper px-4 py-2 text-sm font-medium text-ink hover:bg-mint-tint"
              >
                Cancel
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
