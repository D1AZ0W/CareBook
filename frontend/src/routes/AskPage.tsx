import { useMemo, useState, type FormEvent } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useNavigate, useSearch } from '@tanstack/react-router';
import {
  CalendarCheck,
  Check,
  ChevronDown,
  ChevronUp,
  Loader2,
  Pill,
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
import { formatChatTimestamp } from '@/lib/format';

const STARTER_QUESTIONS = [
  'Should I take 500 mg or 1000 mg of Metformin tonight?',
  'How did my blood sugar, blood pressure, and weight improve in 2026?',
  'Which medicine strips should I bring to my next visit?',
  'Am I allergic to any medicines, and what happened in July?',
];

interface QATurn {
  id: number;
  question: string;
  askedAt: string;
  answer: ChatMessageOut | null;
}

function pairMessagesToTurns(messages: ChatMessageOut[]): QATurn[] {
  const turns: QATurn[] = [];
  for (const msg of messages) {
    if (msg.role === 'user') {
      turns.push({
        id: msg.id,
        question: msg.content,
        askedAt: msg.created_at,
        answer: null,
      });
    } else if (turns.length > 0 && turns[turns.length - 1].answer === null) {
      turns[turns.length - 1].answer = msg;
    } else {
      turns.push({
        id: msg.id,
        question: 'Earlier note',
        askedAt: msg.created_at,
        answer: msg,
      });
    }
  }
  return turns.reverse();
}

function getModeBadge(answer: ChatMessageOut, ollamaReady: boolean) {
  if (answer.is_uncertain) return null;
  if (!answer.used_fallback && answer.citations.length === 0) return null;
  if (
    answer.fallback_reason === 'safety_gate' ||
    (!answer.fallback_reason && answer.used_fallback && answer.defer_to_doctor && ollamaReady)
  ) {
    return {
      label: 'Safety check · Verified records',
      className: 'bg-mint-tint text-teal-brand',
    };
  }
  if (answer.fallback_reason === 'validation_fallback') {
    return {
      label: 'Verified records',
      className: 'bg-mint-tint text-teal-brand',
    };
  }
  if (answer.used_fallback) {
    return {
      label: 'Offline fallback',
      className: 'bg-paper text-muted',
    };
  }
  return {
    label: 'Answered from your records',
    className: 'bg-mint-tint text-teal-brand',
  };
}

function isMedicineRelatedAnswer(answer: ChatMessageOut, question: string): boolean {
  if (
    answer.source_rule_code &&
    /METFORMIN|MED|STRIP|STATIN|AMLODIPINE|AZITHROMYCIN|LOSARTAN|ATORVASTATIN/.test(
      answer.source_rule_code
    )
  ) {
    return true;
  }
  const sanitized = `${question} ${answer.content}`.replace(/general medicine/gi, '');
  return /\b(medicine|medicines|strip|strips|metformin|losartan|atorvastatin|amlodipine|azithromycin|dose)\b/i.test(
    sanitized
  );
}

function isVisitRelatedAnswer(answer: ChatMessageOut, question: string): boolean {
  if (
    answer.citations.some(
      (c) =>
        /upcoming visit|previous visit|visit outcome|rescheduled visit/i.test(c.label)
    )
  ) {
    return true;
  }
  return /\b(appointment|next visit|visit prep|fasting|fast tomorrow|skip breakfast|without breakfast|without food|about breakfast|empty stomach|coming up|missed your|replacement appointment|moved .* to|book again|reschedule in visit prep)\b/i.test(
    `${question} ${answer.content}`
  );
}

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
  const [pendingQuestion, setPendingQuestion] = useState<string | null>(null);
  const [lastFailedQuestion, setLastFailedQuestion] = useState<string | null>(null);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const [expandedIds, setExpandedIds] = useState<Set<number>>(new Set());

  const ollamaReady = isOllamaReady(healthQuery.data?.ollama);
  const messages = chatQuery.data?.items ?? [];
  const turns = useMemo(() => pairMessagesToTurns(messages), [messages]);
  const answeredTurns = useMemo(() => turns.filter((t) => t.answer !== null), [turns]);
  const groupedTurns = useMemo(() => {
    const groups: { turn: QATurn; repeatCount: number }[] = [];
    const indexByQuestion = new Map<string, number>();
    for (const turn of answeredTurns) {
      const key = turn.question.trim().toLowerCase();
      const existingIdx = indexByQuestion.get(key);
      if (existingIdx !== undefined) {
        groups[existingIdx].repeatCount += 1;
      } else {
        indexByQuestion.set(key, groups.length);
        groups.push({ turn, repeatCount: 1 });
      }
    }
    return groups;
  }, [answeredTurns]);
  const isAnswering = askMutation.isPending && Boolean(pendingQuestion);
  const latestGroup = isAnswering ? null : (groupedTurns[0] ?? null);
  const earlierGroups = isAnswering ? groupedTurns : groupedTurns.slice(1);

  const askedQuestions = useMemo(() => {
    const set = new Set<string>();
    for (const t of turns) {
      set.add(t.question.trim().toLowerCase());
    }
    return set;
  }, [turns]);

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
    setPendingQuestion(question);
    setLastFailedQuestion(null);
    setShowSuggestions(false);
    askMutation.mutate(
      {
        question,
        focus_doc_id: search.docId ?? null,
      },
      {
        onError: () => setLastFailedQuestion(question),
        onSettled: () => setPendingQuestion(null),
      }
    );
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
        onSuccess: () => notify('Added to your visit questions.'),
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

  function toggleEarlierTurn(id: number) {
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function renderAnswerBody(answer: ChatMessageOut, question: string) {
    const added = isAlreadyInQuestions(answer);
    const modeBadge = getModeBadge(answer, ollamaReady);
    const showMedsLink = isMedicineRelatedAnswer(answer, question);
    const showVisitLink = isVisitRelatedAnswer(answer, question);
    const noUpcoming = answer.content.toLowerCase().includes('do not have an upcoming appointment');

    return (
      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          {answer.defer_to_doctor ? (
            <span className="inline-flex rounded-full bg-amber-soft px-2.5 py-0.5 text-xs font-semibold text-amber-ink">
              Decision deferred to Dr. A. Sample
            </span>
          ) : null}
          {answer.is_uncertain ? (
            <span className="inline-flex rounded-full bg-leaflet-soft px-2.5 py-0.5 text-xs font-semibold text-leaflet-ink">
              Not found in your records
            </span>
          ) : null}
          {modeBadge ? (
            <span
              className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ${modeBadge.className}`}
            >
              {modeBadge.label}
            </span>
          ) : null}
        </div>

        <p className="whitespace-pre-line text-sm leading-relaxed text-ink sm:text-base">
          {answer.content}
        </p>

        {answer.citations.length > 0 ? (
          <div className="space-y-2">
            {answer.citations.map((cite, idx) => (
              <div
                key={`${answer.id}-c-${idx}`}
                className="rounded-xl border border-border-soft/80 bg-paper p-3"
              >
                <div className="mb-1.5 flex flex-wrap items-center gap-2">
                  <ProvenanceBadge
                    lane={aiSourceToLane(cite.source_type)}
                    docId={cite.doc_id}
                    docTitle={cite.label}
                    docDate={cite.date}
                    labelOverride={cite.source_type === 'my_history' ? cite.label : undefined}
                  />
                </div>
                <p className="text-sm leading-relaxed text-ink/90">“{cite.excerpt}”</p>
              </div>
            ))}
          </div>
        ) : null}

        {answer.suggested_doctor_question || showMedsLink || showVisitLink ? (
          <div className="flex flex-wrap items-center gap-2 pt-0.5">
            {answer.suggested_doctor_question ? (
              added ? (
                <span className="inline-flex min-h-10 items-center gap-1.5 rounded-xl border border-teal-brand/20 bg-mint-tint px-3.5 py-1.5 text-sm font-medium text-teal-brand">
                  <Check className="h-4 w-4 shrink-0" aria-hidden="true" />
                  In your visit questions
                </span>
              ) : (
                <button
                  type="button"
                  onClick={() => handleAddToPrep(answer)}
                  disabled={addQuestion.isPending}
                  className="pressable inline-flex min-h-11 items-center gap-1.5 rounded-xl bg-teal-brand px-4 py-2 text-sm font-semibold text-white hover:bg-teal-brand-hover disabled:opacity-60"
                >
                  <Plus className="h-4 w-4 shrink-0" aria-hidden="true" />
                  Add to visit questions
                </button>
              )
            ) : null}
            {showVisitLink ? (
              <Link
                to="/prep"
                className="pressable inline-flex min-h-11 items-center gap-1.5 rounded-xl border border-teal-brand/25 bg-paper-surface px-3.5 py-2 text-sm font-semibold text-teal-brand hover:bg-mint-tint"
              >
                <CalendarCheck className="h-4 w-4 shrink-0" aria-hidden="true" />
                {noUpcoming ? 'Add next appointment' : 'Open Visit Prep'}
              </Link>
            ) : null}
            {showMedsLink ? (
              <Link
                to="/history"
                search={{ tab: 'medicines', filter: 'all' }}
                className="pressable inline-flex min-h-11 items-center gap-1.5 rounded-xl border border-teal-brand/25 bg-paper-surface px-3.5 py-2 text-sm font-semibold text-teal-brand hover:bg-mint-tint"
              >
                <Pill className="h-4 w-4 shrink-0" aria-hidden="true" />
                Open Medicines &amp; Strips
              </Link>
            ) : null}
          </div>
        ) : null}
      </div>
    );
  }

  const chipsVisible = turns.length === 0 || showSuggestions;

  return (
    <div className="space-y-5">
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
                onSuccess: () => {
                  setExpandedIds(new Set());
                  setShowSuggestions(false);
                  setLastFailedQuestion(null);
                  notify('Chat history cleared.');
                },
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

      {/* Sticky Ask input bar right under the subtitle */}
      <div className="sticky top-[57px] z-20 -mx-1 rounded-2xl bg-paper/95 p-1 backdrop-blur-sm lg:top-[61px]">
        <form
          onSubmit={handleSubmit}
          className="flex flex-col gap-2 rounded-2xl border border-border-soft bg-paper-surface p-3 shadow-sm sm:flex-row"
        >
          <label htmlFor="ask-input" className="sr-only">
            Ask a question about your health records
          </label>
          <input
            id="ask-input"
            name="question"
            maxLength={2000}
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

      {/* Compact suggestion chips directly under input bar */}
      <div className="space-y-2">
        <div className="flex items-center justify-between gap-2">
          {turns.length === 0 ? (
            <p className="text-sm font-medium text-ink">Try asking:</p>
          ) : (
            <button
              type="button"
              aria-expanded={showSuggestions}
              onClick={() => setShowSuggestions((prev) => !prev)}
              className="pressable inline-flex min-h-9 items-center gap-1.5 rounded-lg px-2 py-1 text-sm font-medium text-teal-brand hover:bg-mint-tint"
            >
              <span>{showSuggestions ? 'Hide suggestions' : 'Try another question'}</span>
              {showSuggestions ? (
                <ChevronUp className="h-4 w-4" aria-hidden="true" />
              ) : (
                <ChevronDown className="h-4 w-4" aria-hidden="true" />
              )}
            </button>
          )}
        </div>

        {chipsVisible ? (
          <div className="flex flex-wrap gap-2">
            {STARTER_QUESTIONS.map((q) => {
              const alreadyAsked = askedQuestions.has(q.trim().toLowerCase());
              return (
                <button
                  key={q}
                  type="button"
                  onClick={() => submitQuestion(q)}
                  disabled={askMutation.isPending}
                  className={`pressable inline-flex min-h-10 items-center gap-1.5 rounded-full border px-3.5 py-1.5 text-left text-sm font-medium disabled:opacity-50 ${
                    alreadyAsked
                      ? 'border-border-soft bg-paper text-muted opacity-65 hover:opacity-100'
                      : 'border-teal-brand/25 bg-paper-surface text-teal-brand hover:bg-mint-tint'
                  }`}
                >
                  {alreadyAsked ? (
                    <Check className="h-3.5 w-3.5 shrink-0 text-teal-brand" aria-hidden="true" />
                  ) : null}
                  <span>{q}</span>
                </button>
              );
            })}
          </div>
        ) : null}
      </div>

      {/* Newest-first Q&A cards */}
      <div className="space-y-4">
        {askMutation.isPending && pendingQuestion ? (
          <article
            role="status"
            className="space-y-3 rounded-2xl border border-teal-brand/25 bg-mint-tint p-4 sm:p-5"
          >
            <p className="text-xs font-medium text-teal-brand">Answering now…</p>
            <p className="text-base font-semibold text-ink">{pendingQuestion}</p>
            <div className="flex items-center gap-2.5 text-sm font-medium text-teal-brand">
              <Loader2 className="h-4 w-4 shrink-0 animate-spin" aria-hidden="true" />
              <span>Reading your records and checking safety notes…</span>
            </div>
          </article>
        ) : null}

        {chatQuery.isLoading ? (
          <div className="h-28 animate-pulse rounded-2xl bg-border-soft/50" />
        ) : chatQuery.isError ? (
          <div className="rounded-2xl border border-urgent-ink/25 bg-urgent-soft p-5 text-sm text-ink">
            Could not load your saved chat messages. Make sure CareBook is running on this computer
            and refresh.
          </div>
        ) : !latestGroup && !askMutation.isPending ? (
          <div className="rounded-2xl border border-dashed border-border-soft bg-paper-surface p-8 text-center text-sm text-muted">
            Tap a question above or type your own to ask CareBook using your saved records.
          </div>
        ) : null}

        {lastFailedQuestion ? (
          <div
            role="alert"
            className="rounded-2xl border border-urgent-ink/25 bg-urgent-soft p-4 text-sm text-ink"
          >
            <p className="font-semibold text-urgent-ink">Could not answer your last question</p>
            <p className="mt-1 text-ink/85">
              “{lastFailedQuestion}” did not go through. Make sure CareBook is running on this
              computer and try again.
            </p>
          </div>
        ) : null}

        {latestGroup ? (
          <article
            key={latestGroup.turn.id}
            className="space-y-4 rounded-2xl border border-border-soft bg-paper-surface p-4 sm:p-5"
          >
            <div className="border-b border-border-soft/70 pb-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
                <span className="inline-flex items-center gap-2 font-semibold text-teal-brand">
                  Latest question
                  {latestGroup.repeatCount > 1 ? (
                    <span className="tabular-nums rounded-full bg-mint-tint px-2 py-0.5 text-[11px] font-medium text-teal-brand">
                      Asked {latestGroup.repeatCount}×
                    </span>
                  ) : null}
                </span>
                <span className="tabular-nums">{formatChatTimestamp(latestGroup.turn.askedAt)}</span>
              </div>
              <p className="mt-1 text-base font-semibold text-ink sm:text-lg">
                {latestGroup.turn.question}
              </p>
            </div>

            {latestGroup.turn.answer
              ? renderAnswerBody(latestGroup.turn.answer, latestGroup.turn.question)
              : null}
          </article>
        ) : null}

        {earlierGroups.length > 0 ? (
          <section aria-labelledby="earlier-questions-heading" className="space-y-2.5 pt-1">
            <h2
              id="earlier-questions-heading"
              className="tabular-nums text-sm font-semibold text-muted"
            >
              Earlier questions ({earlierGroups.length})
            </h2>
            <ul className="divide-y divide-border-soft overflow-hidden rounded-2xl border border-border-soft bg-paper-surface">
              {earlierGroups.map(({ turn, repeatCount }) => {
                const isExpanded = expandedIds.has(turn.id);
                const modeBadge = turn.answer ? getModeBadge(turn.answer, ollamaReady) : null;
                return (
                  <li key={turn.id}>
                    <button
                      type="button"
                      aria-expanded={isExpanded}
                      onClick={() => toggleEarlierTurn(turn.id)}
                      className="pressable flex min-h-13 w-full items-center gap-3 px-4 py-3 text-left hover:bg-paper"
                    >
                      <span className="min-w-0 flex-1 truncate text-sm font-medium text-ink sm:text-[15px]">
                        {turn.question}
                      </span>
                      <span className="hidden shrink-0 items-center gap-2 sm:flex">
                        {repeatCount > 1 ? (
                          <span className="tabular-nums whitespace-nowrap rounded-full bg-paper px-2 py-0.5 text-[11px] font-medium text-muted">
                            Asked {repeatCount}×
                          </span>
                        ) : null}
                        {modeBadge ? (
                          <span
                            className={`whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-medium ${modeBadge.className}`}
                          >
                            {modeBadge.label}
                          </span>
                        ) : turn.answer?.is_uncertain ? (
                          <span className="whitespace-nowrap rounded-full bg-leaflet-soft px-2 py-0.5 text-[11px] font-medium text-leaflet-ink">
                            Not found
                          </span>
                        ) : null}
                        <span className="tabular-nums whitespace-nowrap text-xs text-muted">
                          {formatChatTimestamp(turn.askedAt)}
                        </span>
                      </span>
                      {isExpanded ? (
                        <ChevronUp className="h-4 w-4 shrink-0 text-muted" aria-hidden="true" />
                      ) : (
                        <ChevronDown className="h-4 w-4 shrink-0 text-muted" aria-hidden="true" />
                      )}
                    </button>

                    {isExpanded ? (
                      <div className="space-y-3 border-t border-border-soft/70 bg-paper/45 px-4 py-4">
                        <div className="flex flex-wrap items-center justify-between gap-2 sm:hidden">
                          {modeBadge ? (
                            <span
                              className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${modeBadge.className}`}
                            >
                              {modeBadge.label}
                            </span>
                          ) : null}
                          <span className="tabular-nums text-xs text-muted">
                            {formatChatTimestamp(turn.askedAt)}
                          </span>
                        </div>
                        <p className="text-sm font-semibold text-ink">{turn.question}</p>
                        {turn.answer ? renderAnswerBody(turn.answer, turn.question) : null}
                      </div>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          </section>
        ) : null}
      </div>
    </div>
  );
}
