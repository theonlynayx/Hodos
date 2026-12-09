import { regionalLocale } from './preferences';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Chart, CoverageTimeline, Trend } from './ScientificCharts';
import {
  coverageIntervals,
  occupancyPoints,
  type AnalyticsReport as Report,
} from './analytics-evidence';

const stops = ['#192448', '#293d83', '#216ca1', '#20a89d', '#f4bf43'];

export function AnalyticsImagePlane({
  report,
  background,
}: {
  report: Report;
  background?: string;
}) {
  const { t, i18n } = useTranslation();
  const number = new Intl.NumberFormat(regionalLocale(i18n.language), { maximumFractionDigits: 2 });
  const [opacity, setOpacity] = useState(65);
  const [track, setTrack] = useState('');
  const [category, setCategory] = useState('');
  const [showGrid, setShowGrid] = useState(true);
  const w = report.source?.width || 640;
  const h = report.source?.height || 480;
  const rows = report.heatmap.length;
  const columns = report.heatmap[0]?.length ?? 0;
  const heatMax = Math.max(0, ...report.heatmap.flat());
  const tracks = new Map(
    report.trajectories
      .filter((row) => !category || row.label === category)
      .map((row) => [row.track_id, row.label]),
  );
  return (
    <section className="panel analytics-spatial">
      <header className="dashboard-panel-title">
        <h2>{t('analyticsTrajectories')}</h2>
      </header>
      {report.heatmap.length > 0 || report.trajectories.length > 0 ? (
        <>
          <div className="analytics-spatial-controls">
            <label>
              {t('labClass')}{' '}
              <select
                data-analytics-class
                value={category}
                onChange={(event) => {
                  setCategory(event.target.value);
                  setTrack('');
                }}
              >
                <option value="">{t('mediaAll')}</option>
                {[...new Set(report.trajectories.map((row) => row.label))].sort().map((name) => (
                  <option key={name} value={name}>
                    {t(`class_${name}`, { defaultValue: name })}
                  </option>
                ))}
              </select>
            </label>
            <label>
              {t('analyticsTrack')}{' '}
              <select
                data-analytics-track
                value={track}
                onChange={(event) => setTrack(event.target.value)}
              >
                <option value="">{t('analyticsAllTracks')}</option>
                {[...tracks].map(([id, name]) => (
                  <option key={id} value={id}>
                    #{id} · {t(`class_${name}`, { defaultValue: name })}
                  </option>
                ))}
              </select>
            </label>
            {rows > 0 && (
              <label>
                <input
                  type="checkbox"
                  checked={showGrid}
                  onChange={(event) => setShowGrid(event.target.checked)}
                />{' '}
                {t('dashboardHeatmap')}
              </label>
            )}
          </div>
          <svg
            data-analytics-heatmap
            role="img"
            aria-label={t('analyticsImagePlane')}
            viewBox={`0 0 ${w} ${h}`}
          >
            {background && (
              <image href={background} width={w} height={h} preserveAspectRatio="none" />
            )}
            {showGrid &&
              heatMax > 0 &&
              report.heatmap.flatMap((values, y) =>
                values.map(
                  (weight, x) =>
                    weight > 0 && (
                      <rect
                        key={`${x}/${y}`}
                        x={(x * w) / columns}
                        y={(y * h) / rows}
                        width={w / columns}
                        height={h / rows}
                        fill={
                          stops[
                            Math.min(
                              stops.length - 1,
                              Math.floor((weight / heatMax) * stops.length),
                            )
                          ]
                        }
                        opacity={opacity / 100}
                      >
                        <title>
                          {t('dashboardCell', { x: x + 1, y: y + 1 })} · {number.format(weight)}{' '}
                          {t('analyticsUnit_track-seconds')}
                        </title>
                      </rect>
                    ),
                ),
              )}
            {report.geometry.regions.map(({ id, points }) => (
              <polygon
                key={id}
                points={points.map(([x, y]) => `${x * w},${y * h}`).join(' ')}
                fill="lightseagreen"
                fillOpacity="0.16"
                stroke="lightseagreen"
                vectorEffect="non-scaling-stroke"
              >
                <title>
                  {id} ·{' '}
                  {report.regions[id]?.group_seconds == null
                    ? t('analyticsUnavailable')
                    : `${number.format(report.regions[id].group_seconds!)} s`}
                </title>
              </polygon>
            ))}
            {report.geometry.lines.map(({ id, start, end }) => (
              <line
                key={id}
                x1={start[0] * w}
                y1={start[1] * h}
                x2={end[0] * w}
                y2={end[1] * h}
                stroke="#f5bf43"
                vectorEffect="non-scaling-stroke"
              >
                <title>{id}</title>
              </line>
            ))}
            {report.trajectories
              .filter(
                (row) => tracks.has(row.track_id) && (!track || String(row.track_id) === track),
              )
              .map((row, index) => (
                <line
                  key={index}
                  x1={row.start[0] * w}
                  y1={row.start[1] * h}
                  x2={row.end[0] * w}
                  y2={row.end[1] * h}
                  stroke="#c8f8ff"
                  strokeOpacity={track ? 1 : 0.55}
                  vectorEffect="non-scaling-stroke"
                >
                  <title>
                    #{row.track_id} · {number.format(row.seconds)} s
                  </title>
                </line>
              ))}
          </svg>
          {rows > 0 && (
            <div className="dashboard-heat-legend">
              <span>0</span>
              <span className="dashboard-heat-scale" aria-hidden="true" />
              <span>
                {number.format(heatMax)} {t('analyticsUnit_track-seconds')}
              </span>
              <label>
                {t('studioOpacity')}{' '}
                <input
                  data-analytics-opacity
                  type="range"
                  min="0"
                  max="100"
                  value={opacity}
                  onChange={(event) => setOpacity(Number(event.target.value))}
                />
              </label>
            </div>
          )}
          {track || category ? <p className="muted">{t('dashboardTrackFilterScope')}</p> : null}
        </>
      ) : (
        <p>{t('dashboardStationaryRequired')}</p>
      )}
      <p className="muted">{t('analyticsImagePlane')}</p>
    </section>
  );
}

export function AnalyticsTime({
  report,
  bin,
  onSelectBin,
}: {
  report: Report;
  bin: number;
  onSelectBin: (start: number) => void;
}) {
  const { t, i18n } = useTranslation();
  const number = new Intl.NumberFormat(regionalLocale(i18n.language), { maximumFractionDigits: 2 });
  const bins = report.bins.slice(0, 180);
  const observed = bins.some(({ eligible_seconds }) => eligible_seconds > 0);
  const peak = Math.max(
    1,
    ...bins.filter(({ eligible_seconds }) => eligible_seconds > 0).map(({ passages }) => passages),
  );
  const first = bins[0]?.start_seconds ?? 0;
  const last = (bins.at(-1)?.start_seconds ?? 0) + bin;
  const scale = 340 / (last - first);
  const points = occupancyPoints(bins, report.eligibility?.objects ?? [], bin);
  return (
    <section className="panel analytics-time">
      <Trend
        title={t('dashboardOccupancy')}
        points={points}
        unit={t('analyticsUnit_objects')}
        timeUnit="s"
        variant="area"
      />
      <Chart title={t('timelineChartTitle')}>
        {observed ? (
          <>
            <svg viewBox="0 0 390 128" aria-label={t('timelineChartTitle')} role="group">
              <path d="M35 99H375 M35 18H375" />
              <text x="30" y="22" textAnchor="end">
                {number.format(peak)}
              </text>
              <text x="30" y="103" textAnchor="end">
                0
              </text>
              {bins.map((row) => {
                const available = row.eligible_seconds > 0;
                const height = available ? Math.max(2, (row.passages / peak) * 81) : 4;
                const label = `${number.format(row.start_seconds)} s · ${available ? number.format(row.passages) : t('analyticsUnavailable')}`;
                return (
                  <rect
                    key={row.start_seconds}
                    x={35 + (row.start_seconds - first) * scale + bin * scale * 0.12}
                    y={99 - height}
                    width={bin * scale * 0.76}
                    height={height}
                    className={available ? 'chart-bar' : 'chart-gap'}
                    aria-label={label}
                    role="button"
                    tabIndex={0}
                    onClick={() => onSelectBin(row.start_seconds)}
                    onKeyDown={(event) => {
                      if (event.key === 'Enter' || event.key === ' ') {
                        event.preventDefault();
                        onSelectBin(row.start_seconds);
                      }
                    }}
                  >
                    <title>{label}</title>
                  </rect>
                );
              })}
              <text x="35" y="120">
                {number.format(first)} s
              </text>
              <text x="375" y="120" textAnchor="end">
                {number.format(last)} s
              </text>
            </svg>
            <p>{t('timelineChartGuide', { count: bins.length, total: report.bins.length })}</p>
          </>
        ) : (
          <p>{t('timelineUnavailable')}</p>
        )}
      </Chart>
    </section>
  );
}

export function AnalyticsCoverage({ report }: { report: Report }) {
  const { t, i18n } = useTranslation();
  const [stage, setStage] = useState('objects');
  const number = new Intl.NumberFormat(regionalLocale(i18n.language), { maximumFractionDigits: 2 });
  const end = report.source?.duration_seconds ?? report.coverage.analyzed_seconds ?? 0;
  const intervals = coverageIntervals(report.eligibility?.[stage] ?? [], end).map((row) => ({
    label: `${number.format(row.start)}–${number.format(row.end)} s`,
    duration: row.end - row.start,
    available: row.available,
  }));
  return (
    <section className="panel dashboard-coverage">
      <label>
        {t('analyticsCoverage')}{' '}
        <select
          data-analytics-coverage
          value={stage}
          onChange={(event) => setStage(event.target.value)}
        >
          {['objects', 'passages', 'semantic_available'].map((key) => (
            <option key={key} value={key}>
              {t(`dashboardCoverage_${key}`)}
            </option>
          ))}
        </select>
      </label>
      {intervals.length ? (
        <CoverageTimeline title={t('dsCoverage')} intervals={intervals} />
      ) : (
        <p>{t('analyticsUnavailable')}</p>
      )}
      <dl>
        {['fresh_masks', 'reused_masks', 'missing_masks'].map((key) => (
          <div key={key}>
            <dt>{t(`coverage_${key}`)}</dt>
            <dd>
              {report.coverage[key] == null
                ? t('analyticsUnavailable')
                : number.format(report.coverage[key])}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
