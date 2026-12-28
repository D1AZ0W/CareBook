import { useEffect, useState, type ReactNode } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useRouterState } from '@tanstack/react-router';
import {
  CalendarCheck,
  FileText,
  HeartPulse,
  MessageCircleQuestion,
  Pill,
  RotateCcw,
  ShieldAlert,
  WifiOff,
} from 'lucide-react';
import { getOllamaStatusLabel } from '@/api/aiHooks';
import { healthQueryOptions, storyQueryOptions, useResetDemoData } from '@/api/queries';
import { useToast } from '@/components/layout/ToastContext';

const NAV_ITEMS = [
  { to: '/' as const, label: 'My Story', icon: HeartPulse },
  { to: '/history' as const, label: 'Meds & History', icon: Pill },
  { to: '/ask' as const, label: 'Ask CareBook', icon: MessageCircleQuestion },
  { to: '/prep' as const, label: '9 Feb Prep', icon: CalendarCheck },
  { to: '/documents' as const, label: 'Documents', icon: FileText },
];

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  const healthQuery = useQuery(healthQueryOptions());
  const storyQuery = useQuery(storyQueryOptions());
  const resetDemo = useResetDemoData();
  const { notify } = useToast();
  const [confirmOpen, setConfirmOpen] = useState(false);

  const daysUntil = storyQuery.data?.days_until_visit ?? 43;
  const ollamaLabel = getOllamaStatusLabel(healthQuery.data?.ollama);

  useEffect(() => {
    if (!confirmOpen) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') setConfirmOpen(false);
    }
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [confirmOpen]);

  function isActive(to: string): boolean {
    if (to === '/') return pathname === '/';
    return pathname === to || pathname.startsWith(`${to}/`);
  }

  function handleConfirmReset() {
    resetDemo.mutate(undefined, {
      onSuccess: () => {
        setConfirmOpen(false);
        notify('Demo data restored to 28 Dec 2026. Clinic records stayed untouched.');
      },
    });
  }

  return (
    <div className="min-h-dvh bg-paper text-ink lg:flex">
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

        <div className="space-y-3 border-t border-border-soft px-4 py-4">
          <div className="rounded-xl border border-urgent-ink/20 bg-urgent-soft px-3 py-2.5">
            <p className="flex items-center gap-1.5 text-xs font-semibold text-urgent-ink">
              <ShieldAlert className="h-4 w-4 shrink-0" aria-hidden="true" />
              Penicillin allergy
            </p>
            <p className="mt-0.5 text-xs text-ink/80">Skin rash · noted in 6 records</p>
          </div>

          <div className="flex items-center gap-2 rounded-xl bg-paper px-3 py-2 text-xs text-muted">
            <WifiOff className="h-3.5 w-3.5 shrink-0 text-teal-brand" aria-hidden="true" />
            <span className="min-w-0 truncate">{ollamaLabel}</span>
          </div>

          <button
            type="button"
            onClick={() => setConfirmOpen(true)}
            className="pressable flex min-h-11 w-full items-center justify-center gap-2 rounded-xl border border-border-soft bg-paper px-3 py-2 text-sm font-medium text-ink hover:border-teal-brand/40 hover:bg-mint-tint"
          >
            <RotateCcw className="h-4 w-4 shrink-0" aria-hidden="true" />
            Reset demo data
          </button>
        </div>
      </aside>

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Mobile Sticky Header */}
        <header className="no-print sticky top-0 z-30 flex items-center justify-between gap-2 border-b border-border-soft bg-paper-surface/95 px-4 py-2.5 backdrop-blur-sm lg:hidden">
          <Link to="/" className="pressable inline-flex items-center" translate="no">
            <img
              src="/carebook-logo.svg"
              alt="CareBook"
              width={160}
              height={34}
              className="h-8.5 w-auto"
            />
          </Link>
          <div className="flex items-center gap-2">
            <Link
              to="/prep"
              className="pressable tabular-nums inline-flex min-h-9 items-center rounded-full bg-mint-tint px-3 py-1 text-xs font-semibold text-teal-brand"
            >
              {daysUntil}d to 9 Feb
            </Link>
            <button
              type="button"
              onClick={() => setConfirmOpen(true)}
              aria-label="Reset demo data"
              className="pressable inline-flex h-10 w-10 items-center justify-center rounded-xl border border-border-soft bg-paper text-ink hover:bg-mint-tint"
            >
              <RotateCcw className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </header>

        <main
          id="main-content"
          className="mx-auto w-full max-w-5xl flex-1 px-4 pt-5 pb-28 sm:px-6 lg:px-10 lg:pt-8 lg:pb-12"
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
                ? 'History'
                : label === 'Ask CareBook'
                  ? 'Ask'
                  : label === '9 Feb Prep'
                    ? '9 Feb'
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
              This restores Maya’s editable Lane 2 entries, checklist, and doctor questions back
              to the 28 Dec 2026 starting state (including the Metformin 500 mg strip). Your 10
              immutable clinic documents stay untouched.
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
