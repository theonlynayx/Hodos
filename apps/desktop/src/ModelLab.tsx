import { regionalLocale } from './preferences';
import { useEffect, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Action, Badge, SplitPane } from './Foundation';
import { DashboardKpi } from './AnalysisDashboard';
import { Bars, EpochSeries } from './ScientificCharts';
import { readEngine, type ModelLabSummary } from './engine';
import { ViewTabs } from './WorkspaceUI';
import { HistoricalComparisons } from './HistoricalComparisons';

type Experiment = ModelLabSummary['experiments'][number];
type Model = ModelLabSummary['models'][number];
type Dataset = ModelLabSummary['datasets'][number];
const modes = [
  'overview',
  'models',
  'datasets',
  'experiments',
  'evaluation',
  'comparison',
  'labAnnotations',
  'engine',
] as const;
const metricNames: Record<string, string> = {
  'metrics/precision(B)': 'labPrecision',
  'metrics/recall(B)': 'labRecall',
  'metrics/mAP50(B)': 'labMap50',
  'metrics/mAP50-95(B)': 'labMap5095',
  'metrics/mAP50-95(M)': 'labMaskMap5095',
  test_mean_iou: 'labSemanticTestIoU',
  train_loss: 'labLoss',
  val_miou: 'labSemanticValidation',
  val_pixel_accuracy: 'labPixelAccuracy',
};
const object = (value: unknown): Record<string, unknown> =>
  value && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
function canonical(value: unknown): string {
  if (value === null || typeof value !== 'object') return JSON.stringify(value) ?? '';
  if (Array.isArray(value)) return '[' + value.map(canonical).join(',') + ']';
  return (
    '{' +
    Object.entries(object(value))
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([key, item]) => JSON.stringify(key) + ':' + canonical(item))
      .join(',') +
    '}'
  );
}
export function comparisonCompatible(left: Experiment, right: Experiment) {
  const protocol = object(left.observations?.evaluation_protocol);
  return (
    left.id !== right.id &&
    left.kind === 'evaluation' &&
    right.kind === 'evaluation' &&
    left.architecture === right.architecture &&
    left.dataset_id === right.dataset_id &&
    !!left.manifest_sha256 &&
    left.manifest_sha256 === right.manifest_sha256 &&
    left.configuration?.imgsz === right.configuration?.imgsz &&
    Object.keys(protocol).length > 0 &&
    canonical(protocol) === canonical(right.observations?.evaluation_protocol) &&
    Boolean(left.evaluation?.measurements) &&
    Boolean(right.evaluation?.measurements)
  );
}
export function epochPoints(rows: [number, number][]) {
  return [...new Map(rows).entries()]
    .sort(([a], [b]) => a - b)
    .map(([epoch, value], index, points) => ({
      x: epoch,
      value,
      breakBefore: index > 0 && points[index - 1][0] + 1 !== epoch,
    }));
}
function Values({ data }: { data?: Record<string, unknown> }) {
  const { t, i18n } = useTranslation();
  const number = new Intl.NumberFormat(regionalLocale(i18n.language), { maximumFractionDigits: 5 });
  const rows = Object.entries(data ?? {}).filter(
    ([, value]) =>
      typeof value === 'number' || typeof value === 'string' || typeof value === 'boolean',
  );
  if (!rows.length) return <p className="muted">{t('analyticsUnavailable')}</p>;
  return (
    <dl className="lab-values">
      {rows.map(([key, value]) => (
        <div key={key}>
          <dt>{t(metricNames[key] ?? key, { defaultValue: key.replaceAll('_', ' ') })}</dt>
          <dd>{typeof value === 'number' ? number.format(value) : String(value)}</dd>
        </div>
      ))}
    </dl>
  );
}
function Figure({ experiment, figure }: { experiment: string; figure: string }) {
  const { t } = useTranslation();
  const [result, setResult] = useState<{ key: string; url?: string }>();
  const key = experiment + '/' + figure;
  useEffect(() => {
    if (!figure) return;
    const controller = new AbortController();
    let url: string | undefined;
    void readEngine()
      .then((engine) => engine?.labFigure(experiment, figure, controller.signal))
      .then((blob) => {
        if (!blob || controller.signal.aborted) return;
        url = URL.createObjectURL(blob);
        setResult({ key, url });
      })
      .catch(() => {
        if (!controller.signal.aborted) setResult({ key });
      });
    return () => {
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [experiment, figure, key]);
  return (
    <figure className="lab-historical-image">
      <figcaption>
        {t('labHistoricalFigure')} · {figure}
      </figcaption>
      {result?.key === key && result.url ? (
        <img alt={figure} src={result.url} />
      ) : (
        <p>{t(result?.key === key ? 'analyticsUnavailable' : 'labLoading')}</p>
      )}
    </figure>
  );
}
function Evaluation({ record }: { record: Experiment }) {
  const { t, i18n } = useTranslation();
  const [figure, setFigure] = useState('');
  const [panel, setPanel] = useState('validation');
  const number = new Intl.NumberFormat(regionalLocale(i18n.language), { maximumFractionDigits: 4 });
  const semantic = object(record.evaluation?.[panel]);
  const rows = Object.keys(semantic).length ? object(semantic.per_class) : (record.per_class ?? {});
  const metrics = [
    ...new Set(Object.values(rows).flatMap((value) => Object.keys(object(value)))),
  ].filter((key) => Object.values(rows).some((value) => typeof object(value)[key] === 'number'));
  const semanticMatrix = semantic.confusion_matrix;
  const matrix = Array.isArray(semanticMatrix)
    ? (semanticMatrix as number[][])
    : (record.confusion_matrix ?? []);
  const names = record.class_order ?? [];
  const max = Math.max(1, ...matrix.flat());
  const tracking = object(record.evaluation?.tracking);
  return (
    <div className="lab-evaluation">
      <section className="panel">
        <h2>{t('labMode_evaluation')}</h2>
        <p>
          {record.dataset_id} · {t('labState_' + record.status)}
        </p>
        <p className="muted">{t('labEvaluationScope')}</p>
        {Object.keys(record.evaluation ?? {}).filter((key) => ['validation', 'test'].includes(key))
          .length > 1 && (
          <label className="studio-field">
            {t('labPanel')}
            <select value={panel} onChange={(e) => setPanel(e.target.value)}>
              {['validation', 'test']
                .filter((key) => record.evaluation?.[key])
                .map((key) => (
                  <option key={key}>{key}</option>
                ))}
            </select>
          </label>
        )}
        <Values data={Object.keys(semantic).length ? semantic : record.metrics} />
        <details>
          <summary>{t('labProtocol')}</summary>
          <Values data={object(record.observations?.evaluation_protocol)} />
          <code>{record.manifest_sha256}</code>
          <Values data={object(record.evaluation?.measurements)} />
        </details>
      </section>
      {Object.entries(tracking).map(([name, arms]) => (
        <section className="panel" key={name} data-lab-tracking={name}>
          <h2>{t('labTracking_' + name)}</h2>
          <div className="lab-comparison-bars">
            {Object.entries(object(arms)).map(([arm, measurements]) => (
              <div key={arm}>
                <h3>{arm}</h3>
                <Values data={object(measurements)} />
              </div>
            ))}
          </div>
        </section>
      ))}
      <section className="panel" data-lab-per-class>
        <h2>{t('labPerClass')}</h2>
        {Object.keys(rows).length ? (
          <div className="timeline-scroll">
            <table className="analytics-table">
              <thead>
                <tr>
                  <th>{t('labClass')}</th>
                  {metrics.map((key) => (
                    <th key={key}>{key}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {Object.entries(rows).map(([name, row]) => (
                  <tr key={name}>
                    <th scope="row">{name}</th>
                    {metrics.map((key) => {
                      const value = object(row)[key];
                      return (
                        <td key={key}>
                          {typeof value === 'number'
                            ? number.format(value)
                            : t('analyticsUnavailable')}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p>{t('analyticsUnavailable')}</p>
        )}
      </section>
      {!!matrix.length && names.length === matrix.length && (
        <section className="panel" data-lab-confusion>
          <h2>{t('labConfusion')}</h2>
          <p>
            {t(record.architecture === 'segformer-b0' ? 'labSemanticAxes' : 'labConfusionAxes')}
          </p>
          <div className="timeline-scroll">
            <table className="analytics-table lab-confusion">
              <thead>
                <tr>
                  <th aria-label={t('labClass')} />
                  {names.map((name) => (
                    <th key={name}>{name}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {matrix.map((row, index) => (
                  <tr key={names[index]}>
                    <th scope="row">{names[index]}</th>
                    {row.map((count, column) => (
                      <td
                        key={column}
                        title={names[index] + ' / ' + names[column] + ' · ' + count}
                        style={{
                          backgroundColor:
                            'color-mix(in srgb, var(--accent) ' +
                            Math.round((45 * count) / max) +
                            '%, var(--panel-inset))',
                        }}
                      >
                        {number.format(count)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      {!!record.figures?.length && (
        <section className="panel">
          <label className="studio-field">
            {t('labHistoricalFigure')}
            <select value={figure} onChange={(e) => setFigure(e.target.value)}>
              <option value="">{t('geoChoose')}</option>
              {record.figures.map((name) => (
                <option key={name}>{name}</option>
              ))}
            </select>
          </label>
          {figure && <Figure experiment={record.id} figure={figure} />}
        </section>
      )}
    </div>
  );
}
function Training({ record }: { record: Experiment }) {
  const { t } = useTranslation();
  const series = Object.entries(record.training ?? {});
  const [metric, setMetric] = useState('');
  const [hidden, setHidden] = useState<string[]>([]);
  const active =
    series.find(([key]) => key === metric) ??
    series.find(([key]) => key === 'metrics/mAP50-95(B)') ??
    series[0];
  const selected = active?.[0] ?? '';
  const paired = selected.match(/^(?:train|val)\/(.+_loss)$/);
  const task = selected.match(/\(([BM])\)$/)?.[1];
  const matched = series.filter(([key]) => {
    if (paired) return key === 'train/' + paired[1] || key === 'val/' + paired[1];
    if (task) return key.startsWith('metrics/') && key.endsWith('(' + task + ')');
    if (selected.startsWith('lr/')) return key.startsWith('lr/');
    return key === selected;
  });
  return (
    <section className="panel" data-lab-training>
      <h2>{t('labTrainingCurves')}</h2>
      {active ? (
        <>
          <label className="studio-field">
            {t('labMetric')}
            <select data-lab-metric value={active[0]} onChange={(e) => setMetric(e.target.value)}>
              {series.map(([key]) => (
                <option key={key} value={key}>
                  {t(metricNames[key] ?? key, { defaultValue: key })}
                </option>
              ))}
            </select>
          </label>
          <EpochSeries
            title={t(metricNames[active[0]] ?? active[0], { defaultValue: active[0] })}
            series={matched.map(([id, samples]) => ({
              id,
              label: t(metricNames[id] ?? id, { defaultValue: id }),
              points: epochPoints(samples),
            }))}
            hidden={hidden}
            onToggle={(id) =>
              setHidden((current) =>
                current.includes(id) ? current.filter((key) => key !== id) : [...current, id],
              )
            }
            timeUnit={t('labEpoch')}
            unit={t(task || selected.startsWith('val_') ? 'polishFraction' : 'labRecordedValue')}
          />
        </>
      ) : (
        <p>{t('analyticsUnavailable')}</p>
      )}
    </section>
  );
}
function Compare({ experiments }: { experiments: Experiment[] }) {
  const { t, i18n } = useTranslation();
  const evaluated = experiments.filter((row) => row.kind === 'evaluation');
  const [left, setLeft] = useState(
    evaluated.find((row) => evaluated.some((other) => comparisonCompatible(row, other)))?.id ?? '',
  );
  const [right, setRight] = useState('');
  const first = evaluated.find((row) => row.id === left);
  const second =
    evaluated.find((row) => row.id === right) ??
    evaluated.find((row) => first && comparisonCompatible(first, row));
  const safe = first && second && comparisonCompatible(first, second);
  const format = new Intl.NumberFormat(regionalLocale(i18n.language), { maximumFractionDigits: 4 });
  const candidates = safe
    ? Object.keys(first.metrics).filter(
        (key) => Number.isFinite(second.metrics[key]) && key !== 'fitness',
      )
    : [];
  const shared = safe
    ? Object.keys(first.per_class ?? {}).filter((key) => second.per_class?.[key])
    : [];
  return (
    <section className="panel lab-compare" data-lab-comparison={safe ? 'compatible' : 'blocked'}>
      <h2>{t('labMode_comparison')}</h2>
      <div className="ui-toolbar">
        {[
          [left, setLeft],
          [second?.id ?? '', setRight],
        ].map(([selected, select], index) => (
          <label className="studio-field" key={index}>
            {t('labExperiments')} {index + 1}
            <select
              value={selected as string}
              onChange={(e) => (select as (id: string) => void)(e.target.value)}
            >
              <option value="">{t('geoChoose')}</option>
              {evaluated.map((row) => (
                <option key={row.id}>{row.id}</option>
              ))}
            </select>
          </label>
        ))}
      </div>
      <p>{t(safe ? 'labComparisonScope' : 'labComparisonBlocked')}</p>
      {safe && (
        <>
          <div className="lab-comparison-bars">
            {candidates.slice(0, 4).map((key) => (
              <Bars
                key={key}
                title={t(metricNames[key] ?? key, { defaultValue: key })}
                unit=""
                values={[
                  { label: first.id, value: first.metrics[key] },
                  { label: second.id, value: second.metrics[key], color: 'var(--info)' },
                ]}
              />
            ))}
          </div>
          <div className="timeline-scroll">
            <table className="analytics-table">
              <thead>
                <tr>
                  <th>{t('labMetric')}</th>
                  <th>{first.id}</th>
                  <th>{second.id}</th>
                  <th>Δ</th>
                  <th>Δ %</th>
                </tr>
              </thead>
              <tbody>
                {candidates.map((key) => (
                  <tr key={key}>
                    <th>{t(metricNames[key] ?? key, { defaultValue: key })}</th>
                    <td>{format.format(first.metrics[key])}</td>
                    <td>{format.format(second.metrics[key])}</td>
                    <td>{format.format(second.metrics[key] - first.metrics[key])}</td>
                    <td>
                      {first.metrics[key]
                        ? format.format(
                            (100 * (second.metrics[key] - first.metrics[key])) /
                              Math.abs(first.metrics[key]),
                          )
                        : t('analyticsUnavailable')}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {shared.length > 0 && (
            <details>
              <summary>{t('labPerClass')}</summary>
              <dl className="lab-values">
                {shared.map((key) => (
                  <div key={key}>
                    <dt>{key} · Δ AP50–95</dt>
                    <dd>
                      {Number.isFinite(second.per_class?.[key]?.map50_95) &&
                      Number.isFinite(first.per_class?.[key]?.map50_95)
                        ? format.format(
                            second.per_class![key].map50_95 - first.per_class![key].map50_95,
                          )
                        : t('analyticsUnavailable')}
                    </dd>
                  </div>
                ))}
              </dl>
            </details>
          )}
          <div className="lab-comparison-bars">
            {[first, second].map((row) => (
              <section key={row.id}>
                <h3>{row.id}</h3>
                <Values data={row.observations} />
              </section>
            ))}
          </div>
        </>
      )}
    </section>
  );
}
export function ModelLab({
  annotations,
  diagnostics,
  hardware,
  example,
}: {
  annotations?: ReactNode;
  diagnostics?: ReactNode;
  hardware?: ReactNode;
  example?: ReactNode;
}) {
  const { t, i18n } = useTranslation();
  const [catalog, setCatalog] = useState<ModelLabSummary>();
  const [failed, setFailed] = useState(false);
  const [version, refresh] = useState(0);
  const [mode, setMode] = useState<(typeof modes)[number]>('overview');
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState('');
  const [selection, setSelection] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    void readEngine()
      .then((engine) => {
        if (!engine) throw Error();
        return engine.modelLab(controller.signal);
      })
      .then((data) => {
        if (!controller.signal.aborted) setCatalog(data);
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [version]);
  const normalized = search.trim().toLocaleLowerCase(i18n.language);
  const matches = (value: string) => value.toLocaleLowerCase(i18n.language).includes(normalized);
  const models = catalog?.models ?? [];
  const datasets = catalog?.datasets ?? [];
  const experiments = [...(catalog?.experiments ?? [])].sort((a, b) =>
    b.created_at.localeCompare(a.created_at),
  );
  const roles = catalog?.operational ?? {};
  const defaultDetector = models.find((row) => row.id === roles.detect);
  const detectorEvidence = experiments.find((row) => row.id === defaultDetector?.experiment_id);
  const previewTraining =
    detectorEvidence && Object.keys(detectorEvidence.training ?? {}).length
      ? detectorEvidence
      : experiments.find((row) => Object.keys(row.training ?? {}).length > 0);
  const modelFacets = (row: Model) =>
    [
      row.architecture,
      row.task,
      row.status,
      row.evaluation_status,
      row.dataset_id ?? '',
      Object.values(roles).includes(row.id) ? t('labOperational') : '',
    ].filter(Boolean);
  const modelList = models.filter(
    (row) =>
      matches([row.id, ...modelFacets(row)].join(' ')) &&
      (!filter || modelFacets(row).includes(filter)),
  );
  const datasetList = datasets.filter((row) => matches(row.name + ' ' + row.id));
  const experimentList = experiments.filter(
    (row) =>
      (mode !== 'evaluation' || row.kind === 'evaluation' || !!row.confusion_matrix?.length) &&
      matches(row.id + ' ' + row.dataset_id),
  );
  const model = modelList.find((row) => row.id === selection) ?? modelList[0];
  const dataset = datasetList.find((row) => row.id === selection) ?? datasetList[0];
  const experiment = experimentList.find((row) => row.id === selection) ?? experimentList[0];
  function navigate(target: typeof mode, id = '') {
    setMode(target);
    setSelection(id);
    setSearch('');
    setFilter('');
  }
  const label = (row: Model | Dataset | Experiment) =>
    'name' in row ? row.name : row.architecture + ' · ' + row.id.replaceAll('-', ' ');
  const list = (rows: (Dataset | Model | Experiment)[], id?: string) => (
    <div className="panel lab-records">
      <input
        value={search}
        type="search"
        aria-label={t('labSearch')}
        placeholder={t('labSearch')}
        onChange={(e) => setSearch(e.target.value)}
      />
      {mode === 'models' && (
        <select
          aria-label={t('libraryFilters')}
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        >
          <option value="">{t('mediaAll')}</option>
          {[...new Set(models.flatMap(modelFacets))].sort().map((key) => (
            <option key={key}>{key}</option>
          ))}
        </select>
      )}
      {!rows.length && <p>{t('labEmpty')}</p>}
      {rows.map((row) => (
        <Action
          key={row.id}
          data-lab-record={row.id}
          aria-pressed={id === row.id}
          onClick={() => setSelection(row.id)}
        >
          {label(row)}
        </Action>
      ))}
    </div>
  );
  return (
    <div className="lab-workspace" data-lab-mode={mode}>
      <ViewTabs
        tabs={modes.map((value) => ({
          value,
          label: t(value === 'labAnnotations' || value === 'engine' ? value : 'labMode_' + value),
        }))}
        value={mode}
        onChange={navigate}
        label={t('models')}
        panel="lab-workspace"
      />
      <div id="lab-workspace" role="tabpanel" aria-labelledby={'lab-workspace-' + mode}>
        {mode === 'labAnnotations' ? (
          annotations
        ) : mode === 'engine' ? (
          diagnostics
        ) : !catalog ? (
          <section className="panel">
            <p role={failed ? 'alert' : 'status'}>{t(failed ? 'labUnavailable' : 'labLoading')}</p>
            <Action
              onClick={() => {
                setFailed(false);
                refresh(version + 1);
              }}
            >
              {t('labRefresh')}
            </Action>
          </section>
        ) : mode === 'overview' ? (
          <div className="lab-overview">
            <section className="panel lab-overview-summary">
              <dl className="dashboard-kpis">
                <DashboardKpi label={t('labModels')} value={String(models.length)} />
                <DashboardKpi
                  label={t('labTrained')}
                  value={String(models.filter((row) => row.experiment_id).length)}
                />
                <DashboardKpi
                  label={t('labCandidates')}
                  value={String(models.filter((row) => row.status === 'evaluated').length)}
                />
                <DashboardKpi label={t('labDatasets')} value={String(datasets.length)} />
                <DashboardKpi label={t('labExperiments')} value={String(experiments.length)} />
                <DashboardKpi
                  label={t('labMode_evaluation')}
                  value={String(experiments.filter((row) => row.kind === 'evaluation').length)}
                />
              </dl>
            </section>
            <section className="panel">
              <h2>{t('labOperational')}</h2>
              {Object.entries(roles).map(([role, id]) => (
                <div className="lab-role" key={role}>
                  <span>{t('studioTask_' + role)}</span>
                  <Action onClick={() => navigate('models', id)}>{id}</Action>
                </div>
              ))}
              <div className="lab-role">
                <span>{t('studioTask_track')}</span>
                <Badge>ByteTrack</Badge>
              </div>
              <p className="muted">{t('labOperationalScope')}</p>
              {hardware}
              {detectorEvidence && (
                <>
                  <div className="lab-role">
                    <span>{t('polishDetectorDevelopment')}</span>
                    <Action onClick={() => navigate('experiments', detectorEvidence.id)}>
                      {t('labMode_experiments')}
                    </Action>
                  </div>
                  <Values
                    data={Object.fromEntries(
                      [
                        'metrics/mAP50(B)',
                        'metrics/mAP50-95(B)',
                        'metrics/precision(B)',
                        'metrics/recall(B)',
                      ].map((key) => [key, detectorEvidence.metrics[key]]),
                    )}
                  />
                </>
              )}
            </section>
            {previewTraining && <Training record={previewTraining} />}
            {example}
            <section className="panel lab-recent">
              <h2>{t('labMode_experiments')}</h2>
              {experiments.slice(0, 6).map((row) => (
                <div key={row.id} className="lab-role">
                  <Action onClick={() => navigate('experiments', row.id)}>{row.id}</Action>
                  <span>
                    {row.created_at.slice(0, 10)} · {t('labState_' + row.status)}
                  </span>
                </div>
              ))}
            </section>
            <section className="panel">
              <h2>{t('labDatasets')}</h2>
              {datasets.slice(0, 5).map((row) => (
                <div key={row.id} className="lab-role">
                  <Action onClick={() => navigate('datasets', row.id)}>{row.name}</Action>
                </div>
              ))}
            </section>
            {!!catalog.refinement?.length && (
              <section className="panel lab-overview-comparison">
                <HistoricalComparisons panels={catalog.refinement} />
              </section>
            )}
          </div>
        ) : mode === 'comparison' ? (
          <>
            <HistoricalComparisons panels={catalog.refinement ?? []} />
            <Compare experiments={experiments} />
          </>
        ) : (
          <SplitPane
            className="lab-split"
            label={t('territoryInspector')}
            initial={29}
            min={21}
            max={48}
            first={
              mode === 'models'
                ? list(modelList, model?.id)
                : mode === 'datasets'
                  ? list(datasetList, dataset?.id)
                  : list(experimentList, experiment?.id)
            }
            second={
              mode === 'models' && model ? (
                <div className="lab-inspector">
                  <section className="panel" data-lab-model={model.id}>
                    <h2>{model.architecture}</h2>
                    <p>
                      {t('labState_' + model.status)} · {t('labState_' + model.evaluation_status)} ·{' '}
                      {model.framework}
                    </p>
                    {Object.values(roles).includes(model.id) && (
                      <Badge tone="info">{t('labOperational')}</Badge>
                    )}
                    <p>{model.license}</p>
                    <p>{model.restrictions}</p>
                    <Values data={model.metrics} />
                    <div className="ui-toolbar">
                      {model.dataset_id && (
                        <Action onClick={() => navigate('datasets', model.dataset_id!)}>
                          {t('labDatasets')}
                        </Action>
                      )}
                      {model.experiment_id && (
                        <Action onClick={() => navigate('experiments', model.experiment_id!)}>
                          {t('labExperiments')}
                        </Action>
                      )}
                    </div>
                    <ul>
                      {model.limitations.map((line) => (
                        <li key={line}>{line}</li>
                      ))}
                    </ul>
                    <details>
                      <summary>{t('labProvenance')}</summary>
                      <p>{model.id}</p>
                      <code>{model.weight_sha256}</code>
                      <Values data={model.initialization} />
                    </details>
                  </section>
                  {experiments
                    .filter((row) => row.id === model.experiment_id)
                    .map((row) => (
                      <section key={row.id} className="panel">
                        <h2>{t('labProtocol')}</h2>
                        <Values data={row.configuration} />
                        <Values data={row.hardware} />
                        <Values data={row.observations} />
                      </section>
                    ))}
                </div>
              ) : mode === 'datasets' && dataset ? (
                <section className="panel" data-lab-dataset={dataset.id}>
                  <h2>{dataset.name}</h2>
                  <p>
                    {dataset.annotation_format} · {dataset.task}
                  </p>
                  <p>{dataset.official_source}</p>
                  <p>{dataset.license}</p>
                  <p>{dataset.restrictions}</p>
                  <Values data={dataset.splits} />
                  <ul>
                    {dataset.limitations?.map((line) => (
                      <li key={line}>{line}</li>
                    ))}
                  </ul>
                  <details>
                    <summary>{t('labProvenance')}</summary>
                    <p>{dataset.id}</p>
                    <pre>{JSON.stringify(dataset.statistics, null, 2)}</pre>
                    <pre>{JSON.stringify(dataset.provenance, null, 2)}</pre>
                  </details>
                </section>
              ) : experiment ? (
                mode === 'evaluation' ? (
                  <Evaluation key={experiment.id} record={experiment} />
                ) : (
                  <div className="lab-inspector">
                    <section className="panel" data-lab-experiment={experiment.id}>
                      <h2>{experiment.id}</h2>
                      <p>
                        {experiment.architecture} · {experiment.dataset_id} ·{' '}
                        {experiment.created_at}
                      </p>
                      <Badge>{t('labState_' + experiment.status)}</Badge>
                      <Values data={experiment.metrics} />
                      <details>
                        <summary>{t('labProtocol')}</summary>
                        <Values data={experiment.configuration} />
                        <Values data={experiment.initialization} />
                        <Values data={experiment.hardware} />
                        <Values data={experiment.observations} />
                      </details>
                      <ul>
                        {experiment.limitations?.map((line) => (
                          <li key={line}>{line}</li>
                        ))}
                      </ul>
                      {experiment.kind === 'evaluation' && (
                        <Action onClick={() => navigate('evaluation', experiment.id)}>
                          {t('labMode_evaluation')}
                        </Action>
                      )}
                    </section>
                    <Training key={experiment.id} record={experiment} />
                  </div>
                )
              ) : (
                <p>{t('labEmpty')}</p>
              )
            }
          />
        )}
      </div>
    </div>
  );
}
