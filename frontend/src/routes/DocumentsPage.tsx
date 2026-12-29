import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useNavigate, useSearch } from '@tanstack/react-router';
import { BookOpen, FileText, MessageCircleQuestion, Search, Sparkles, X } from 'lucide-react';
import { documentsQueryOptions } from '@/api/queries';
import { OriginalNoteDrawer } from '@/components/documents/OriginalNoteDrawer';
import { ProvenanceBadge } from '@/components/provenance/ProvenanceBadge';
import { formatClinicalDate } from '@/lib/format';

const SEARCH_VOCABULARY = [
  'Metformin',
  'Atorvastatin',
  'Losartan',
  'Amlodipine',
  'Azithromycin',
  'Penicillin',
  'HbA1c',
  'Cholesterol',
  'Glucose',
  'Creatinine',
  'Potassium',
  'Pneumonia',
  'Influenza',
  'Eye',
  'Urine',
  'Fasting',
  'Leaflet',
];

function editDistance(a: string, b: string): number {
  const m = a.length;
  const n = b.length;
  const dp = Array.from({ length: m + 1 }, (_, i) =>
    Array.from({ length: n + 1 }, (_, j) => (i === 0 ? j : j === 0 ? i : 0))
  );
  for (let i = 1; i <= m; i++) {
    for (let j = 1; j <= n; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      dp[i][j] = Math.min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + cost);
    }
  }
  return dp[m][n];
}

function suggestTerms(query: string): string[] {
  const q = query.trim().toLowerCase();
  if (q.length < 3) return [];
  return SEARCH_VOCABULARY.map((word) => ({
    word,
    dist: editDistance(q, word.toLowerCase()),
  }))
    .filter((entry) => entry.dist > 0 && entry.dist <= 2)
    .sort((a, b) => a.dist - b.dist)
    .slice(0, 3)
    .map((entry) => entry.word);
}

export function DocumentsPage() {
  const navigate = useNavigate({ from: '/documents' });
  const search = useSearch({ from: '/documents' });
  const [drawerDocId, setDrawerDocId] = useState<number | null>(null);

  const laneFilter = search.lane === 'all' ? undefined : search.lane;
  const docsQuery = useQuery(
    documentsQueryOptions({
      q: search.q || undefined,
      provenance_lane: laneFilter,
    })
  );

  function updateSearch(next: { q?: string; lane?: 'all' | 'medical_record' | 'general_leaflet' }) {
    navigate({
      search: {
        q: next.q !== undefined ? next.q : search.q,
        lane: next.lane !== undefined ? next.lane : search.lane,
      },
      replace: true,
    });
  }

  const items = docsQuery.data?.items ?? [];
  const isSearching = Boolean(search.q.trim());
  const suggestions = isSearching && items.length === 0 ? suggestTerms(search.q) : [];

  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <h1 className="text-3xl font-bold tracking-tight text-ink">Medical Documents</h1>
        <p className="max-w-2xl text-base text-muted">
          All 10 of your 2026 health documents, searchable by any word. Each opens with a short
          plain summary first — view the original note anytime.
        </p>
      </header>

      {/* Search & Lane Filter */}
      <div className="space-y-3 rounded-2xl border border-border-soft bg-paper-surface p-4">
        <div className="relative">
          <label htmlFor="doc-search" className="sr-only">
            Search your 10 medical documents
          </label>
          <Search
            className="pointer-events-none absolute top-1/2 left-3.5 h-5 w-5 -translate-y-1/2 text-muted"
            aria-hidden="true"
          />
          <input
            id="doc-search"
            type="search"
            enterKeyHint="search"
            autoComplete="off"
            value={search.q}
            onChange={(e) => updateSearch({ q: e.target.value })}
            placeholder="Search medicines, tests, or words (e.g., Metformin, urine, pneumonia)…"
            className="min-h-12 w-full rounded-xl border border-border-soft bg-paper pr-11 pl-11 text-ink placeholder:text-muted"
          />
          {search.q ? (
            <button
              type="button"
              onClick={() => updateSearch({ q: '' })}
              aria-label="Clear search"
              className="pressable absolute top-1/2 right-2 inline-flex h-9 w-9 -translate-y-1/2 items-center justify-center rounded-lg text-muted hover:bg-mint-tint hover:text-ink"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          ) : null}
        </div>

        <div className="chip-rail">
          {(
            [
              ['all', isSearching ? 'All' : 'All (10)'],
              ['medical_record', isSearching ? 'Clinic Records' : 'Clinic Records (9)'],
              ['general_leaflet', isSearching ? 'General Leaflet' : 'General Leaflet (1)'],
            ] as const
          ).map(([laneKey, label]) => (
            <button
              key={laneKey}
              type="button"
              aria-pressed={search.lane === laneKey}
              onClick={() => updateSearch({ lane: laneKey })}
              className={`pressable min-h-10 rounded-full border px-3.5 py-1.5 text-sm font-medium ${
                search.lane === laneKey
                  ? 'border-teal-brand bg-teal-brand text-white'
                  : 'border-border-soft bg-paper text-ink hover:bg-mint-tint'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
        {isSearching && !docsQuery.isLoading ? (
          <p className="tabular-nums text-xs font-medium text-muted">
            Showing {items.length} of 10 documents for “{search.q.trim()}”
          </p>
        ) : null}
      </div>

      {/* Results */}
      {docsQuery.isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="h-56 animate-pulse rounded-2xl bg-border-soft/50" />
          <div className="h-56 animate-pulse rounded-2xl bg-border-soft/50" />
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-border-soft bg-paper-surface p-8 text-center">
          <p className="text-base font-medium text-ink">
            No documents matched “{search.q}”.
          </p>
          <p className="mt-1 text-sm text-muted">
            {suggestions.length > 0
              ? 'Check the spelling or tap a suggestion below.'
              : 'Try another word such as “Metformin”, “HbA1c”, “Penicillin”, or “flu”.'}
          </p>
          {suggestions.length > 0 ? (
            <div className="mt-3 flex flex-wrap justify-center gap-2">
              {suggestions.map((word) => (
                <button
                  key={word}
                  type="button"
                  onClick={() => updateSearch({ q: word })}
                  className="pressable min-h-10 rounded-full border border-teal-brand/30 bg-mint-tint px-3.5 py-1.5 text-sm font-medium text-teal-brand hover:bg-teal-brand/10"
                >
                  Did you mean {word}?
                </button>
              ))}
            </div>
          ) : null}
          <button
            type="button"
            onClick={() => updateSearch({ q: '', lane: 'all' })}
            className="pressable mt-4 min-h-11 rounded-xl bg-teal-brand px-4 py-2 text-sm font-semibold text-white"
          >
            Show all 10 documents
          </button>
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          {items.map((doc) => {
            const isLeaflet = doc.provenance_lane === 'general_leaflet';
            return (
              <article
                key={doc.id}
                className={`card-interactive flex h-full flex-col rounded-2xl border p-5 ${
                  isLeaflet
                    ? 'border-leaflet-ink/25 bg-leaflet-soft/45'
                    : 'border-border-soft bg-paper-surface'
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <ProvenanceBadge
                    lane={doc.provenance_lane}
                    docId={doc.id}
                    docTitle={isLeaflet ? 'General Clinic Leaflet' : `Document ${doc.doc_number}`}
                    docDate={doc.doc_date}
                    compact
                  />
                  <span className="tabular-nums text-xs text-muted">
                    {formatClinicalDate(doc.doc_date)}
                  </span>
                </div>

                {doc.has_ai_explanation ? (
                  <p className="mt-2 inline-flex w-fit items-center gap-1 rounded-full bg-mint-tint px-2.5 py-0.5 text-[11px] font-medium text-teal-brand">
                    <Sparkles className="h-3 w-3 shrink-0" aria-hidden="true" />
                    Local AI explained
                  </p>
                ) : null}

                {isLeaflet ? (
                  <p className="mt-2 rounded-lg bg-leaflet-soft px-2.5 py-1.5 text-xs font-semibold text-leaflet-ink">
                    General info — Dr. A. Sample’s instructions come first.
                  </p>
                ) : null}

                <h2 className="mt-3 text-lg font-semibold leading-snug text-ink">{doc.title}</h2>
                <p className="mt-0.5 text-xs text-muted">
                  {[doc.facility, doc.clinician].filter(Boolean).join(' · ')}
                </p>

                {doc.match_snippet ? (
                  <p className="mt-2.5 rounded-xl border border-teal-brand/20 bg-mint-tint px-3 py-2 text-xs leading-relaxed text-ink">
                    <span className="font-semibold text-teal-brand">
                      Match in {doc.match_section ?? 'note'}:
                    </span>{' '}
                    {doc.match_snippet}
                  </p>
                ) : null}

                <ul className="mt-3 flex-1 space-y-1.5 text-sm leading-relaxed text-ink/90">
                  {doc.plain_summary.lines.map((line) => (
                    <li key={line}>• {line}</li>
                  ))}
                </ul>

                <div className="mt-4 flex flex-wrap gap-2 pt-2">
                  <button
                    type="button"
                    onClick={() => setDrawerDocId(doc.id)}
                    className="pressable inline-flex min-h-11 items-center gap-1.5 rounded-xl border border-teal-brand/30 bg-mint-tint px-3.5 py-2 text-sm font-semibold text-teal-brand hover:bg-teal-brand/10"
                  >
                    {isLeaflet ? (
                      <BookOpen className="h-4 w-4 shrink-0" aria-hidden="true" />
                    ) : (
                      <FileText className="h-4 w-4 shrink-0" aria-hidden="true" />
                    )}
                    Plain-language &amp; original record
                  </button>
                  <Link
                    to="/documents/$docId"
                    params={{ docId: String(doc.id) }}
                    className="pressable inline-flex min-h-11 items-center rounded-xl border border-border-soft bg-paper px-3.5 py-2 text-sm font-medium text-ink hover:bg-mint-tint"
                  >
                    Full details
                  </Link>
                  <Link
                    to="/ask"
                    search={{ docId: doc.id }}
                    aria-label={`Ask CareBook about ${doc.title}`}
                    className="pressable inline-flex min-h-11 items-center justify-center rounded-xl border border-border-soft bg-paper px-3 text-teal-brand hover:bg-mint-tint"
                  >
                    <MessageCircleQuestion className="h-4 w-4" aria-hidden="true" />
                  </Link>
                </div>
              </article>
            );
          })}
        </div>
      )}

      <p className="text-xs text-muted">
        These 10 seeded 2026 PDFs are read-only in this demo. To record new readings, symptoms, or
        notes, add them in My History.
      </p>

      <OriginalNoteDrawer docId={drawerDocId} onClose={() => setDrawerDocId(null)} />
    </div>
  );
}
