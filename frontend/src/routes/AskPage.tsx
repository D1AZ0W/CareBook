import { useMemo, useState, type FormEvent } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useNavigate, useSearch } from '@tanstack/react-router';
import {
  Check,
  Loader2,
  Plus,
  Send,
  Sparkles,
  Trash2,
  WifiOff,
  X,
} from 'lucide-react';
import { aiSourceToLane, getOllamaStatusLabel, isOllamaReady } from '@/api/aiHooks';
import {
  chatHistoryQueryOptions,
  documentDetailQueryOptions,
  healthQueryOptions,
  prepQueryOptions,
  useAddDoctorQuestion,
  useAskCareBook,
  useClearChat,
} from '@/api/queries';
import type { ChatMessageOut } from '@/api/types';
import { useToast } from '@/components/layout/ToastContext';
import { ProvenanceBadge } from '@/components/provenance/ProvenanceBadge';

const STARTER_QUESTIONS = [
  'Should I take 500 mg or 1000 mg of Metformin tonight?',
  'How did my blood sugar, blood pressure, and weight improve in 2026?',
  'Which medicine strips should I bring to my 9 Feb visit?',
  'Am I allergic to any medicines, and what happened in July?',
];

export function AskPage() {
  const navigate = useNavigate({ from: '/ask' });
  const search = useSearch({ from: '/ask' });
  const healthQuery = useQuery(healthQueryOptions());
  const chatQuery = useQuery(chatHistoryQueryOptions());
  const prepQuery = useQuery(prepQueryOptions());
  const focusDocQuery = useQuery({
    ...documentDetailQueryOptions(search.docId ?? 0),
    enabled: Boolean(search.docId && search.docId > 0),
  });
  const askMutation = useAskCareBook();
  const clearMutation = useClearChat();
  const addQuestion = useAddDoctorQuestion();
  const { notify } = useToast();

  const [input, setInput] = useState('');

  const ollamaReady = isOllamaReady(healthQuery.data?.ollama);
  const messages = chatQuery.data?.items ?? [];

  const savedQuestionKeys = useMemo(() => {
    const ruleCodes = new Set<string>();
    const texts = new Set<string>();
    for (const q of prepQuery.data?.questions ?? []) {
      if (q.source_rule_code) ruleCodes.add(q.source_rule_code);
      texts.add(q.question_text.trim().toLowerCase());
    }
    return { ruleCodes, texts };
  }, [prepQuery.data?.questions]);

  function submitQuestion(raw: string) {
    const question = raw.trim();
    if (!question || askMutation.isPending) return;
    setInput('');
    askMutation.mutate({
      question,
      focus_doc_id: search.docId ?? null,
    });
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    submitQuestion(input);
  }

  function handleAddToPrep(msg: ChatMessageOut) {
    if (!msg.suggested_doctor_question) return;
    const primary = msg.citations[0];
    const sourceLane = primary ? aiSourceToLane(primary.source_type) : 'custom';
    addQuestion.mutate(
      {
        question_text: msg.suggested_doctor_question,
        reason_text: 'Added from Ask CareBook',
        source_lane: sourceLane,
        source_doc_id: primary?.doc_id ?? null,
        source_rule_code: msg.source_rule_code ?? null,
        source_quote: primary?.excerpt ?? null,
      },
      {
        onSuccess: () => notify('Added to your 9 Feb doctor questions.'),
      }
    );
  }

  function isAlreadyInQuestions(msg: ChatMessageOut): boolean {
    if (msg.source_rule_code && savedQuestionKeys.ruleCodes.has(msg.source_rule_code)) {
      return true;
    }
    if (!msg.suggested_doctor_question) return false;
    return savedQuestionKeys.texts.has(msg.suggested_doctor_question.trim().toLowerCase());
  }

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-3xl font-bold tracking-tight text-ink">Ask CareBook</h1>
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium ${
                ollamaReady
                  ? 'border-teal-brand/25 bg-mint-tint text-teal-brand'
                  : 'border-border-soft bg-paper-surface text-muted'
              }`}
            >
              {ollamaReady ? (
                <Sparkles className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              ) : (
                <WifiOff className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              )}
              {getOllamaStatusLabel(healthQuery.data?.ollama)}
            </span>
          </div>
          <p className="max-w-2xl text-base text-muted">
            Ask about your visits, labs, medicines, or saved notes. Every answer cites whether it
            came from a Clinic Record, the General Leaflet, or your My History.
          </p>
        </div>

        {messages.length > 0 ? (
          <button
            type="button"
            disabled={clearMutation.isPending}
            onClick={() =>
              clearMutation.mutate(undefined, {
                onSuccess: () => notify('Chat history cleared.'),
              })
            }
            className="pressable inline-flex min-h-11 items-center gap-1.5 rounded-xl border border-border-soft bg-paper-surface px-3.5 py-2 text-sm font-medium text-muted hover:bg-urgent-soft hover:text-urgent-ink disabled:opacity-60"
          >
            <Trash2 className="h-4 w-4 shrink-0" aria-hidden="true" />
            Clear chat
          </button>
        ) : null}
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
          <button
            type="button"
            onClick={() => navigate({ search: { docId: undefined }, replace: true })}
            aria-label="Clear focused document"
            className="pressable ml-auto inline-flex h-8 w-8 items-center justify-center rounded-lg text-muted hover:bg-mint-tint hover:text-ink"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      ) : null}

      {/* 4 realistic starter chips */}
      <div className="space-y-2">
        <p className="text-sm font-medium text-ink">Try asking:</p>
        <div className="flex flex-wrap gap-2">
          {STARTER_QUESTIONS.map((q) => (
            <button
              key={q}
              type="button"
              onClick={() => submitQuestion(q)}
              disabled={askMutation.isPending}
              className="pressable min-h-11 rounded-full border border-teal-brand/25 bg-paper-surface px-4 py-2 text-left text-sm font-medium text-teal-brand hover:bg-mint-tint disabled:opacity-60"
            >
              {q}
            </button>
          ))}
        </div>
      </div>

      {/* Conversation thread */}
      <div className="space-y-4">
        {chatQuery.isLoading ? (
          <div className="h-28 animate-pulse rounded-2xl bg-border-soft/50" />
        ) : chatQuery.isError ? (
          <div className="rounded-2xl border border-urgent-ink/25 bg-urgent-soft p-5 text-sm text-ink">
            Could not load your saved chat messages. Make sure CareBook is running on this computer
            and refresh.
          </div>
        ) : messages.length === 0 && !askMutation.isPending ? (
          <div className="rounded-2xl border border-dashed border-border-soft bg-paper-surface p-8 text-center text-sm text-muted">
            Tap a question above or type your own below to ask CareBook using your saved records.
          </div>
        ) : (
          messages.map((msg) => {
            const added = isAlreadyInQuestions(msg);
            return (
              <article
                key={msg.id}
                className={`rounded-2xl border p-4 sm:p-5 ${
                  msg.role === 'user'
                    ? 'ml-auto max-w-xl border-teal-brand/20 bg-teal-brand text-white'
                    : 'border-border-soft bg-paper-surface text-ink'
                }`}
              >
                {msg.role === 'assistant' ? (
                  <div className="mb-2.5 flex flex-wrap items-center gap-2">
                    {msg.defer_to_doctor ? (
                      <span className="inline-flex rounded-full bg-amber-soft px-2.5 py-0.5 text-xs font-semibold text-amber-ink">
                        Decision deferred to Dr. A. Sample
                      </span>
                    ) : null}
                    {msg.is_uncertain ? (
                      <span className="inline-flex rounded-full bg-leaflet-soft px-2.5 py-0.5 text-xs font-semibold text-leaflet-ink">
                        Not found in your records
                      </span>
                    ) : null}
                    {!msg.is_uncertain ? (
                      <span
                        className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ${
                          msg.used_fallback
                            ? 'bg-paper text-muted'
                            : 'bg-mint-tint text-teal-brand'
                        }`}
                      >
                        {msg.used_fallback ? 'Verified records (offline fallback)' : 'Local AI · grounded'}
                      </span>
                    ) : null}
                  </div>
                ) : null}

                <p className="text-sm leading-relaxed sm:text-base">{msg.content}</p>

                {msg.citations.length > 0 ? (
                  <div className="mt-3 space-y-2">
                    {msg.citations.map((cite, idx) => (
                      <div
                        key={`${msg.id}-c-${idx}`}
                        className="rounded-xl border border-border-soft/80 bg-paper p-3"
                      >
                        <div className="mb-1.5 flex flex-wrap items-center gap-2">
                          <ProvenanceBadge
                            lane={aiSourceToLane(cite.source_type)}
                            docId={cite.doc_id}
                            docTitle={cite.label}
                            docDate={cite.date}
                            labelOverride={
                              cite.source_type === 'my_history' ? cite.label : undefined
                            }
                          />
                        </div>
                        <p className="text-sm leading-relaxed text-ink/90">“{cite.excerpt}”</p>
                      </div>
                    ))}
                  </div>
                ) : null}

                {msg.role === 'assistant' && msg.suggested_doctor_question ? (
                  <div className="mt-3.5">
                    {added ? (
                      <span className="inline-flex min-h-10 items-center gap-1.5 rounded-xl border border-teal-brand/20 bg-mint-tint px-3.5 py-1.5 text-sm font-medium text-teal-brand">
                        <Check className="h-4 w-4 shrink-0" aria-hidden="true" />
                        In your 9 Feb questions
                      </span>
                    ) : (
                      <button
                        type="button"
                        onClick={() => handleAddToPrep(msg)}
                        disabled={addQuestion.isPending}
                        className="pressable inline-flex min-h-11 items-center gap-1.5 rounded-xl bg-teal-brand px-4 py-2 text-sm font-semibold text-white hover:bg-teal-brand-hover disabled:opacity-60"
                      >
                        <Plus className="h-4 w-4 shrink-0" aria-hidden="true" />
                        Add to 9 Feb questions
                      </button>
                    )}
                  </div>
                ) : null}
              </article>
            );
          })
        )}

        {askMutation.isPending ? (
          <div
            role="status"
            className="flex items-center gap-3 rounded-2xl border border-teal-brand/20 bg-mint-tint p-4 text-sm font-medium text-teal-brand"
          >
            <Loader2 className="h-4 w-4 shrink-0 animate-spin" aria-hidden="true" />
            <span>Reading your records and checking safety notes…</span>
          </div>
        ) : null}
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
          disabled={askMutation.isPending || !input.trim()}
          className="pressable inline-flex min-h-12 items-center justify-center gap-2 rounded-xl bg-teal-brand px-5 py-2.5 text-sm font-semibold text-white hover:bg-teal-brand-hover disabled:opacity-50"
        >
          <Send className="h-4 w-4" aria-hidden="true" />
          {askMutation.isPending ? 'Thinking…' : 'Ask CareBook'}
        </button>
      </form>
    </div>
  );
}
