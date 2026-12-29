import { useState, type FormEvent } from 'react';
import {
  CalendarCheck,
  CalendarPlus,
  ChevronDown,
  ChevronUp,
  MapPin,
  Pencil,
  Printer,
  Save,
  Trash2,
  X,
} from 'lucide-react';
import {
  useCreateAppointment,
  useDeleteAppointment,
  useUpdateAppointment,
} from '@/api/queries';
import type { AppointmentOut, PrepResponse } from '@/api/types';
import { useToast } from '@/components/layout/ToastContext';
import { ProvenanceBadge } from '@/components/provenance/ProvenanceBadge';
import { formatClinicalDate, formatCountdownAway } from '@/lib/format';

type AppointmentFormMode =
  | null
  | { mode: 'create' }
  | { mode: 'edit'; appointment: AppointmentOut };

interface VisitScheduleCardProps {
  prep: PrepResponse;
  selectedAppointmentId: number | null;
  onSelectAppointment: (id: number | null) => void;
}

export function VisitScheduleCard({
  prep,
  selectedAppointmentId,
  onSelectAppointment,
}: VisitScheduleCardProps) {
  const createAppointment = useCreateAppointment();
  const updateAppointment = useUpdateAppointment();
  const deleteAppointment = useDeleteAppointment();
  const { notify } = useToast();

  const [formMode, setFormMode] = useState<AppointmentFormMode>(null);
  const [apptTitle, setApptTitle] = useState('');
  const [apptDate, setApptDate] = useState('');
  const [apptLocation, setApptLocation] = useState('');
  const [apptNotes, setApptNotes] = useState('');
  const [apptFasting, setApptFasting] = useState(false);
  const [showPastVisits, setShowPastVisits] = useState(false);

  const appointments = prep.appointments ?? [];
  const activeAppt =
    prep.selected_appointment ??
    (selectedAppointmentId !== null
      ? appointments.find((a) => a.id === selectedAppointmentId) ?? null
      : null) ??
    prep.next_appointment ??
    null;

  const upcomingOthers = appointments.filter(
    (a) =>
      a.status === 'upcoming' &&
      a.appointment_date >= prep.reference_date &&
      a.id !== activeAppt?.id
  );
  const pastVisits = appointments.filter(
    (a) => a.appointment_date < prep.reference_date && a.id !== activeAppt?.id
  );
  const appointmentSaving = createAppointment.isPending || updateAppointment.isPending;

  const activeDaysUntil = activeAppt
    ? Math.round(
        (Date.parse(`${activeAppt.appointment_date}T00:00:00Z`) -
          Date.parse(`${prep.reference_date}T00:00:00Z`)) /
          86_400_000
      )
    : (prep.days_until_next_visit ?? prep.days_until_visit);

  const activeFormMode =
    formMode?.mode === 'edit' && !appointments.some((a) => a.id === formMode.appointment.id)
      ? null
      : formMode;

  function openCreateAppointment() {
    setFormMode({ mode: 'create' });
    setApptTitle('');
    setApptDate(prep.followup_date);
    setApptLocation('');
    setApptNotes('');
    setApptFasting(false);
  }

  function openEditAppointment(appt: AppointmentOut) {
    setFormMode({ mode: 'edit', appointment: appt });
    setApptTitle(appt.title);
    setApptDate(appt.appointment_date);
    setApptLocation(appt.location);
    setApptNotes(appt.notes);
    setApptFasting(appt.fasting_required);
  }

  function handleSaveAppointment(e: FormEvent) {
    e.preventDefault();
    const title = apptTitle.trim();
    if (!title || !apptDate) return;
    if (activeFormMode?.mode === 'edit') {
      updateAppointment.mutate(
        {
          id: activeFormMode.appointment.id,
          payload: {
            title,
            appointment_date: apptDate,
            location: apptLocation.trim(),
            notes: apptNotes.trim(),
            fasting_required: apptFasting,
          },
        },
        {
          onSuccess: () => {
            setFormMode(null);
            notify('Visit updated.');
          },
        }
      );
    } else if (activeFormMode?.mode === 'create') {
      createAppointment.mutate(
        {
          title,
          appointment_date: apptDate,
          location: apptLocation.trim(),
          notes: apptNotes.trim(),
          fasting_required: apptFasting,
        },
        {
          onSuccess: (created) => {
            setFormMode(null);
            onSelectAppointment(created.id);
            notify('New visit added.');
          },
        }
      );
    }
  }

  function handleDeleteAppointment(appt: AppointmentOut) {
    deleteAppointment.mutate(appt.id, {
      onSuccess: () => {
        if (formMode?.mode === 'edit' && formMode.appointment.id === appt.id) {
          setFormMode(null);
        }
        if (selectedAppointmentId === appt.id) {
          onSelectAppointment(null);
        }
        notify(`Removed “${appt.title}”.`, 'success', {
          label: 'Undo',
          onClick: () => {
            createAppointment.mutate(
              {
                title: appt.title,
                appointment_date: appt.appointment_date,
                location: appt.location,
                notes: appt.notes,
                fasting_required: appt.fasting_required,
              },
              {
                onSuccess: (restored) => {
                  onSelectAppointment(restored.id);
                  notify(`Restored “${restored.title}”.`);
                },
              }
            );
          },
        });
      },
    });
  }

  return (
    <>
      <header className="print-card space-y-5 rounded-3xl border border-teal-brand/20 bg-mint-tint p-5 sm:p-7">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0">
            <p className="inline-flex flex-wrap items-center gap-1.5 text-sm font-semibold text-teal-brand">
              <CalendarCheck className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>
                Maya Example ·{' '}
                {activeAppt?.location
                  ? `${activeAppt.location}`
                  : activeDaysUntil < 0
                    ? 'Past visit'
                    : 'Upcoming visit'}
              </span>
            </p>
            <h1 className="mt-1.5 text-3xl font-bold tracking-tight text-ink">
              {activeAppt?.title ?? 'Visit Prep'}
            </h1>
            <p className="tabular-nums mt-2 text-base text-ink/85">
              <strong className="font-semibold text-ink">
                {formatClinicalDate(activeAppt?.appointment_date ?? prep.followup_date)} ·{' '}
                {formatCountdownAway(activeDaysUntil)}
              </strong>{' '}
              (from {formatClinicalDate(prep.reference_date)}). {prep.fasting_note}
            </p>
            {activeAppt?.notes ? (
              <p className="mt-1.5 text-sm leading-relaxed text-ink/80">{activeAppt.notes}</p>
            ) : null}
            <div className="mt-3 flex flex-wrap items-center gap-2">
              {activeAppt?.source_type === 'document' ? (
                <ProvenanceBadge
                  lane="medical_record"
                  docId={activeAppt.source_doc_id}
                  docTitle={activeAppt.source_doc_title ?? 'Outpatient visit note'}
                  docDate={activeAppt.source_doc_date ?? '2026-11-10'}
                />
              ) : activeAppt?.source_type === 'my_history' ? (
                <ProvenanceBadge lane="my_history" labelOverride="My History" />
              ) : null}
              {activeAppt?.original_doc_date &&
              activeAppt.appointment_date !== activeAppt.original_doc_date ? (
                <span className="inline-flex items-center rounded-full border border-history-ink/20 bg-history-soft px-3 py-1 text-xs font-medium text-history-ink">
                  Rescheduled in My History · Clinic note recorded{' '}
                  {formatClinicalDate(activeAppt.original_doc_date)}
                </span>
              ) : null}
            </div>
          </div>

          <div className="no-print flex flex-wrap items-center gap-2 sm:shrink-0 sm:justify-end">
            {activeAppt ? (
              <button
                type="button"
                onClick={() => openEditAppointment(activeAppt)}
                className="pressable inline-flex min-h-11 items-center justify-center gap-1.5 rounded-xl border border-teal-brand/30 bg-paper-surface px-4 py-2 text-sm font-semibold text-teal-brand hover:bg-white"
              >
                <Pencil className="h-4 w-4" aria-hidden="true" />
                Reschedule
              </button>
            ) : null}
            {activeAppt?.source_type === 'my_history' ? (
              <button
                type="button"
                disabled={deleteAppointment.isPending}
                onClick={() => handleDeleteAppointment(activeAppt)}
                aria-label={`Remove ${activeAppt.title}`}
                className="pressable inline-flex min-h-11 items-center justify-center gap-1.5 rounded-xl border border-urgent-ink/25 bg-paper-surface px-3.5 py-2 text-sm font-semibold text-urgent-ink hover:bg-urgent-soft disabled:opacity-50"
              >
                <Trash2 className="h-4 w-4" aria-hidden="true" />
                Remove
              </button>
            ) : null}
            <button
              type="button"
              onClick={openCreateAppointment}
              className="pressable inline-flex min-h-11 items-center justify-center gap-1.5 rounded-xl border border-teal-brand/30 bg-paper-surface px-4 py-2 text-sm font-semibold text-teal-brand hover:bg-white"
            >
              <CalendarPlus className="h-4 w-4" aria-hidden="true" />
              Add visit
            </button>
            <button
              type="button"
              onClick={() => window.print()}
              className="pressable inline-flex min-h-11 items-center justify-center gap-2 rounded-xl bg-teal-brand px-4 py-2.5 text-sm font-semibold text-white hover:bg-teal-brand-hover"
            >
              <Printer className="h-4 w-4" aria-hidden="true" />
              Print this visit
            </button>
          </div>
        </div>

        {activeFormMode ? (
          <form
            onSubmit={handleSaveAppointment}
            className="no-print space-y-4 rounded-2xl border border-teal-brand/25 bg-paper-surface p-4 sm:p-5"
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 className="text-lg font-semibold text-ink">
                  {activeFormMode.mode === 'edit' ? 'Reschedule visit' : 'Add upcoming visit'}
                </h2>
                {activeFormMode.mode === 'edit' &&
                activeFormMode.appointment.source_type === 'document' ? (
                  <p className="mt-1 text-xs text-muted">
                    Your original clinic-recorded date (
                    {formatClinicalDate(
                      activeFormMode.appointment.original_doc_date ??
                        activeFormMode.appointment.appointment_date
                    )}
                    ) will stay saved for reference.
                  </p>
                ) : null}
              </div>
              <button
                type="button"
                onClick={() => setFormMode(null)}
                aria-label="Close visit form"
                className="pressable inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-border-soft bg-paper text-muted hover:text-ink"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <label htmlFor="appt-title" className="mb-1 block text-sm font-medium text-ink">
                  Visit title
                </label>
                <input
                  id="appt-title"
                  type="text"
                  required
                  value={apptTitle}
                  onChange={(e) => setApptTitle(e.target.value)}
                  placeholder="e.g. Eye screening follow-up"
                  className="min-h-12 w-full rounded-xl border border-border-soft bg-paper px-3.5 py-2 text-base text-ink placeholder:text-muted"
                />
              </div>

              <div>
                <label htmlFor="appt-date" className="mb-1 block text-sm font-medium text-ink">
                  Date
                </label>
                <input
                  id="appt-date"
                  type="date"
                  required
                  value={apptDate}
                  onChange={(e) => setApptDate(e.target.value)}
                  className="tabular-nums min-h-12 w-full rounded-xl border border-border-soft bg-paper px-3.5 py-2 text-base text-ink"
                />
              </div>

              <div>
                <label htmlFor="appt-location" className="mb-1 block text-sm font-medium text-ink">
                  Clinic or location
                </label>
                <input
                  id="appt-location"
                  type="text"
                  value={apptLocation}
                  onChange={(e) => setApptLocation(e.target.value)}
                  placeholder="e.g. Sample Valley Clinic"
                  className="min-h-12 w-full rounded-xl border border-border-soft bg-paper px-3.5 py-2 text-base text-ink placeholder:text-muted"
                />
              </div>

              <div className="sm:col-span-2">
                <label htmlFor="appt-notes" className="mb-1 block text-sm font-medium text-ink">
                  Notes
                </label>
                <textarea
                  id="appt-notes"
                  rows={2}
                  value={apptNotes}
                  onChange={(e) => setApptNotes(e.target.value)}
                  placeholder="e.g. Bring previous reports or medicine strips"
                  className="w-full rounded-xl border border-border-soft bg-paper px-3.5 py-2 text-base text-ink placeholder:text-muted"
                />
              </div>
            </div>

            <label className="flex min-h-11 cursor-pointer items-center gap-2.5 text-sm font-medium text-ink">
              <input
                type="checkbox"
                checked={apptFasting}
                onChange={(e) => setApptFasting(e.target.checked)}
                className="h-5 w-5 rounded border-border-soft accent-teal-brand"
              />
              Fasting blood test required (8 hours, water allowed)
            </label>

            <div className="flex flex-wrap justify-end gap-2">
              <button
                type="button"
                onClick={() => setFormMode(null)}
                className="pressable min-h-11 rounded-xl border border-border-soft bg-paper px-4 py-2 text-sm font-medium text-ink hover:bg-mint-tint"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={appointmentSaving || !apptTitle.trim() || !apptDate}
                className="pressable inline-flex min-h-11 items-center gap-1.5 rounded-xl bg-teal-brand px-5 py-2 text-sm font-semibold text-white hover:bg-teal-brand-hover disabled:opacity-50"
              >
                <Save className="h-4 w-4" aria-hidden="true" />
                {appointmentSaving
                  ? 'Saving…'
                  : activeFormMode.mode === 'edit'
                    ? 'Save visit'
                    : 'Add visit'}
              </button>
            </div>
          </form>
        ) : null}
      </header>

      {upcomingOthers.length > 0 ? (
        <section
          aria-labelledby="other-visits-heading"
          className="no-print space-y-3 rounded-2xl border border-border-soft bg-paper-surface p-5"
        >
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 id="other-visits-heading" className="text-lg font-semibold text-ink">
              Other upcoming visits ({upcomingOthers.length})
            </h2>
            <p className="text-xs text-muted">Tap a visit to view or print its checklist &amp; questions</p>
          </div>
          <ul className="space-y-3">
            {upcomingOthers.map((appt) => (
              <li
                key={appt.id}
                className="flex flex-col gap-3 rounded-2xl border border-border-soft bg-paper p-4 sm:flex-row sm:items-center sm:justify-between"
              >
                <button
                  type="button"
                  onClick={() => onSelectAppointment(appt.id)}
                  className="min-w-0 flex-1 space-y-1 text-left"
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="tabular-nums text-sm font-semibold text-teal-brand">
                      {formatClinicalDate(appt.appointment_date)}
                    </span>
                    {appt.fasting_required ? (
                      <span className="rounded-full bg-mint-tint px-2.5 py-0.5 text-xs font-medium text-teal-brand">
                        Fasting
                      </span>
                    ) : null}
                    {appt.source_type === 'document' ? (
                      <ProvenanceBadge
                        lane="medical_record"
                        docId={appt.source_doc_id}
                        docTitle={appt.source_doc_title ?? 'Outpatient visit note'}
                        docDate={appt.source_doc_date ?? '2026-11-10'}
                        compact
                      />
                    ) : (
                      <ProvenanceBadge lane="my_history" labelOverride="My History" compact />
                    )}
                  </div>
                  <p className="text-base font-semibold text-ink hover:text-teal-brand">
                    {appt.title}
                  </p>
                  {appt.location ? (
                    <p className="inline-flex items-center gap-1 text-sm text-muted">
                      <MapPin className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                      {appt.location}
                    </p>
                  ) : null}
                  {appt.original_doc_date && appt.appointment_date !== appt.original_doc_date ? (
                    <p className="text-xs text-muted">
                      Originally {formatClinicalDate(appt.original_doc_date)} in clinic note
                    </p>
                  ) : null}
                </button>

                <div className="flex shrink-0 flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => onSelectAppointment(appt.id)}
                    className="pressable inline-flex min-h-10 items-center rounded-xl border border-teal-brand/25 bg-mint-tint px-3 py-1.5 text-sm font-medium text-teal-brand hover:bg-teal-brand/10"
                  >
                    Open prep
                  </button>
                  <button
                    type="button"
                    onClick={() => openEditAppointment(appt)}
                    className="pressable inline-flex min-h-10 items-center gap-1.5 rounded-xl border border-border-soft bg-paper-surface px-3.5 py-1.5 text-sm font-medium text-ink hover:bg-mint-tint"
                  >
                    <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                    Reschedule
                  </button>
                  {appt.source_type === 'my_history' ? (
                    <button
                      type="button"
                      disabled={deleteAppointment.isPending}
                      onClick={() => handleDeleteAppointment(appt)}
                      aria-label={`Remove ${appt.title}`}
                      className="pressable inline-flex h-10 w-10 items-center justify-center rounded-xl border border-border-soft bg-paper-surface text-muted hover:bg-urgent-soft hover:text-urgent-ink disabled:opacity-50"
                    >
                      <Trash2 className="h-4 w-4" aria-hidden="true" />
                    </button>
                  ) : null}
                </div>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {pastVisits.length > 0 ? (
        <section className="no-print rounded-2xl border border-border-soft bg-paper-surface px-4 py-3">
          <button
            type="button"
            aria-expanded={showPastVisits}
            onClick={() => setShowPastVisits((prev) => !prev)}
            className="pressable flex min-h-10 w-full items-center justify-between text-left text-sm font-medium text-muted hover:text-ink"
          >
            <span>Past visits ({pastVisits.length})</span>
            {showPastVisits ? (
              <ChevronUp className="h-4 w-4 shrink-0" aria-hidden="true" />
            ) : (
              <ChevronDown className="h-4 w-4 shrink-0" aria-hidden="true" />
            )}
          </button>
          {showPastVisits ? (
            <ul className="mt-2 divide-y divide-border-soft/70 border-t border-border-soft/70">
              {pastVisits.map((appt) => (
                <li key={appt.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-ink/80">{appt.title}</p>
                    <p className="tabular-nums text-xs text-muted">
                      {formatClinicalDate(appt.appointment_date)}
                      {appt.location ? ` · ${appt.location}` : ''}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => onSelectAppointment(appt.id)}
                      className="pressable min-h-9 rounded-lg border border-border-soft px-2.5 text-xs font-medium text-muted hover:text-ink"
                    >
                      View
                    </button>
                    {appt.source_type === 'my_history' ? (
                      <button
                        type="button"
                        onClick={() => handleDeleteAppointment(appt)}
                        aria-label={`Remove ${appt.title}`}
                        className="pressable inline-flex h-9 w-9 items-center justify-center rounded-lg border border-border-soft text-muted hover:bg-urgent-soft hover:text-urgent-ink"
                      >
                        <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      </button>
                    ) : null}
                  </div>
                </li>
              ))}
            </ul>
          ) : null}
        </section>
      ) : null}
    </>
  );
}
