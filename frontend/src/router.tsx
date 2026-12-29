import {
  createRootRoute,
  createRoute,
  createRouter,
  Outlet,
} from '@tanstack/react-router';
import { AppShell } from '@/components/layout/AppShell';
import { LiveChecksProvider } from '@/components/safety/LiveChecksContext';
import { AskPage } from '@/routes/AskPage';
import { DocumentDetailPage } from '@/routes/DocumentDetailPage';
import { DocumentsPage } from '@/routes/DocumentsPage';
import { HistoryPage } from '@/routes/HistoryPage';
import { PrepPage } from '@/routes/PrepPage';
import { StoryPage } from '@/routes/StoryPage';

const rootRoute = createRootRoute({
  component: () => (
    <LiveChecksProvider>
      <AppShell>
        <Outlet />
      </AppShell>
    </LiveChecksProvider>
  ),
});

const storyRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/',
  component: StoryPage,
});

const HISTORY_FILTERS = [
  'all',
  'strips',
  'conditions',
  'symptoms',
  'allergies',
  'bp',
  'habits',
  'family',
] as const;

export type HistoryFilterKey = (typeof HISTORY_FILTERS)[number];

const VALID_HISTORY_FILTERS = new Set<string>(HISTORY_FILTERS);

const historyRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/history',
  validateSearch: (search: Record<string, unknown>): {
    tab: 'medicines' | 'history';
    filter?: HistoryFilterKey;
    add?: boolean;
  } => {
    const tab = search.tab === 'history' ? 'history' : 'medicines';
    const rawFilter = typeof search.filter === 'string' ? search.filter : '';
    const filter = VALID_HISTORY_FILTERS.has(rawFilter)
      ? (rawFilter as HistoryFilterKey)
      : undefined;
    const add = search.add === true || search.add === 'true' || search.add === '1';
    return { tab, ...(filter ? { filter } : {}), ...(add ? { add: true } : {}) };
  },
  component: HistoryPage,
});

const askRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/ask',
  validateSearch: (search: Record<string, unknown>) => {
    const num = Number(search.docId);
    return { docId: Number.isFinite(num) && num > 0 ? num : undefined };
  },
  component: AskPage,
});

const prepRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/prep',
  component: PrepPage,
});

const documentsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/documents',
  validateSearch: (search: Record<string, unknown>) => {
    const q = typeof search.q === 'string' ? search.q : '';
    const rawLane = search.lane;
    const lane =
      rawLane === 'medical_record' || rawLane === 'general_leaflet' || rawLane === 'all'
        ? rawLane
        : 'all';
    return { q, lane };
  },
  component: DocumentsPage,
});

const documentDetailRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/documents/$docId',
  component: DocumentDetailPage,
});

const routeTree = rootRoute.addChildren([
  storyRoute,
  historyRoute,
  askRoute,
  prepRoute,
  documentsRoute,
  documentDetailRoute,
]);

export const router = createRouter({
  routeTree,
  defaultPreload: 'intent',
  scrollRestoration: true,
});

declare module '@tanstack/react-router' {
  interface Register {
    router: typeof router;
  }
}
