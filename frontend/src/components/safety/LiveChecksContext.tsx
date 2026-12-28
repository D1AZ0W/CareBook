import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useRouterState } from '@tanstack/react-router';
import { AlertTriangle, CheckCircle2, Info, X } from 'lucide-react';
import { conflictsQueryOptions } from '@/api/queries';
import { ConflictCard } from '@/components/safety/ConflictCard';

interface LiveChecksContextValue {
  isOpen: boolean;
  openChecks: () => void;
  closeChecks: () => void;
}

const LiveChecksContext = createContext<LiveChecksContextValue | null>(null);

const SEVERITY_ORDER = { urgent: 0, amber: 1, info: 2 } as const;

export function LiveChecksProvider({ children }: { children: ReactNode }) {
  const [isOpen, setIsOpen] = useState(false);
  const pathname = useRouterState({ select: (s) => s.location.pathname });

  const openChecks = useCallback(() => setIsOpen(true), []);
  const closeChecks = useCallback(() => setIsOpen(false), []);

  useEffect(() => {
    setIsOpen(false);
  }, [pathname]);

  return (
    <LiveChecksContext.Provider value={{ isOpen, openChecks, closeChecks }}>
      {children}
      {isOpen ? <LiveChecksDrawer onClose={closeChecks} /> : null}
    </LiveChecksContext.Provider>
  );
}

export function useLiveChecks() {
  const ctx = useContext(LiveChecksContext);
  if (!ctx) {
    throw new Error('useLiveChecks must be used within LiveChecksProvider');
  }
  return ctx;
}

function LiveChecksDrawer({ onClose }: { onClose: () => void }) {
  const conflictsQuery = useQuery(conflictsQueryOptions());

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') onClose();
    }
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [onClose]);

  const allItems = conflictsQuery.data?.items ?? [];
  const safetyItems = allItems
    .filter((item) => item.category !== 'preventive')
    .sort((a, b) => SEVERITY_ORDER[a.severity] - SEVERITY_ORDER[b.severity]);
  const preventiveItems = allItems.filter((item) => item.category === 'preventive');

  const urgentCount = safetyItems.filter((i) => i.severity === 'urgent').length;
  const amberCount = safetyItems.filter((i) => i.severity === 'amber').length;
  const infoCount = safetyItems.filter((i) => i.severity === 'info').length;

  return (
    <div
      className="no-print fixed inset-0 z-50 flex items-end justify-center sm:items-stretch sm:justify-end"
      role="dialog"
      aria-modal="true"
      aria-labelledby="checks-drawer-title"
    >
      <button
        type="button"
        aria-label="Close live checks"
        onClick={onClose}
        className="drawer-backdrop fixed inset-0 bg-ink/40 backdrop-blur-[1px]"
      />
      <div className="sheet-panel relative z-10 flex max-h-[88dvh] w-full flex-col rounded-t-3xl border-t border-border-soft bg-paper shadow-2xl sm:h-full sm:max-h-none sm:max-w-xl sm:rounded-none sm:border-t-0 sm:border-l">
        <div className="flex justify-center pt-2.5 sm:hidden" aria-hidden="true">
          <span className="h-1.5 w-10 rounded-full bg-border-soft" />
        </div>

        <header className="flex items-start justify-between gap-3 border-b border-border-soft bg-paper-surface px-5 py-4">
          <div className="min-w-0">
            <h2
              id="checks-drawer-title"
              className="flex items-center gap-2 text-lg font-semibold text-ink"
            >
              <AlertTriangle className="h-5 w-5 shrink-0 text-amber-notice" aria-hidden="true" />
              Live checks against your records
            </h2>
            <div className="mt-1.5 flex flex-wrap gap-1.5">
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
              {infoCount > 0 ? (
                <span className="tabular-nums rounded-full bg-mint-tint px-2.5 py-0.5 text-xs font-semibold text-teal-brand">
                  {infoCount} helpful
                </span>
              ) : null}
              {safetyItems.length === 0 && !conflictsQuery.isLoading ? (
                <span className="inline-flex items-center gap-1 rounded-full bg-mint-tint px-2.5 py-0.5 text-xs font-semibold text-teal-brand">
                  <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                  All clear
                </span>
              ) : null}
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close checks drawer"
            className="pressable inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-border-soft bg-paper text-ink hover:bg-mint-tint"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </header>

        <div className="flex-1 space-y-5 overflow-y-auto px-4 py-4 pb-[max(1.5rem,env(safe-area-inset-bottom))] sm:px-5 sm:py-5">
          {conflictsQuery.isLoading ? (
            <div className="space-y-3">
              <div className="h-32 animate-pulse rounded-2xl bg-border-soft/60" />
              <div className="h-32 animate-pulse rounded-2xl bg-border-soft/50" />
            </div>
          ) : safetyItems.length === 0 ? (
            <div className="rounded-2xl border border-teal-brand/20 bg-mint-tint p-5 text-sm text-ink">
              <p className="font-semibold text-teal-brand">No conflicts found right now</p>
              <p className="mt-1 text-ink/85">
                Your active My History entries match your 10 clinic records.
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              {safetyItems.map((item) => (
                <ConflictCard key={item.rule_code} conflict={item} />
              ))}
            </div>
          )}

          {preventiveItems.length > 0 ? (
            <details className="rounded-2xl border border-border-soft bg-paper-surface p-4">
              <summary className="flex cursor-pointer select-none items-center gap-2 text-sm font-semibold text-ink">
                <Info className="h-4 w-4 shrink-0 text-teal-brand" aria-hidden="true" />
                Upcoming 9 Feb reminders ({preventiveItems.length})
              </summary>
              <div className="mt-3 space-y-3">
                {preventiveItems.map((item) => (
                  <ConflictCard key={item.rule_code} conflict={item} />
                ))}
              </div>
            </details>
          ) : null}
        </div>
      </div>
    </div>
  );
}
