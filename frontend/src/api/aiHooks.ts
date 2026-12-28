import type { OllamaStatus, ProvenanceCitation } from './types';

/**
 * Clean Phase 3 integration contracts for local Ollama (`qwen2.5:3b`).
 * Phase 2 keeps these endpoints decoupled so Phase 3 SSE streaming drops in
 * without rewriting UI components.
 */

export interface AskCareBookRequest {
  question: string;
  focusDocId?: number | null;
}

export interface AskCareBookMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  citations: ProvenanceCitation[];
  requiresDoctorDeferral?: boolean;
  suggestedQuestion?: string | null;
  sourceRuleCode?: string | null;
  mode: 'phase2_preview' | 'ollama_live' | 'offline_fallback';
}

export interface DaughterUpdateRequest {
  tone: 'warm' | 'brief';
  includedSections: string[];
  baseDraft: string;
}

export function getOllamaStatusLabel(status?: OllamaStatus): string {
  if (!status) return 'Checking offline helper…';
  if (status.reachable && status.model_available) {
    return 'Private offline helper ready';
  }
  if (status.reachable && !status.model_available) {
    return 'Offline helper needs setup';
  }
  return 'Working offline on this device';
}

export function isDecisionQuestion(question: string): boolean {
  const q = question.toLowerCase();
  return (
    q.includes('should i') ||
    q.includes('which dose') ||
    q.includes('can i take') ||
    q.includes('can i stop') ||
    q.includes('change my dose') ||
    q.includes('500 or 1000') ||
    q.includes('500 mg or 1000')
  );
}

/**
 * Placeholder hook for Phase 3 document re-explanation (`POST /api/v1/documents/{id}/explain`).
 */
export function useDocumentAiExplainPlaceholder() {
  return {
    availableInPhase: 3,
    enabled: false,
    helperLabel: 'Plain-language explanation helper is coming soon.',
  };
}

/**
 * Placeholder hook for Phase 3 Daughter Update polishing (`POST /api/v1/daughter-update/generate`).
 */
export function useDaughterUpdateAiPlaceholder() {
  return {
    availableInPhase: 3,
    enabled: false,
    helperLabel: 'Drafted from your records now. Extra message polishing is coming soon.',
  };
}
