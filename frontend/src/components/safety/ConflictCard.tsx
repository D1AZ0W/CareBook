import { AlertTriangle, Check, Info, Plus, ShieldAlert } from 'lucide-react';
import { useAddDoctorQuestion } from '@/api/queries';
import type { ConflictItem } from '@/api/types';
import { useToast } from '@/components/layout/ToastContext';
import { CitationQuoteRow, ProvenanceBadge } from '@/components/provenance/ProvenanceBadge';

export function getConflictKey(conflict: ConflictItem, idx: number): string {
  return `${conflict.rule_code}-${conflict.citations[0]?.history_item_id ?? idx}`;
}

interface ConflictCardProps {
  conflict: ConflictItem;
  showQuotesByDefault?: boolean;
}

export function ConflictCard({ conflict, showQuotesByDefault = false }: ConflictCardProps) {
  const addQuestion = useAddDoctorQuestion();
  const { notify } = useToast();

  const isUrgent = conflict.severity === 'urgent';
  const isAmber = conflict.severity === 'amber';

  const containerClass = isUrgent
    ? 'border-urgent-ink/35 bg-urgent-soft text-ink'
    : isAmber
      ? 'border-amber-notice/35 bg-amber-soft/75 text-ink'
      : 'border-teal-brand/20 bg-mint-tint text-ink';

  const badgeClass = isUrgent
    ? 'bg-urgent-ink text-white'
    : isAmber
      ? 'bg-amber-notice text-white'
      : 'bg-teal-brand/15 text-teal-brand';

  const badgeText = isUrgent
    ? 'Urgent safety check'
    : isAmber
      ? 'Check with Dr. A. Sample'
      : 'Helpful reminder';

  const Icon = isUrgent ? ShieldAlert : isAmber ? AlertTriangle : Info;

  function handleAddQuestion() {
    if (!conflict.suggested_question || conflict.already_in_questions) return;
    const primaryCite = conflict.citations[0];
    addQuestion.mutate(
      {
        question_text: conflict.suggested_question,
        reason_text: conflict.message,
        source_lane: primaryCite?.lane ?? 'custom',
        source_doc_id: primaryCite?.doc_id ?? null,
        source_rule_code: conflict.rule_code,
        source_quote: primaryCite?.quote ?? null,
      },
      {
        onSuccess: () => notify('Added to your 9 Feb doctor questions.'),
      }
    );
  }

  return (
    <article className={`rounded-2xl border p-4 sm:p-5 ${containerClass}`}>
      <div className="flex flex-wrap items-center gap-2">
        <span
          className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${badgeClass}`}
        >
          <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          {badgeText}
        </span>
        {conflict.citations.map((cite, idx) => (
          <ProvenanceBadge
            key={`${conflict.rule_code}-${idx}`}
            lane={cite.lane}
            docId={cite.doc_id}
            docTitle={cite.doc_title}
            docDate={cite.doc_date}
            compact
          />
        ))}
      </div>

      <h3 className="mt-3 text-base font-semibold leading-snug text-ink sm:text-lg">
        {conflict.title}
      </h3>
      <p className="mt-1.5 text-sm leading-relaxed text-ink/90 sm:text-base">{conflict.message}</p>
      <p className="mt-2 text-sm font-medium text-ink">{conflict.patient_action}</p>

      {conflict.citations.length > 0 ? (
        <details className="mt-3" open={showQuotesByDefault}>
          <summary className="cursor-pointer select-none text-sm font-medium text-teal-brand hover:text-teal-brand-hover">
            View source quotes ({conflict.citations.length})
          </summary>
          <div className="mt-2 space-y-2">
            {conflict.citations.map((cite, idx) => (
              <CitationQuoteRow key={`${conflict.rule_code}-q-${idx}`} citation={cite} />
            ))}
          </div>
        </details>
      ) : null}

      {conflict.suggested_question ? (
        <div className="mt-4">
          {conflict.already_in_questions ? (
            <span className="inline-flex min-h-11 items-center gap-1.5 rounded-xl border border-teal-brand/25 bg-white/90 px-4 py-2 text-sm font-medium text-teal-brand">
              <Check className="h-4 w-4 shrink-0" aria-hidden="true" />
              In your 9 Feb questions
            </span>
          ) : (
            <button
              type="button"
              onClick={handleAddQuestion}
              disabled={addQuestion.isPending}
              className="pressable inline-flex min-h-11 items-center gap-2 rounded-xl bg-teal-brand px-4 py-2.5 text-sm font-semibold text-white hover:bg-teal-brand-hover disabled:opacity-60"
            >
              <Plus className="h-4 w-4 shrink-0" aria-hidden="true" />
              {addQuestion.isPending ? 'Adding…' : 'Add to 9 Feb questions'}
            </button>
          )}
        </div>
      ) : null}
    </article>
  );
}
