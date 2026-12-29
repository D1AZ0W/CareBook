import { Link } from '@tanstack/react-router';
import { ArrowDownRight, ArrowRight, FileText, Hospital } from 'lucide-react';
import type { MetricTrajectory } from '@/api/types';
import { formatClinicalDate, formatShortDayMonth } from '@/lib/format';

interface TrendSparkCardProps {
  metric: MetricTrajectory;
}

export function TrendSparkCard({ metric }: TrendSparkCardProps) {
  const isBp = metric.metric_key === 'bp';
  const points = metric.points;

  const width = 260;
  const height = 72;
  const padX = 12;
  const padY = 12;

  const allNums = points.flatMap((p) =>
    p.secondary_num !== null ? [p.value_num, p.secondary_num] : [p.value_num]
  );
  const minVal = allNums.length > 0 ? Math.min(...allNums) : 0;
  const maxVal = allNums.length > 0 ? Math.max(...allNums) : 1;
  const span = maxVal - minVal || 1;

  const mapX = (index: number) => {
    if (points.length <= 1) return width / 2;
    return padX + (index / (points.length - 1)) * (width - padX * 2);
  };
  const mapY = (val: number) => height - padY - ((val - minVal) / span) * (height - padY * 2);

  const primaryCoords = points.map((p, i) => ({ x: mapX(i), y: mapY(p.value_num), p }));
  const primaryLine = primaryCoords.map((c) => `${c.x},${c.y}`).join(' ');
  const areaPath =
    primaryCoords.length >= 2
      ? `M ${primaryCoords[0].x},${height - 4} L ${primaryCoords.map((c) => `${c.x},${c.y}`).join(' L ')} L ${primaryCoords[primaryCoords.length - 1].x},${height - 4} Z`
      : '';

  const secondaryCoords = isBp
    ? points
        .map((p, i) =>
          p.secondary_num !== null ? { x: mapX(i), y: mapY(p.secondary_num), p } : null
        )
        .filter((item): item is NonNullable<typeof item> => item !== null)
    : [];
  const secondaryLine = secondaryCoords.map((c) => `${c.x},${c.y}`).join(' ');

  const latestPoint = points[points.length - 1];
  const deltaText = (() => {
    if (metric.absolute_delta === null) return '';
    if (isBp && metric.secondary_delta !== null) {
      const sSign = metric.absolute_delta > 0 ? '+' : '';
      const dSign = metric.secondary_delta > 0 ? '+' : '';
      return `${sSign}${metric.absolute_delta}/${dSign}${metric.secondary_delta} mmHg`;
    }
    const sign = metric.absolute_delta > 0 ? '+' : '';
    if (metric.metric_key === 'hba1c') {
      return `${sign}${metric.absolute_delta} percentage pts`;
    }
    return `${sign}${metric.absolute_delta}${metric.unit ? ` ${metric.unit}` : ''}`;
  })();

  const isPositiveTrend = metric.direction === 'improving' || metric.direction === 'stable';

  return (
    <article className="card-interactive flex h-full flex-col rounded-2xl border border-border-soft bg-paper-surface p-4 sm:p-5">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="text-base font-semibold text-ink">{metric.metric_label}</h3>
          <p className="mt-0.5 text-xs text-muted">
            {metric.reference_range
              ? `Lab normal range: ${metric.reference_range}`
              : 'Tracked across visits'}
          </p>
        </div>
        {deltaText ? (
          <span
            className={`tabular-nums inline-flex shrink-0 items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold ${
              isPositiveTrend
                ? 'bg-mint-tint text-teal-brand'
                : 'bg-amber-soft text-amber-ink'
            }`}
          >
            {metric.direction === 'improving' ? (
              <ArrowDownRight className="h-3.5 w-3.5" aria-hidden="true" />
            ) : (
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            {deltaText}
          </span>
        ) : null}
      </div>

      <div className="mt-3 flex items-baseline gap-2">
        <span className="tabular-nums text-2xl font-bold tracking-tight text-ink">
          {metric.latest_value ?? '—'}
        </span>
        {metric.unit ? <span className="text-sm font-medium text-muted">{metric.unit}</span> : null}
        {metric.first_value && metric.first_value !== metric.latest_value ? (
          <span className="tabular-nums ml-auto text-xs text-muted">
            from {metric.first_value}
          </span>
        ) : null}
      </div>

      <p className="mt-1 text-sm text-teal-brand">{metric.status_label}</p>
      {metric.metric_key === 'hba1c' ? (
        <p className="mt-1 text-xs leading-relaxed text-muted">
          Below 5.7% is the lab range for people without diabetes. Your doctor sets your personal
          target and noted your blood sugar is well controlled (10 Nov).
        </p>
      ) : null}

      {points.length > 0 ? (
        <div className="mt-3 rounded-xl bg-paper px-2 py-1.5">
          <svg
            viewBox={`0 0 ${width} ${height}`}
            className="h-18 w-full"
            role="img"
            aria-label={`${metric.metric_label} trend from ${metric.first_value ?? ''} to ${metric.latest_value ?? ''} ${metric.unit ?? ''}`}
          >
            {areaPath ? <path d={areaPath} fill="#0F766E" fillOpacity="0.09" /> : null}
            {primaryCoords.length >= 2 ? (
              <polyline
                fill="none"
                stroke="#0F766E"
                strokeWidth="2.5"
                strokeLinecap="round"
                strokeLinejoin="round"
                points={primaryLine}
              />
            ) : null}
            {secondaryCoords.length >= 2 ? (
              <polyline
                fill="none"
                stroke="#64748B"
                strokeWidth="2"
                strokeDasharray="4 4"
                strokeLinecap="round"
                strokeLinejoin="round"
                points={secondaryLine}
              />
            ) : null}
            {secondaryCoords.map((c, idx) => (
              <circle
                key={`s-${idx}`}
                cx={c.x}
                cy={c.y}
                r={idx === secondaryCoords.length - 1 ? 4 : 3}
                fill="#FFFFFF"
                stroke="#64748B"
                strokeWidth="2"
              />
            ))}
            {primaryCoords.map((c, idx) => {
              const isLast = idx === primaryCoords.length - 1;
              return (
                <circle
                  key={`p-${idx}`}
                  cx={c.x}
                  cy={c.y}
                  r={isLast ? 5 : 3.5}
                  fill={isLast ? '#0F766E' : '#FFFFFF'}
                  stroke="#0F766E"
                  strokeWidth="2"
                />
              );
            })}
          </svg>
          <div className="tabular-nums flex items-center justify-between px-1 text-[11px] font-medium text-muted">
            {points.map((p) => (
              <span key={`${metric.metric_key}-${p.date}`}>{formatShortDayMonth(p.date)}</span>
            ))}
          </div>
        </div>
      ) : null}

      <div className="mt-3 flex flex-wrap items-center gap-2 pt-1 text-xs text-muted">
        {metric.includes_embedded_visit_note ? (
          <Link
            to="/documents/$docId"
            params={{ docId: '10' }}
            className="pressable inline-flex items-center gap-1 rounded-full border border-teal-brand/20 bg-mint-tint px-2 py-0.5 font-medium text-teal-brand hover:border-teal-brand/45"
          >
            <FileText className="h-3 w-3" aria-hidden="true" />
            Includes 10 Nov visit note lab
          </Link>
        ) : latestPoint ? (
          <Link
            to="/documents/$docId"
            params={{ docId: String(latestPoint.document_id) }}
            className="pressable inline-flex items-center gap-1 rounded-full border border-border-soft bg-paper px-2 py-0.5 font-medium text-muted hover:text-ink"
          >
            <FileText className="h-3 w-3" aria-hidden="true" />
            {formatClinicalDate(latestPoint.date)}
          </Link>
        ) : null}

        {metric.inpatient_notes.length > 0 ? (
          <span className="inline-flex items-center gap-1 rounded-full bg-amber-soft/70 px-2 py-0.5 font-medium text-amber-ink">
            <Hospital className="h-3 w-3" aria-hidden="true" />
            July hospital values kept separate
          </span>
        ) : null}
      </div>
    </article>
  );
}
