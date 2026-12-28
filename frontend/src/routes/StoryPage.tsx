import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from '@tanstack/react-router';
import {
  ArrowRight,
  CalendarCheck,
  CheckCircle2,
  Clock,
  ShieldAlert,
  Sparkles,
} from 'lucide-react';
import { storyQueryOptions, trendsQueryOptions } from '@/api/queries';
import { TrendSparkCard } from '@/components/charts/TrendSparkCard';
import { ProvenanceBadge } from '@/components/provenance/ProvenanceBadge';
import { ConflictCard } from '@/components/safety/ConflictCard';
import { formatClinicalDate } from '@/lib/format';

export function StoryPage() {
  const storyQuery = useQuery(storyQueryOptions());
  const trendsQuery = useQuery(trendsQueryOptions());
  const [showAllMetrics, setShowAllMetrics] = useState(false);

  if (storyQuery.isLoading) {
    return (
      <div className="space-y-6" aria-busy="true">
        <div className="h-36 animate-pulse rounded-3xl bg-border-soft/50" />
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="h-52 animate-pulse rounded-2xl bg-border-soft/40" />
          <div className="h-52 animate-pulse rounded-2xl bg-border-soft/40" />
          <div className="h-52 animate-pulse rounded-2xl bg-border-soft/40" />
          <div className="h-52 animate-pulse rounded-2xl bg-border-soft/40" />
        </div>
      </div>
    );
  }

  if (storyQuery.isError || !storyQuery.data) {
    return (
      <div className="rounded-2xl border border-urgent-ink/25 bg-urgent-soft p-6 text-ink">
        <h1 className="text-xl font-semibold text-urgent-ink">Could not load your health story</h1>
        <p className="mt-2 text-sm text-ink/85">
          Check that the local CareBook backend is running on <code>127.0.0.1:8000</code>, then
          refresh this page.
        </p>
      </div>
    );
  }

  const story = storyQuery.data;
  const allMetrics = trendsQuery.data?.metrics ?? story.headline_metrics;
  const visibleMetrics = showAllMetrics ? allMetrics : story.headline_metrics;

  return (
    <div className="space-y-8">
      {/* Direction 2 Hero — My 2026 Health Story & Feb 9 Prep */}
      <section className="rounded-3xl border border-teal-brand/15 bg-mint-tint p-5 sm:p-8">
        <div className="flex flex-col gap-5 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0 max-w-2xl">
            <p className="tabular-nums text-sm font-medium text-teal-brand">
              Today’s note date: {formatClinicalDate(story.reference_date)} · Patient{' '}
              {story.patient.patient_no}
            </p>
            <h1 className="mt-2 text-3xl font-bold tracking-tight text-ink sm:text-4xl">
              My 2026 Health Story
            </h1>
            <p className="mt-3 text-base leading-relaxed text-ink/85 sm:text-lg">
              Welcome back, {story.patient.name.split(' ')[0]}. Across 10 medical documents this
              year, every main number moved in the right direction — lower blood sugar, lower
              blood pressure, lighter weight, clear eyes, and your flu shot done.
            </p>
          </div>

          <Link
            to="/prep"
            className="pressable flex shrink-0 flex-col rounded-2xl border border-teal-brand/25 bg-paper-surface px-5 py-4 hover:border-teal-brand/50"
          >
            <span className="flex items-center gap-1.5 text-xs font-semibold text-teal-brand">
              <CalendarCheck className="h-4 w-4" aria-hidden="true" />
              Next visit
            </span>
            <span className="tabular-nums mt-1 text-3xl font-bold text-ink">
              {story.days_until_visit} days
            </span>
            <span className="mt-0.5 text-sm text-muted">
              {formatClinicalDate(story.followup_date)} · Fasting
            </span>
          </Link>
        </div>

        <div className="mt-5 flex flex-wrap items-center gap-2.5">
          <span className="inline-flex min-h-9 items-center gap-1.5 rounded-full border border-urgent-ink/25 bg-urgent-soft px-3 py-1 text-xs font-semibold text-urgent-ink">
            <ShieldAlert className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            {story.patient.allergy_banner} · {story.patient.allergy_doc_count} records
          </span>
          <span className="inline-flex min-h-9 items-center gap-1.5 rounded-full border border-teal-brand/20 bg-paper-surface px-3 py-1 text-xs font-medium text-teal-brand">
            <Sparkles className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            Sugar-free tea &amp; ~30 min walks
          </span>
          <Link
            to="/prep"
            className="pressable inline-flex min-h-11 items-center gap-1.5 rounded-xl bg-teal-brand px-4 py-2 text-sm font-semibold text-white hover:bg-teal-brand-hover sm:ml-auto"
          >
            Open 9 Feb prep sheet
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>
      </section>

      {/* Gentle Top Attention Banner (Active Conflicts) */}
      {story.top_conflicts.length > 0 ? (
        <section aria-labelledby="attention-heading" className="space-y-3">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 id="attention-heading" className="text-xl font-semibold text-ink">
              Worth checking before 9 February
            </h2>
            <Link
              to="/history"
              search={{ tab: 'all' }}
              className="text-sm font-medium text-teal-brand hover:text-teal-brand-hover"
            >
              Review meds &amp; history
            </Link>
          </div>
          <div className="space-y-3">
            {story.top_conflicts.map((conflict) => (
              <ConflictCard key={conflict.rule_code} conflict={conflict} />
            ))}
          </div>
        </section>
      ) : null}

      {/* Progress Sparklines */}
      <section aria-labelledby="progress-heading" className="space-y-4">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <div>
            <h2 id="progress-heading" className="text-xl font-semibold text-ink">
              Your 2026 progress
            </h2>
            <p className="mt-0.5 text-sm text-muted">
              Combines February &amp; May lab reports with embedded results from your 10 November
              visit note.
            </p>
          </div>
          {allMetrics.length > 4 ? (
            <button
              type="button"
              onClick={() => setShowAllMetrics((prev) => !prev)}
              className="pressable min-h-10 rounded-xl border border-border-soft bg-paper-surface px-3.5 py-1.5 text-sm font-medium text-teal-brand hover:border-teal-brand/40 hover:bg-mint-tint"
            >
              {showAllMetrics ? 'Show main 4 charts' : `Show all ${allMetrics.length} numbers`}
            </button>
          ) : null}
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          {visibleMetrics.map((metric) => (
            <TrendSparkCard key={metric.metric_key} metric={metric} />
          ))}
        </div>
      </section>

      {/* Preventive & Screening Status */}
      <section aria-labelledby="preventive-heading" className="space-y-3">
        <h2 id="preventive-heading" className="text-xl font-semibold text-ink">
          Yearly checks &amp; vaccines
        </h2>
        <div className="chip-rail sm:grid sm:grid-cols-2 sm:gap-3 sm:overflow-visible lg:grid-cols-3">
          {story.preventive_items.map((item) => {
            const isUpToDate = item.status === 'up_to_date';
            return (
              <article
                key={item.item_key}
                className="flex w-[270px] flex-col rounded-2xl border border-border-soft bg-paper-surface p-4 sm:w-auto"
              >
                <div className="flex items-start justify-between gap-2">
                  <span
                    className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold ${
                      isUpToDate
                        ? 'bg-mint-tint text-teal-brand'
                        : 'bg-amber-soft text-amber-ink'
                    }`}
                  >
                    {isUpToDate ? (
                      <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                    ) : (
                      <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                    )}
                    {isUpToDate ? 'Up to date' : 'Ask on 9 Feb'}
                  </span>
                </div>
                <h3 className="mt-2.5 text-base font-semibold text-ink">{item.label}</h3>
                <p className="mt-1 flex-1 text-sm leading-relaxed text-muted">{item.details}</p>
                <div className="mt-3">
                  <ProvenanceBadge
                    lane={item.provenance_lane}
                    docId={item.source_doc_id}
                    docTitle={item.source_doc_title}
                    docDate={item.source_doc_date}
                    compact
                  />
                </div>
              </article>
            );
          })}
        </div>
      </section>

      {/* Chronological 2026 Timeline */}
      <section aria-labelledby="timeline-heading" className="space-y-4">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 id="timeline-heading" className="text-xl font-semibold text-ink">
            Month-by-month timeline
          </h2>
          <Link
            to="/documents"
            search={{ q: '', lane: 'all' }}
            className="text-sm font-medium text-teal-brand hover:text-teal-brand-hover"
          >
            Browse all 10 documents
          </Link>
        </div>

        <ol className="relative space-y-4 border-l-2 border-teal-brand/20 pl-5 sm:pl-6">
          {story.timeline.map((event) => {
            const dotColor =
              event.mood === 'progress' || event.mood === 'recovery'
                ? 'bg-teal-brand'
                : event.mood === 'caution'
                  ? 'bg-amber-notice'
                  : 'bg-muted';
            return (
              <li key={event.id} className="relative">
                <span
                  aria-hidden="true"
                  className={`absolute top-5 -left-[27px] h-3.5 w-3.5 rounded-full border-2 border-paper sm:-left-[31px] ${dotColor}`}
                />
                <article className="rounded-2xl border border-border-soft bg-paper-surface p-4 sm:p-5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="tabular-nums text-xs font-semibold text-teal-brand">
                      {event.chapter_title} · {formatClinicalDate(event.event_date)}
                    </span>
                    <ProvenanceBadge
                      lane={event.provenance_lane}
                      docId={event.document_id}
                      docTitle={event.doc_title}
                      docDate={event.event_date}
                    />
                  </div>
                  <h3 className="mt-2 text-base font-semibold text-ink sm:text-lg">
                    {event.headline}
                  </h3>
                  <p className="mt-1 text-sm leading-relaxed text-ink/85 sm:text-base">
                    {event.plain_detail}
                  </p>
                </article>
              </li>
            );
          })}
        </ol>
      </section>
    </div>
  );
}
