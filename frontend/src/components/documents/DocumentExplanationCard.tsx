import { useEffect } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from '@tanstack/react-router';
import { Loader2, MessageCircleQuestion, RefreshCw, Sparkles } from 'lucide-react';
import {
  carebookKeys,
  documentExplanationQueryOptions,
  useRegenerateDocumentExplanation,
} from '@/api/queries';

interface DocumentExplanationCardProps {
  docId: number;
  fallbackLines: string[];
  fallbackDisclaimer?: string | null;
  showDisclaimer?: boolean;
  onAskClick?: () => void;
}

export function DocumentExplanationCard({
  docId,
  fallbackLines,
  fallbackDisclaimer,
  showDisclaimer = false,
  onAskClick,
}: DocumentExplanationCardProps) {
  const qc = useQueryClient();
  const explainQuery = useQuery({
    ...documentExplanationQueryOptions(docId),
    enabled: docId > 0,
  });
  const regenMutation = useRegenerateDocumentExplanation(docId);

  useEffect(() => {
    if (explainQuery.data && !explainQuery.data.cached && !explainQuery.data.used_fallback) {
      void qc.invalidateQueries({ queryKey: carebookKeys.documents() });
    }
  }, [explainQuery.data, qc]);

  const explanation = explainQuery.data;
  const disclaimer = explanation?.disclaimer ?? fallbackDisclaimer;

  return (
    <section className="space-y-3 rounded-2xl border border-teal-brand/20 bg-mint-tint p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-sm font-semibold text-teal-brand sm:text-base">
            Plain-language explanation
          </h2>
          {explanation ? (
            <span
              className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                explanation.used_fallback
                  ? 'bg-paper text-muted'
                  : 'bg-paper-surface text-teal-brand'
              }`}
            >
              <Sparkles className="h-3 w-3 shrink-0" aria-hidden="true" />
              {explanation.used_fallback
                ? 'Quick summary (offline fallback)'
                : `Local AI${explanation.cached ? ' · cached' : ''}`}
            </span>
          ) : null}
        </div>
        <button
          type="button"
          disabled={regenMutation.isPending || explainQuery.isLoading}
          onClick={() => regenMutation.mutate()}
          className="pressable inline-flex min-h-9 items-center gap-1.5 rounded-lg border border-teal-brand/25 bg-paper-surface px-3 py-1 text-xs font-medium text-teal-brand hover:bg-teal-brand/10 disabled:opacity-60"
        >
          <RefreshCw
            className={`h-3.5 w-3.5 ${regenMutation.isPending ? 'animate-spin' : ''}`}
            aria-hidden="true"
          />
          {regenMutation.isPending ? 'Updating…' : 'Regenerate'}
        </button>
      </div>

      {showDisclaimer && disclaimer ? (
        <p className="rounded-lg bg-leaflet-soft px-3 py-2 text-xs font-semibold text-leaflet-ink">
          {disclaimer}
        </p>
      ) : null}

      {explainQuery.isLoading || regenMutation.isPending ? (
        <div className="flex items-center gap-2 py-2.5 text-sm text-teal-brand">
          <Loader2 className="h-4 w-4 shrink-0 animate-spin" aria-hidden="true" />
          <span>Preparing a calm plain-language summary…</span>
        </div>
      ) : explanation ? (
        <div className="space-y-3">
          <p className="text-sm leading-relaxed text-ink sm:text-base">{explanation.summary}</p>
          <ul className="space-y-1.5 text-sm leading-relaxed text-ink sm:text-base">
            {explanation.key_points.map((pt) => (
              <li key={pt}>• {pt}</li>
            ))}
          </ul>
          <div className="rounded-xl border border-teal-brand/15 bg-paper-surface p-3.5">
            <p className="text-xs font-semibold text-teal-brand">What this means for you</p>
            <p className="mt-1 text-sm leading-relaxed text-ink/90 sm:text-base">
              {explanation.what_this_means_for_you}
            </p>
          </div>
        </div>
      ) : (
        <ul className="space-y-1.5 text-sm leading-relaxed text-ink sm:text-base">
          {fallbackLines.map((line) => (
            <li key={line}>• {line}</li>
          ))}
        </ul>
      )}

      <div className="flex flex-wrap gap-2 pt-1">
        <Link
          to="/ask"
          search={{ docId }}
          onClick={onAskClick}
          className="pressable inline-flex min-h-10 items-center gap-2 rounded-xl bg-teal-brand px-4 py-1.5 text-sm font-semibold text-white hover:bg-teal-brand-hover"
        >
          <MessageCircleQuestion className="h-4 w-4 shrink-0" aria-hidden="true" />
          Ask CareBook about this note
        </Link>
      </div>
    </section>
  );
}
