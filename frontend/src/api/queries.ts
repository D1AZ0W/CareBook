import {
  focusManager,
  MutationCache,
  QueryClient,
  queryOptions,
  useMutation,
  useQueryClient,
} from '@tanstack/react-query';
import { ApiError, fetchJson } from './client';
import type {
  AppointmentCreate,
  AppointmentOut,
  AppointmentUpdate,
  AskRequest,
  AskResponse,
  ChatClearResponse,
  ChatHistoryResponse,
  ConflictsResponse,
  DaughterUpdateDraftOut,
  DaughterUpdateGenerateRequest,
  DaughterUpdateSaveRequest,
  DemoReferenceDateResponse,
  DemoResetResponse,
  DoctorQuestionCreate,
  DoctorQuestionOut,
  DoctorQuestionUpdate,
  DocumentDetail,
  DocumentExplanationResponse,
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
      staleTime: 0,
      refetchOnWindowFocus: 'always',
      refetchOnReconnect: 'always',
      retry: 1,
    },
    mutations: {
      networkMode: 'always',
    },
  },
});

if (typeof window !== 'undefined') {
  focusManager.setEventListener((handleFocus) => {
    const onVisibility = () => handleFocus(document.visibilityState !== 'hidden');
    const onFocus = () => handleFocus(true);
    window.addEventListener('visibilitychange', onVisibility, false);
    window.addEventListener('focus', onFocus, false);
    window.addEventListener('pageshow', onFocus, false);
    return () => {
      window.removeEventListener('visibilitychange', onVisibility);
      window.removeEventListener('focus', onFocus);
      window.removeEventListener('pageshow', onFocus);
    };
  });
}

export const carebookKeys = {
  all: ['carebook'] as const,
  health: () => [...carebookKeys.all, 'health'] as const,
  story: () => [...carebookKeys.all, 'story'] as const,
  trends: () => [...carebookKeys.all, 'trends'] as const,
  medicines: () => [...carebookKeys.all, 'medicines'] as const,
  conflicts: () => [...carebookKeys.all, 'conflicts'] as const,
  prep: (appointmentId?: number | null) =>
    appointmentId !== undefined && appointmentId !== null
      ? ([...carebookKeys.all, 'prep', appointmentId] as const)
      : ([...carebookKeys.all, 'prep'] as const),
  documents: (filters?: { q?: string; provenance_lane?: string }) =>
    [...carebookKeys.all, 'documents', filters ?? {}] as const,
  document: (docId: number) => [...carebookKeys.all, 'document', docId] as const,
  history: (filters?: { category?: string }) =>
    [...carebookKeys.all, 'history', filters ?? {}] as const,
  chat: () => [...carebookKeys.all, 'chat'] as const,
  daughterUpdate: () => [...carebookKeys.all, 'daughter-update'] as const,
  docExplanation: (docId: number) => [...carebookKeys.all, 'doc-explanation', docId] as const,
};

export const healthQueryOptions = () =>
  queryOptions({
    queryKey: carebookKeys.health(),
    queryFn: () => fetchJson<HealthResponse>('/api/v1/health'),
    staleTime: 0,
    refetchInterval: 5_000,
    refetchIntervalInBackground: false,
  });

export const storyQueryOptions = () =>
  queryOptions({
    queryKey: carebookKeys.story(),
    queryFn: () => fetchJson<StoryResponse>('/api/v1/story'),
    refetchInterval: 5_000,
    refetchIntervalInBackground: false,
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
    refetchInterval: 5_000,
    refetchIntervalInBackground: false,
  });

export const prepQueryOptions = (appointmentId?: number | null) =>
  queryOptions({
    queryKey: carebookKeys.prep(appointmentId),
    queryFn: () =>
      fetchJson<PrepResponse>(
        appointmentId ? `/api/v1/prep?appointment_id=${appointmentId}` : '/api/v1/prep'
      ),
    refetchInterval: 5_000,
    refetchIntervalInBackground: false,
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
    refetchInterval: 5_000,
    refetchIntervalInBackground: false,
  });
};

export const chatHistoryQueryOptions = () =>
  queryOptions({
    queryKey: carebookKeys.chat(),
    queryFn: () => fetchJson<ChatHistoryResponse>('/api/v1/ai/chat'),
  });

export const latestDaughterUpdateQueryOptions = () =>
  queryOptions({
    queryKey: carebookKeys.daughterUpdate(),
    queryFn: () => fetchJson<DaughterUpdateDraftOut>('/api/v1/ai/daughter-update/latest'),
    refetchInterval: 5_000,
    refetchIntervalInBackground: false,
  });

export const documentExplanationQueryOptions = (docId: number) =>
  queryOptions({
    queryKey: carebookKeys.docExplanation(docId),
    queryFn: () =>
      fetchJson<DocumentExplanationResponse>(`/api/v1/ai/explain-document/${docId}`, {
        method: 'POST',
        body: JSON.stringify({ regenerate: false }),
      }),
    enabled: docId > 0,
    retry: 0,
    staleTime: (query) => (query.state.data?.used_fallback ? 0 : Infinity),
  });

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

export function useSetDemoReferenceDate() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (referenceDate: string | null) =>
      fetchJson<DemoReferenceDateResponse>('/api/v1/demo/reference-date', {
        method: 'PUT',
        body: JSON.stringify({ reference_date: referenceDate }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: carebookKeys.all }),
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
      return Promise.all([
        invalidateClinicalState(qc),
        qc.invalidateQueries({ queryKey: carebookKeys.health() }),
        qc.invalidateQueries({ queryKey: carebookKeys.chat() }),
        qc.invalidateQueries({ queryKey: carebookKeys.daughterUpdate() }),
      ]);
    },
  });
}

export function useAskCareBook() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: AskRequest) =>
      fetchJson<AskResponse>('/api/v1/ai/ask', {
        method: 'POST',
        body: JSON.stringify(payload),
      }),
    onSuccess: (res, variables) => {
      qc.setQueryData<ChatHistoryResponse>(carebookKeys.chat(), (prev) => {
        const items = prev?.items ?? [];
        if (res.id !== null && items.some((m) => m.id === res.id)) {
          return prev;
        }
        const tempUserId = -Date.now();
        const userMsg = {
          id: tempUserId,
          role: 'user' as const,
          content: variables.question.trim(),
          citations: [],
          is_uncertain: false,
          defer_to_doctor: false,
          suggested_doctor_question: null,
          source_rule_code: null,
          used_fallback: false,
          fallback_reason: null,
          created_at: res.created_at,
        };
        const assistantMsg = {
          id: res.id ?? tempUserId - 1,
          role: 'assistant' as const,
          content: res.answer,
          citations: res.citations,
          is_uncertain: res.is_uncertain,
          defer_to_doctor: res.defer_to_doctor,
          suggested_doctor_question: res.suggested_doctor_question,
          source_rule_code: res.source_rule_code,
          used_fallback: res.used_fallback,
          fallback_reason: res.fallback_reason ?? null,
          created_at: res.created_at,
        };
        return {
          session_id: prev?.session_id ?? variables.session_id ?? 'default',
          items: [...items, userMsg, assistantMsg],
        };
      });
      return Promise.all([
        qc.invalidateQueries({ queryKey: carebookKeys.chat() }),
        qc.invalidateQueries({ queryKey: carebookKeys.health() }),
      ]);
    },
    onError: () => qc.invalidateQueries({ queryKey: carebookKeys.health() }),
  });
}

export function useClearChat() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () =>
      fetchJson<ChatClearResponse>('/api/v1/ai/chat', {
        method: 'DELETE',
      }),
    onSuccess: () => {
      qc.setQueryData<ChatHistoryResponse>(carebookKeys.chat(), {
        session_id: 'default',
        items: [],
      });
    },
  });
}

export function useRegenerateDocumentExplanation(docId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () =>
      fetchJson<DocumentExplanationResponse>(`/api/v1/ai/explain-document/${docId}`, {
        method: 'POST',
        body: JSON.stringify({ regenerate: true }),
      }),
    onSuccess: (data) => {
      qc.setQueryData(carebookKeys.docExplanation(docId), data);
      return Promise.all([
        qc.invalidateQueries({ queryKey: carebookKeys.documents() }),
        qc.invalidateQueries({ queryKey: carebookKeys.health() }),
      ]);
    },
    onError: () => qc.invalidateQueries({ queryKey: carebookKeys.health() }),
  });
}

export function usePreviewDaughterUpdate() {
  return useMutation({
    mutationFn: (payload: DaughterUpdateGenerateRequest) =>
      fetchJson<DaughterUpdateDraftOut>('/api/v1/ai/daughter-update/preview', {
        method: 'POST',
        body: JSON.stringify(payload),
      }),
  });
}

export function useGenerateDaughterUpdate() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: DaughterUpdateGenerateRequest) =>
      fetchJson<DaughterUpdateDraftOut>('/api/v1/ai/daughter-update', {
        method: 'POST',
        body: JSON.stringify(payload),
      }),
    onSuccess: (data) => {
      qc.setQueryData(carebookKeys.daughterUpdate(), data);
      return qc.invalidateQueries({ queryKey: carebookKeys.health() });
    },
    onError: () => qc.invalidateQueries({ queryKey: carebookKeys.health() }),
  });
}

export function useSaveDaughterUpdate() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: DaughterUpdateSaveRequest) =>
      fetchJson<DaughterUpdateDraftOut>('/api/v1/ai/daughter-update/latest', {
        method: 'PUT',
        body: JSON.stringify(payload),
      }),
    onSuccess: (data) => {
      qc.setQueryData(carebookKeys.daughterUpdate(), data);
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

function invalidateVisitSchedule(qc: ReturnType<typeof useQueryClient>) {
  return Promise.all([
    qc.invalidateQueries({ queryKey: carebookKeys.prep() }),
    qc.invalidateQueries({ queryKey: carebookKeys.story() }),
    qc.invalidateQueries({ queryKey: carebookKeys.conflicts() }),
    qc.invalidateQueries({ queryKey: carebookKeys.health() }),
    qc.invalidateQueries({ queryKey: carebookKeys.daughterUpdate() }),
  ]);
}

export function useCreateAppointment() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: AppointmentCreate) =>
      fetchJson<AppointmentOut>('/api/v1/prep/appointments', {
        method: 'POST',
        body: JSON.stringify(payload),
      }),
    onSuccess: () => invalidateVisitSchedule(qc),
  });
}

export function useUpdateAppointment() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: AppointmentUpdate }) =>
      fetchJson<AppointmentOut>(`/api/v1/prep/appointments/${id}`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      }),
    onSuccess: () => invalidateVisitSchedule(qc),
  });
}

export type DeleteAppointmentInput =
  | number
  | {
      id: number;
      questionAction?: 'keep' | 'return' | 'delete';
      returnToAppointmentId?: number | null;
    };

export interface DeleteAppointmentResponse {
  deleted_id: number;
  preserved_questions?: number;
  target_appointment_id?: number | null;
}

export function useDeleteAppointment() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: DeleteAppointmentInput) => {
      const id = typeof input === 'number' ? input : input.id;
      const params = new URLSearchParams();
      if (typeof input !== 'number') {
        if (input.questionAction) {
          params.set('question_action', input.questionAction);
        }
        if (input.returnToAppointmentId) {
          params.set('return_to_appointment_id', String(input.returnToAppointmentId));
        }
      }
      const qs = params.toString();
      return fetchJson<DeleteAppointmentResponse>(
        `/api/v1/prep/appointments/${id}${qs ? `?${qs}` : ''}`,
        {
          method: 'DELETE',
        }
      );
    },
    onSuccess: () => invalidateVisitSchedule(qc),
  });
}
