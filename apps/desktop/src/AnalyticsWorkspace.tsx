import { regionalLocale } from './preferences';
import { projectRequest, type ProjectMedia } from './ProjectWorkspace';
import { useMediaPreview } from './MediaThumbnail';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { readEngine } from './engine';
import type { AnalysisJob, DetectionFrame } from './analysis-types';
import { DonutPlot } from './ScientificCharts';
import { Action, ActionMenu } from './Foundation';
import { AnalysisContext, AnalysisPicker, DashboardKpi } from './AnalysisDashboard';
import { AnalyticsCoverage, AnalyticsImagePlane, AnalyticsTime } from './AnalyticsVisuals';
import { eligiblePassageTotal, type AnalyticsReport as Report } from './analytics-evidence';
import { studioClassColor } from './StudioSummary';

function Composition({ report }: { report: Report }) {
  const { t, i18n } = useTranslation();
  const entries = report.indicators.flatMap((row) =>
    row.id.startsWith('composition.') && row.value != null && row.value >= 0 && row.value <= 1
      ? [{ label: row.id.slice('composition.'.length), value: row.value }]
      : [],
  );
  const percent = new Intl.NumberFormat(regionalLocale(i18n.language), {
    style: 'percent',
    maximumFractionDigits: 1,
  });
  return (
    <section className="panel analytics-composition">
      <h2>{t('analyticsComposition')}</h2>
      {entries.length ? (
        <div className="composition-layout">
          <DonutPlot
            values={entries.map((row) => ({
              ...row,
              color: studioClassColor(row.label),
            }))}
          />
          <ul>
            {entries.map(({ label, value }) => (
              <li key={label}>
                <i style={{ backgroundColor: studioClassColor(label) }} aria-hidden="true" />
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
  onStudio,
}: {
  initialJob?: string;
  onSceneChange?: (id: string) => void;
  onStudio?: (id: string) => void;
} = {}) {
  const { t, i18n } = useTranslation();
  const [jobs, setJobs] = useState<AnalysisJob[]>([]);
  const initialScene = useRef(initialJob);
  const [job, setJob] = useState('');
  const [bin, setBin] = useState(5);
  const [selected, setSelected] = useState('');
  const [selectedBin, setSelectedBin] = useState<number>();
  const [direction, setDirection] = useState('');
  const [passageClass, setPassageClass] = useState('');
  const [report, setReport] = useState<Report>();
  const [sourceMedia, setSourceMedia] = useState<ProjectMedia>();
  const [playbackFor, setPlaybackFor] = useState('');
  const [playbackError, setPlaybackError] = useState('');
  const photo = report?.source?.kind === 'image';
  const sourceHash = report?.source?.sha256;
  const [still, setStill] = useState<{ job: string; frame: DetectionFrame }>();
  const view = useMediaPreview(
    sourceMedia?.sha256 === sourceHash ? sourceMedia : undefined,
    !photo,
  );
  const playback = useMediaPreview(
    !photo && playbackFor === job && sourceMedia?.sha256 === sourceHash ? sourceMedia : undefined,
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
  const format = new Intl.NumberFormat(regionalLocale(i18n.language), { maximumFractionDigits: 3 });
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
            setSelectedBin(undefined);
            setDirection('');
            setPassageClass('');
            setStatus('ready');
          }
        } catch {
          if (!controller.signal.aborted) setStatus('error');
        }
      })();
    return () => controller.abort();
  }, [job, bin, refresh]);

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
  const activeJob = jobs.find(({ id }) => id === job);
  const passageValue = report ? eligiblePassageTotal(report.bins) : null;
  const observedTracks = report?.indicators.find((entry) => entry.id === 'unique_tracks')?.value;
  const eligibleTime = report?.bins.some((row) => row.eligible_seconds > 0)
    ? report.bins.reduce((sum, row) => sum + row.eligible_seconds, 0)
    : null;
  const selectedInterval = report?.bins.find((row) => row.start_seconds === selectedBin);
  const photoFrame = still?.job === job ? still.frame : undefined;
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
      <section className="panel dashboard-toolbar">
        <AnalysisPicker
          jobs={jobs}
          value={job}
          attribute="data-analytics-job"
          onChange={(id) => {
            if (id === job) return;
            setReport(undefined);
            setJob(id);
            onSceneChange?.(id);
            setStatus('loading');
          }}
        />
        {!photo && (
          <label className="dashboard-bin">
            {t('analyticsBin')}
            <select
              aria-label={t('analyticsBin')}
              data-analytics-bin
              value={bin}
              onChange={(event) => {
                setReport(undefined);
                setBin(Number(event.target.value));
                setStatus('loading');
              }}
            >
              {[1, 2, 5, 10, 30, 60].map((value) => (
                <option key={value} value={value}>
                  {value} s
                </option>
              ))}
            </select>
          </label>
        )}
        <Action variant="ghost" onClick={() => setRefresh((value) => value + 1)}>
          {t('analyticsRefresh')}
        </Action>
        {onStudio && job && (
          <Action variant="ghost" onClick={() => onStudio(job)}>
            {t('studio')}
          </Action>
        )}
        {report && (
          <ActionMenu
            label={t('dashboardExport')}
            items={[
              { label: 'JSON', onSelect: () => void download(false) },
              { label: 'CSV', onSelect: () => void download(true) },
            ]}
          />
        )}
      </section>
      {status === 'error' && <p role="alert">{t('analyticsError')}</p>}
      {!report && status === 'empty' && <p>{t('analyticsNoScenes')}</p>}
      {!report && status === 'loading' && <p role="status">{t('analyticsLoading')}</p>}
      {report && (
        <>
          <section className="panel analytics-overview">
            <AnalysisContext job={activeJob} source={report.source} camera={report.camera_mode} />
            <dl className="dashboard-kpis">
              <DashboardKpi
                label={t('coverage_sampled_frames')}
                value={num(report.coverage.sampled_frames)}
              />
              <DashboardKpi
                label={t('coverage_processed_frames')}
                value={num(report.coverage.processed_frames)}
              />
              <DashboardKpi
                label={t('studioDetectionTotal')}
                value={num(photo ? photoFrame?.detections.length : activeJob?.progress.detections)}
              />
              {!photo && (
                <>
                  <DashboardKpi label={t('studioTrackTotal')} value={num(observedTracks)} />
                  <DashboardKpi label={t('studioPassages')} value={num(passageValue)} />
                  <DashboardKpi
                    label={t('analyticsEligible')}
                    value={num(eligibleTime)}
                    unit={eligibleTime === null ? undefined : 's'}
                  />
                  <DashboardKpi
                    label={t('coverage_objects_seconds')}
                    value={num(report.coverage.objects_seconds)}
                    unit="s"
                  />
                </>
              )}
            </dl>
          </section>
          {photo && (
            <section className="panel analytics-photo">
              <h2>{t('studioPreview')}</h2>
              {view && (
                <div className="analytics-photo-view">
                  <img src={view} alt={t('studioPreview')} />
                  {photoFrame?.semantic && (
                    <img
                      className="analytics-photo-mask"
                      alt=""
                      aria-hidden="true"
                      src={`data:image/png;base64,${photoFrame.semantic.data}`}
                    />
                  )}
                  {still?.job === job && (
                    <svg
                      viewBox={`0 0 ${still.frame.width} ${still.frame.height}`}
                      aria-hidden="true"
                    >
                      {still.frame.detections.flatMap(({ mask }, index) =>
                        (mask ?? []).map((ring, part) => (
                          <polygon
                            key={`${index}/${part}`}
                            points={ring.map(([x, y]) => `${x},${y}`).join(' ')}
                          />
                        )),
                      )}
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
                          : new Intl.NumberFormat(regionalLocale(i18n.language), {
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
              <AnalyticsImagePlane key={job} report={report} background={view} />
              <AnalyticsTime report={report} bin={bin} onSelectBin={setSelectedBin} />
              <div className="analytics-sidebar">
                <Composition report={report} />
                <AnalyticsCoverage key={job} report={report} />
              </div>
              {sourceMedia?.sha256 === sourceHash && sourceMedia?.state === 'verified' && (
                <section className="panel analytics-source-playback">
                  <details
                    open={playbackFor === job}
                    onToggle={(event) => {
                      const open = event.currentTarget.open;
                      setPlaybackFor(open ? job : '');
                      if (open) setPlaybackError('');
                    }}
                  >
                    <summary>{t('polishPlayback')}</summary>
                    {playbackError === job ? (
                      <p role="alert">{t('polishVideoUnavailable')}</p>
                    ) : playback ? (
                      <video
                        key={job}
                        controls
                        preload="metadata"
                        src={playback}
                        aria-label={t('polishPlayback')}
                        onError={() => setPlaybackError(job)}
                      />
                    ) : (
                      <p role="status">{t('analyticsLoading')}</p>
                    )}
                    <p className="muted">{t('polishPlaybackScope')}</p>
                  </details>
                </section>
              )}
              {!!report.geometry?.regions?.length && (
                <section className="panel analytics-zones">
                  <h2>{t('polishZones')}</h2>
                  <div className="timeline-scroll">
                    <table className="analytics-table">
                      <thead>
                        <tr>
                          {[
                            'polishZones',
                            'polishZoneEntry',
                            'polishZoneExit',
                            'polishZoneDwell',
                            'analyticsEligible',
                          ].map((key) => (
                            <th scope="col" key={key}>
                              {t(key)}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {report.geometry.regions.map(({ id }) => {
                          const rows = ['entry', 'exit', 'dwell'].map((kind) =>
                            report.indicators.find((row) => row.id === `region_${kind}.${id}`),
                          );
                          const eligible = rows.find((row) => row?.value != null)?.eligible_seconds;
                          return (
                            <tr key={id}>
                              <th scope="row">{id}</th>
                              {rows.map((row, index) => (
                                <td key={index}>{num(row?.value)}</td>
                              ))}
                              <td>
                                {num(eligible)}
                                {eligible === undefined ? '' : ' s'}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                  <p className="muted">{t('polishZoneScope')}</p>
                </section>
              )}
            </>
          )}
          <section className="panel analytics-coverage">
            <details>
              <summary>{t('dashboardTechnical')}</summary>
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
              <button
                type="button"
                onClick={() => void download(false)}
                data-analytics-export="json"
              >
                JSON
              </button>{' '}
              <button type="button" onClick={() => void download(true)} data-analytics-export="csv">
                CSV
              </button>
            </details>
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
                {item.value === null && (
                  <p className="dashboard-reason">
                    {item.limitations.includes('configured_line_required')
                      ? t('dashboardNeedLine')
                      : t('dashboardNeedEvidence')}
                    {onStudio && job && (
                      <Action variant="ghost" onClick={() => onStudio(job)}>
                        {t('studio')}
                      </Action>
                    )}
                  </p>
                )}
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
            {selectedInterval && (
              <p role="status" data-selected-bin={selectedInterval.start_seconds}>
                {num(selectedInterval.start_seconds)} s · {t('studioPassages')}{' '}
                {num(selectedInterval.eligible_seconds ? selectedInterval.passages : null)} ·{' '}
                {t('analyticsEligible')} {num(selectedInterval.eligible_seconds)} s
              </p>
            )}
            {!photo && (
              <div className="analytics-spatial-controls">
                <label>
                  {t('dashboardDirection')}{' '}
                  <select
                    data-analytics-direction
                    value={direction}
                    onChange={(event) => setDirection(event.target.value)}
                  >
                    <option value="">{t('mediaAll')}</option>
                    {['negative_to_positive', 'positive_to_negative'].map((value) => (
                      <option key={value} value={value}>
                        {t('studioDirection_' + value)}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  {t('labClass')}{' '}
                  <select
                    data-analytics-passage-class
                    value={passageClass}
                    onChange={(event) => setPassageClass(event.target.value)}
                  >
                    <option value="">{t('mediaAll')}</option>
                    {[
                      ...new Set(
                        report.indicators
                          .filter((row) => row.id.startsWith('passages.'))
                          .map((row) => row.id.split('.').at(-1)!),
                      ),
                    ].map((value) => (
                      <option key={value} value={value}>
                        {t('class_' + value, { defaultValue: value })}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
            )}
            {report.indicators
              .filter(({ id }) => {
                const parts = id.split('.');
                if (photo) return /^(road_surface|sidewalk_surface)/.test(id);
                if (parts[0] === 'passages')
                  return (
                    Boolean(passageClass) &&
                    parts.at(-1) === passageClass &&
                    (!direction || parts.includes(direction))
                  );
                if (parts[0] === 'directional' || parts[0] === 'flow')
                  return !passageClass && (!direction || parts.includes(direction));
                return /^(composition|road_surface|sidewalk_surface|region_entry|region_exit|region_dwell)/.test(
                  id,
                );
              })
              .map((row) => (
                <button
                  className="analytics-bar"
                  type="button"
                  key={row.id}
                  onClick={() => setSelected(row.id)}
                >
                  {label(row.id)}{' '}
                  <strong>
                    {num(row.value)}
                    {row.value != null &&
                      ` · ${t('analyticsUnit_' + row.unit, { defaultValue: row.unit })}`}
                  </strong>
                  {row.value != null && (
                    <meter
                      min={0}
                      max={row.unit === 'fraction' ? 1 : directionalMax}
                      value={row.value}
                    />
                  )}
                </button>
              ))}
            {!photo && !!report.bins.length && (
              <details>
                <summary>{t('analyticsTimeline')}</summary>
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
              </details>
            )}
          </section>
        </>
      )}
    </div>
  );
}
