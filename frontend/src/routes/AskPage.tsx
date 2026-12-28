import { useState, type FormEvent } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useSearch } from '@tanstack/react-router';
import { Check, Plus, Send, WifiOff } from 'lucide-react';
import { getOllamaStatusLabel, isDecisionQuestion, type AskCareBookMessage } from '@/api/aiHooks';
import { fetchJson } from '@/api/client';
import {
  conflictsQueryOptions,
  documentDetailQueryOptions,
  healthQueryOptions,
  useAddDoctorQuestion,
} from '@/api/queries';
import type { DocumentSearchResponse, ProvenanceCitation } from '@/api/types';
import { useToast } from '@/components/layout/ToastContext';
import { CitationQuoteRow, ProvenanceBadge } from '@/components/provenance/ProvenanceBadge';

const STARTER_QUESTIONS = [
  'Which medicine strips should I bring on 9 Feb?',
  'Did my blood sugar improve across 2026?',
  'Should I take 500 mg or 1000 mg of Metformin?',
  'Am I allergic to any medicines?',
  'When was my last urine kidney test?',
];

export function AskPage() {
  const search = useSearch({ from: '/ask' });
  const healthQuery = useQuery(healthQueryOptions());
  const conflictsQuery = useQuery(conflictsQueryOptions());
  const focusDocQuery = useQuery({
    ...documentDetailQueryOptions(search.docId ?? 0),
    enabled: Boolean(search.docId && search.docId > 0),
  });
  const addQuestion = useAddDoctorQuestion();
  const { notify } = useToast();

  const [input, setInput] = useState('');
  const [isSearching, setIsSearching] = useState(false);
  const [addedIds, setAddedIds] = useState<Set<string>>(new Set());
  const [messages, setMessages] = useState<AskCareBookMessage[]>([]);

  async function runPreviewQuery(rawQuestion: string) {
    const question = rawQuestion.trim();
    if (!question) return;

    const userMsg: AskCareBookMessage = {
      id: `u-${Date.now()}`,
      role: 'user',
      content: question,
      citations: [],
      mode: 'phase2_preview',
    };
    setMessages((prev) => [...prev, userMsg]);
    setInput('');
    setIsSearching(true);

    try {
      const searchRes = await fetchJson<DocumentSearchResponse>(
        `/api/v1/documents?q=${encodeURIComponent(question)}`
      );
      const decision = isDecisionQuestion(question);
      const citations: ProvenanceCitation[] = searchRes.items.slice(0, 3).map((doc) => ({
        lane: doc.provenance_lane,
        doc_id: doc.id,
        doc_title: doc.title,
        doc_date: doc.doc_date,
        history_item_id: null,
        quote: doc.match_snippet || doc.plain_summary.lines[0],
        disclaimer: doc.plain_summary.disclaimer,
      }));

      let replyContent: string;
      if (decision) {
        replyContent =
          'Only Dr. A. Sample can confirm which medicine or dose to take. Here are the matching notes from your records — you can add this question to your 9 February list.';
      } else if (citations.length === 0) {
        replyContent =
          'I couldn’t find information about that in your 10 medical documents. You can add it straight to your 9 February questions for Dr. A. Sample.';
      } else {
        replyContent = `Here ${searchRes.total === 1 ? 'is 1 matching note' : `are ${searchRes.total} matching notes`} from your records:`;
      }

      const metforminRule = conflictsQuery.data?.items.find(
        (c) => c.rule_code === 'DOC_METFORMIN_DOSE_CONFLICT'
      );
      const assistantMsg: AskCareBookMessage = {
        id: `a-${Date.now()}`,
        role: 'assistant',
        content: replyContent,
        citations,
        requiresDoctorDeferral: decision,
        suggestedQuestion:
          decision && question.toLowerCase().includes('metformin') && metforminRule?.suggested_question
            ? metforminRule.suggested_question
            : question,
        sourceRuleCode:
          decision && question.toLowerCase().includes('metformin')
            ? 'DOC_METFORMIN_DOSE_CONFLICT'
            : null,
        mode: 'phase2_preview',
      };
      setMessages((prev) => [...prev, assistantMsg]);
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          id: `e-${Date.now()}`,
          role: 'assistant',
          content:
            'CareBook couldn’t reach your saved records just now. Please make sure the app is running on this computer and try again.',
          citations: [],
          mode: 'offline_fallback',
        },
      ]);
    } finally {
      setIsSearching(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void runPreviewQuery(input);
  }

  function handleAddToPrep(msg: AskCareBookMessage) {
    const text = msg.suggestedQuestion ?? msg.content;
    const primary = msg.citations[0];
    addQuestion.mutate(
      {
        question_text: text,
        reason_text: 'Added from Ask CareBook',
        source_lane: primary?.lane ?? 'custom',
        source_doc_id: primary?.doc_id ?? null,
        source_rule_code: msg.sourceRuleCode ?? null,
        source_quote: primary?.quote ?? null,
      },
      {
        onSuccess: () => {
          setAddedIds((prev) => new Set(prev).add(msg.id));
          notify('Added to your 9 Feb doctor questions.');
        },
      }
    );
  }

  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-3xl font-bold tracking-tight text-ink">Ask CareBook</h1>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-teal-brand/20 bg-mint-tint px-3 py-1 text-xs font-medium text-teal-brand">
            <WifiOff className="h-3.5 w-3.5" aria-hidden="true" />
            {getOllamaStatusLabel(healthQuery.data?.ollama)}
          </span>
        </div>
        <p className="max-w-2xl text-base text-muted">
          Ask a question about your visits, lab results, medicines, or saved notes. Every answer
          shows which record it came from.
        </p>
      </header>

      {focusDocQuery.data ? (
        <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-border-soft bg-paper-surface px-4 py-3 text-sm">
          <span className="text-muted">Focusing on:</span>
          <ProvenanceBadge
            lane={focusDocQuery.data.provenance_lane}
            docId={focusDocQuery.data.id}
            docTitle={focusDocQuery.data.title}
            docDate={focusDocQuery.data.doc_date}
            compact
          />
        </div>
      ) : null}

      {/* Starter chips */}
      <div className="space-y-2">
        <p className="text-sm font-medium text-ink">Try asking:</p>
        <div className="chip-rail pb-1">
          {STARTER_QUESTIONS.map((q) => (
            <button
              key={q}
              type="button"
              onClick={() => void runPreviewQuery(q)}
              disabled={isSearching}
              className="pressable min-h-11 rounded-full border border-teal-brand/25 bg-paper-surface px-4 py-2 text-sm font-medium text-teal-brand hover:bg-mint-tint"
            >
              {q}
            </button>
          ))}
        </div>
      </div>

      {/* Conversation thread */}
      <div className="space-y-4">
        {messages.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-border-soft bg-paper-surface p-8 text-center text-sm text-muted">
            Tap a question above or type your own below to look through your health records.
          </div>
        ) : (
          messages.map((msg) => (
            <article
              key={msg.id}
              className={`rounded-2xl border p-4 sm:p-5 ${
                msg.role === 'user'
                  ? 'ml-auto max-w-xl border-teal-brand/20 bg-teal-brand text-white'
                  : 'border-border-soft bg-paper-surface text-ink'
              }`}
            >
              {msg.requiresDoctorDeferral ? (
                <p className="mb-2 inline-flex rounded-full bg-amber-soft px-2.5 py-0.5 text-xs font-semibold text-amber-ink">
                  Decision deferred to Dr. A. Sample
                </p>
              ) : null}
              <p className="text-sm leading-relaxed sm:text-base">{msg.content}</p>

              {msg.citations.length > 0 ? (
                <div className="mt-3 space-y-2">
                  {msg.citations.map((cite, idx) => (
                    <CitationQuoteRow key={`${msg.id}-c-${idx}`} citation={cite} />
                  ))}
                </div>
              ) : null}

              {msg.role === 'assistant' && msg.suggestedQuestion ? (
                <div className="mt-3">
                  {addedIds.has(msg.id) ? (
                    <span className="inline-flex min-h-10 items-center gap-1.5 rounded-xl bg-mint-tint px-3.5 py-1.5 text-sm font-medium text-teal-brand">
                      <Check className="h-4 w-4" aria-hidden="true" />
                      Added to 9 Feb questions
                    </span>
                  ) : (
                    <button
                      type="button"
                      onClick={() => handleAddToPrep(msg)}
                      disabled={addQuestion.isPending}
                      className="pressable inline-flex min-h-10 items-center gap-1.5 rounded-xl border border-teal-brand/30 bg-mint-tint px-3.5 py-1.5 text-sm font-semibold text-teal-brand hover:bg-teal-brand/10"
                    >
                      <Plus className="h-4 w-4" aria-hidden="true" />
                      Add to 9 Feb questions
                    </button>
                  )}
                </div>
              ) : null}
            </article>
          ))
        )}
      </div>

      {/* Composer */}
      <form
        onSubmit={handleSubmit}
        className="flex flex-col gap-2 rounded-2xl border border-border-soft bg-paper-surface p-3 sm:flex-row"
      >
        <label htmlFor="ask-input" className="sr-only">
          Ask a question about your health records
        </label>
        <input
          id="ask-input"
          type="text"
          enterKeyHint="send"
          autoComplete="off"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about a test, medicine strip, allergy, or note…"
          className="min-h-12 flex-1 rounded-xl border border-border-soft bg-paper px-4 py-2 text-ink placeholder:text-muted"
        />
        <button
          type="submit"
          disabled={isSearching || !input.trim()}
          className="pressable inline-flex min-h-12 items-center justify-center gap-2 rounded-xl bg-teal-brand px-5 py-2.5 text-sm font-semibold text-white hover:bg-teal-brand-hover disabled:opacity-50"
        >
          <Send className="h-4 w-4" aria-hidden="true" />
          {isSearching ? 'Checking…' : 'Check records'}
        </button>
      </form>
    </div>
  );
}
