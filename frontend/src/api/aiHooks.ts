import type { AiSourceType, OllamaStatus, ProvenanceLane } from './types';

export function getOllamaStatusLabel(status?: OllamaStatus): string {
  if (!status) return 'Checking local AI…';
  if (status.reachable && status.model_available) {
    return `Local AI ready (${status.model})`;
  }
  if (status.reachable && !status.model_available) {
    return 'Local AI model missing';
  }
  return 'Local AI offline · Rules active';
}

export function isOllamaReady(status?: OllamaStatus): boolean {
  return Boolean(status?.reachable && status?.model_available);
}

export function aiSourceToLane(sourceType: AiSourceType): ProvenanceLane {
  if (sourceType === 'leaflet') return 'general_leaflet';
  if (sourceType === 'my_history') return 'my_history';
  return 'medical_record';
}
