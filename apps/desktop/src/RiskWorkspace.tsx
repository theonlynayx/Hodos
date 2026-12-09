import { regionalLocale } from './preferences';
import { sceneLabel, type ProjectSite, type SegmentContext } from './ProjectWorkspace';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { readEngine } from './engine';
import type { AnalysisJob } from './analysis-types';
import { Action, ActionMenu, Badge } from './Foundation';
import { AnalysisContext, AnalysisPicker } from './AnalysisDashboard';
import { Contributions, ScenarioInterval } from './ScientificCharts';
import { RiskSourceLinks, type EvidenceTarget } from './RiskSourceLinks';

const dims = ['T', 'I', 'E', 'C'] as const;
const dimensionColors = { T: '#e7b449', I: '#f48b69', E: '#67c8a6', C: '#8aabff' };
type Dimension = (typeof dims)[number];
type Config = {
  dimension_weights: Record<Dimension, number>;
  indicator_weights: Record<string, number>;
  minimum_coverage: Record<string, number>;
  normalizers: Record<string, { method: 'linear'; low: number; high: number; origin: string }>;
  missing_scenario: number;
  counting_line: string | null;
  visibility: { level: number; reference: string } | null;
  validation_reference: string | null;
};
type Method = { configuration: Config; registry: Record<string, { minimum_coverage: number }> };
type Score = {
  state: string;
  value: number | null;
  known_points: number;
  available_weight: number;
  lower: number;
  upper: number;
  scenario_value: number;
};
type Row = {
  id: string;
  dimension: Dimension;
  input_state: string;
  state: string;
  source: string;
  score: number | null;
  weight: number;
  points: number | null;
  raw: number | null;
  coverage: number | null;
  eligible_seconds: number | null;
  reason: string | null;
  evidence: string[];
  inputs: Array<{ id: string; unit: string; numerator: number | null; denominator: number | null }>;
  normalizer: { method: string; origin: string; low: number; high: number; points: number[][] };
};
type Scenario = {
  id: string;
  configuration: Config;
  srri: Score;
  dqi: Score;
  delta_if_complete: number | null;
  conditional_delta: number;
  dimension_deltas: Record<Dimension, number>;
  indicator_deltas: Record<string, number>;
  baseline_ranks: Record<string, number>;
  ranks: Record<string, number>;
};
type Report = {
  id: string;
  source_analysis_id: string;
  methodology: string;
  configuration: Config;
  camera_mode: string;
  counting_line: string | null;
  srri: Score;
  dqi: Score;
  dimensions: Record<Dimension, Score>;
  dimension_contributions: Record<Dimension, number>;
  contributions: Row[];
  quality: Record<
    string,
    { state: string; score: number | null; weight: number; reason: string; evidence: string[] }
  >;
  missing_indicators: string[];
  priority_drivers: string[];
  low_quality: string[];
  sensitivity: Scenario[];
  models: Record<string, { id: string; checkpoint_sha256: string }>;
};

export function RiskWorkspace({
  initialJob,
  onSceneChange,
  sites,
  onNavigate,
}: {
  initialJob?: string;
  onSceneChange?: (id: string) => void;
  sites?: ProjectSite[];
  onNavigate?: (target: EvidenceTarget, id: string, segment?: SegmentContext) => void;
} = {}) {
  const { t, i18n } = useTranslation();
  const [jobs, setJobs] = useState<AnalysisJob[]>([]);
  const initialScene = useRef(initialJob);
  const [job, setJob] = useState('');
  const [compare, setCompare] = useState('');
  const [compareVisibility, setCompareVisibility] = useState('');
  const [compareReview, setCompareReview] = useState('');
  const [method, setMethod] = useState<Method>();
  const [config, setConfig] = useState<Config>();
  const [report, setReport] = useState<Report>();
  const [baseline, setBaseline] = useState<Report>();
  const assessmentRequest = useRef<AbortController | undefined>(undefined);
  const [selection, setSelection] = useState('');
  const [scenario, setScenario] = useState('');
  const [status, setStatus] = useState('loading');
  const [visibility, setVisibility] = useState('');
  const [review, setReview] = useState('');
  const [validation, setValidation] = useState('');
  const [active, setActive] = useState<{
    job: string;
    configuration: Config;
    comparison_ids: string[];
  }>();
  const format = new Intl.NumberFormat(regionalLocale(i18n.language), { maximumFractionDigits: 2 });
  const number = (value: number | null) =>
    value == null ? t('analyticsUnavailable') : format.format(value);
  const indicator = (id: string) =>
    t('riskIndicator_' + id, { defaultValue: t('metric_' + id, { defaultValue: id }) });
  const state = (id: string) =>
    t('riskState_' + id, {
      defaultValue: t('sceneState_' + id, { defaultValue: t('analyticsInsufficient') }),
    });

  useEffect(() => {
    const controller = new AbortController();
    void (async () => {
      try {
        const engine = await readEngine();
        if (!engine) throw new Error();
        const [all, definitions] = await Promise.all([
          engine.analysisJobs(controller.signal),
          engine.assessmentMethod<Method>(controller.signal),
        ]);
        if (controller.signal.aborted) return;
        const eligible = all.filter(
          (item) => item.result_available && item.configuration.task === 'scene',
        );
        setJobs(eligible);
        setMethod(definitions);
        setConfig(definitions.configuration);
        const preferred = initialScene.current;
        setJob((current) => {
          const available = current || preferred || '';
          return eligible.some(({ id }) => id === available)
            ? available
            : ((eligible.find((entry) => entry.status === 'completed') ?? eligible[0])?.id ?? '');
        });
        setStatus(eligible.length ? 'ready' : 'empty');
      } catch {
        if (!controller.signal.aborted) setStatus('error');
      }
    })();
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!job || !method) return;
    const controller = new AbortController();
    assessmentRequest.current?.abort();
    assessmentRequest.current = controller;
    const payload = { configuration: method.configuration, comparison_ids: [] };
    void readEngine()
      .then((engine) => engine?.assess<Report>(job, payload, controller.signal))
      .then((result) => {
        if (!result || controller.signal.aborted) return;
        setActive({ job, ...payload });
        setReport(result);
        setBaseline(result);
        setSelection(result.contributions[0]?.id ?? '');
        setScenario(result.sensitivity[0]?.id ?? '');
        setStatus('ready');
      })
      .catch(() => {
        if (!controller.signal.aborted) setStatus('error');
      });
    return () => assessmentRequest.current?.abort();
  }, [job, method]);

  async function run() {
    if (!config || !job) return;
    const configuration = {
      ...config,
      visibility:
        visibility && review.trim()
          ? { level: Number(visibility), reference: review.trim() }
          : null,
      validation_reference: validation.trim() || null,
      comparison_visibility:
        compare && compareVisibility && compareReview.trim()
          ? { [compare]: { level: Number(compareVisibility), reference: compareReview.trim() } }
          : {},
    };
    const payload = { configuration, comparison_ids: compare && compare !== job ? [compare] : [] };
    setStatus('calculating');
    assessmentRequest.current?.abort();
    const controller = new AbortController();
    assessmentRequest.current = controller;
    try {
      const engine = await readEngine();
      if (!engine) throw new Error();
      const result = await engine.assess<Report>(
        job,
        payload,
        AbortSignal.any([controller.signal, AbortSignal.timeout(30000)]),
      );
      if (controller.signal.aborted) return;
      setActive({ job, ...payload });
      setReport(result);
      setSelection(result.contributions[0]?.id ?? '');
      setScenario(result.sensitivity[0]?.id ?? '');
      setStatus('ready');
    } catch {
      if (!controller.signal.aborted) setStatus('error');
    }
  }

  async function download(csv: boolean) {
    if (!report || !active) return;
    try {
      const engine = await readEngine();
      if (!engine) throw new Error();
      const content = csv
        ? await engine.assessmentCsv(
            active.job,
            { configuration: active.configuration, comparison_ids: active.comparison_ids },
            AbortSignal.timeout(30000),
          )
        : JSON.stringify(report, null, 2);
      const url = URL.createObjectURL(
        new Blob([content], { type: csv ? 'text/csv' : 'application/json' }),
      );
      const link = document.createElement('a');
      link.href = url;
      link.download = 'hodos-assessment-' + report.source_analysis_id + (csv ? '.csv' : '.json');
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
    } catch {
      setStatus('error');
    }
  }

  const row = report?.contributions.find((item) => item.id === selection);
  const variant = report?.sensitivity.find((item) => item.id === scenario);
  const activeJob = jobs.find((item) => item.id === job);
  const jobConfig = activeJob?.configuration;
  const lines = jobConfig?.tracking?.lines ?? [];
  const eligibleComparators = jobs.filter((candidate) => {
    const other = candidate.configuration;
    return (
      candidate.id !== job &&
      jobConfig?.camera_mode === 'stationary' &&
      other.camera_mode === 'stationary' &&
      other.sample_hz === jobConfig.sample_hz &&
      other.model_id === jobConfig.model_id &&
      other.scene?.semantic_model_id === jobConfig.scene?.semantic_model_id &&
      other.scene?.detector_model_id === jobConfig.scene?.detector_model_id &&
      JSON.stringify([...other.classes].sort()) === JSON.stringify([...jobConfig.classes].sort())
    );
  });
  const total = config
    ? Object.values(config.dimension_weights).reduce((sum, value) => sum + value, 0)
    : 0;
  function summary(score: Score) {
    return (
      <div className="risk-score-readout">
        <strong>
          {score.state === 'unavailable'
            ? t('analyticsUnavailable')
            : score.value === null
              ? `${number(score.lower)}–${number(score.upper)}`
              : `${number(score.value)} / 100`}
        </strong>
        <span>
          {state(score.state)} · {t('riskAvailableWeight')} {number(score.available_weight * 100)} %
        </span>
        <span>
          {t('riskBounds')} {number(score.lower)}–{number(score.upper)}
        </span>
        {score.value === null && <span>{t('riskIncompleteScore')}</span>}
      </div>
    );
  }

  function boundsBar(score: Score) {
    return (
      <svg className="risk-range" aria-hidden="true" viewBox="0 0 100 6" preserveAspectRatio="none">
        <line x1="0" x2="100" y1="3" y2="3" className="chart-grid" />
        <line
          x1={score.lower}
          x2={score.upper}
          y1="3"
          y2="3"
          className={score.state === 'unavailable' ? 'risk-range-unknown' : 'risk-range-available'}
        />
        {score.value !== null && <circle cx={score.value} cy="3" r="1.4" className="chart-bar" />}
      </svg>
    );
  }

  return (
    <div className="analytics-workspace risk-workspace" data-risk-status={status}>
      <p className="muted risk-scope">{t('riskScope')}</p>
      {status === 'calculating' && <p role="status">{t('analyticsLoading')}</p>}
      {status === 'empty' && <p>{t('analyticsNoScenes')}</p>}
      {status === 'loading' && <p role="status">{t('analyticsLoading')}</p>}
      {status === 'error' && <p role="alert">{t('riskError')}</p>}
      {config && jobs.length > 0 && (
        <form
          className="panel"
          onSubmit={(event) => {
            event.preventDefault();
            void run();
          }}
        >
          <div className="analytics-controls">
            <AnalysisPicker
              jobs={jobs}
              value={job}
              attribute="data-risk-job"
              onChange={(id) => {
                if (id === job) return;
                setJob(id);
                onSceneChange?.(id);
                setVisibility('');
                setReview('');
                setValidation('');
                setCompare('');
                setCompareVisibility('');
                setCompareReview('');
                setConfig(method?.configuration ?? config);
                setReport(undefined);
                setBaseline(undefined);
                setStatus('calculating');
              }}
            />
            <label className="studio-field">
              {t('riskLine')}
              <select
                value={config.counting_line ?? ''}
                onChange={(event) =>
                  setConfig({ ...config, counting_line: event.target.value || null })
                }
              >
                <option value="">{t('riskAutomatic')}</option>
                {lines.map((line) => (
                  <option key={line.id}>{line.id}</option>
                ))}
              </select>
            </label>
            <label className="studio-field">
              {t('riskCompare')}
              <select
                value={compare}
                onChange={(event) => {
                  setCompare(event.target.value);
                  setCompareVisibility('');
                  setCompareReview('');
                }}
              >
                <option value="">{t('analyticsUnavailable')}</option>
                {eligibleComparators.map((item) => (
                  <option key={item.id} value={item.id}>
                    {sceneLabel(item, i18n.language)} · {t(`labState_${item.status}`)}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <details data-risk-configuration>
            <summary>{t('riskConfiguration')}</summary>
            <p>{t('dashboardScenarioGuide')}</p>
            <Action
              onClick={() => {
                assessmentRequest.current?.abort();
                setConfig(method?.configuration ?? config);
                setVisibility('');
                setReview('');
                setValidation('');
                setCompare('');
                setCompareVisibility('');
                setCompareReview('');
                if (baseline) {
                  setReport(baseline);
                  setSelection(baseline.contributions[0]?.id ?? '');
                  setScenario(baseline.sensitivity[0]?.id ?? '');
                  setStatus('ready');
                  setActive({
                    job,
                    configuration: method?.configuration ?? config,
                    comparison_ids: [],
                  });
                }
              }}
            >
              {t('dashboardResetMethod')}
            </Action>

            <div className="analytics-controls">
              {dims.map((dim) => (
                <label className="studio-field" key={dim}>
                  {t('riskDim_' + dim)} (%)
                  <input
                    data-risk-weight={dim}
                    type="number"
                    min="0"
                    max="100"
                    step="0.1"
                    value={Math.round(config.dimension_weights[dim] * 1000) / 10}
                    onChange={(event) =>
                      setConfig({
                        ...config,
                        dimension_weights: {
                          ...config.dimension_weights,
                          [dim]: Number(event.target.value) / 100,
                        },
                      })
                    }
                  />
                </label>
              ))}
              <label className="studio-field">
                {t('riskMotorShare')} (%)
                <input
                  type="number"
                  min="0"
                  max="100"
                  value={Math.round(config.indicator_weights.motor_flow * 100)}
                  onChange={(event) => {
                    const weight = Number(event.target.value) / 100;
                    setConfig({
                      ...config,
                      indicator_weights: {
                        ...config.indicator_weights,
                        motor_flow: weight,
                        pedestrian_flow: 1 - weight,
                      },
                    });
                  }}
                />
              </label>
              <label className="studio-field">
                {t('riskMotorReference')}
                <input
                  type="number"
                  min="1"
                  max="10000"
                  value={config.normalizers.motor_flow?.high ?? 30}
                  onChange={(event) =>
                    setConfig({
                      ...config,
                      normalizers: {
                        ...config.normalizers,
                        motor_flow: {
                          method: 'linear',
                          low: 0,
                          high: Number(event.target.value),
                          origin: 'user_configured',
                        },
                      },
                    })
                  }
                />
              </label>
              <label className="studio-field">
                {t('riskMotorCoverage')} (%)
                <input
                  type="number"
                  min="0"
                  max="100"
                  value={
                    100 *
                    (config.minimum_coverage.motor_flow ??
                      method?.registry.motor_flow.minimum_coverage ??
                      0.5)
                  }
                  onChange={(event) =>
                    setConfig({
                      ...config,
                      minimum_coverage: {
                        ...config.minimum_coverage,
                        motor_flow: Number(event.target.value) / 100,
                      },
                    })
                  }
                />
              </label>
              <label className="studio-field">
                {t('riskAssumption')} (%)
                <input
                  type="number"
                  min="0"
                  max="100"
                  value={config.missing_scenario * 100}
                  onChange={(event) =>
                    setConfig({ ...config, missing_scenario: Number(event.target.value) / 100 })
                  }
                />
              </label>
            </div>
            <div className="analytics-controls">
              <label className="studio-field">
                {t('riskVisibility')}
                <select value={visibility} onChange={(event) => setVisibility(event.target.value)}>
                  <option value="">{t('analyticsUnavailable')}</option>
                  {[0, 1, 2].map((level) => (
                    <option key={level} value={level}>
                      {t('riskVisibility_' + level)}
                    </option>
                  ))}
                </select>
              </label>
              <label className="studio-field">
                {t('riskReview')}
                <input
                  maxLength={500}
                  required={Boolean(visibility)}
                  value={review}
                  onChange={(event) => setReview(event.target.value)}
                />
              </label>
              <label className="studio-field">
                {t('riskValidation')}
                <input
                  maxLength={500}
                  value={validation}
                  onChange={(event) => setValidation(event.target.value)}
                />
              </label>
            </div>
            {compare && compare !== job && (
              <div className="analytics-controls">
                <label className="studio-field">
                  {t('riskCompare')} · {t('riskVisibility')}
                  <select
                    value={compareVisibility}
                    onChange={(event) => setCompareVisibility(event.target.value)}
                  >
                    <option value="">{t('analyticsUnavailable')}</option>
                    {[0, 1, 2].map((level) => (
                      <option key={level} value={level}>
                        {t('riskVisibility_' + level)}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="studio-field">
                  {t('riskCompare')} · {t('riskReview')}
                  <input
                    value={compareReview}
                    maxLength={500}
                    required={Boolean(compareVisibility)}
                    onChange={(event) => setCompareReview(event.target.value)}
                  />
                </label>
              </div>
            )}
          </details>
          {Math.abs(total - 1) > 0.000001 && <p role="status">{t('riskWeightSum')}</p>}
          <Action
            data-risk-run
            variant="primary"
            type="submit"
            disabled={status === 'calculating' || Math.abs(total - 1) > 0.000001}
          >
            {t('riskCalculate')}
          </Action>
          {report && (
            <ActionMenu
              label={t('dashboardExport')}
              items={[
                { label: 'JSON', onSelect: () => void download(false) },
                { label: 'CSV', onSelect: () => void download(true) },
              ]}
            />
          )}
        </form>
      )}
      {report && (
        <>
          <div className="panel risk-observation-context">
            <AnalysisContext job={activeJob} camera={report.camera_mode} />
            {report.counting_line && (
              <Badge>
                {t('riskLine')} · {report.counting_line}
              </Badge>
            )}
            {baseline && baseline.id !== report.id && (
              <Badge tone="info">{t('dashboardAlternative')}</Badge>
            )}
          </div>
          <section className="panel" data-risk-summary>
            <h2>SRRI · {t('riskPriority')}</h2>
            {summary(report.srri)}
            {boundsBar(report.srri)}
            {report.missing_indicators.length > 0 && (
              <p>
                {t('riskMissing')} · {report.missing_indicators.length}
              </p>
            )}
            {report.priority_drivers.length > 0 && (
              <p>
                {t('riskDrivers')} · {report.priority_drivers.map(indicator).join(', ')}
              </p>
            )}
            <div className="analytics-controls">
              <button data-risk-export="json" type="button" onClick={() => void download(false)}>
                JSON
              </button>
              <button data-risk-export="csv" type="button" onClick={() => void download(true)}>
                CSV
              </button>
            </div>
          </section>
          <section className="panel" data-risk-quality>
            <h2>DQI · {t('riskQuality')}</h2>
            {summary(report.dqi)}
            {boundsBar(report.dqi)}
            <p className="muted">{t('dashboardDqiScope')}</p>
            <details className="risk-quality-detail">
              <summary>{t('analyticsEvidence')}</summary>
              {Object.entries(report.quality).map(([key, item]) => (
                <details key={key}>
                  <summary>
                    {t('riskQuality_' + key)} · {number(item.score)} · {state(item.state)}
                  </summary>
                  <p>
                    {t('riskReason_' + item.reason)} · {t('riskWeight')} {number(item.weight * 100)}{' '}
                    %
                  </p>
                  <p>{item.evidence.join(', ')}</p>
                </details>
              ))}
            </details>
          </section>
          <section className="panel risk-factors">
            <h2>{t('riskDrivers')}</h2>
            {report.configuration && (
              <p className="muted" data-risk-formula>
                SRRI ={' '}
                {dims
                  .map((dim) => `${number(report.configuration.dimension_weights[dim])} ${dim}`)
                  .join(' + ')}
              </p>
            )}
            <div className="risk-factor-grid">
              {dims.map((dim) => {
                const score = report.dimensions[dim];
                const missing = report.contributions.filter(
                  (item) => item.dimension === dim && report.missing_indicators.includes(item.id),
                );
                return (
                  <div
                    className="risk-dimension"
                    data-risk-dimension-state={score.state}
                    key={dim}
                    style={{ borderBlockStartColor: dimensionColors[dim] }}
                  >
                    <strong>{t('riskDim_' + dim)}</strong>
                    {report.configuration && (
                      <span>
                        {t('riskWeight')}{' '}
                        {number(report.configuration.dimension_weights[dim] * 100)} %
                      </span>
                    )}
                    {boundsBar(score)}
                    <span>
                      {state(score.state)} · {t('riskAvailableWeight')}{' '}
                      {number(score.available_weight * 100)} %
                    </span>
                    <span>
                      {t('riskScore')}{' '}
                      {score.value === null ? t('riskState_unavailable') : number(score.value)}
                    </span>
                    {score.available_weight > 0 && (
                      <span data-risk-known-points>
                        {t('riskKnownPoints')} {number(report.dimension_contributions[dim])}
                      </span>
                    )}
                    <span>
                      {t('riskBounds')} {number(score.lower)}–{number(score.upper)}
                    </span>
                    {missing.length > 0 && (
                      <span className="muted">
                        {t('riskMissing')} ·{' '}
                        {missing
                          .map((item) => `${indicator(item.id)} (${state(item.state)})`)
                          .join(', ')}
                      </span>
                    )}
                  </div>
                );
              })}
            </div>
            <Contributions
              title={t('dashboardContribution')}
              scale={100}
              unit="/ 100"
              values={dims.map((dim) => ({
                label: t('riskDim_' + dim),
                color: dimensionColors[dim],
                value:
                  report.dimensions[dim].available_weight > 0
                    ? report.dimension_contributions[dim]
                    : null,
              }))}
            />
          </section>
          <section className="panel risk-missing" data-risk-missing>
            <h2>{t('riskMissing')}</h2>
            {report.missing_indicators.length === 0 ? (
              <p>{t('dashboardNoMissing')}</p>
            ) : (
              <ul>
                {report.missing_indicators.map((id) => (
                  <li key={id}>
                    <Action
                      variant="ghost"
                      onClick={() => {
                        setSelection(id);
                        document
                          .querySelector('[data-risk-indicator]')
                          ?.scrollIntoView({ block: 'nearest' });
                      }}
                    >
                      {indicator(id)}
                    </Action>
                    {report.contributions.find((item) => item.id === id)?.reason && (
                      <span>
                        {t(
                          'riskReason_' +
                            report.contributions.find((item) => item.id === id)?.reason,
                        )}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>
          <RiskSourceLinks job={job} sites={sites} onNavigate={onNavigate} />
          <section className="panel risk-indicator-card">
            <h2>{t('analyticsInspect')}</h2>
            <select
              aria-label={t('analyticsInspect')}
              data-risk-indicator
              value={selection}
              onChange={(event) => setSelection(event.target.value)}
            >
              {report.contributions.map((item) => (
                <option key={item.id} value={item.id}>
                  {indicator(item.id)} · {state(item.state)}
                </option>
              ))}
            </select>
            {row && (
              <div data-risk-detail data-risk-indicator-state={row.state}>
                <p>
                  <strong>
                    {indicator(row.id)} · {state(row.state)}
                  </strong>
                </p>
                {report.missing_indicators.includes(row.id) && <p>{t('riskMissing')}</p>}
                <p>
                  {t('riskValue')} {number(row.raw)} · {t('riskScore')} {number(row.score)} ·{' '}
                  {t('riskKnownPoints')} {number(row.points)} · {t('riskWeight')}{' '}
                  {number(row.weight * 100)} %
                </p>
                <p>
                  {t('riskSourceState')} {state(row.input_state)} · {t('analyticsCoverage')}{' '}
                  {row.coverage === null
                    ? t('riskState_unavailable')
                    : `${number(row.coverage * 100)} %`}{' '}
                  · {t('analyticsEligible')} {number(row.eligible_seconds)}
                </p>
                {row.reason && <p>{t('riskReason_' + row.reason)}</p>}
                {row.source !== 'unsupported' && (
                  <p>
                    {t('riskNormalization')} {t('riskNorm_' + row.normalizer.method)} ·{' '}
                    {t('riskOrigin_' + row.normalizer.origin)} ·{' '}
                    {row.normalizer.points.length
                      ? row.normalizer.points
                          .map(([x, y]) => number(x) + ' → ' + number(y * 100))
                          .join(', ')
                      : number(row.normalizer.low) + '–' + number(row.normalizer.high)}
                  </p>
                )}
                <details>
                  <summary>{t('analyticsEvidence')}</summary>
                  {row.inputs.map((input) => (
                    <p key={input.id}>
                      {input.id} · {t('analyticsNumerator')} {number(input.numerator)} ·{' '}
                      {t('analyticsDenominator')} {number(input.denominator)}
                    </p>
                  ))}
                  <p className="analytics-references">
                    {row.evidence.join(', ') || t('analyticsUnavailable')}
                  </p>
                  <p>
                    {report.source_analysis_id} · {report.methodology}
                  </p>
                  {Object.values(report.models).map((model) => (
                    <p key={model.id}>
                      {model.id} · {model.checkpoint_sha256}
                    </p>
                  ))}
                </details>
              </div>
            )}
          </section>
          <section className="panel" data-risk-sensitivity>
            <h2>{t('riskSensitivity')}</h2>
            {baseline && baseline.id !== report.id && (
              <div className="risk-scenario-bounds">
                <ScenarioInterval
                  title={t('dashboardDefaultMethod')}
                  bounds={
                    baseline.srri.state === 'unavailable'
                      ? null
                      : [baseline.srri.lower, baseline.srri.upper]
                  }
                  scale={100}
                  unit="/ 100"
                />
                <ScenarioInterval
                  title={t('dashboardAlternative')}
                  bounds={
                    report.srri.state === 'unavailable'
                      ? null
                      : [report.srri.lower, report.srri.upper]
                  }
                  scale={100}
                  unit="/ 100"
                />
              </div>
            )}
            {report.sensitivity.map((item) => (
              <button
                className="analytics-bar"
                key={item.id}
                type="button"
                aria-pressed={item.id === scenario}
                onClick={() => setScenario(item.id)}
              >
                <span>{t('riskScenario_' + item.id)}</span>
                <span>
                  {item.srri.state === 'unavailable'
                    ? t('analyticsUnavailable')
                    : `${number(item.srri.lower)}–${number(item.srri.upper)}`}
                </span>
              </button>
            ))}
            {variant && (
              <div data-risk-scenario={variant.id}>
                <div className="risk-scenario-bounds">
                  <ScenarioInterval
                    title={t('dashboardCurrent')}
                    bounds={
                      report.srri.state === 'unavailable'
                        ? null
                        : [report.srri.lower, report.srri.upper]
                    }
                    scale={100}
                    unit="/ 100"
                  />
                  <ScenarioInterval
                    title={t('riskScenario_' + variant.id)}
                    bounds={
                      variant.srri.state === 'unavailable'
                        ? null
                        : [variant.srri.lower, variant.srri.upper]
                    }
                    scale={100}
                    unit="/ 100"
                  />
                </div>
                <p>{t('dashboardAssumption_' + variant.id)}</p>
                <p>
                  DQI · {state(variant.dqi.state)} · {number(variant.dqi.value)}
                </p>
                <p>
                  {t('riskScenario_' + variant.id)} · {t('riskConditionalDelta')}{' '}
                  {number(variant.conditional_delta)} · {t('riskBounds')}{' '}
                  {number(variant.srri.lower)}–{number(variant.srri.upper)}
                </p>
                <p>
                  {dims.map((dim) => dim + ' ' + number(variant.dimension_deltas[dim])).join(' · ')}
                </p>
                {Object.entries(variant.indicator_deltas)
                  .filter(([, value]) => Math.abs(value) > 0.001)
                  .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]))
                  .map(([key, value]) => (
                    <p key={key}>
                      {indicator(key)} · {number(value)}
                    </p>
                  ))}
                <p>
                  {t('riskRanking')}{' '}
                  {Object.keys(variant.ranks).length
                    ? Object.entries(variant.ranks)
                        .map(
                          ([key, rank]) =>
                            key.slice(0, 8) +
                            ' ' +
                            (variant.baseline_ranks[key] ?? '—') +
                            ' → ' +
                            rank,
                        )
                        .join(' · ')
                    : t('analyticsUnavailable')}
                </p>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
