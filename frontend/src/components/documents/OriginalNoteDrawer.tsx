import { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from '@tanstack/react-router';
import { ChevronDown, ChevronUp, Loader2, RefreshCw, Sparkles, X } from 'lucide-react';
import {
  carebookKeys,
  documentDetailQueryOptions,
  documentExplanationQueryOptions,
  useRegenerateDocumentExplanation,
} from '@/api/queries';
import { ProvenanceBadge } from '@/components/provenance/ProvenanceBadge';
import { formatClinicalDate } from '@/lib/format';

interface OriginalNoteDrawerProps {
  docId: number | null;
  onClose: () => void;
}

export function OriginalNoteDrawer({ docId, onClose }: OriginalNoteDrawerProps) {
  const qc = useQueryClient();
  const [showOriginal, setShowOriginal] = useState(false);

  const activeId = docId ?? 0;
  const detailQuery = useQuery({
    ...documentDetailQueryOptions(activeId),
    enabled: activeId > 0,
  });
  const explainQuery = useQuery({
    ...documentExplanationQueryOptions(activeId),
    enabled: activeId > 0,
  });
  const regenMutation = useRegenerateDocumentExplanation(activeId);

  useEffect(() => {
    setShowOriginal(false);
  }, [docId]);

  useEffect(() => {
    if (explainQuery.data && !explainQuery.data.cached && !explainQuery.data.used_fallback) {
      void qc.invalidateQueries({ queryKey: carebookKeys.documents() });
    }
  }, [explainQuery.data, qc]);

  useEffect(() => {
    if (docId === null) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') onClose();
    }
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [docId, onClose]);

  if (docId === null) return null;

  const doc = detailQuery.data;
  const explanation = explainQuery.data;

  return (
    <div
      className="no-print fixed inset-0 z-50 flex justify-end"
      role="dialog"
      aria-modal="true"
      aria-label={doc ? `Plain explanation: ${doc.title}` : 'Document explanation'}
    >
      <button
        type="button"
        aria-label="Close drawer"
        onClick={onClose}
        className="drawer-backdrop fixed inset-0 bg-ink/35 backdrop-blur-[1px]"
      />
      <div className="drawer-panel relative z-10 flex h-full w-full max-w-xl flex-col border-l border-border-soft bg-paper shadow-2xl">
        <header className="flex items-start justify-between gap-3 border-b border-border-soft bg-paper-surface px-5 py-4">
          <div className="min-w-0 flex-1">
            {doc ? (
              <>
                <ProvenanceBadge
                  lane={doc.provenance_lane}
                  docId={doc.id}
                  docTitle={doc.title}
                  docDate={doc.doc_date}
                />
                <h2 className="mt-2 text-lg font-semibold leading-snug text-ink">{doc.title}</h2>
                <p className="mt-0.5 text-sm text-muted">
                  {formatClinicalDate(doc.doc_date)}
                  {doc.facility ? ` · ${doc.facility}` : ''}
                  {doc.clinician ? ` · ${doc.clinician}` : ''}
                </p>
              </>
            ) : (
              <h2 className="text-lg font-semibold text-ink">Loading document…</h2>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close drawer"
            className="pressable inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-border-soft bg-paper text-ink hover:bg-mint-tint"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </header>

        <div className="flex-1 space-y-5 overflow-y-auto px-5 py-5">
          {detailQuery.isLoading ? (
            <div className="space-y-3">
              <div className="h-5 w-2/3 animate-pulse rounded-lg bg-border-soft/70" />
              <div className="h-24 w-full animate-pulse rounded-xl bg-border-soft/50" />
              <div className="h-40 w-full animate-pulse rounded-xl bg-border-soft/40" />
            </div>
          ) : detailQuery.isError ? (
            <p className="rounded-xl border border-urgent-ink/25 bg-urgent-soft p-4 text-sm text-urgent-ink">
              Could not load this document right now. Please make sure CareBook is running on this
              computer and try again.
            </p>
          ) : doc ? (
            <>
              {/* Plain-language explanation card FIRST */}
              <section className="space-y-3 rounded-2xl border border-teal-brand/20 bg-mint-tint p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-sm font-semibold text-teal-brand">
                      Plain-language explanation
                    </h3>
                    {explanation ? (
                      <span
                        className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ${
                          explanation.used_fallback
                            ? 'bg-paper text-muted'
                            : 'bg-paper-surface text-teal-brand'
                        }`}
                      >
                        <Sparkles className="h-3 w-3 shrink-0" aria-hidden="true" />
                        {explanation.used_fallback
                          ? 'Quick summary (deterministic fallback)'
                          : `Local AI${explanation.cached ? ' · cached' : ''}`}
                      </span>
                    ) : null}
                  </div>
                  <button
                    type="button"
                    disabled={regenMutation.isPending || explainQuery.isLoading}
                    onClick={() => regenMutation.mutate()}
                    className="pressable inline-flex min-h-9 items-center gap-1 rounded-lg border border-teal-brand/25 bg-paper-surface px-2.5 py-1 text-xs font-medium text-teal-brand hover:bg-teal-brand/10 disabled:opacity-60"
                  >
                    <RefreshCw
                      className={`h-3.5 w-3.5 ${regenMutation.isPending ? 'animate-spin' : ''}`}
                      aria-hidden="true"
                    />
                    {regenMutation.isPending ? 'Updating…' : 'Regenerate'}
                  </button>
                </div>

                {doc.plain_summary.disclaimer || explanation?.disclaimer ? (
                  <p className="rounded-lg bg-leaflet-soft px-3 py-2 text-xs font-semibold text-leaflet-ink">
                    {explanation?.disclaimer ?? doc.plain_summary.disclaimer}
                  </p>
                ) : null}

                {explainQuery.isLoading || regenMutation.isPending ? (
                  <div className="flex items-center gap-2 py-3 text-sm text-teal-brand">
                    <Loader2 className="h-4 w-4 shrink-0 animate-spin" aria-hidden="true" />
                    <span>Preparing a calm plain-language summary…</span>
                  </div>
                ) : explanation ? (
                  <div className="space-y-3">
                    <p className="text-sm leading-relaxed text-ink">{explanation.summary}</p>
                    <ul className="space-y-1.5 text-sm leading-relaxed text-ink">
                      {explanation.key_points.map((pt) => (
                        <li key={pt}>• {pt}</li>
                      ))}
                    </ul>
                    <div className="rounded-xl border border-teal-brand/15 bg-paper-surface p-3">
                      <p className="text-xs font-semibold text-teal-brand">
                        What this means for you
                      </p>
                      <p className="mt-1 text-sm leading-relaxed text-ink/90">
                        {explanation.what_this_means_for_you}
                      </p>
                    </div>
                  </div>
                ) : (
                  <ul className="space-y-1.5 text-sm leading-relaxed text-ink">
                    {doc.plain_summary.lines.map((line) => (
                      <li key={line}>• {line}</li>
                    ))}
                  </ul>
                )}

                <div className="flex flex-wrap gap-2 pt-1">
                  <Link
                    to="/ask"
                    search={{ docId: doc.id }}
                    onClick={onClose}
                    className="pressable inline-flex min-h-10 items-center rounded-xl bg-teal-brand px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-teal-brand-hover"
                  >
                    Ask CareBook about this note
                  </Link>
                </div>
              </section>

              {/* Collapsible original record underneath */}
              <section className="overflow-hidden rounded-2xl border border-border-soft bg-paper-surface">
                <button
                  type="button"
                  aria-expanded={showOriginal}
                  onClick={() => setShowOriginal((prev) => !prev)}
                  className="pressable flex min-h-12 w-full items-center justify-between gap-2 px-4 py-3 text-left text-sm font-semibold text-ink hover:bg-paper"
                >
                  <span>View original record ({doc.filename})</span>
                  {showOriginal ? (
                    <ChevronUp className="h-4 w-4 shrink-0 text-muted" aria-hidden="true" />
                  ) : (
                    <ChevronDown className="h-4 w-4 shrink-0 text-muted" aria-hidden="true" />
                  )}
                </button>
                {showOriginal ? (
                  <pre className="whitespace-pre-wrap border-t border-border-soft p-4 font-sans text-sm leading-relaxed text-ink">
                    {doc.raw_text}
                  </pre>
                ) : null}
              </section>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
