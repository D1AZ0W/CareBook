import { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ChevronDown, ChevronUp, X } from 'lucide-react';
import { documentDetailQueryOptions } from '@/api/queries';
import { DocumentExplanationCard } from '@/components/documents/DocumentExplanationCard';
import { ProvenanceBadge } from '@/components/provenance/ProvenanceBadge';
import { formatClinicalDate } from '@/lib/format';

interface OriginalNoteDrawerProps {
  docId: number | null;
  onClose: () => void;
}

export function OriginalNoteDrawer({ docId, onClose }: OriginalNoteDrawerProps) {
  const [showOriginal, setShowOriginal] = useState(false);

  const activeId = docId ?? 0;
  const detailQuery = useQuery({
    ...documentDetailQueryOptions(activeId),
    enabled: activeId > 0,
  });

  useEffect(() => {
    setShowOriginal(false);
  }, [docId]);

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
              <DocumentExplanationCard
                docId={doc.id}
                fallbackLines={doc.plain_summary.lines}
                fallbackDisclaimer={doc.plain_summary.disclaimer}
                showDisclaimer
                onAskClick={onClose}
              />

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
