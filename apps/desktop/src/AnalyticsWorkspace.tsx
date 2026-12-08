import { projectRequest, sceneLabel, type ProjectMedia } from './ProjectWorkspace';
import { useMediaPreview } from './MediaThumbnail';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { readEngine } from './engine';
import type { AnalysisJob, DetectionFrame } from './analysis-types';

type Point = [number, number];
type Indicator = {
  id: string;
  definition: string;
  unit: string;
  value: number | null;
  state: string;
  numerator: number | null;
  denominator: number | null;
  eligible_seconds: number;
  coverage: number | null;
  evidence: string[];
  limitations: string[];
};
type Report = {
  source: { sha256: string; width: number; height: number; kind: string } | null;
  source_analysis_id: string;
  methodology: string;
  camera_mode: string;
  coverage: Record<string, number | null>;
  indicators: Indicator[];
  models: Record<string, { id: string; checkpoint_sha256: string }>;
  bins: Array<{
    start_seconds: number;
    passages: number;
    eligible_seconds: number;
    object_seconds: number;
    object_coverage_seconds: number;
  }>;
  heatmap: number[][];
  trajectories: Array<{ track_id: number; start: Point; end: Point }>;
  geometry: {
    regions: Array<{ id: string; points: Point[] }>;
    lines: Array<{ id: string; start: Point; end: Point }>;
  };
  regions: Record<string, { group_seconds?: number }>;
};

function PassageTimeline({ bins }: { bins: Report['bins'] }) {
  const { t, i18n } = useTranslation();
  const number = new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 2 });
  const firstBins = bins.slice(0, 180);
  const valid = firstBins.filter((row) => row.eligible_seconds > 0);
  if (!valid.length) return <p className="muted">{t('timelineUnavailable')}</p>;
  const peak = Math.max(1, ...valid.map((row) => row.passages));
  const plot = { left: 39, right: 368, top: 20, bottom: 172 };
  const slot = (plot.right - plot.left) / firstBins.length;
  const plotHeight = plot.bottom - plot.top;
  const axisTime = firstBins.at(-1)?.start_seconds ?? 0;
  return (
    <figure className="passage-chart">
      <figcaption>{t('timelineChartTitle')}</figcaption>
      <p className="muted">
        {t('timelineChartGuide', { count: firstBins.length, total: bins.length })}
      </p>
      <svg role="img" aria-label={t('timelineChartTitle')} viewBox="0 0 382 204">
        {[0, 0.5, 1].map((tick) => (
          <g key={tick}>
            <line
              x1={plot.left}
              x2={plot.right}
              y1={plot.bottom - tick * plotHeight}
              y2={plot.bottom - tick * plotHeight}
              className="chart-grid"
            />
            <text x={plot.left - 7} y={plot.bottom + 4 - tick * plotHeight} textAnchor="end">
              {number.format(peak * tick)}
            </text>
          </g>
        ))}
        {firstBins.map((row, index) => {
          const x = plot.left + index * slot;
          const label =
            row.eligible_seconds > 0 ? number.format(row.passages) : t('analyticsUnavailable');
          const h = row.eligible_seconds > 0 ? Math.max(2, (row.passages / peak) * plotHeight) : 4;
          return (
            <rect
              key={row.start_seconds}
              x={x + slot * 0.13}
              y={plot.bottom - h}
              width={slot * 0.74}
              height={h}
              className={row.eligible_seconds ? 'chart-bar' : 'chart-gap'}
            >
              <title>
                {number.format(row.start_seconds)} s · {label}
              </title>
            </rect>
          );
        })}
        <text x={plot.left} y={192}>
          {number.format(firstBins[0].start_seconds)} s
        </text>
        <text x={plot.right} y={192} textAnchor="end">
          {number.format(axisTime)} s
        </text>
      </svg>
    </figure>
  );
}

const compositionColors: Record<string, string> = {
  person: '#16c6b7',
  car: '#e0af36',
  bicycle: '#a58af5',
  bus: '#518ce2',
  truck: '#65b87a',
  motorcycle: '#d376a1',
};

function Composition({ report }: { report: Report }) {
  const { t, i18n } = useTranslation();
  const entries = report.indicators.flatMap((row) =>
    row.id.startsWith('composition.') && row.value != null && row.value >= 0 && row.value <= 1
      ? [{ label: row.id.slice('composition.'.length), value: row.value }]
      : [],
  );
  const percent = new Intl.NumberFormat(i18n.language, {
    style: 'percent',
    maximumFractionDigits: 1,
  });
  let offset = 0;
  return (
    <section className="panel analytics-composition">
      <h2>{t('analyticsComposition')}</h2>
      {entries.length ? (
        <div className="composition-layout">
          <svg viewBox="0 0 108 108" aria-hidden="true">
            <circle cx="54" cy="54" r="42" fill="none" stroke="var(--line)" strokeWidth="12" />
            {entries.map(({ label, value }) => {
              const start = offset;
              offset += value * 100;
              return (
                <circle
                  key={label}
                  cx="54"
                  cy="54"
                  r="42"
                  pathLength="100"
                  fill="none"
                  stroke={compositionColors[label] ?? 'var(--muted)'}
                  strokeWidth="12"
                  strokeDasharray={`${value * 100} ${100 - value * 100}`}
                  strokeDashoffset={-start}
                  transform="rotate(-90 54 54)"
                />
              );
            })}
          </svg>
          <ul>
            {entries.map(({ label, value }) => (
              <li key={label}>
                <i
                  style={{ backgroundColor: compositionColors[label] ?? 'var(--muted)' }}
                  aria-hidden="true"
                />
                {t('class_' + label, { defaultValue: label })}
                <strong>{percent.format(value)}</strong>
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <p>{t('analyticsUnavailable')}</p>
      )}
    </section>
  );
}

export function AnalyticsWorkspace({
  initialJob,
  onSceneChange,
}: { initialJob?: string; onSceneChange?: (id: string) => void } = {}) {
  const { t, i18n } = useTranslation();
  const [jobs, setJobs] = useState<AnalysisJob[]>([]);
  const initialScene = useRef(initialJob);
  const [job, setJob] = useState('');
  const [bin, setBin] = useState(5);
  const [selected, setSelected] = useState('');
  const [track, setTrack] = useState('');
  const [report, setReport] = useState<Report>();
  const [sourceMedia, setSourceMedia] = useState<ProjectMedia>();
  const photo = report?.source?.kind === 'image';
  const sourceHash =
    photo || report?.camera_mode === 'stationary' ? report?.source?.sha256 : undefined;
  const [still, setStill] = useState<{ job: string; frame: DetectionFrame }>();
  const view = useMediaPreview(
    sourceMedia?.sha256 === sourceHash ? sourceMedia : undefined,
    !photo,
  );
  useEffect(() => {
    if (!sourceHash) return;
    const controller = new AbortController();
    void projectRequest<ProjectMedia[]>('current/media', controller.signal)
      .then((media) => {
        if (!controller.signal.aborted)
          setSourceMedia(media.find(({ sha256 }) => sha256 === sourceHash));
      })
      .catch(() => {
        if (!controller.signal.aborted) setSourceMedia(undefined);
      });
    return () => controller.abort();
  }, [sourceHash]);
  useEffect(() => {
    if (!photo || !job) return;
    const controller = new AbortController();
    void readEngine()
      .then((engine) => engine?.analysisResult(job, controller.signal))
      .then((result) => {
        const frame = result?.frames[0];
        if (!controller.signal.aborted && frame && result?.source?.sha256 === sourceHash)
          setStill({ job, frame });
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, [photo, job, sourceHash]);
  const [status, setStatus] = useState('loading');
  const [refresh, setRefresh] = useState(0);
  const format = new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 3 });
  const num = (value: number | null | undefined) =>
    value == null ? t('analyticsUnavailable') : format.format(value);

  useEffect(() => {
    const controller = new AbortController();
    void (async () => {
      try {
        const engine = await readEngine();
        if (!engine) throw Error();
        const all = await engine.analysisJobs(controller.signal);
        const scenes = all.filter(
          (item) => item.result_available && item.configuration.task === 'scene',
        );
        if (!controller.signal.aborted) {
          setJobs(scenes);
          const preferred = initialScene.current;
          setJob((old) => {
            const available = old || preferred || '';
            return scenes.some(({ id }) => id === available)
              ? available
              : ((scenes.find((entry) => entry.status === 'completed') ?? scenes[0])?.id ?? '');
          });
          setStatus(scenes.length ? 'ready' : 'empty');
        }
      } catch {
        if (!controller.signal.aborted) setStatus('error');
      }
    })();
    return () => controller.abort();
  }, [refresh]);

  useEffect(() => {
    const controller = new AbortController();
    if (job)
      void (async () => {
        try {
          const engine = await readEngine();
          if (!engine) throw Error();
          const data = await engine.analytics<Report>(job, bin, controller.signal);
          if (!controller.signal.aborted) {
            setReport(data);
            setSelected(data.indicators[0]?.id ?? '');
            setTrack('');
            setStatus('ready');
          }
        } catch {
          if (!controller.signal.aborted) setStatus('error');
        }
      })();
    return () => controller.abort();
  }, [job, bin]);

  async function download(csv: boolean) {
    if (!report) return;
    try {
      const engine = await readEngine();
      if (!engine) throw Error();
      const data = csv
        ? await engine.analyticsCsv(job, bin, AbortSignal.timeout(15000))
        : JSON.stringify(report, null, 2);
      const url = URL.createObjectURL(
        new Blob([data], { type: csv ? 'text/csv;charset=utf-8' : 'application/json' }),
      );
      const link = document.createElement('a');
      link.href = url;
      link.download = 'hodos-analytics-' + report.source_analysis_id + (csv ? '.csv' : '.json');
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
    } catch {
      setStatus('error');
    }
  }

  const visibleIndicators = (report?.indicators ?? []).filter(
    (row) => !photo || row.state !== 'not_applicable',
  );
  const item = visibleIndicators.find((row) => row.id === selected) ?? visibleIndicators[0];
  const metric = item?.id.split('.')[0] ?? '';
  const definition = 'analyticsDefinition_' + metric;
  const directionalMax = Math.max(
    1,
    ...(report?.indicators ?? [])
      .filter((row) => row.id.startsWith('directional.'))
      .map((row) => row.value ?? 0),
  );
  const passagesMax = Math.max(1, ...(report?.bins ?? []).map((row) => row.passages));
  const occupancyMax = Math.max(
    1,
    ...(report?.bins ?? []).map((row) =>
      row.object_coverage_seconds ? row.object_seconds / row.object_coverage_seconds : 0,
    ),
  );
  const heatMax = Math.max(1, ...(report?.heatmap.flat() ?? []));
  function label(id: string) {
    const [key, ...detail] = id.split('.');
    return [
      t('metric_' + key, { defaultValue: key.replaceAll('_', ' ') }),
      ...detail.map((part) =>
        t('class_' + part, { defaultValue: t('direction_' + part, { defaultValue: part }) }),
      ),
    ].join(' · ');
  }

  return (
    <div className="analytics-workspace analytics-dashboard" data-analytics={status}>
      <section className="panel analytics-controls">
        <label className="studio-field">
          {t('analyticsAnalysis')}
          <select
            data-analytics-job
            value={job}
            onChange={(e) => {
              if (e.target.value === job) return;
              setReport(undefined);
              setJob(e.target.value);
              onSceneChange?.(e.target.value);
              setStatus('loading');
            }}
          >
            {!jobs.length && <option value="">{t('analyticsUnavailable')}</option>}
            {jobs.map((row) => (
              <option key={row.id} value={row.id} title={row.id}>
                {sceneLabel(row, i18n.language)} · {t(`labState_${row.status}`)} ·{' '}
                {t('studio_' + row.configuration.kind, { defaultValue: row.configuration.kind })}
              </option>
            ))}
          </select>
        </label>
        {!photo && (
          <label className="studio-field">
            {t('analyticsBin')}
            <select
              value={bin}
              onChange={(e) => {
                setReport(undefined);
                setBin(Number(e.target.value));
                setStatus('loading');
              }}
            >
              {[1, 2, 5, 10, 30, 60].map((n) => (
                <option key={n} value={n}>
                  {n} s
                </option>
              ))}
            </select>
          </label>
        )}
        <button type="button" onClick={() => setRefresh((value) => value + 1)}>
          {t('analyticsRefresh')}
        </button>
      </section>
      {status === 'error' && <p role="alert">{t('analyticsError')}</p>}
      {!report && status === 'empty' && <p>{t('analyticsNoScenes')}</p>}
      {!report && status === 'loading' && <p role="status">{t('analyticsLoading')}</p>}
      {report && (
        <>
          <section className="panel analytics-overview">
            <h2>{t('analyticsSceneOverview')}</h2>
            <dl className="analytics-metrics">
              {(photo
                ? ['sampled_frames', 'processed_frames']
                : [
                    'sampled_frames',
                    'processed_frames',
                    'objects_seconds',
                    'semantic_available_seconds',
                  ]
              ).map((key) => (
                <div key={key}>
                  <dt>{t('coverage_' + key)}</dt>
                  <dd>{num(report.coverage[key])}</dd>
                </div>
              ))}
              {photo && still?.job === job && (
                <div>
                  <dt>{t('analyticsPhotoObjects')}</dt>
                  <dd>{num(still.frame.detections.length)}</dd>
                </div>
              )}
            </dl>
          </section>
          {photo && (
            <section className="panel analytics-photo">
              <h2>{t('studioPreview')}</h2>
              {view && (
                <div className="analytics-photo-view">
                  <img src={view} alt={t('studioPreview')} />
                  {still?.job === job && (
                    <svg
                      viewBox={`0 0 ${still.frame.width} ${still.frame.height}`}
                      aria-hidden="true"
                    >
                      {still.frame.detections.map(({ box }, index) => (
                        <rect
                          key={index}
                          x={box.x1}
                          y={box.y1}
                          width={box.x2 - box.x1}
                          height={box.y2 - box.y1}
                          vectorEffect="non-scaling-stroke"
                        />
                      ))}
                    </svg>
                  )}
                </div>
              )}
              <p className="muted">{t('analyticsPhotoScope')}</p>
            </section>
          )}
          {photo && (
            <section className="panel analytics-photo-details">
              <h2>{t('analyticsComposition')}</h2>
              <dl className="analytics-metrics">
                {still?.job === job &&
                  Array.from(new Set(still.frame.detections.map(({ label }) => label))).map(
                    (label) => (
                      <div key={label}>
                        <dt>{t(`class_${label}`, { defaultValue: label })}</dt>
                        <dd>
                          {still.frame.detections.filter((row) => row.label === label).length}
                        </dd>
                      </div>
                    ),
                  )}
                {report.indicators
                  .filter(({ id }) => ['road_surface', 'sidewalk_surface'].includes(id))
                  .map((item) => (
                    <div key={item.id}>
                      <dt>{label(item.id)}</dt>
                      <dd>
                        {item.value == null
                          ? t('analyticsUnavailable')
                          : new Intl.NumberFormat(i18n.language, {
                              style: 'percent',
                              maximumFractionDigits: 1,
                            }).format(item.value)}
                      </dd>
                    </div>
                  ))}
              </dl>
            </section>
          )}
          {!photo && (
            <>
              <section className="panel analytics-spatial">
                <h2>{t('analyticsTrajectories')}</h2>
                <p>{t('analyticsImagePlane')}</p>
                {report.heatmap.length > 0 && (
                  <p>{t('analyticsHeatScale', { max: num(heatMax) })}</p>
                )}
                <label className="studio-field">
                  {t('analyticsTrack')}
                  <select value={track} onChange={(event) => setTrack(event.target.value)}>
                    <option value="">{t('analyticsAllTracks')}</option>
                    {[...new Set(report.trajectories.map((row) => row.track_id))].map((id) => (
                      <option key={id} value={id}>
                        #{id}
                      </option>
                    ))}
                  </select>
                </label>
                {report.trajectories.length || report.heatmap.length ? (
                  <svg
                    data-analytics-heatmap
                    role="img"
                    aria-label={t('analyticsImagePlane')}
                    viewBox="0 0 640 360"
                  >
                    {view && (
                      <image
                        href={view}
                        width="640"
                        height="360"
                        preserveAspectRatio="none"
                        opacity="0.62"
                      />
                    )}
                    {report.heatmap.flatMap((row, y) =>
                      row.map((weight, x) => (
                        <rect
                          key={y * 16 + x}
                          x={x * 40}
                          y={y * 30}
                          width={40}
                          height={30}
                          fill="orange"
                          opacity={weight / heatMax}
                        >
                          <title>{num(weight)} s</title>
                        </rect>
                      )),
                    )}
                    {report.geometry.regions.map(({ id, points }) => (
                      <polygon
                        key={id}
                        points={points.map(([x, y]) => x * 640 + ',' + y * 360).join(' ')}
                        fill="lightseagreen"
                        fillOpacity={0.16}
                        stroke="lightseagreen"
                      >
                        <title>
                          {id} · {num(report.regions[id]?.group_seconds)} s
                        </title>
                      </polygon>
                    ))}
                    {report.geometry.lines.map(({ id, start, end }) => (
                      <line
                        key={id}
                        x1={start[0] * 640}
                        x2={end[0] * 640}
                        y1={start[1] * 360}
                        y2={end[1] * 360}
                        stroke="orange"
                      />
                    ))}
                    {report.trajectories
                      .filter((row) => !track || String(row.track_id) === track)
                      .map((row, idx) => (
                        <line
                          key={idx}
                          x1={row.start[0] * 640}
                          x2={row.end[0] * 640}
                          y1={row.start[1] * 360}
                          y2={row.end[1] * 360}
                          stroke="currentColor"
                          strokeOpacity={track ? 1 : 0.45}
                        >
                          <title>#{row.track_id}</title>
                        </line>
                      ))}
                  </svg>
                ) : (
                  <p>{t('analyticsUnavailable')}</p>
                )}
              </section>
              <section className="panel analytics-time">
                {report.bins.length > 0 ? (
                  <PassageTimeline bins={report.bins} />
                ) : (
                  <p>{t('timelineUnavailable')}</p>
                )}
              </section>
              <Composition report={report} />
            </>
          )}
          <section className="panel analytics-coverage">
            <h2>{t('analyticsCoverage')}</h2>
            <p>
              {report.source?.width} × {report.source?.height} ·{' '}
              {t('camera_' + report.camera_mode, { defaultValue: report.camera_mode })}
            </p>
            <dl className="analytics-metrics">
              {Object.entries(report.coverage)
                .filter(([name]) => !photo || !name.includes('_seconds'))
                .map(([name, value]) => (
                  <div key={name}>
                    <dt>{t('coverage_' + name)}</dt>
                    <dd>{num(value)}</dd>
                  </div>
                ))}
            </dl>
            <button type="button" onClick={() => void download(false)} data-analytics-export="json">
              JSON
            </button>{' '}
            <button type="button" onClick={() => void download(true)} data-analytics-export="csv">
              CSV
            </button>
          </section>
          <section className="panel analytics-evidence">
            <h2>{t('analyticsIndicators')}</h2>
            <label className="studio-field">
              {t('analyticsInspect')}
              <select
                data-analytics-indicator
                value={item?.id ?? ''}
                onChange={(event) => setSelected(event.target.value)}
              >
                {visibleIndicators.map((row) => (
                  <option value={row.id} key={row.id}>
                    {label(row.id)} · {num(row.value)}
                  </option>
                ))}
              </select>
            </label>
            {item && (
              <div data-analytics-detail>
                <h3>{label(item.id)}</h3>
                <p>
                  {num(item.value)} · {t('analyticsUnit_' + item.unit)} ·{' '}
                  {t('sceneState_' + item.state, { defaultValue: t('analyticsInsufficient') })}
                </p>
                <p>
                  {t(
                    i18n.exists(definition)
                      ? definition
                      : 'analyticsDefinition_' +
                          (metric.endsWith('_time')
                            ? 'time'
                            : metric.endsWith('_events')
                              ? 'events'
                              : 'unsupported'),
                  )}
                </p>
                <dl className="analytics-metrics">
                  <div>
                    <dt>{t('analyticsNumerator')}</dt>
                    <dd>{num(item.numerator)}</dd>
                  </div>
                  <div>
                    <dt>{t('analyticsDenominator')}</dt>
                    <dd>{num(item.denominator)}</dd>
                  </div>
                  {!photo && (
                    <div>
                      <dt>{t('analyticsEligible')}</dt>
                      <dd>{num(item.eligible_seconds)}</dd>
                    </div>
                  )}
                  {!photo && (
                    <div>
                      <dt>{t('analyticsCoverage')}</dt>
                      <dd>{num(item.coverage == null ? null : item.coverage * 100)} %</dd>
                    </div>
                  )}
                </dl>
                <details>
                  <summary>{t('analyticsEvidence')}</summary>
                  <p>{report.methodology}</p>
                  {Object.values(report.models).map((model) => (
                    <p key={model.id} title={model.checkpoint_sha256}>
                      {model.id} · {model.checkpoint_sha256.slice(0, 12)}
                    </p>
                  ))}
                  <p>
                    {item.limitations
                      .map((limit) =>
                        t('sceneLimit_' + limit, {
                          defaultValue: t('analyticsLimit_' + limit, { defaultValue: limit }),
                        }),
                      )
                      .join(' · ')}
                  </p>
                  <p className="analytics-references">
                    {item.evidence.join(', ') || t('analyticsUnavailable')}
                  </p>
                </details>
              </div>
            )}
          </section>
          <section className="panel analytics-table-card">
            <h2>{t('analyticsTraffic')}</h2>
            {report.indicators
              .filter(({ id }) =>
                /^(directional|composition|road_surface|sidewalk_surface)/.test(id),
              )
              .map((row) => (
                <button
                  className="analytics-bar"
                  type="button"
                  key={row.id}
                  onClick={() => setSelected(row.id)}
                >
                  {label(row.id)} <strong>{num(row.value)}</strong>
                  {row.value != null && (
                    <meter
                      min={0}
                      max={row.unit === 'fraction' ? 1 : directionalMax}
                      value={row.value}
                    />
                  )}
                </button>
              ))}
            {!!report.bins.length && (
              <div className="timeline-scroll">
                <table className="analytics-table" data-analytics-timeline>
                  <caption>{t('analyticsTimeline')}</caption>
                  <thead>
                    <tr>
                      {['time', 'passages', 'occupancy', 'eligible'].map((key) => (
                        <th key={key}>{t('analyticsColumn_' + key)}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {report.bins.map((row) => (
                      <tr key={row.start_seconds}>
                        <td>{num(row.start_seconds)}</td>
                        <td>
                          {num(row.eligible_seconds ? row.passages : null)}{' '}
                          {row.eligible_seconds > 0 && (
                            <meter min={0} max={passagesMax} value={row.passages} />
                          )}
                        </td>
                        <td>
                          {num(
                            row.object_coverage_seconds
                              ? row.object_seconds / row.object_coverage_seconds
                              : null,
                          )}
                          {row.object_coverage_seconds > 0 && (
                            <meter
                              min={0}
                              max={occupancyMax}
                              value={row.object_seconds / row.object_coverage_seconds}
                            />
                          )}
                        </td>
                        <td>{num(row.eligible_seconds)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
