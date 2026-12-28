import { useEffect } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from '@tanstack/react-router';
import { Sparkles, X } from 'lucide-react';
import { useDocumentAiExplainPlaceholder } from '@/api/aiHooks';
import { documentDetailQueryOptions } from '@/api/queries';
import { ProvenanceBadge } from '@/components/provenance/ProvenanceBadge';
import { formatClinicalDate } from '@/lib/format';

interface OriginalNoteDrawerProps {
  docId: number | null;
  onClose: () => void;
}

export function OriginalNoteDrawer({ docId, onClose }: OriginalNoteDrawerProps) {
  const aiExplain = useDocumentAiExplainPlaceholder();
  const detailQuery = useQuery({
    ...documentDetailQueryOptions(docId ?? 0),
    enabled: docId !== null && docId > 0,
  });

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

  return (
    <div
      className="no-print fixed inset-0 z-50 flex justify-end"
      role="dialog"
      aria-modal="true"
      aria-label={doc ? `Original note: ${doc.title}` : 'Original doctor note'}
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
              <h2 className="text-lg font-semibold text-ink">Loading original note…</h2>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close original note drawer"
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
              <div className="h-48 w-full animate-pulse rounded-xl bg-border-soft/50" />
            </div>
          ) : detailQuery.isError ? (
            <p className="rounded-xl border border-urgent-ink/25 bg-urgent-soft p-4 text-sm text-urgent-ink">
              Could not load this document right now. Please make sure CareBook is running on this
              computer and try again.
            </p>
          ) : doc ? (
            <>
              <section className="rounded-2xl border border-teal-brand/20 bg-mint-tint p-4">
                <h3 className="text-sm font-semibold text-teal-brand">Plain-language summary</h3>
                <ul className="mt-2 space-y-1.5 text-sm leading-relaxed text-ink">
                  {doc.plain_summary.lines.map((line) => (
                    <li key={line}>• {line}</li>
                  ))}
                </ul>
                {doc.plain_summary.disclaimer ? (
                  <p className="mt-3 rounded-lg bg-leaflet-soft px-3 py-2 text-xs font-semibold text-leaflet-ink">
                    {doc.plain_summary.disclaimer}
                  </p>
                ) : null}
                <div className="mt-3 flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled
                    className="inline-flex min-h-10 items-center gap-1.5 rounded-xl border border-teal-brand/20 bg-white/80 px-3 py-1.5 text-xs font-medium text-muted opacity-80"
                    title={aiExplain.helperLabel}
                  >
                    <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                    Explain in simpler words (coming soon)
                  </button>
                  <Link
                    to="/ask"
                    search={{ docId: doc.id }}
                    onClick={onClose}
                    className="pressable inline-flex min-h-10 items-center rounded-xl bg-teal-brand px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-brand-hover"
                  >
                    Ask CareBook about this note
                  </Link>
                </div>
              </section>

              <section>
                <div className="mb-2 flex items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-ink">
                    Original extracted document text
                  </h3>
                  <span className="tabular-nums text-xs text-muted">{doc.filename}</span>
                </div>
                <pre className="whitespace-pre-wrap rounded-2xl border border-border-soft bg-paper-surface p-4 font-sans text-sm leading-relaxed text-ink">
                  {doc.raw_text}
                </pre>
              </section>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
