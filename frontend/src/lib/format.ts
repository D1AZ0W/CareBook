const shortDateFormatter = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
});

const shortDayMonthFormatter = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
});

const monthYearFormatter = new Intl.DateTimeFormat('en-GB', {
  month: 'short',
  year: 'numeric',
});

const chatTimestampFormatter = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
});

export function formatClinicalDate(isoDate?: string | null): string {
  if (!isoDate) return '';
  const datePart = isoDate.slice(0, 10);
  const parsed = new Date(`${datePart}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return isoDate;
  return shortDateFormatter.format(parsed);
}

export function formatShortDayMonth(isoDate?: string | null): string {
  if (!isoDate) return '';
  const datePart = isoDate.slice(0, 10);
  const parsed = new Date(`${datePart}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return isoDate;
  return shortDayMonthFormatter.format(parsed);
}

export function formatChatTimestamp(iso?: string | null): string {
  if (!iso) return '';
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return '';
  return chatTimestampFormatter.format(parsed);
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

export function formatDaysUntil(days: number): string {
  if (days === 0) return 'Today';
  if (days === 1) return '1 day';
  if (days > 1) return `${days} days`;
  if (days === -1) return 'Yesterday';
  return `${Math.abs(days)} days ago`;
}

export function formatCountdownAway(days: number): string {
  if (days === 0) return 'Today';
  if (days === 1) return '1 day away';
  if (days > 1) return `${days} days away`;
  if (days === -1) return 'Yesterday';
  return `${Math.abs(days)} days ago`;
}
