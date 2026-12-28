import { Link } from '@tanstack/react-router';
import { BookOpen, FileText, UserPen } from 'lucide-react';
import type { ProvenanceCitation, ProvenanceLane } from '@/api/types';
import { formatClinicalDate } from '@/lib/format';

export const LEAFLET_DISCLAIMER = 'General info — Dr. A. Sample’s instructions come first.';

interface ProvenanceBadgeProps {
  lane: ProvenanceLane;
  docId?: number | null;
  docTitle?: string | null;
  docDate?: string | null;
  labelOverride?: string;
  compact?: boolean;
}

export function ProvenanceBadge({
  lane,
  docId,
  docTitle,
  docDate,
  labelOverride,
  compact = false,
}: ProvenanceBadgeProps) {
  const formattedDate = docDate ? formatClinicalDate(docDate) : '';

  if (lane === 'general_leaflet') {
    const content = (
      <>
        <BookOpen className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        <span className="min-w-0 truncate">
          {labelOverride ?? 'General Clinic Leaflet'}
          {formattedDate ? ` · ${formattedDate}` : ''}
        </span>
      </>
    );
    const className =
      'inline-flex max-w-full items-center gap-1.5 rounded-full border border-leaflet-ink/20 bg-leaflet-soft px-2.5 py-1 text-xs font-medium text-leaflet-ink';
    return (
      <span className="inline-flex flex-wrap items-center gap-1.5">
        {docId ? (
          <Link
            to="/documents/$docId"
            params={{ docId: String(docId) }}
            className={`${className} pressable hover:border-leaflet-ink/40 hover:bg-leaflet-soft/80`}
          >
            {content}
          </Link>
        ) : (
          <span className={className}>{content}</span>
        )}
        {!compact ? (
          <span className="text-xs font-medium text-leaflet-ink">{LEAFLET_DISCLAIMER}</span>
        ) : null}
      </span>
    );
  }

  if (lane === 'my_history') {
    return (
      <span className="inline-flex max-w-full items-center gap-1.5 rounded-full border border-history-ink/20 bg-history-soft px-2.5 py-1 text-xs font-medium text-history-ink">
        <UserPen className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        <span className="min-w-0 truncate">
          {labelOverride ?? 'My History (You entered)'}
          {formattedDate ? ` · ${formattedDate}` : ''}
        </span>
      </span>
    );
  }

  const label = labelOverride ?? (docTitle ? `${docTitle}` : 'Clinic Record');
  const className =
    'inline-flex max-w-full items-center gap-1.5 rounded-full border border-teal-brand/20 bg-mint-tint px-2.5 py-1 text-xs font-medium text-teal-brand';
  const content = (
    <>
      <FileText className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span className="min-w-0 truncate">
        {label}
        {formattedDate ? ` · ${formattedDate}` : ''}
      </span>
    </>
  );

  if (docId) {
    return (
      <Link
        to="/documents/$docId"
        params={{ docId: String(docId) }}
        className={`${className} pressable hover:border-teal-brand/45 hover:bg-teal-brand/10`}
      >
        {content}
      </Link>
    );
  }
  return <span className={className}>{content}</span>;
}

export function CitationQuoteRow({ citation }: { citation: ProvenanceCitation }) {
  return (
    <div className="rounded-xl border border-border-soft/80 bg-white/80 p-3">
      <div className="mb-1.5 flex flex-wrap items-center gap-2">
        <ProvenanceBadge
          lane={citation.lane}
          docId={citation.doc_id}
          docTitle={citation.doc_title}
          docDate={citation.doc_date}
        />
      </div>
      <p className="text-sm leading-relaxed text-ink/90">“{citation.quote}”</p>
    </div>
  );
}
