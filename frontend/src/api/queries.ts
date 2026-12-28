import {
  MutationCache,
  QueryClient,
  queryOptions,
  useMutation,
  useQueryClient,
} from '@tanstack/react-query';
import { ApiError, fetchJson } from './client';
import type {
  ConflictsResponse,
  DemoResetResponse,
  DoctorQuestionCreate,
  DoctorQuestionOut,
  DoctorQuestionUpdate,
  DocumentDetail,
  DocumentSearchResponse,
  HealthResponse,
  HistoryDeleteResponse,
  HistoryItemCreate,
  HistoryItemUpdate,
  HistoryListResponse,
  HistoryMutationResponse,
  MedicineSummaryResponse,
  PrepChecklistItemOut,
  PrepResponse,
  StoryResponse,
  TrendsResponse,
} from './types';

let mutationErrorHandler: ((message: string) => void) | null = null;

export function setMutationErrorHandler(fn: ((message: string) => void) | null) {
  mutationErrorHandler = fn;
}

export const queryClient = new QueryClient({
  mutationCache: new MutationCache({
    onError: (error) => {
      const msg =
        error instanceof ApiError && error.status >= 400 && error.status < 500
          ? error.message
          : 'Could not save that change. Make sure CareBook is running on this computer and try again.';
      mutationErrorHandler?.(msg);
    },
  }),
  defaultOptions: {
    queries: {
      // Keep 127.0.0.1 requests running even when Wi-Fi / internet is off.
      networkMode: 'always',
      staleTime: 30_000,
      retry: 1,
    },
    mutations: {
      networkMode: 'always',
    },
  },
});

export const carebookKeys = {
  all: ['carebook'] as const,
  health: () => [...carebookKeys.all, 'health'] as const,
  story: () => [...carebookKeys.all, 'story'] as const,
  trends: () => [...carebookKeys.all, 'trends'] as const,
  medicines: () => [...carebookKeys.all, 'medicines'] as const,
  conflicts: () => [...carebookKeys.all, 'conflicts'] as const,
  prep: () => [...carebookKeys.all, 'prep'] as const,
  documents: (filters?: { q?: string; provenance_lane?: string }) =>
    [...carebookKeys.all, 'documents', filters ?? {}] as const,
  document: (docId: number) => [...carebookKeys.all, 'document', docId] as const,
  history: (filters?: { category?: string }) =>
    [...carebookKeys.all, 'history', filters ?? {}] as const,
};

export const healthQueryOptions = () =>
  queryOptions({
    queryKey: carebookKeys.health(),
    queryFn: () => fetchJson<HealthResponse>('/api/v1/health'),
    staleTime: 15_000,
  });

export const storyQueryOptions = () =>
  queryOptions({
    queryKey: carebookKeys.story(),
    queryFn: () => fetchJson<StoryResponse>('/api/v1/story'),
  });

export const trendsQueryOptions = () =>
  queryOptions({
    queryKey: carebookKeys.trends(),
    queryFn: () => fetchJson<TrendsResponse>('/api/v1/trends'),
  });

export const medicinesQueryOptions = () =>
  queryOptions({
    queryKey: carebookKeys.medicines(),
    queryFn: () => fetchJson<MedicineSummaryResponse>('/api/v1/medicines/summary'),
  });

export const conflictsQueryOptions = () =>
  queryOptions({
    queryKey: carebookKeys.conflicts(),
    queryFn: () => fetchJson<ConflictsResponse>('/api/v1/conflicts'),
  });

export const prepQueryOptions = () =>
  queryOptions({
    queryKey: carebookKeys.prep(),
    queryFn: () => fetchJson<PrepResponse>('/api/v1/prep'),
  });

export const documentsQueryOptions = (filters?: { q?: string; provenance_lane?: string }) => {
  const params = new URLSearchParams();
  if (filters?.q?.trim()) params.set('q', filters.q.trim());
  if (filters?.provenance_lane) params.set('provenance_lane', filters.provenance_lane);
  const qs = params.toString();
  return queryOptions({
    queryKey: carebookKeys.documents(filters),
    queryFn: () => fetchJson<DocumentSearchResponse>(`/api/v1/documents${qs ? `?${qs}` : ''}`),
  });
};

export const documentDetailQueryOptions = (docId: number) =>
  queryOptions({
    queryKey: carebookKeys.document(docId),
    queryFn: () => fetchJson<DocumentDetail>(`/api/v1/documents/${docId}`),
    enabled: docId > 0,
  });

export const historyQueryOptions = (filters?: { category?: string }) => {
  const params = new URLSearchParams();
  if (filters?.category) params.set('category', filters.category);
  const qs = params.toString();
  return queryOptions({
    queryKey: carebookKeys.history(filters),
    queryFn: () => fetchJson<HistoryListResponse>(`/api/v1/history${qs ? `?${qs}` : ''}`),
  });
};

function invalidateClinicalState(qc: ReturnType<typeof useQueryClient>) {
  return Promise.all([
    qc.invalidateQueries({ queryKey: carebookKeys.history() }),
    qc.invalidateQueries({ queryKey: carebookKeys.story() }),
    qc.invalidateQueries({ queryKey: carebookKeys.prep() }),
  ]);
}

export function useCreateHistoryItem() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: HistoryItemCreate) =>
      fetchJson<HistoryMutationResponse>('/api/v1/history', {
        method: 'POST',
        body: JSON.stringify(payload),
      }),
    onSuccess: (res) => {
      qc.setQueryData(carebookKeys.conflicts(), res.conflicts);
      return invalidateClinicalState(qc);
    },
  });
}

export function useUpdateHistoryItem() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: HistoryItemUpdate }) =>
      fetchJson<HistoryMutationResponse>(`/api/v1/history/${id}`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      }),
    onSuccess: (res) => {
      qc.setQueryData(carebookKeys.conflicts(), res.conflicts);
      return invalidateClinicalState(qc);
    },
  });
}

export function useDeleteHistoryItem() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) =>
      fetchJson<HistoryDeleteResponse>(`/api/v1/history/${id}`, {
        method: 'DELETE',
      }),
    onSuccess: (res) => {
      qc.setQueryData(carebookKeys.conflicts(), res.conflicts);
      return invalidateClinicalState(qc);
    },
  });
}

export function useResetDemoData() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () =>
      fetchJson<DemoResetResponse>('/api/v1/demo/reset', {
        method: 'POST',
      }),
    onSuccess: (res) => {
      qc.setQueryData(carebookKeys.conflicts(), res.conflicts);
      return invalidateClinicalState(qc);
    },
  });
}

export function useAddDoctorQuestion() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: DoctorQuestionCreate) =>
      fetchJson<DoctorQuestionOut>('/api/v1/prep/questions', {
        method: 'POST',
        body: JSON.stringify(payload),
      }),
    onSuccess: () =>
      Promise.all([
        qc.invalidateQueries({ queryKey: carebookKeys.prep() }),
        qc.invalidateQueries({ queryKey: carebookKeys.conflicts() }),
        qc.invalidateQueries({ queryKey: carebookKeys.story() }),
      ]),
  });
}

export function useUpdateDoctorQuestion() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: DoctorQuestionUpdate }) =>
      fetchJson<DoctorQuestionOut>(`/api/v1/prep/questions/${id}`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      }),
    onSuccess: () =>
      Promise.all([
        qc.invalidateQueries({ queryKey: carebookKeys.prep() }),
        qc.invalidateQueries({ queryKey: carebookKeys.conflicts() }),
      ]),
  });
}

export function useDeleteDoctorQuestion() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) =>
      fetchJson<{ deleted_id: number }>(`/api/v1/prep/questions/${id}`, {
        method: 'DELETE',
      }),
    onSuccess: () =>
      Promise.all([
        qc.invalidateQueries({ queryKey: carebookKeys.prep() }),
        qc.invalidateQueries({ queryKey: carebookKeys.conflicts() }),
        qc.invalidateQueries({ queryKey: carebookKeys.story() }),
      ]),
  });
}

export function useTogglePrepChecklist() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, isCompleted }: { id: number; isCompleted: boolean }) =>
      fetchJson<PrepChecklistItemOut>(`/api/v1/prep/checklist/${id}`, {
        method: 'PATCH',
        body: JSON.stringify({ is_completed: isCompleted }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: carebookKeys.prep() }),
  });
}
