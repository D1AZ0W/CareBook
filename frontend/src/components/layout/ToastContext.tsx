import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { AlertTriangle, CheckCircle2, Info, X } from 'lucide-react';
import { setMutationErrorHandler } from '@/api/queries';

type ToastTone = 'success' | 'info' | 'error';

interface ToastAction {
  label: string;
  onClick: () => void;
}

interface ToastState {
  id: number;
  message: string;
  tone: ToastTone;
  action?: ToastAction;
}

interface ToastContextValue {
  notify: (message: string, tone?: ToastTone, action?: ToastAction) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<ToastState | null>(null);

  const notify = useCallback(
    (message: string, tone: ToastTone = 'success', action?: ToastAction) => {
      setToast({ id: Date.now(), message, tone, action });
    },
    []
  );

  useEffect(() => {
    setMutationErrorHandler((msg) => notify(msg, 'error'));
    return () => setMutationErrorHandler(null);
  }, [notify]);

  useEffect(() => {
    if (!toast) return;
    const ms = toast.action ? 6000 : 3600;
    const timer = window.setTimeout(() => setToast(null), ms);
    return () => window.clearTimeout(timer);
  }, [toast]);

  return (
    <ToastContext.Provider value={{ notify }}>
      {children}
      <div
        aria-live="polite"
        aria-atomic="true"
        className="no-print pointer-events-none fixed inset-x-0 bottom-20 z-[60] flex justify-center px-4 lg:bottom-6"
      >
        {toast ? (
          <div
            role={toast.tone === 'error' ? 'alert' : 'status'}
            className="pointer-events-auto flex max-w-md items-center gap-2.5 rounded-2xl border border-border-soft bg-ink px-4 py-3 text-sm font-medium text-paper shadow-lg"
          >
            {toast.tone === 'error' ? (
              <AlertTriangle className="h-4 w-4 shrink-0 text-rose-300" aria-hidden="true" />
            ) : toast.tone === 'success' ? (
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-300" aria-hidden="true" />
            ) : (
              <Info className="h-4 w-4 shrink-0 text-sky-300" aria-hidden="true" />
            )}
            <span className="min-w-0 flex-1">{toast.message}</span>
            {toast.action ? (
              <button
                type="button"
                onClick={() => {
                  const fn = toast.action?.onClick;
                  setToast(null);
                  fn?.();
                }}
                className="pressable shrink-0 rounded-lg bg-white/15 px-2.5 py-1 text-xs font-semibold text-white hover:bg-white/25"
              >
                {toast.action.label}
              </button>
            ) : null}
            <button
              type="button"
              onClick={() => setToast(null)}
              aria-label="Dismiss message"
              className="pressable rounded-lg p-1 text-paper/75 hover:bg-white/10 hover:text-paper"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        ) : null}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    throw new Error('useToast must be used within ToastProvider');
  }
  return ctx;
}
