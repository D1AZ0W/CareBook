import type { MetricTrajectory, StoryResponse } from '@/api/types';

const shortDateFormatter = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
});

const monthYearFormatter = new Intl.DateTimeFormat('en-GB', {
  month: 'short',
  year: 'numeric',
});

export function formatClinicalDate(isoDate?: string | null): string {
  if (!isoDate) return '';
  const datePart = isoDate.slice(0, 10);
  const parsed = new Date(`${datePart}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return isoDate;
  return shortDateFormatter.format(parsed);
}

export function formatMonthYear(isoDate?: string | null): string {
  if (!isoDate) return '';
  const datePart = isoDate.slice(0, 10);
  const parsed = new Date(`${datePart}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return isoDate;
  return monthYearFormatter.format(parsed);
}

export function formatNumber(value: number, maxFractionDigits = 1): string {
  return new Intl.NumberFormat('en-GB', {
    maximumFractionDigits: maxFractionDigits,
  }).format(value);
}

export type DaughterSectionKey =
  | 'progress'
  | 'labs'
  | 'medicines'
  | 'hospital'
  | 'followup';

export function buildDaughterUpdateDraft(params: {
  story?: StoryResponse;
  metrics?: MetricTrajectory[];
  daysUntilVisit: number;
  tone: 'warm' | 'brief';
  included: Record<DaughterSectionKey, boolean>;
}): string {
  const { metrics = [], daysUntilVisit, tone, included } = params;
  const byKey = new Map(metrics.map((m) => [m.metric_key, m]));
  const hba1c = byKey.get('hba1c');
  const bp = byKey.get('bp');
  const weight = byKey.get('weight_kg');
  const ldl = byKey.get('ldl');

  const lines: string[] = [];
  if (tone === 'warm') {
    lines.push('Hi beta, here is a quick health update from my CareBook notes (as of 28 Dec 2026):');
  } else {
    lines.push('Health update (28 Dec 2026):');
  }

  if (included.progress) {
    lines.push(
      tone === 'warm'
        ? '\n• Overall: I am feeling well and keeping up with my routine — no ankle swelling, tea without sugar now, and walking about 30 minutes most days.'
        : '\n• Feeling well: no ankle swelling, unsweetened tea, ~30 min daily walks.'
    );
  }

  if (included.labs && (hba1c || bp || weight || ldl)) {
    const parts: string[] = [];
    if (hba1c?.first_value && hba1c.latest_value) {
      parts.push(`HbA1c ${hba1c.first_value}% → ${hba1c.latest_value}%`);
    }
    if (bp?.first_value && bp.latest_value) {
      parts.push(`BP ${bp.first_value} → ${bp.latest_value} mmHg`);
    }
    if (weight?.first_value && weight.latest_value) {
      parts.push(`Weight ${weight.first_value} → ${weight.latest_value} kg`);
    }
    if (ldl?.first_value && ldl.latest_value) {
      parts.push(`LDL ${ldl.first_value} → ${ldl.latest_value} mg/dL`);
    }
    lines.push(`\n• Progress since February: ${parts.join(', ')}. (November values came from Dr. A. Sample’s 10 Nov visit note.)`);
  }

  if (included.medicines) {
    lines.push(
      '\n• Medicines: Losartan 50 mg (morning) and Atorvastatin 20 mg (night, increased in November). I am double-checking my Metformin dose (500 mg vs 1000 mg) with Dr. A. Sample at the next visit so all my records match. Penicillin allergy stays flagged everywhere.'
    );
  }

  if (included.hospital) {
    lines.push(
      '\n• July hospital stay & checks: Fully recovered from the July chest infection. Eye screening in August was clear, and I got my seasonal flu shot in September.'
    );
  }

  if (included.followup) {
    lines.push(
      `\n• Next visit: 9 Feb 2027 (${daysUntilVisit} days away) with an 8-hour fasting blood test (water is allowed). I am bringing my medicine strips and asking about the pneumonia vaccine and yearly urine kidney check.`
    );
  }

  if (tone === 'warm') {
    lines.push('\nDon’t worry about me — everything is written down clearly for the doctor. Love you!');
  }

  return lines.join('\n').trim();
}
