import { useLayoutEffect, useRef, useState, type FormEvent } from 'react';
import { Link } from '@tanstack/react-router';
import {
  Activity,
  CalendarCheck,
  CalendarPlus,
  ChevronDown,
  ChevronUp,
  HelpCircle,
  MapPin,
  Pencil,
  Pill,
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
import type { AppointmentOut, AppointmentStatus, PrepResponse } from '@/api/types';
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
  const [carryOverFromId, setCarryOverFromId] = useState<number | null>(null);
  const [showPastVisits, setShowPastVisits] = useState(false);
  const [outcomeEditingId, setOutcomeEditingId] = useState<number | null>(null);
  const [outcomeStatus, setOutcomeStatus] = useState<AppointmentStatus>('completed');
  const [outcomeNotes, setOutcomeNotes] = useState('');
  const [pendingRemoveAppt, setPendingRemoveAppt] = useState<AppointmentOut | null>(null);

  const removeDialog = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const dialog = removeDialog.current;
    if (!dialog || !pendingRemoveAppt) return;
    const opener = document.activeElement;
    dialog.showModal();
    return () => {
      dialog.close();
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus();
    };
  }, [pendingRemoveAppt]);

  const appointments = prep.appointments ?? [];
  const isPastAppt = (a: AppointmentOut) =>
    a.appointment_date < prep.reference_date || a.status !== 'upcoming';

  const activeAppt =
    prep.selected_appointment ??
    (selectedAppointmentId !== null
      ? appointments.find((a) => a.id === selectedAppointmentId) ?? null
      : null) ??
    prep.next_appointment ??
    null;

  const activeIsPast = Boolean(activeAppt && isPastAppt(activeAppt));
  const upcomingOthers = appointments.filter(
    (a) => !isPastAppt(a) && a.id !== activeAppt?.id
  );
  const pastVisits = appointments.filter((a) => isPastAppt(a) && a.id !== activeAppt?.id);
  const pastVisitsExpanded = showPastVisits || !prep.next_appointment;
  const appointmentSaving = createAppointment.isPending || updateAppointment.isPending;

  const statusBadge = (status: AppointmentStatus) => {
    if (status === 'completed') {
      return { label: 'Attended', className: 'bg-mint-tint text-teal-brand' };
    }
    if (status === 'missed') {
      return { label: 'Missed', className: 'bg-amber-soft text-amber-ink' };
    }
    if (status === 'cancelled') {
      return { label: 'Cancelled', className: 'bg-paper text-muted border border-border-soft' };
    }
    return { label: 'Not recorded yet', className: 'bg-amber-soft/80 text-amber-ink' };
  };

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
    setOutcomeEditingId(null);
    setCarryOverFromId(null);
    setFormMode({ mode: 'create' });
    setApptTitle('');
    setApptDate(prep.next_appointment ? prep.followup_date : prep.reference_date);
    setApptLocation('');
    setApptNotes('');
    setApptFasting(false);
  }

  function openRescheduleMissed(appt: AppointmentOut) {
    setOutcomeEditingId(null);
    setCarryOverFromId(appt.id);
    setFormMode({ mode: 'create' });
    setApptTitle(appt.title);
    setApptDate(prep.reference_date);
    setApptLocation(appt.location);
    setApptNotes(appt.notes);
    setApptFasting(appt.fasting_required);
  }

  function openOutcomeEditor(appt: AppointmentOut) {
    setFormMode(null);
    setOutcomeEditingId(appt.id);
    setOutcomeStatus(appt.status);
    setOutcomeNotes(appt.outcome_notes ?? '');
  }

  function handleSaveOutcome(e: FormEvent, appt: AppointmentOut) {
    e.preventDefault();
    updateAppointment.mutate(
      {
        id: appt.id,
        payload: {
          status: outcomeStatus,
          outcome_notes: outcomeNotes.trim(),
        },
      },
      {
        onSuccess: () => {
          setOutcomeEditingId(null);
          notify('Saved visit outcome.');
        },
      }
    );
  }

  const unansweredCount = prep.questions.filter((q) => !q.is_checked).length;

  function openEditAppointment(appt: AppointmentOut) {
    setOutcomeEditingId(null);
    setCarryOverFromId(null);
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
      const carriedId = carryOverFromId;
      createAppointment.mutate(
        {
          title,
          appointment_date: apptDate,
          location: apptLocation.trim(),
          notes: apptNotes.trim(),
          fasting_required: apptFasting,
          carry_over_from_appointment_id: carriedId,
        },
        {
          onSuccess: (created) => {
            setFormMode(null);
            setCarryOverFromId(null);
            onSelectAppointment(created.id);
            notify(
              carriedId
                ? 'Replacement appointment scheduled with your unanswered questions.'
                : 'New visit added.'
            );
          },
        }
      );
    }
  }

  function confirmDeleteAppointment(
    appt: AppointmentOut,
    questionAction: 'keep' | 'return' | 'delete',
    returnToAppointmentId?: number | null
  ) {
    deleteAppointment.mutate(
      { id: appt.id, questionAction, returnToAppointmentId },
      {
        onSuccess: (res) => {
          setPendingRemoveAppt(null);
          if (formMode?.mode === 'edit' && formMode.appointment.id === appt.id) {
            setFormMode(null);
          }
          if (selectedAppointmentId === appt.id) {
            onSelectAppointment(null);
          }
          const preserved = res.preserved_questions ?? 0;
          if (questionAction === 'keep' && preserved > 0) {
            const target = res.target_appointment_id
              ? appointments.find((a) => a.id === res.target_appointment_id)
              : null;
            notify(
              target
                ? `Removed “${appt.title}” — kept ${preserved} ${preserved === 1 ? 'question' : 'questions'} for ${target.title}.`
                : `Removed “${appt.title}” — saved ${preserved} ${preserved === 1 ? 'question' : 'questions'} for your next visit.`
            );
            return;
          }
          if (questionAction === 'return' && preserved > 0) {
            const target = res.target_appointment_id
              ? appointments.find((a) => a.id === res.target_appointment_id)
              : null;
            notify(
              target
                ? `Removed “${appt.title}” — returned ${preserved} ${preserved === 1 ? 'question' : 'questions'} to ${target.title}.`
                : `Removed “${appt.title}” — kept ${preserved} ${preserved === 1 ? 'question' : 'questions'}.`
            );
            return;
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
      }
    );
  }

  function handleDeleteAppointment(appt: AppointmentOut) {
    const qCount = Math.max(
      appt.unanswered_question_count ?? 0,
      appt.id === activeAppt?.id ? unansweredCount : 0
    );
    if (qCount > 0) {
      setPendingRemoveAppt(appt);
      return;
    }
    confirmDeleteAppointment(appt, 'keep');
  }

  const pendingRemoveCount = pendingRemoveAppt
    ? Math.max(
        pendingRemoveAppt.unanswered_question_count ?? 0,
        pendingRemoveAppt.id === activeAppt?.id ? unansweredCount : 0
      )
    : 0;
  const returnTargetAppt = pendingRemoveAppt
    ? appointments.find((a) => a.id !== pendingRemoveAppt.id && a.source_type === 'document') ??
      appointments.find((a) => a.id !== pendingRemoveAppt.id && isPastAppt(a)) ??
      null
    : null;

  return (
    <>
      <header className="print-card space-y-5 rounded-3xl border border-teal-brand/20 bg-mint-tint p-5 sm:p-7">
        <div className="flex flex-col gap-4">
          <div className="min-w-0">
            <p className="inline-flex flex-wrap items-center gap-1.5 text-sm font-semibold text-teal-brand">
              <CalendarCheck className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>
                Maya Example ·{' '}
                {!activeAppt
                  ? 'Visit Prep'
                  : activeAppt.location
                    ? `${activeAppt.location}`
                    : activeIsPast
                      ? 'Past visit'
                      : 'Upcoming visit'}
              </span>
            </p>
            <h1 className="mt-1.5 text-3xl font-bold tracking-tight text-ink">
              {activeAppt?.title ?? 'No upcoming appointment scheduled'}
            </h1>
            {activeAppt ? (
              <p className="tabular-nums mt-2 text-base text-ink/85">
                <strong className="font-semibold text-ink">
                  {formatClinicalDate(activeAppt.appointment_date)} ·{' '}
                  {formatCountdownAway(activeDaysUntil)}
                </strong>{' '}
                (from {formatClinicalDate(prep.reference_date)}). {prep.fasting_note}
              </p>
            ) : (
              <p className="mt-2 text-base text-ink/85">
                All scheduled appointment dates have passed as of{' '}
                {formatClinicalDate(prep.reference_date)}. Add your next visit, or open a past
                visit below to record what happened.
              </p>
            )}
            {activeAppt?.notes ? (
              <p className="mt-1.5 text-sm leading-relaxed text-ink/80">
                {activeIsPast ? (
                  <strong className="font-semibold text-ink">Before the visit: </strong>
                ) : null}
                {activeAppt.notes}
              </p>
            ) : null}
            {activeAppt?.outcome_notes ? (
              <div className="mt-2.5 rounded-xl border border-history-ink/20 bg-history-soft px-3.5 py-2.5 text-sm leading-relaxed text-ink">
                <p className="text-xs font-semibold text-history-ink">
                  What happened (My History)
                </p>
                <p className="mt-0.5 text-ink/90">{activeAppt.outcome_notes}</p>
              </div>
            ) : null}
            {activeAppt ? (
              <div className="mt-3 flex flex-wrap items-center gap-2">
                {activeIsPast ? (
                  <span
                    className={`inline-flex items-center rounded-full px-3 py-1 text-xs font-semibold ${statusBadge(activeAppt.status).className}`}
                  >
                    {statusBadge(activeAppt.status).label}
                  </span>
                ) : null}
                {activeAppt.source_type === 'document' ? (
                  <ProvenanceBadge
                    lane="medical_record"
                    docId={activeAppt.source_doc_id}
                    docTitle={activeAppt.source_doc_title ?? 'Outpatient visit note'}
                    docDate={activeAppt.source_doc_date ?? '2026-11-10'}
                  />
                ) : (
                  <ProvenanceBadge lane="my_history" labelOverride="My History" />
                )}
                {activeAppt.original_doc_date &&
                activeAppt.appointment_date !== activeAppt.original_doc_date ? (
                  <span className="inline-flex items-center rounded-full border border-history-ink/20 bg-history-soft px-3 py-1 text-xs font-medium text-history-ink">
                    Rescheduled in My History · Clinic note recorded{' '}
                    {formatClinicalDate(activeAppt.original_doc_date)}
                  </span>
                ) : null}
              </div>
            ) : null}
          </div>

          <div className="no-print flex flex-wrap items-center gap-2 border-t border-teal-brand/15 pt-4">
            {activeAppt && activeIsPast ? (
              <button
                type="button"
                onClick={() => openOutcomeEditor(activeAppt)}
                className="pressable inline-flex min-h-11 items-center justify-center gap-1.5 rounded-xl bg-teal-brand px-4 py-2 text-sm font-semibold text-white hover:bg-teal-brand-hover"
              >
                <Pencil className="h-4 w-4" aria-hidden="true" />
                Record what happened
              </button>
            ) : activeAppt ? (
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
            {activeAppt && activeIsPast ? (
              <button
                type="button"
                onClick={() => onSelectAppointment(null)}
                className="pressable inline-flex min-h-11 items-center justify-center rounded-xl border border-border-soft bg-paper-surface px-3.5 py-2 text-sm font-medium text-ink hover:bg-white"
              >
                Back to current
              </button>
            ) : null}
            <button
              type="button"
              onClick={openCreateAppointment}
              className={`pressable inline-flex min-h-11 items-center justify-center gap-1.5 rounded-xl px-4 py-2 text-sm font-semibold ${
                activeAppt
                  ? 'border border-teal-brand/30 bg-paper-surface text-teal-brand hover:bg-white'
                  : 'bg-teal-brand text-white hover:bg-teal-brand-hover'
              }`}
            >
              <CalendarPlus className="h-4 w-4" aria-hidden="true" />
              {activeAppt ? 'Add visit' : 'Add next appointment'}
            </button>
            {activeAppt ? (
              <button
                type="button"
                onClick={() => window.print()}
                className={`pressable inline-flex min-h-11 items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold ${
                  activeIsPast
                    ? 'border border-teal-brand/30 bg-paper-surface text-teal-brand hover:bg-white'
                    : 'bg-teal-brand text-white hover:bg-teal-brand-hover'
                }`}
              >
                <Printer className="h-4 w-4" aria-hidden="true" />
                Print this visit
              </button>
            ) : null}
          </div>
        </div>

        {activeAppt && (activeAppt.status === 'missed' || activeAppt.status === 'cancelled') ? (
          <div className="no-print flex flex-col gap-3 rounded-2xl border border-amber-notice/35 bg-amber-soft/80 p-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="space-y-1">
              <p className="text-base font-semibold text-ink">
                {activeAppt.status === 'missed'
                  ? 'You missed this appointment.'
                  : 'This appointment was cancelled.'}
              </p>
              <p className="text-sm text-ink/85">
                You can schedule a replacement appointment and keep your unanswered questions
                {unansweredCount > 0 ? ` (${unansweredCount} unanswered).` : '.'}
              </p>
            </div>
            <button
              type="button"
              onClick={() => openRescheduleMissed(activeAppt)}
              className="pressable inline-flex min-h-11 shrink-0 items-center justify-center gap-1.5 rounded-xl bg-teal-brand px-4 py-2 text-sm font-semibold text-white hover:bg-teal-brand-hover"
            >
              <CalendarPlus className="h-4 w-4" aria-hidden="true" />
              Reschedule appointment
            </button>
          </div>
        ) : null}

        {activeAppt && activeAppt.status === 'completed' ? (
          <div className="no-print space-y-2.5 rounded-2xl border border-teal-brand/20 bg-paper-surface p-4">
            <p className="text-xs font-semibold text-teal-brand">Next steps after this visit</p>
            <div className="flex flex-wrap gap-2">
              <Link
                to="/history"
                search={{ tab: 'history', filter: 'strips', add: true }}
                className="pressable inline-flex min-h-10 items-center gap-1.5 rounded-xl border border-border-soft bg-paper px-3 py-1.5 text-sm font-medium text-ink hover:bg-mint-tint"
              >
                <Pill className="h-4 w-4 text-teal-brand" aria-hidden="true" />
                Add / update medicine
              </Link>
              <Link
                to="/history"
                search={{ tab: 'history', filter: 'bp', add: true }}
                className="pressable inline-flex min-h-10 items-center gap-1.5 rounded-xl border border-border-soft bg-paper px-3 py-1.5 text-sm font-medium text-ink hover:bg-mint-tint"
              >
                <Activity className="h-4 w-4 text-teal-brand" aria-hidden="true" />
                Record blood pressure
              </Link>
              <button
                type="button"
                onClick={openCreateAppointment}
                className="pressable inline-flex min-h-10 items-center gap-1.5 rounded-xl border border-teal-brand/25 bg-mint-tint px-3 py-1.5 text-sm font-medium text-teal-brand hover:bg-teal-brand/10"
              >
                <CalendarPlus className="h-4 w-4" aria-hidden="true" />
                Add follow-up visit
              </button>
              {unansweredCount > 0 ? (
                <button
                  type="button"
                  onClick={() =>
                    document
                      .getElementById('questions-heading')
                      ?.scrollIntoView({ behavior: 'smooth', block: 'start' })
                  }
                  className="pressable inline-flex min-h-10 items-center gap-1.5 rounded-xl border border-amber-notice/30 bg-amber-soft/75 px-3 py-1.5 text-sm font-medium text-amber-ink hover:bg-amber-soft"
                >
                  <HelpCircle className="h-4 w-4" aria-hidden="true" />
                  Review unanswered questions ({unansweredCount})
                </button>
              ) : null}
            </div>
          </div>
        ) : null}

        {activeAppt && outcomeEditingId === activeAppt.id ? (
          <form
            onSubmit={(e) => handleSaveOutcome(e, activeAppt)}
            className="no-print space-y-3 rounded-2xl border border-teal-brand/25 bg-paper-surface p-4 sm:p-5"
          >
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-base font-semibold text-ink">
                Record what happened at this visit
              </h2>
              <button
                type="button"
                onClick={() => setOutcomeEditingId(null)}
                aria-label="Close outcome form"
                className="pressable inline-flex h-9 w-9 items-center justify-center rounded-lg border border-border-soft bg-paper text-muted hover:text-ink"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
            <div className="flex flex-wrap gap-2">
              {(
                [
                  { value: 'upcoming', label: 'Not recorded yet' },
                  { value: 'completed', label: 'Attended' },
                  { value: 'missed', label: 'Missed (did not go)' },
                  { value: 'cancelled', label: 'Cancelled' },
                ] as { value: AppointmentStatus; label: string }[]
              ).map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  aria-pressed={outcomeStatus === opt.value}
                  onClick={() => setOutcomeStatus(opt.value)}
                  className={`pressable min-h-10 rounded-xl border px-3.5 py-1.5 text-sm font-medium ${
                    outcomeStatus === opt.value
                      ? 'border-teal-brand bg-mint-tint text-teal-brand'
                      : 'border-border-soft bg-paper text-muted hover:text-ink'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
            <div>
              <label htmlFor="visit-outcome-notes" className="mb-1 block text-sm font-medium text-ink">
                What happened / notes
              </label>
              <textarea
                id="visit-outcome-notes"
                rows={3}
                value={outcomeNotes}
                onChange={(e) => setOutcomeNotes(e.target.value)}
                placeholder="e.g. Dr. confirmed my dose, or I plan to rebook next week…"
                className="w-full rounded-xl border border-border-soft bg-paper px-3.5 py-2 text-base text-ink placeholder:text-muted"
              />
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setOutcomeEditingId(null)}
                className="pressable min-h-10 rounded-xl border border-border-soft bg-paper px-4 py-1.5 text-sm font-medium text-ink"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={updateAppointment.isPending}
                className="pressable inline-flex min-h-10 items-center gap-1.5 rounded-xl bg-teal-brand px-4 py-1.5 text-sm font-semibold text-white hover:bg-teal-brand-hover disabled:opacity-50"
              >
                <Save className="h-4 w-4" aria-hidden="true" />
                Save visit note
              </button>
            </div>
          </form>
        ) : null}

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
            aria-expanded={pastVisitsExpanded}
            onClick={() => setShowPastVisits((prev) => !prev)}
            className="pressable flex min-h-10 w-full items-center justify-between text-left text-sm font-medium text-muted hover:text-ink"
          >
            <span>Past visits ({pastVisits.length})</span>
            {pastVisitsExpanded ? (
              <ChevronUp className="h-4 w-4 shrink-0" aria-hidden="true" />
            ) : (
              <ChevronDown className="h-4 w-4 shrink-0" aria-hidden="true" />
            )}
          </button>
          {pastVisitsExpanded ? (
            <ul className="mt-2 divide-y divide-border-soft/70 border-t border-border-soft/70">
              {pastVisits.map((appt) => {
                const badge = statusBadge(appt.status);
                return (
                  <li
                    key={appt.id}
                    className="flex flex-wrap items-center justify-between gap-2 py-2.5"
                  >
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="text-sm font-medium text-ink/85">{appt.title}</p>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${badge.className}`}
                        >
                          {badge.label}
                        </span>
                      </div>
                      <p className="tabular-nums text-xs text-muted">
                        {formatClinicalDate(appt.appointment_date)}
                        {appt.location ? ` · ${appt.location}` : ''}
                      </p>
                      {appt.outcome_notes ? (
                        <p className="mt-0.5 line-clamp-1 text-xs text-history-ink">
                          Outcome: {appt.outcome_notes}
                        </p>
                      ) : null}
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          onSelectAppointment(appt.id);
                          openOutcomeEditor(appt);
                        }}
                        className="pressable min-h-9 rounded-lg border border-border-soft px-2.5 text-xs font-medium text-teal-brand hover:bg-mint-tint"
                      >
                        Record / View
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
                );
              })}
            </ul>
          ) : null}
        </section>
      ) : null}

      {pendingRemoveAppt ? (
        <dialog
          ref={removeDialog}
          aria-labelledby="remove-appt-title"
          className="no-print m-auto max-h-[90dvh] w-[calc(100%-2rem)] max-w-md overflow-y-auto rounded-3xl bg-paper-surface text-ink shadow-xl backdrop:bg-ink/40"
          onCancel={() => setPendingRemoveAppt(null)}
          onClick={(event) => {
            if (event.target === event.currentTarget) setPendingRemoveAppt(null);
          }}
        >
          <div className="space-y-4 border border-border-soft p-6 [overflow-wrap:anywhere]">
            <div className="space-y-1.5">
              <h2 id="remove-appt-title" className="text-lg font-semibold text-ink">
                Keep your saved questions?
              </h2>
              <p className="text-sm leading-relaxed text-ink/85">
                <strong className="font-semibold text-ink">{pendingRemoveAppt.title}</strong> has{' '}
                {pendingRemoveCount} unanswered{' '}
                {pendingRemoveCount === 1 ? 'question' : 'questions'}. Removing this date will not
                lose them unless you choose to delete them too.
              </p>
            </div>
            <div className="flex flex-col gap-2">
              <button
                type="button"
                disabled={deleteAppointment.isPending}
                onClick={() => confirmDeleteAppointment(pendingRemoveAppt, 'keep')}
                className="pressable min-h-11 w-full rounded-xl bg-teal-brand px-4 py-2 text-sm font-semibold text-white hover:bg-teal-brand-hover disabled:opacity-50"
              >
                Keep for next visit
              </button>
              {returnTargetAppt ? (
                <button
                  type="button"
                  disabled={deleteAppointment.isPending}
                  onClick={() =>
                    confirmDeleteAppointment(pendingRemoveAppt, 'return', returnTargetAppt.id)
                  }
                  className="pressable min-h-11 w-full rounded-xl border border-teal-brand/30 bg-mint-tint px-4 py-2 text-sm font-semibold text-teal-brand hover:bg-teal-brand/10 disabled:opacity-50"
                >
                  Return to {returnTargetAppt.title} (
                  {formatClinicalDate(returnTargetAppt.appointment_date)})
                </button>
              ) : null}
              <button
                type="button"
                disabled={deleteAppointment.isPending}
                onClick={() => confirmDeleteAppointment(pendingRemoveAppt, 'delete')}
                className="pressable min-h-11 w-full rounded-xl border border-urgent-ink/25 bg-paper px-4 py-2 text-sm font-medium text-urgent-ink hover:bg-urgent-soft disabled:opacity-50"
              >
                Delete questions too
              </button>
              <button
                type="button"
                onClick={() => setPendingRemoveAppt(null)}
                className="pressable min-h-10 w-full rounded-xl px-4 py-2 text-sm font-medium text-muted hover:text-ink"
              >
                Cancel
              </button>
            </div>
          </div>
        </dialog>
      ) : null}
    </>
  );
}
