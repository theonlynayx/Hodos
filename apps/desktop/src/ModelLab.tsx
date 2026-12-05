import { useEffect, useReducer, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { readEngine } from './engine';
import type { ModelLabSummary } from './engine';

type LabState = { status: 'loading' | 'failed' } | { status: 'ready'; catalog: ModelLabSummary };

const metrics = [
  ['metrics/precision(B)', 'labPrecision'],
  ['metrics/recall(B)', 'labRecall'],
  ['metrics/mAP50(B)', 'labMap50'],
  ['metrics/mAP50-95(B)', 'labMap5095'],
  ['metrics/mAP50-95(M)', 'labMaskMap5095'],
  ['test_mean_iou', 'labSemanticTestIoU'],
] as const;

function Scores({ values }: { values: Record<string, number> }) {
  const { t, i18n } = useTranslation();
  const format = new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 3 });
  return (
    <div className="lab-scores">
      {metrics.map(([key, label]) =>
        values[key] === undefined ? null : (
          <span key={key}>
            {t(label)} <strong>{format.format(values[key])}</strong>
          </span>
        ),
      )}
    </div>
  );
}

function RegistryMetrics({ models }: { models: ModelLabSummary['models'] }) {
  const { t, i18n } = useTranslation();
  const number = new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 4 });
  const grouped = new Map<string, ModelLabSummary['models']>();
  for (const model of models) {
    if (!model.dataset_id) continue;
    const group = grouped.get(model.dataset_id) ?? [];
    grouped.set(model.dataset_id, [...group, model]);
  }
  const comparable = [...grouped].flatMap(([dataset, rows]) => {
    const shared = metrics.filter(
      ([key]) => rows.filter(({ metrics }) => Number.isFinite(metrics[key])).length >= 2,
    );
    return shared.length ? [{ dataset, rows, shared }] : [];
  });
  if (!comparable.length) return null;
  return (
    <details className="lab-comparison">
      <summary>{t('labRecordedComparison')}</summary>
      <p className="muted">{t('labComparisonLimits')}</p>
      {comparable.map(({ dataset, rows, shared }) => (
        <div key={dataset} className="timeline-scroll">
          <table className="analytics-table">
            <caption>{dataset}</caption>
            <thead>
              <tr>
                <th scope="col">{t('labModels')}</th>
                {shared.map(([key, label]) => (
                  <th scope="col" key={key}>
                    {t(label)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map(({ id, metrics }) => (
                <tr key={id}>
                  <th scope="row">{id}</th>
                  {shared.map(([key]) => (
                    <td key={key}>
                      {Number.isFinite(metrics[key])
                        ? number.format(metrics[key])
                        : t('analyticsUnavailable')}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}
    </details>
  );
}

export function ModelLab() {
  const { t } = useTranslation();
  const [state, setState] = useState<LabState>({ status: 'loading' });
  const [generation, refresh] = useReducer((previous: number) => previous + 1, 0);
  const [collection, setCollection] = useState<'models' | 'datasets' | 'experiments'>('models');

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const engine = await readEngine();
        if (!engine) throw new Error('engine_starting');
        const catalog = await engine.modelLab(controller.signal);
        if (!controller.signal.aborted) setState({ status: 'ready', catalog });
      } catch {
        if (!controller.signal.aborted) setState({ status: 'failed' });
      }
    }
    void load();
    return () => controller.abort();
  }, [generation]);

  return (
    <section className="panel lab-panel" aria-labelledby="model-lab-heading">
      <div className="panel-heading">
        <h2 id="model-lab-heading">{t('labRecords')}</h2>
        <button
          className="icon-button"
          type="button"
          aria-label={t('labRefresh')}
          onClick={() => {
            setState({ status: 'loading' });
            refresh();
          }}
        >
          <RefreshCw size={16} />
        </button>
      </div>
      {state.status === 'loading' && (
        <p className="muted" role="status">
          {t('labLoading')}
        </p>
      )}
      {state.status === 'failed' && (
        <p className="muted" role="alert">
          {t('labUnavailable')}
        </p>
      )}
      {state.status === 'ready' && (
        <>
          <dl className="analytics-metrics lab-inventory">
            <div>
              <dt>{t('labModels')}</dt>
              <dd>{state.catalog.models.length}</dd>
            </div>
            <div>
              <dt>{t('labDatasets')}</dt>
              <dd>{state.catalog.datasets.length}</dd>
            </div>
            <div>
              <dt>{t('labExperiments')}</dt>
              <dd>{state.catalog.experiments.length}</dd>
            </div>
          </dl>
          <label className="studio-field">
            {t('labCollection')}
            <select
              value={collection}
              onChange={(event) => setCollection(event.target.value as typeof collection)}
            >
              <option value="models">{t('labModels')}</option>
              <option value="datasets">{t('labDatasets')}</option>
              <option value="experiments">{t('labExperiments')}</option>
            </select>
          </label>
          {collection === 'models' && <RegistryMetrics models={state.catalog.models} />}
          {collection === 'datasets' && (
            <div className="lab-group">
              <h3>{t('labDatasets')}</h3>
              {state.catalog.datasets.length === 0 && <p className="muted">{t('labEmpty')}</p>}
              {state.catalog.datasets.map((record) => (
                <div className="lab-record" key={record.id}>
                  <strong>{record.name}</strong>
                  <span>{t(`labState_${record.status}`)}</span>
                  <small>
                    {record.id} ·{' '}
                    {[
                      (record.splits.train !== undefined || record.splits.val !== undefined) &&
                        t('labSplitCounts', {
                          train: record.splits.train ?? 0,
                          val: record.splits.val ?? 0,
                        }),
                      record.splits.test !== undefined &&
                        t('labTestCount', { test: record.splits.test }),
                    ]
                      .filter(Boolean)
                      .join(' · ')}
                  </small>
                </div>
              ))}
            </div>
          )}
          {collection === 'models' && (
            <div className="lab-group">
              <h3>{t('labModels')}</h3>
              {state.catalog.models.length === 0 && <p className="muted">{t('labEmpty')}</p>}
              {state.catalog.models.map((record) => (
                <div className="lab-record" key={record.id}>
                  <strong>{record.id}</strong>
                  <span>{t(`labState_${record.status}`)}</span>
                  <small>
                    {record.architecture} · {t(`labState_${record.evaluation_status}`)}
                  </small>
                  <Scores values={record.metrics} />
                  <details>
                    <summary>{t('labProvenance')}</summary>
                    <dl>
                      <dt>{t('labDatasets')}</dt>
                      <dd>{record.dataset_id ?? t('unknown')}</dd>
                      <dt>{t('labExperiments')}</dt>
                      <dd>{record.experiment_id ?? t('unknown')}</dd>
                      <dt>{t('labCheckpoint')}</dt>
                      <dd>
                        <code>{record.weight_sha256}</code>
                      </dd>
                      <dt>{t('labLicense')}</dt>
                      <dd>{record.license}</dd>
                    </dl>
                    <p>{record.restrictions}</p>
                    {record.limitations.length > 0 && (
                      <ul>
                        {record.limitations.map((item, index) => (
                          <li key={index}>{item}</li>
                        ))}
                      </ul>
                    )}
                  </details>
                </div>
              ))}
            </div>
          )}
          {collection === 'experiments' && (
            <div className="lab-group">
              <h3>{t('labExperiments')}</h3>
              {state.catalog.experiments.length === 0 && <p className="muted">{t('labEmpty')}</p>}
              {state.catalog.experiments.map((record) => (
                <div className="lab-record" key={record.id}>
                  <strong>{record.id}</strong>
                  <span>{t(`labState_${record.status}`)}</span>
                  <small>
                    {t(`labKind_${record.kind}`)} · {record.dataset_id} · {record.created_at}
                  </small>
                  <Scores values={record.metrics} />
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </section>
  );
}
