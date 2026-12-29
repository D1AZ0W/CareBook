import { useState, type KeyboardEvent } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from '@tanstack/react-router';
import {
  AlertTriangle,
  ArrowRight,
  CalendarCheck,
  CalendarDays,
  CheckCircle2,
  Clock,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  TrendingUp,
} from 'lucide-react';
import { storyQueryOptions, trendsQueryOptions } from '@/api/queries';
import { TrendSparkCard } from '@/components/charts/TrendSparkCard';
import { ProvenanceBadge } from '@/components/provenance/ProvenanceBadge';
import { ConflictCard, getConflictKey } from '@/components/safety/ConflictCard';
import { formatClinicalDate, formatDaysUntil, formatShortDayMonth } from '@/lib/format';

type StorySectionKey = 'progress' | 'checks' | 'preventive' | 'timeline';

const SECTION_ORDER: StorySectionKey[] = ['progress', 'checks', 'preventive', 'timeline'];

export function StoryPage() {
  const storyQuery = useQuery(storyQueryOptions());
  const trendsQuery = useQuery(trendsQueryOptions());
  const [activeSection, setActiveSection] = useState<StorySectionKey>('progress');
  const [showAllMetrics, setShowAllMetrics] = useState(false);

  if (storyQuery.isLoading) {
    return (
      <div className="space-y-5" aria-busy="true">
        <div className="h-36 animate-pulse rounded-3xl bg-border-soft/50" />
        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4 sm:gap-3">
          <div className="h-22 animate-pulse rounded-2xl bg-border-soft/45" />
          <div className="h-22 animate-pulse rounded-2xl bg-border-soft/45" />
          <div className="h-22 animate-pulse rounded-2xl bg-border-soft/45" />
          <div className="h-22 animate-pulse rounded-2xl bg-border-soft/45" />
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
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
          Make sure CareBook is running on this computer, then refresh this page.
        </p>
      </div>
    );
  }

  const story = storyQuery.data;
  const hasUpcomingVisit = Boolean(story.next_appointment);
  const nextVisitShort = formatShortDayMonth(story.followup_date);
  const daysUntil = story.days_until_next_visit ?? story.days_until_visit;
  const fastingSuffix = story.next_appointment?.fasting_required === false ? '' : ' · Fasting';
  const allMetrics = trendsQuery.data?.metrics ?? story.headline_metrics;
  const visibleMetrics = showAllMetrics ? allMetrics : story.headline_metrics;
  const urgentConflicts = story.top_conflicts.filter((c) => c.severity === 'urgent');
  const nonUrgentConflicts = story.top_conflicts.filter((c) => c.severity !== 'urgent');
  const duePreventiveCount = story.preventive_items.filter((i) => i.status !== 'up_to_date').length;

  const tiles: {
    key: StorySectionKey;
    label: string;
    subtitle: string;
    count: number;
    icon: typeof TrendingUp;
    tone: 'teal' | 'amber' | 'urgent';
  }[] = [
    {
      key: 'progress',
      label: 'Progress',
      subtitle: `${story.headline_metrics.length} main numbers`,
      count: allMetrics.length,
      icon: TrendingUp,
      tone: 'teal',
    },
    {
      key: 'checks',
      label: 'To check',
      subtitle:
        urgentConflicts.length > 0
          ? `${urgentConflicts.length} urgent above`
          : story.top_conflicts.length > 0
            ? hasUpcomingVisit
              ? `Before ${nextVisitShort}`
              : 'Review before next visit'
            : 'All clear',
      count: story.top_conflicts.length,
      icon: AlertTriangle,
      tone:
        urgentConflicts.length > 0
          ? 'urgent'
          : story.top_conflicts.length > 0
            ? 'amber'
            : 'teal',
    },
    {
      key: 'preventive',
      label: 'Yearly checks',
      subtitle: duePreventiveCount > 0 ? `${duePreventiveCount} to ask at visit` : 'All up to date',
      count: story.preventive_items.length,
      icon: ShieldCheck,
      tone: 'teal',
    },
    {
      key: 'timeline',
      label: 'Timeline',
      subtitle: 'Feb – Nov 2026',
      count: story.timeline.length,
      icon: CalendarDays,
      tone: 'teal',
    },
  ];

  function handleTabKeyDown(e: KeyboardEvent<HTMLDivElement>) {
    const idx = SECTION_ORDER.indexOf(activeSection);
    if (e.key === 'ArrowRight') {
      e.preventDefault();
      const next = SECTION_ORDER[(idx + 1) % SECTION_ORDER.length];
      setActiveSection(next);
      document.getElementById(`story-tab-${next}`)?.focus();
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault();
      const prev = SECTION_ORDER[(idx - 1 + SECTION_ORDER.length) % SECTION_ORDER.length];
      setActiveSection(prev);
      document.getElementById(`story-tab-${prev}`)?.focus();
    }
  }

  return (
    <div className="space-y-5">
      {/* Compact Hero — My 2026 Health Story & Feb 9 Prep */}
      <section className="rounded-3xl border border-teal-brand/15 bg-mint-tint p-5 sm:p-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0 max-w-2xl">
            <p className="tabular-nums text-sm font-medium text-teal-brand">
              Today’s note date: {formatClinicalDate(story.reference_date)}
            </p>
            <h1 className="mt-1.5 text-3xl font-bold tracking-tight text-ink sm:text-4xl">
              My 2026 Health Story
            </h1>
            <p className="mt-2 text-base leading-relaxed text-ink/85">
              Welcome back, {story.patient.name.split(' ')[0]}. Across 10 medical documents this
              year, your main numbers improved — lower sugar, lower blood pressure, lighter weight,
              clear eyes, and your flu shot done.
            </p>
          </div>

          <Link
            to="/prep"
            className="pressable flex shrink-0 flex-col rounded-2xl border border-teal-brand/25 bg-paper-surface px-5 py-3.5 hover:border-teal-brand/50"
          >
            <span className="flex items-center gap-1.5 text-xs font-semibold text-teal-brand">
              <CalendarCheck className="h-4 w-4" aria-hidden="true" />
              Next visit
            </span>
            {hasUpcomingVisit ? (
              <>
                <span className="tabular-nums mt-0.5 text-3xl font-bold text-ink">
                  {formatDaysUntil(daysUntil)}
                </span>
                <span className="mt-0.5 text-sm text-muted">
                  {formatClinicalDate(story.followup_date)}
                  {fastingSuffix}
                </span>
              </>
            ) : (
              <>
                <span className="mt-0.5 text-xl font-bold text-ink">No upcoming visit</span>
                <span className="mt-0.5 text-sm text-muted">
                  Tap to add your next appointment
                </span>
              </>
            )}
          </Link>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-2.5">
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
            Open visit prep sheet
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>
      </section>

      {/* Safety exception: urgent red alerts always remain visible inline */}
      {urgentConflicts.length > 0 ? (
        <section aria-label="Urgent safety alerts" className="space-y-3">
          {urgentConflicts.map((conflict, idx) => (
            <ConflictCard
              key={getConflictKey(conflict, idx)}
              conflict={conflict}
              showQuotesByDefault
            />
          ))}
        </section>
      ) : null}

      {/* Clickable Section Icon Tabs */}
      <div
        role="tablist"
        aria-label="My 2026 health story sections"
        onKeyDown={handleTabKeyDown}
        className="grid grid-cols-2 gap-2.5 sm:grid-cols-4 sm:gap-3"
      >
        {tiles.map(({ key, label, subtitle, count, icon: Icon, tone }) => {
          const selected = activeSection === key;
          const isUrgent = tone === 'urgent';
          const isAmber = tone === 'amber';
          return (
            <button
              key={key}
              id={`story-tab-${key}`}
              type="button"
              role="tab"
              aria-selected={selected}
              aria-controls={`story-panel-${key}`}
              tabIndex={selected ? 0 : -1}
              onClick={() => setActiveSection(key)}
              className={`story-tile flex min-h-[82px] flex-col justify-between rounded-2xl border p-3.5 text-left ${
                selected
                  ? isUrgent
                    ? 'border-urgent-ink/45 bg-urgent-soft text-ink'
                    : isAmber
                      ? 'border-amber-notice/50 bg-amber-soft/75 text-ink'
                      : 'border-teal-brand/45 bg-mint-tint text-ink'
                  : isUrgent
                    ? 'border-urgent-ink/30 bg-urgent-soft/55 text-ink hover:border-urgent-ink/50'
                    : 'border-border-soft bg-paper-surface text-ink hover:border-teal-brand/30 hover:bg-paper'
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <span
                  aria-hidden="true"
                  className={`story-tile-icon inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${
                    selected
                      ? isUrgent
                        ? 'bg-urgent-ink text-white'
                        : isAmber
                          ? 'bg-amber-notice text-white'
                          : 'bg-teal-brand text-white'
                      : isUrgent
                        ? 'bg-urgent-ink/15 text-urgent-ink'
                        : isAmber
                          ? 'bg-amber-soft text-amber-ink'
                          : 'bg-mint-tint text-teal-brand'
                  }`}
                >
                  <Icon className="h-4.5 w-4.5" />
                </span>
                <span
                  className={`tabular-nums rounded-full px-2 py-0.5 text-xs font-semibold ${
                    isUrgent
                      ? 'bg-urgent-ink text-white'
                      : isAmber
                        ? 'bg-amber-soft text-amber-ink'
                        : selected
                          ? 'bg-paper-surface text-teal-brand'
                          : 'bg-paper text-muted'
                  }`}
                >
                  {count}
                </span>
              </div>

              <div className="mt-2.5 min-w-0">
                <span className="block truncate text-sm font-semibold text-ink sm:text-[15px]">
                  {label}
                </span>
                <span className="block truncate text-xs text-muted">{subtitle}</span>
              </div>

              <span
                aria-hidden="true"
                className={`story-tile-bar ${
                  isUrgent ? 'bg-urgent-ink' : isAmber ? 'bg-amber-notice' : 'bg-teal-brand'
                }`}
              />
            </button>
          );
        })}
      </div>

      {/* Active Section Panel */}
      <section
        key={activeSection}
        id={`story-panel-${activeSection}`}
        role="tabpanel"
        aria-labelledby={`story-tab-${activeSection}`}
        className="story-panel space-y-4"
      >
        {activeSection === 'progress' ? (
          <>
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <div>
                <h2 className="text-xl font-semibold text-ink">Your 2026 progress</h2>
                <p className="mt-0.5 text-sm text-muted">
                  Combines February &amp; May lab reports with embedded results from your 10
                  November visit note.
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

            <div className="story-stagger grid gap-4 sm:grid-cols-2">
              {visibleMetrics.map((metric) => (
                <TrendSparkCard key={metric.metric_key} metric={metric} />
              ))}
            </div>
          </>
        ) : null}

        {activeSection === 'checks' ? (
          <>
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 className="text-xl font-semibold text-ink">
                Worth checking before your next visit
              </h2>
              <Link
                to="/history"
                search={{ tab: 'medicines' }}
                className="text-sm font-medium text-teal-brand hover:text-teal-brand-hover"
              >
                Review meds &amp; history
              </Link>
            </div>

            {urgentConflicts.length > 0 ? (
              <p className="rounded-xl border border-urgent-ink/25 bg-urgent-soft px-3.5 py-2.5 text-sm font-medium text-urgent-ink">
                {urgentConflicts.length === 1
                  ? 'Urgent safety alert pinned above.'
                  : `${urgentConflicts.length} urgent safety alerts pinned above.`}
              </p>
            ) : null}

            {nonUrgentConflicts.length === 0 ? (
              urgentConflicts.length === 0 ? (
                <div className="rounded-2xl border border-teal-brand/20 bg-mint-tint p-5 text-sm text-ink">
                  <p className="font-semibold text-teal-brand">All clear</p>
                  <p className="mt-1 text-ink/85">
                    Nothing needs checking before your next visit right now.
                  </p>
                </div>
              ) : null
            ) : (
              <div className="story-stagger space-y-3">
                {nonUrgentConflicts.map((conflict, idx) => (
                  <ConflictCard key={getConflictKey(conflict, idx)} conflict={conflict} />
                ))}
              </div>
            )}
          </>
        ) : null}

        {activeSection === 'preventive' ? (
          <>
            <h2 className="text-xl font-semibold text-ink">Yearly checks &amp; vaccines</h2>
            <div className="story-stagger grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {story.preventive_items.map((item) => {
                const isUpToDate = item.status === 'up_to_date';
                return (
                  <article
                    key={item.item_key}
                    className="flex flex-col rounded-2xl border border-border-soft bg-paper-surface p-4"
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
                        {isUpToDate
                          ? 'Up to date'
                          : item.status === 'follow_up_open'
                            ? 'Follow-up open'
                            : 'Ask at visit'}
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
          </>
        ) : null}

        {activeSection === 'timeline' ? (
          <>
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 className="text-xl font-semibold text-ink">Month-by-month timeline</h2>
              <Link
                to="/documents"
                search={{ q: '', lane: 'all' }}
                className="text-sm font-medium text-teal-brand hover:text-teal-brand-hover"
              >
                Browse all 10 documents
              </Link>
            </div>

            <ol className="story-stagger relative space-y-4 border-l-2 border-teal-brand/20 pl-5 sm:pl-6">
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
          </>
        ) : null}
      </section>
    </div>
  );
}
