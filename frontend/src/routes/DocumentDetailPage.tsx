import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useParams } from '@tanstack/react-router';
import { ArrowLeft, ChevronDown, ChevronUp, MessageCircleQuestion, Sparkles } from 'lucide-react';
import { useDocumentAiExplainPlaceholder } from '@/api/aiHooks';
import { documentDetailQueryOptions } from '@/api/queries';
import { ProvenanceBadge } from '@/components/provenance/ProvenanceBadge';
import { formatClinicalDate } from '@/lib/format';

export function DocumentDetailPage() {
  const { docId } = useParams({ from: '/documents/$docId' });
  const numericId = Number(docId);
  const aiExplain = useDocumentAiExplainPlaceholder();
  const [showRaw, setShowRaw] = useState(true);

  const detailQuery = useQuery(documentDetailQueryOptions(numericId));

  if (detailQuery.isLoading) {
    return (
      <div className="space-y-4">
        <div className="h-8 w-40 animate-pulse rounded-lg bg-border-soft/60" />
        <div className="h-44 animate-pulse rounded-2xl bg-border-soft/50" />
      </div>
    );
  }

  if (detailQuery.isError || !detailQuery.data) {
    return (
      <div className="rounded-2xl border border-urgent-ink/25 bg-urgent-soft p-6">
        <h1 className="text-xl font-semibold text-urgent-ink">Document not found</h1>
        <p className="mt-2 text-sm text-ink">
          We couldn’t find record #{docId} in your 10 local documents.
        </p>
        <Link
          to="/documents"
          search={{ q: '', lane: 'all' }}
          className="pressable mt-4 inline-flex min-h-11 items-center gap-2 rounded-xl bg-teal-brand px-4 py-2 text-sm font-semibold text-white"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back to documents
        </Link>
      </div>
    );
  }

  const doc = detailQuery.data;
  const isLeaflet = doc.provenance_lane === 'general_leaflet';

  return (
    <div className="space-y-6">
      <Link
        to="/documents"
        search={{ q: '', lane: 'all' }}
        className="pressable inline-flex min-h-10 items-center gap-1.5 text-sm font-medium text-teal-brand hover:text-teal-brand-hover"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        All 10 documents
      </Link>

      <header className="rounded-3xl border border-border-soft bg-paper-surface p-5 sm:p-7">
        <div className="flex flex-wrap items-center gap-2">
          <ProvenanceBadge
            lane={doc.provenance_lane}
            docTitle={isLeaflet ? 'General Clinic Leaflet' : 'Clinic Record'}
            docDate={doc.doc_date}
          />
          <span className="tabular-nums text-xs text-muted">{doc.filename}</span>
        </div>

        <h1 className="mt-3 text-2xl font-bold tracking-tight text-ink sm:text-3xl">
          {doc.title}
        </h1>
        <p className="mt-1 text-sm text-muted">
          {formatClinicalDate(doc.doc_date)}
          {doc.facility ? ` · ${doc.facility}` : ''}
          {doc.clinician ? ` · ${doc.clinician}` : ''}
        </p>

        {doc.plain_summary.disclaimer ? (
          <p className="mt-4 rounded-xl border border-leaflet-ink/20 bg-leaflet-soft px-4 py-2.5 text-sm font-semibold text-leaflet-ink">
            {doc.plain_summary.disclaimer}
          </p>
        ) : null}

        <div className="mt-5 rounded-2xl border border-teal-brand/20 bg-mint-tint p-4 sm:p-5">
          <h2 className="text-base font-semibold text-teal-brand">3-line plain summary</h2>
          <ul className="mt-2 space-y-1.5 text-base leading-relaxed text-ink">
            {doc.plain_summary.lines.map((line) => (
              <li key={line}>• {line}</li>
            ))}
          </ul>
          {doc.plain_summary.takeaways.length > 0 ? (
            <div className="mt-4 flex flex-wrap gap-2">
              {doc.plain_summary.takeaways.map((t) => (
                <span
                  key={t}
                  className="rounded-full border border-teal-brand/15 bg-paper-surface px-3 py-1 text-xs font-medium text-ink"
                >
                  {t}
                </span>
              ))}
            </div>
          ) : null}
          <div className="mt-4 flex flex-wrap gap-2">
            <Link
              to="/ask"
              search={{ docId: doc.id }}
              className="pressable inline-flex min-h-11 items-center gap-2 rounded-xl bg-teal-brand px-4 py-2 text-sm font-semibold text-white hover:bg-teal-brand-hover"
            >
              <MessageCircleQuestion className="h-4 w-4" aria-hidden="true" />
              Ask CareBook about this note
            </Link>
            <button
              type="button"
              disabled
              title={aiExplain.helperLabel}
              className="inline-flex min-h-11 items-center gap-1.5 rounded-xl border border-border-soft bg-paper px-4 py-2 text-sm font-medium text-muted opacity-80"
            >
              <Sparkles className="h-4 w-4" aria-hidden="true" />
              Explain in simpler words (coming soon)
            </button>
          </div>
        </div>
      </header>

      {/* Extracted Observations */}
      {doc.observations.length > 0 ? (
        <section className="space-y-3 rounded-2xl border border-border-soft bg-paper-surface p-5">
          <h2 className="text-lg font-semibold text-ink">Extracted measurements &amp; labs</h2>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[460px] text-left text-sm">
              <thead>
                <tr className="border-b border-border-soft text-xs font-semibold text-muted">
                  <th className="py-2 pr-4">Test / Finding</th>
                  <th className="py-2 pr-4">Result</th>
                  <th className="py-2 pr-4">Context</th>
                  <th className="py-2">Reference</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-soft/60">
                {doc.observations.map((obs) => (
                  <tr key={obs.id}>
                    <td className="py-2.5 pr-4 font-medium text-ink">
                      {obs.metric_label}
                      {obs.is_embedded_in_note ? (
                        <span className="ml-2 rounded-full bg-mint-tint px-2 py-0.5 text-[11px] font-medium text-teal-brand">
                          Embedded in note
                        </span>
                      ) : null}
                    </td>
                    <td className="tabular-nums py-2.5 pr-4 text-ink">
                      {obs.value_text} {obs.unit ?? ''}
                      {obs.flag ? (
                        <span className="ml-1.5 rounded bg-amber-soft px-1.5 py-0.5 text-xs font-semibold text-amber-ink">
                          {obs.flag}
                        </span>
                      ) : null}
                    </td>
                    <td className="py-2.5 pr-4 text-muted">{obs.context.replaceAll('_', ' ')}</td>
                    <td className="py-2.5 text-muted">{obs.reference_range ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      {/* Extracted Medication Events */}
      {doc.medication_events.length > 0 ? (
        <section className="space-y-3 rounded-2xl border border-border-soft bg-paper-surface p-5">
          <h2 className="text-lg font-semibold text-ink">Medicines mentioned in this note</h2>
          <div className="space-y-2.5">
            {doc.medication_events.map((med) => (
              <div key={med.id} className="rounded-xl border border-border-soft bg-paper p-3.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="font-semibold text-ink">
                    {med.medicine_name}{' '}
                    {med.dose ? <span className="tabular-nums font-normal text-muted">{med.dose}</span> : null}
                  </p>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                      med.authority === 'hospital_unverified'
                        ? 'bg-amber-soft text-amber-ink'
                        : 'bg-mint-tint text-teal-brand'
                    }`}
                  >
                    {med.action.replaceAll('_', ' ')}
                  </span>
                </div>
                <p className="mt-1 text-sm text-muted">
                  {[med.frequency, med.timing_note].filter(Boolean).join(' · ')}
                </p>
                <p className="mt-1.5 text-xs text-ink/80">“{med.source_quote}”</p>
              </div>
            ))}
          </div>
        </section>
      ) : null}

      {/* Expandable Original Verbatim Note */}
      <section className="rounded-2xl border border-border-soft bg-paper-surface p-5">
        <button
          type="button"
          onClick={() => setShowRaw((prev) => !prev)}
          aria-expanded={showRaw}
          className="pressable flex min-h-11 w-full items-center justify-between gap-2 text-left text-lg font-semibold text-ink"
        >
          <span>Original doctor’s note (verbatim extracted text)</span>
          {showRaw ? (
            <ChevronUp className="h-5 w-5 shrink-0 text-muted" aria-hidden="true" />
          ) : (
            <ChevronDown className="h-5 w-5 shrink-0 text-muted" aria-hidden="true" />
          )}
        </button>
        {showRaw ? (
          <pre className="mt-3 whitespace-pre-wrap rounded-xl border border-border-soft bg-paper p-4 font-sans text-sm leading-relaxed text-ink">
            {doc.raw_text}
          </pre>
        ) : null}
      </section>
    </div>
  );
}
