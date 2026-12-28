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
