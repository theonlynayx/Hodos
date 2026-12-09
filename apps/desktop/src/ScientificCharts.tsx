import { regionalLocale } from './preferences';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

type Point = { x: number; value: number | null; breakBefore?: boolean };
type Datum = { label: string; value: number | null; color?: string };
const plot = { left: 47, right: 458, top: 18, bottom: 124 };
const seriesColors = ['var(--accent)', 'var(--info)', 'var(--warning)', 'var(--simulation)'];

function useNumber() {
  const { i18n } = useTranslation();
  return new Intl.NumberFormat(regionalLocale(i18n.language), { maximumFractionDigits: 2 });
}

export function Chart({ title, children }: { title: string; children: ReactNode }) {
  return (
    <figure className="ui-chart">
      <figcaption>{title}</figcaption>
      {children}
    </figure>
  );
}

export function EpochSeries({
  title,
  timeUnit,
  unit,
  series,
  hidden,
  onToggle,
}: {
  title: string;
  timeUnit: string;
  unit: string;
  series: { id: string; label: string; points: Point[] }[];
  hidden: string[];
  onToggle: (id: string) => void;
}) {
  const number = useNumber();
  const active = series.filter(({ id }) => !hidden.includes(id));
  const points = series.flatMap((row) => row.points);
  const start = Math.min(...points.map(({ x }) => x));
  const end = Math.max(...points.map(({ x }) => x));
  const max = Math.max(Number.EPSILON, ...points.map(({ value }) => value ?? 0));
  const xPosition = (epoch: number) =>
    plot.left + ((epoch - start) / (end - start || 1)) * (plot.right - plot.left);
  const yPosition = (value: number) => plot.bottom - (value / max) * (plot.bottom - plot.top);
  const color = (id: string) =>
    seriesColors[series.findIndex((row) => row.id === id) % seriesColors.length];
  return (
    <Chart title={title}>
      <p className="ui-chart-units">
        {unit} · {timeUnit}
      </p>
      <div className="chart-series-controls">
        {series.map(({ id, label }) => (
          <label key={id}>
            <input type="checkbox" checked={!hidden.includes(id)} onChange={() => onToggle(id)} />
            <span style={{ color: color(id) }} aria-hidden="true">
              ●
            </span>{' '}
            {label}
          </label>
        ))}
      </div>
      <svg viewBox="0 0 475 150" role="img" aria-label={title}>
        {[0, max / 2, max].map((value) => (
          <g key={value}>
            <path d={`M${plot.left} ${yPosition(value)} H${plot.right}`} />
            <text x={plot.left - 6} y={yPosition(value) + 4} textAnchor="end">
              {number.format(value)}
            </text>
          </g>
        ))}
        {active.map(({ id, label, points }) => {
          const lines: string[] = [];
          let penUp = true;
          for (const point of points) {
            if (point.value === null) {
              penUp = true;
              continue;
            }
            lines.push(
              `${penUp || point.breakBefore ? 'M' : 'L'}${xPosition(point.x)},${yPosition(point.value)}`,
            );
            penUp = false;
          }
          return (
            <g key={id} data-chart-series={id}>
              <path
                d={lines.join(' ')}
                style={{ stroke: color(id), fill: 'none', strokeWidth: 2 }}
              />
              {points.map(({ x, value }) =>
                value === null ? null : (
                  <circle
                    key={x}
                    cx={xPosition(x)}
                    cy={yPosition(value)}
                    r="3"
                    style={{ fill: color(id) }}
                  >
                    <title>
                      {label} · {timeUnit} {x} · {number.format(value)} {unit}
                    </title>
                  </circle>
                ),
              )}
            </g>
          );
        })}
        {[...new Set([start, end])].map((epoch) => (
          <text
            key={epoch}
            x={xPosition(epoch)}
            y="143"
            textAnchor={epoch === start ? 'start' : 'end'}
          >
            {timeUnit} {epoch}
          </text>
        ))}
      </svg>
    </Chart>
  );
}

export function Trend({
  title,
  points,
  timeUnit,
  unit,
  variant = 'line',
}: {
  title: string;
  points: Point[];
  timeUnit: string;
  unit: string;
  variant?: 'line' | 'area' | 'sparkline';
}) {
  const { t } = useTranslation();
  const number = useNumber();
  const valid = points.flatMap(({ value }) => (value === null ? [] : [value]));
  if (!valid.length)
    return (
      <Chart title={title}>
        <p>{t('analyticsUnavailable')}</p>
      </Chart>
    );
  const first = points[0].x;
  const last = points[points.length - 1].x;
  const minimum = Math.min(0, ...valid);
  const maximum = Math.max(minimum + 1, ...valid);
  const x = (value: number) =>
    plot.left + ((value - first) / (last - first || 1)) * (plot.right - plot.left);
  const y = (value: number) =>
    plot.bottom - ((value - minimum) / (maximum - minimum)) * (plot.bottom - plot.top);
  const segments: Array<[number, number][]> = [[]];
  points.forEach((point) => {
    if ((point.value === null || point.breakBefore) && segments.at(-1)?.length) segments.push([]);
    if (point.value !== null) segments.at(-1)?.push([x(point.x), y(point.value)]);
  });
  return (
    <Chart title={title}>
      <p className="ui-chart-units">
        {unit} · {timeUnit}
      </p>
      <svg
        viewBox={variant === 'sparkline' ? '38 8 430 126' : '0 0 475 150'}
        role="img"
        aria-label={title}
      >
        {variant !== 'sparkline' &&
          [minimum, (minimum + maximum) / 2, maximum].map((value) => (
            <g key={value}>
              <path d={`M${plot.left} ${y(value)} H${plot.right}`} />
              <text x={plot.left - 6} y={y(value) + 4} textAnchor="end">
                {number.format(value)}
              </text>
            </g>
          ))}
        {segments
          .filter((segment) => segment.length)
          .map((segment) => {
            const coordinates = segment.map((point) => point.join(',')).join(' ');
            return (
              <g key={coordinates}>
                {variant === 'area' && (
                  <polygon
                    className="ui-chart-area"
                    points={`${segment[0][0]},${y(0)} ${coordinates} ${segment.at(-1)![0]},${y(0)}`}
                  />
                )}
                <polyline className="ui-chart-line" points={coordinates} />
              </g>
            );
          })}
        {points.map(({ x: at, value }, index) =>
          value === null ? (
            <path
              key={index}
              className="ui-chart-gap"
              data-missing
              d={`M${x(at)} ${plot.bottom - 6} v6`}
            >
              <title>{t('analyticsUnavailable')}</title>
            </path>
          ) : (
            <circle key={index} cx={x(at)} cy={y(value)} r="3">
              <title>
                {number.format(at)} {timeUnit} · {number.format(value)} {unit}
              </title>
            </circle>
          ),
        )}
        {variant !== 'sparkline' && (
          <>
            <text x={plot.left} y="143">
              {number.format(first)} {timeUnit}
            </text>
            {first !== last && (
              <text x={plot.right} y="143" textAnchor="end">
                {number.format(last)} {timeUnit}
              </text>
            )}
          </>
        )}
      </svg>
    </Chart>
  );
}

export function ChartLegend({ values, unit }: { values: Datum[]; unit: string }) {
  const { t } = useTranslation();
  const number = useNumber();
  return (
    <ul className="ui-chart-legend">
      {values.map(({ label, value, color }) => (
        <li key={label}>
          <i style={{ backgroundColor: color }} />
          {label}
          <strong>
            {value === null ? t('analyticsUnavailable') : `${number.format(value)} ${unit}`}
          </strong>
        </li>
      ))}
    </ul>
  );
}

export function DonutPlot({ values }: { values: Datum[] }) {
  let offset = 0;
  return (
    <svg className="ui-donut" viewBox="0 0 108 108" aria-hidden="true">
      <circle cx="54" cy="54" r="42" fill="none" stroke="var(--line)" strokeWidth="12" />
      {values.flatMap(({ value, color, label }) => {
        if (value === null || value <= 0 || value > 1) return [];
        const start = offset;
        offset += value * 100;
        return [
          <circle
            key={label}
            cx="54"
            cy="54"
            r="42"
            pathLength="100"
            fill="none"
            stroke={color ?? 'var(--accent)'}
            strokeWidth="12"
            strokeDasharray={`${value * 100} ${100 - value * 100}`}
            strokeDashoffset={-start}
            transform="rotate(-90 54 54)"
          />,
        ];
      })}
    </svg>
  );
}

export function Bars({
  title,
  values,
  unit,
  vertical = false,
}: {
  title: string;
  values: Datum[];
  unit: string;
  vertical?: boolean;
}) {
  const maximum = Math.max(1, ...values.map(({ value }) => value ?? 0));
  return (
    <Chart title={title}>
      <div className={`ui-bars ${vertical ? 'ui-bars-vertical' : ''}`} aria-hidden="true">
        {values.map(({ label, value, color }) => (
          <div key={label}>
            <span
              style={{
                [vertical ? 'height' : 'width']: `${(100 * (value ?? 0)) / maximum}%`,
                backgroundColor: color,
              }}
              data-missing={value === null || undefined}
            />
          </div>
        ))}
      </div>
      <ChartLegend values={values} unit={unit} />
    </Chart>
  );
}

export function CoverageTimeline({
  title,
  intervals,
}: {
  title: string;
  intervals: { label: string; duration: number; available: boolean }[];
}) {
  const { t } = useTranslation();
  return (
    <Chart title={title}>
      <div className="ui-coverage">
        {intervals.map(({ label, duration, available }) => (
          <div
            key={label}
            style={{ flexGrow: duration }}
            data-missing={!available || undefined}
            title={`${label} · ${t(available ? 'dsState_observed' : 'dsState_unavailable')}`}
          />
        ))}
      </div>
      <ul className="ui-chart-legend">
        {intervals.map(({ label, available }) => (
          <li key={label}>
            {label}
            <strong>{t(available ? 'dsState_observed' : 'dsState_unavailable')}</strong>
          </li>
        ))}
      </ul>
    </Chart>
  );
}

export function ScenarioInterval({
  title,
  bounds,
  scale,
  unit,
}: {
  title: string;
  bounds: [number, number] | null;
  scale: number;
  unit: string;
}) {
  const { t } = useTranslation();
  const number = useNumber();
  const text = bounds
    ? `${number.format(bounds[0])}–${number.format(bounds[1])} ${unit}`
    : t('analyticsUnavailable');
  return (
    <Chart title={title}>
      <strong>{text}</strong>
      {bounds && (
        <div className="ui-interval" aria-hidden="true">
          <span
            style={{
              insetInlineStart: `${(bounds[0] / scale) * 100}%`,
              width: `${((bounds[1] - bounds[0]) / scale) * 100}%`,
            }}
          />
        </div>
      )}
    </Chart>
  );
}

export function Contributions({
  title,
  values,
  unit,
  scale,
}: {
  title: string;
  values: Datum[];
  unit: string;
  scale: number;
}) {
  return (
    <Chart title={title}>
      <div className="ui-coverage" aria-hidden="true">
        {values.map(({ label, value, color }) =>
          value === null ? null : (
            <div
              key={label}
              style={{ width: `${(value / scale) * 100}%`, backgroundColor: color }}
            />
          ),
        )}
      </div>
      <ChartLegend values={values} unit={unit} />
    </Chart>
  );
}
