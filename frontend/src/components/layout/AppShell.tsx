import { useEffect, useState, type ReactNode } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useRouterState } from '@tanstack/react-router';
import {
  AlertTriangle,
  CalendarCheck,
  ChevronRight,
  FileText,
  HeartPulse,
  Info,
  MessageCircleQuestion,
  Pill,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  WifiOff,
  X,
} from 'lucide-react';
import { getOllamaStatusLabel, isOllamaReady } from '@/api/aiHooks';
import {
  conflictsQueryOptions,
  healthQueryOptions,
  prepQueryOptions,
  storyQueryOptions,
  useResetDemoData,
  useSetDemoReferenceDate,
} from '@/api/queries';
import { useToast } from '@/components/layout/ToastContext';
import { useLiveChecks } from '@/components/safety/LiveChecksContext';
import { formatClinicalDate, formatDaysUntil, formatShortDayMonth } from '@/lib/format';

function addOneDayIso(isoDate: string): string | null {
  const ms = Date.parse(`${isoDate}T00:00:00Z`);
  if (Number.isNaN(ms)) return null;
  const next = new Date(ms + 86_400_000);
  return next.toISOString().slice(0, 10);
}

const NAV_ITEMS = [
  { to: '/' as const, label: 'My Story', icon: HeartPulse },
  { to: '/history' as const, label: 'Meds & History', icon: Pill },
  { to: '/ask' as const, label: 'Ask CareBook', icon: MessageCircleQuestion },
  { to: '/prep' as const, label: 'Visit Prep', icon: CalendarCheck },
  { to: '/documents' as const, label: 'Documents', icon: FileText },
];

function normalizeAllergyName(raw: string): string {
  return raw.trim().replace(/\s+allergy$/i, '').trim();
}

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  const healthQuery = useQuery(healthQueryOptions());
  const storyQuery = useQuery(storyQueryOptions());
  const conflictsQuery = useQuery(conflictsQueryOptions());
  const prepQuery = useQuery(prepQueryOptions());
  const resetDemo = useResetDemoData();
  const setDemoDate = useSetDemoReferenceDate();
  const { notify } = useToast();
  const { openChecks } = useLiveChecks();
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [infoOpen, setInfoOpen] = useState(false);
  const [demoDateInput, setDemoDateInput] = useState('');

  const ollamaReady = isOllamaReady(healthQuery.data?.ollama);
  const ollamaLabel = getOllamaStatusLabel(healthQuery.data?.ollama);
  const ollamaModel = healthQuery.data?.ollama.model;

  const recordAllergies = storyQuery.data?.allergies ?? [];
  const activeHistoryAllergies = storyQuery.data?.my_history_allergies ?? [];
  const recordAllergyKeys = new Set(
    recordAllergies.map((a) => normalizeAllergyName(a.allergen).toLowerCase())
  );
  const extraHistoryAllergies = activeHistoryAllergies.filter(
    (label) => !recordAllergyKeys.has(normalizeAllergyName(label).toLowerCase())
  );
  const primaryRecordAllergy = recordAllergies[0] ?? null;
  const hasAnyAllergy = Boolean(primaryRecordAllergy || activeHistoryAllergies.length > 0);
  const allergyLoading = storyQuery.isLoading && !hasAnyAllergy;
  const allergyError = storyQuery.isError && !hasAnyAllergy;

  let allergyTitle = 'No recorded allergies';
  let allergySubtitle = 'Tap to review or add';
  if (allergyError) {
    allergyTitle = 'Allergies unavailable';
    allergySubtitle = 'Check connection and refresh';
  } else if (primaryRecordAllergy) {
    const primaryName = normalizeAllergyName(primaryRecordAllergy.allergen);
    const extraCount = recordAllergies.length - 1 + extraHistoryAllergies.length;
    allergyTitle = `${primaryName} allergy${extraCount > 0 ? ` +${extraCount}` : ''}`;
    const docWord = primaryRecordAllergy.documented_in_count === 1 ? 'record' : 'records';
    const reactionText = primaryRecordAllergy.reaction
      ? `${primaryRecordAllergy.reaction.charAt(0).toUpperCase()}${primaryRecordAllergy.reaction.slice(1)} · `
      : '';
    allergySubtitle = `${reactionText}noted in ${primaryRecordAllergy.documented_in_count} ${docWord}`;
    if (extraHistoryAllergies.length > 0) {
      allergySubtitle += ` · +${extraHistoryAllergies.length} in My History`;
    }
  } else if (activeHistoryAllergies.length > 0) {
    const firstName = normalizeAllergyName(activeHistoryAllergies[0]);
    const extraCount = activeHistoryAllergies.length - 1;
    allergyTitle = `${firstName} allergy${extraCount > 0 ? ` +${extraCount}` : ''}`;
    allergySubtitle = 'In My History';
  }
  const safetyConflicts = (conflictsQuery.data?.items ?? []).filter(
    (c) => c.category !== 'preventive'
  );
  const actionableConflicts = safetyConflicts.filter(
    (c) => c.severity === 'urgent' || c.severity === 'amber'
  );
  const infoNotesCount = safetyConflicts.filter((c) => c.severity === 'info').length;
  const checksCount = actionableConflicts.length;
  const hasUrgent = actionableConflicts.some((c) => c.severity === 'urgent');
  const hasAmber = actionableConflicts.some((c) => c.severity === 'amber');
  const questionsCount = prepQuery.data?.questions.length ?? 0;
  const hasUpcomingVisit = Boolean(
    prepQuery.data?.next_appointment ?? storyQuery.data?.next_appointment
  );
  const scheduleLoaded = Boolean(prepQuery.data || storyQuery.data);
  const nextVisitDate = hasUpcomingVisit
    ? (prepQuery.data?.followup_date ?? storyQuery.data?.followup_date ?? null)
    : null;
  const nextVisitShort = nextVisitDate ? formatShortDayMonth(nextVisitDate) : null;
  const currentRefDate = healthQuery.data?.reference_date ?? '2026-12-28';
  const defaultRefDate = healthQuery.data?.default_reference_date ?? '2026-12-28';
  const isCustomRefDate = Boolean(healthQuery.data?.is_custom_reference_date);
  const dayAfterNextVisit = nextVisitDate ? addOneDayIso(nextVisitDate) : null;
  const daysUntil =
    prepQuery.data?.days_until_next_visit ??
    storyQuery.data?.days_until_next_visit ??
    storyQuery.data?.days_until_visit ??
    null;
  const countdownSummary = !scheduleLoaded
    ? 'Next visit loading'
    : !hasUpcomingVisit
      ? 'No upcoming visit scheduled'
      : nextVisitShort && daysUntil !== null
        ? daysUntil === 0
          ? `Visit today (${nextVisitShort})`
          : daysUntil > 0
            ? `${formatDaysUntil(daysUntil)} to ${nextVisitShort}`
            : daysUntil === -1
              ? `Yesterday (${nextVisitShort})`
              : `${Math.abs(daysUntil)} days ago (${nextVisitShort})`
        : 'Next visit loading';

  useEffect(() => {
    if (infoOpen) {
      setDemoDateInput(currentRefDate);
    }
  }, [infoOpen, currentRefDate]);

  useEffect(() => {
    if (!confirmOpen && !infoOpen) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        setConfirmOpen(false);
        setInfoOpen(false);
      }
    }
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [confirmOpen, infoOpen]);

  function isActive(to: string): boolean {
    if (to === '/') return pathname === '/';
    return pathname === to || pathname.startsWith(`${to}/`);
  }

  function handleApplyDemoDate(nextIso: string | null) {
    setDemoDate.mutate(nextIso, {
      onSuccess: (res) => {
        setDemoDateInput(res.reference_date);
        notify(
          res.is_custom
            ? `Demo date set to ${formatClinicalDate(res.reference_date)}.`
            : `Demo date restored to ${formatClinicalDate(res.reference_date)}.`
        );
      },
    });
  }

  function handleConfirmReset() {
    resetDemo.mutate(undefined, {
      onSuccess: () => {
        setConfirmOpen(false);
        notify('Demo data restored to 28 Dec 2026. Clinic records stayed untouched.');
      },
    });
  }

  const checksPillStyle = hasUrgent
    ? 'border-urgent-ink/30 bg-urgent-soft text-urgent-ink hover:bg-urgent-soft/80'
    : hasAmber
      ? 'border-amber-notice/35 bg-amber-soft/85 text-amber-ink hover:bg-amber-soft'
      : 'border-teal-brand/20 bg-mint-tint text-teal-brand hover:bg-teal-brand/10';

  const checksBadgeStyle = hasUrgent
    ? 'bg-urgent-ink text-white'
    : hasAmber
      ? 'bg-amber-notice text-white'
      : 'bg-teal-brand/15 text-teal-brand';

  return (
    <div className="min-h-dvh overflow-x-clip bg-paper text-ink lg:flex">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-xl focus:bg-teal-brand focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-white"
      >
        Skip to main content
      </a>

      {/* Desktop Left Sidebar */}
      <aside className="no-print hidden w-68 shrink-0 flex-col border-r border-border-soft bg-paper-surface lg:sticky lg:top-0 lg:flex lg:h-dvh">
        <div className="border-b border-border-soft px-5 py-5">
          <Link to="/" className="pressable inline-flex items-center" translate="no">
            <img
              src="/carebook-logo.svg"
              alt="CareBook — Your health, made clear"
              width={210}
              height={45}
              className="h-11 w-auto"
            />
          </Link>
        </div>

        <nav aria-label="Primary navigation" className="flex-1 space-y-1.5 px-3 py-4">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => {
            const active = isActive(to);
            return (
              <Link
                key={to}
                to={to}
                className={`pressable flex min-h-12 items-center gap-3 rounded-xl px-3.5 py-2.5 text-[15px] font-medium ${
                  active
                    ? 'bg-mint-tint text-teal-brand'
                    : 'text-ink/80 hover:bg-paper hover:text-ink'
                }`}
                aria-current={active ? 'page' : undefined}
              >
                <Icon className="h-5 w-5 shrink-0" aria-hidden="true" />
                <span>{label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="space-y-2.5 border-t border-border-soft px-4 py-4">
          {allergyLoading ? (
            <div className="h-13 animate-pulse rounded-xl bg-border-soft/50" aria-hidden="true" />
          ) : (
            <Link
              to="/history"
              search={{ tab: 'history', filter: 'allergies' }}
              className={`pressable group flex items-center justify-between gap-2 rounded-xl border px-3 py-2.5 ${
                hasAnyAllergy
                  ? 'border-urgent-ink/20 bg-urgent-soft hover:border-urgent-ink/35'
                  : allergyError
                    ? 'border-amber-notice/30 bg-amber-soft/50 hover:border-amber-notice/50'
                    : 'border-border-soft bg-paper hover:border-teal-brand/35 hover:bg-mint-tint'
              }`}
            >
              <div className="min-w-0">
                <p
                  className={`flex items-center gap-1.5 text-xs font-semibold ${
                    hasAnyAllergy
                      ? 'text-urgent-ink'
                      : allergyError
                        ? 'text-amber-ink'
                        : 'text-ink'
                  }`}
                >
                  {hasAnyAllergy ? (
                    <ShieldAlert className="h-4 w-4 shrink-0" aria-hidden="true" />
                  ) : allergyError ? (
                    <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
                  ) : (
                    <ShieldCheck className="h-4 w-4 shrink-0 text-teal-brand" aria-hidden="true" />
                  )}
                  <span className="truncate">{allergyTitle}</span>
                </p>
                <p className="mt-0.5 truncate text-xs text-ink/80">{allergySubtitle}</p>
              </div>
              <ChevronRight
                className={`h-4 w-4 shrink-0 transition-transform group-hover:translate-x-0.5 ${
                  hasAnyAllergy
                    ? 'text-urgent-ink/70'
                    : allergyError
                      ? 'text-amber-ink/70'
                      : 'text-muted'
                }`}
                aria-hidden="true"
              />
            </Link>
          )}

          <div
            className={`mx-auto flex w-fit max-w-full items-center justify-center gap-1.5 whitespace-nowrap rounded-full px-3 py-1.5 text-[11px] font-medium ${
              ollamaReady
                ? 'border border-teal-brand/20 bg-mint-tint text-teal-brand'
                : 'border border-border-soft bg-paper text-muted'
            }`}
          >
            {ollamaReady ? (
              <Sparkles className="h-3.5 w-3.5 shrink-0 text-teal-brand" aria-hidden="true" />
            ) : (
              <WifiOff className="h-3.5 w-3.5 shrink-0 text-muted" aria-hidden="true" />
            )}
            <span className="truncate">{ollamaLabel}</span>
          </div>

          <div className="flex items-center justify-center gap-3 text-xs text-muted/85">
            <button
              type="button"
              onClick={() => setInfoOpen(true)}
              className="pressable inline-flex min-h-9 items-center gap-1 rounded-lg px-2 py-1 font-medium hover:text-ink hover:underline"
            >
              <Info className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              About demo
            </button>
            <span aria-hidden="true">·</span>
            <button
              type="button"
              onClick={() => setConfirmOpen(true)}
              className="pressable inline-flex min-h-9 items-center gap-1 rounded-lg px-2 py-1 font-medium hover:text-ink hover:underline"
            >
              <RotateCcw className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              Reset
            </button>
          </div>
          <p className="text-center text-[11px] text-muted/75">
            Local single-patient demo · stays on this device
          </p>
        </div>
      </aside>

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Desktop Top Utility Bar */}
        <header className="no-print sticky top-0 z-30 hidden items-center justify-between border-b border-border-soft/80 bg-paper/95 px-10 py-2.5 backdrop-blur-sm lg:flex">
          <p className="tabular-nums text-xs font-medium text-muted">
            Maya Example ·{' '}
            {isCustomRefDate ? (
              <span className="font-semibold text-amber-ink">
                Demo date: {formatClinicalDate(currentRefDate)} ·{' '}
              </span>
            ) : null}
            {countdownSummary}
          </p>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={openChecks}
              aria-label={`Open live checks (${checksCount} to check${infoNotesCount > 0 ? `, ${infoNotesCount} note` : ''})`}
              className={`pressable inline-flex min-h-10 items-center gap-2 whitespace-nowrap rounded-full border px-3.5 py-1.5 text-sm font-semibold ${checksPillStyle}`}
            >
              <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>Checks</span>
              <span
                className={`tabular-nums inline-flex min-w-5 items-center justify-center rounded-full px-1.5 py-0.5 text-xs font-bold leading-none ${checksBadgeStyle}`}
              >
                {checksCount}
              </span>
            </button>
            <Link
              to="/prep"
              className="pressable inline-flex min-h-10 items-center gap-2 whitespace-nowrap rounded-full border border-teal-brand/25 bg-mint-tint px-3.5 py-1.5 text-sm font-semibold text-teal-brand hover:bg-teal-brand/10"
            >
              <CalendarCheck className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>
                {hasUpcomingVisit && nextVisitShort
                  ? `Next visit · ${nextVisitShort}`
                  : 'Visit prep'}
              </span>
              <span className="tabular-nums inline-flex min-w-5 items-center justify-center rounded-full bg-teal-brand px-1.5 py-0.5 text-xs font-bold leading-none text-white">
                {questionsCount}
              </span>
            </Link>
          </div>
        </header>

        {/* Mobile Sticky Header */}
        <header className="no-print sticky top-0 z-30 flex items-center justify-between gap-1.5 border-b border-border-soft bg-paper-surface/95 px-2.5 py-2 backdrop-blur-sm lg:hidden">
          <Link to="/" className="pressable inline-flex shrink-0 items-center" translate="no">
            <img
              src="/favicon.svg"
              alt="CareBook"
              width={28}
              height={28}
              className="h-7 w-7 shrink-0"
            />
          </Link>
          <div className="flex min-w-0 items-center gap-1.5">
            <button
              type="button"
              onClick={openChecks}
              aria-label={`Open live checks (${checksCount} to check)`}
              className={`pressable inline-flex min-h-9 items-center gap-1 whitespace-nowrap rounded-full border px-2.5 py-1 text-xs font-semibold ${checksPillStyle}`}
            >
              <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>Checks</span>
              <span
                className={`tabular-nums inline-flex min-w-4.5 items-center justify-center rounded-full px-1 py-0.5 text-[11px] font-bold leading-none ${checksBadgeStyle}`}
              >
                {checksCount}
              </span>
            </button>
            <Link
              to="/prep"
              aria-label={
                hasUpcomingVisit && nextVisitShort
                  ? `Next visit ${nextVisitShort}, ${questionsCount} questions`
                  : `Visit prep, ${questionsCount} questions`
              }
              className="pressable inline-flex min-h-9 items-center gap-1 whitespace-nowrap rounded-full border border-teal-brand/25 bg-mint-tint px-2.5 py-1 text-xs font-semibold text-teal-brand"
            >
              <CalendarCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>{hasUpcomingVisit && nextVisitShort ? nextVisitShort : 'Prep'}</span>
              <span className="tabular-nums inline-flex min-w-4.5 items-center justify-center rounded-full bg-teal-brand px-1 py-0.5 text-[11px] font-bold leading-none text-white">
                {questionsCount}
              </span>
            </Link>
            <button
              type="button"
              onClick={() => setInfoOpen(true)}
              aria-label="About demo and reset options"
              className="pressable relative inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-border-soft bg-paper text-muted hover:bg-mint-tint hover:text-ink"
            >
              <Info className="h-4 w-4" aria-hidden="true" />
              {isCustomRefDate ? (
                <span
                  className="absolute top-1.5 right-1.5 h-2 w-2 rounded-full bg-amber-notice"
                  aria-hidden="true"
                />
              ) : null}
            </button>
          </div>
        </header>

        <main
          id="main-content"
          className="mx-auto w-full max-w-5xl flex-1 px-4 pt-5 pb-28 sm:px-6 lg:px-10 lg:pt-7 lg:pb-12"
        >
          {children}
        </main>
      </div>

      {/* Mobile Bottom Tab Bar */}
      <nav
        aria-label="Mobile navigation"
        className="no-print fixed inset-x-0 bottom-0 z-40 border-t border-border-soft bg-paper-surface/95 px-1 pt-1.5 pb-[max(0.5rem,env(safe-area-inset-bottom))] backdrop-blur-sm lg:hidden"
      >
        <div className="mx-auto grid max-w-lg grid-cols-5 gap-0.5">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => {
            const active = isActive(to);
            const shortLabel =
              label === 'Meds & History'
                ? 'Meds'
                : label === 'Ask CareBook'
                  ? 'Ask'
                  : label === 'Visit Prep'
                    ? 'Prep'
                    : label;
            return (
              <Link
                key={to}
                to={to}
                aria-current={active ? 'page' : undefined}
                className={`pressable flex min-h-12 flex-col items-center justify-center gap-0.5 rounded-xl px-1 py-1 text-[11px] font-medium ${
                  active ? 'bg-mint-tint text-teal-brand' : 'text-muted hover:text-ink'
                }`}
              >
                <Icon className="h-5 w-5 shrink-0" aria-hidden="true" />
                <span className="truncate">{shortLabel}</span>
              </Link>
            );
          })}
        </div>
      </nav>

      {/* About & Shared-Demo Dialog */}
      {infoOpen ? (
        <div
          className="no-print fixed inset-0 z-50 flex items-center justify-center p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="info-dialog-title"
        >
          <button
            type="button"
            aria-label="Close about dialog"
            onClick={() => setInfoOpen(false)}
            className="drawer-backdrop fixed inset-0 bg-ink/40"
          />
          <div className="relative z-10 w-full max-w-md space-y-4 rounded-2xl border border-border-soft bg-paper-surface p-6 shadow-xl">
            <div className="flex items-start justify-between gap-2">
              <h2 id="info-dialog-title" className="text-lg font-semibold text-ink">
                About this CareBook demo
              </h2>
              <button
                type="button"
                onClick={() => setInfoOpen(false)}
                aria-label="Close"
                className="pressable inline-flex h-9 w-9 items-center justify-center rounded-lg border border-border-soft bg-paper text-muted hover:text-ink"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
            <p className="text-sm leading-relaxed text-ink/85">
              This is a local, single-patient offline demo for Maya Example. All notes and chats
              are stored in one shared database on this computer — do not enter real personal
              medical details.
            </p>
            <dl className="space-y-1.5 rounded-xl border border-border-soft bg-paper p-3 text-xs text-muted">
              <div className="flex justify-between gap-2">
                <dt>Patient reference</dt>
                <dd className="tabular-nums font-medium text-ink">
                  {storyQuery.data?.patient.patient_no ?? 'SV-0001'}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt>Local AI model</dt>
                <dd className="font-medium text-ink">
                  {ollamaModel ?? 'Offline (rules active)'}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt>Reference date</dt>
                <dd className="tabular-nums font-medium text-ink">
                  {currentRefDate}{' '}
                  <span className="text-muted">
                    ({isCustomRefDate ? 'simulated' : 'default'})
                  </span>
                </dd>
              </div>
            </dl>
            <div className="space-y-2 rounded-xl border border-border-soft bg-paper p-3">
              <label htmlFor="demo-ref-date" className="block text-xs font-semibold text-ink">
                Simulate demo date
              </label>
              <div className="flex gap-2">
                <input
                  id="demo-ref-date"
                  type="date"
                  value={demoDateInput}
                  onChange={(e) => setDemoDateInput(e.target.value)}
                  className="min-h-11 min-w-0 flex-1 rounded-xl border border-border-soft bg-paper-surface px-3 text-base text-ink"
                />
                <button
                  type="button"
                  disabled={!demoDateInput || setDemoDate.isPending}
                  onClick={() => handleApplyDemoDate(demoDateInput)}
                  className="pressable min-h-11 shrink-0 rounded-xl bg-teal-brand px-3.5 text-sm font-semibold text-white hover:bg-teal-brand-hover disabled:opacity-50"
                >
                  Apply
                </button>
              </div>
              <div className="flex flex-wrap gap-1.5">
                <button
                  type="button"
                  disabled={setDemoDate.isPending}
                  onClick={() => handleApplyDemoDate(null)}
                  className="pressable rounded-lg border border-border-soft bg-paper-surface px-2.5 py-1 text-xs font-medium text-ink hover:bg-mint-tint disabled:opacity-50"
                >
                  {formatClinicalDate(defaultRefDate)} (default)
                </button>
                {dayAfterNextVisit ? (
                  <button
                    type="button"
                    disabled={setDemoDate.isPending}
                    onClick={() => handleApplyDemoDate(dayAfterNextVisit)}
                    className="pressable rounded-lg border border-teal-brand/25 bg-mint-tint px-2.5 py-1 text-xs font-medium text-teal-brand hover:bg-teal-brand/10 disabled:opacity-50"
                  >
                    Day after next visit ({formatShortDayMonth(dayAfterNextVisit)})
                  </button>
                ) : null}
              </div>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
              <button
                type="button"
                onClick={() => {
                  setInfoOpen(false);
                  setConfirmOpen(true);
                }}
                className="pressable inline-flex min-h-10 items-center gap-1.5 rounded-xl border border-border-soft bg-paper px-3.5 py-2 text-xs font-medium text-ink hover:bg-mint-tint"
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                Reset demo data
              </button>
              <button
                type="button"
                onClick={() => setInfoOpen(false)}
                className="pressable min-h-10 rounded-xl bg-teal-brand px-4 py-2 text-xs font-semibold text-white hover:bg-teal-brand-hover"
              >
                Done
              </button>
            </div>
          </div>
        </div>
      ) : null}

      {/* Reset Demo Data Confirmation Dialog */}
      {confirmOpen ? (
        <div
          className="no-print fixed inset-0 z-50 flex items-center justify-center p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="reset-dialog-title"
        >
          <button
            type="button"
            aria-label="Close confirmation"
            onClick={() => setConfirmOpen(false)}
            className="drawer-backdrop fixed inset-0 bg-ink/40"
          />
          <div className="relative z-10 w-full max-w-md rounded-2xl border border-border-soft bg-paper-surface p-6 shadow-xl">
            <h2 id="reset-dialog-title" className="text-lg font-semibold text-ink">
              Reset My History demo data?
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-muted">
              This restores your My History notes, checklist, appointments, and visit questions
              back to the 28 Dec 2026 starting state. Your 10 clinic records stay untouched.
            </p>
            <div className="mt-5 flex flex-wrap justify-end gap-2">
              <button
                type="button"
                onClick={() => setConfirmOpen(false)}
                className="pressable min-h-11 rounded-xl border border-border-soft bg-paper px-4 py-2 text-sm font-medium text-ink hover:bg-mint-tint"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmReset}
                disabled={resetDemo.isPending}
                className="pressable min-h-11 rounded-xl bg-teal-brand px-4 py-2 text-sm font-semibold text-white hover:bg-teal-brand-hover disabled:opacity-60"
              >
                {resetDemo.isPending ? 'Resetting…' : 'Reset demo data'}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
