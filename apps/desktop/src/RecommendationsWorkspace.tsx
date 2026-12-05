import { WorkspaceEmpty } from './WorkspaceUI';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { readEngine } from './engine';
import {
  body,
  download,
  projectError,
  projectRequest,
  type ProjectState,
  type SegmentContext,
} from './ProjectWorkspace';

type GeographicStudy = {
  network: { id: string } | null;
  snapshots: Array<{ id: string; acquired_at: string }>;
  roads: { features: Array<{ id: string; properties: { osm_way_id: number; length_m: number } }> };
};
type Recommendation = {
  id: string;
  rule: string;
  version: string;
  trigger: string;
  category: string;
  state: string;
  site_id: string;
  snapshot_id: string;
  segment_id: string;
  missing: string[];
  action: string;
  indicators: Array<{
    id: string;
    raw?: number;
    value?: number;
    unit: string;
    state: string;
    observation: string;
  }>;
  assessments: string[];
  observations: Array<{ id: string; reference: string; method: string }>;
  srri: { segment_state: string; value: number | null; bounds: [number, number] | null };
  dqi_components: Record<
    string,
    Record<string, { state: string; score: number | null; reason: string }>
  >;
  geography: { source: string; attribution: string; osm_way_id: number };
  limitations: string[];
};

export default function RecommendationsWorkspace({
  state,
  selection,
  onProject,
}: {
  state: ProjectState | null;
  selection?: SegmentContext;
  onProject: () => void;
}) {
  const { t, i18n } = useTranslation();
  const sites = state?.current?.sites ?? [];
  const [site, setSite] = useState(selection?.site ?? '');
  const [snapshot, setSnapshot] = useState(selection?.snapshot ?? '');
  const [study, setStudy] = useState<GeographicStudy | null>(null);
  const [segment, setSegment] = useState(selection?.segment ?? '');
  const [category, setCategory] = useState('');
  const [results, setResults] = useState<Recommendation[]>([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);
  const activeSite = site || sites[0]?.id || '';
  const activeSnapshot = study?.network?.id ?? '';
  const format = new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 2 });
  const number = (value: number | null | undefined) =>
    value == null ? t('unknown') : format.format(value);

  useEffect(() => {
    if (!activeSite) return;
    const controller = new AbortController();
    async function read() {
      const engine = await readEngine();
      if (!engine) throw new Error();
      const query = snapshot ? `?snapshot=${snapshot}` : '';
      const response = await engine.geography<GeographicStudy>(
        `sites/${activeSite}${query}`,
        controller.signal,
      );
      if (!controller.signal.aborted) setStudy(response);
    }
    void read().catch((err) => {
      if (!controller.signal.aborted) setError(projectError(err));
    });
    return () => controller.abort();
  }, [activeSite, snapshot]);

  useEffect(() => {
    if (!segment || !activeSnapshot) return;
    const controller = new AbortController();
    projectRequest<Recommendation[]>('current/recommendations', controller.signal)
      .then((rows) => {
        if (!controller.signal.aborted)
          setResults(
            rows.filter(
              (item) => item.segment_id === segment && item.snapshot_id === activeSnapshot,
            ),
          );
      })
      .catch((err) => {
        if (!controller.signal.aborted) setError(projectError(err));
      });
    return () => controller.abort();
  }, [segment, activeSnapshot]);

  async function generate() {
    setError('');
    setBusy(true);
    try {
      setResults(
        await projectRequest<Recommendation[]>(
          'current/recommendations',
          new AbortController().signal,
          body({ site: activeSite, snapshot: activeSnapshot, segment }),
        ),
      );
      setReady(true);
    } catch (error) {
      setError(projectError(error));
    } finally {
      setBusy(false);
    }
  }

  function reset() {
    setStudy(null);
    setSegment('');
    setResults([]);
    setReady(false);
    setError('');
  }

  if (!state?.current)
    return (
      <WorkspaceEmpty
        action={
          <button type="button" className="studio-action primary" onClick={onProject}>
            {t('project')}
          </button>
        }
      >
        {t('project_required')}
      </WorkspaceEmpty>
    );
  const shown = results.filter((item) => !category || item.category === category);
  return (
    <div className="analytics-workspace project-workspace" data-recommendations>
      <section className="panel">
        <p className="muted">{t('recommendationScope')}</p>
        {!sites.length && <p>{t('recommendationNoSites')}</p>}
        <div className="analytics-controls">
          <label className="studio-field">
            {t('projectSites')}
            <select
              data-rec-site
              value={activeSite}
              onChange={(e) => {
                reset();
                setSite(e.target.value);
                setSnapshot('');
              }}
            >
              {sites.map(({ id, label }) => (
                <option key={id} value={id}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label className="studio-field">
            {t('recommendationSnapshot')}
            <select
              data-rec-snapshot
              value={activeSnapshot}
              onChange={(e) => {
                reset();
                setSnapshot(e.target.value);
              }}
            >
              {study?.snapshots.map(({ id, acquired_at }) => (
                <option key={id} value={id}>
                  {acquired_at} · {id.slice(0, 8)}
                </option>
              ))}
            </select>
          </label>
          <label className="studio-field">
            {t('recommendationSegment')}
            <select
              data-rec-segment
              value={segment}
              onChange={(e) => {
                setSegment(e.target.value);
                setReady(false);
                setResults([]);
              }}
            >
              <option value="">{t('recommendationSelectSegment')}</option>
              {study?.roads.features.map(({ id, properties }) => (
                <option key={id} value={id}>
                  OSM {properties.osm_way_id} · {number(properties.length_m)} m · {id.slice(0, 8)}
                </option>
              ))}
            </select>
          </label>
          <label className="studio-field">
            {t('recommendationCategory')}
            <select value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="">{t('recommendationAll')}</option>
              {['inspection', 'further_study', 'candidate_intervention'].map((key) => (
                <option key={key} value={key}>
                  {t(`rec_${key}`)}
                </option>
              ))}
            </select>
          </label>
          <button
            data-rec-generate
            type="button"
            className="geo-action"
            disabled={!segment || busy}
            onClick={() => void generate()}
          >
            {t('recommendationGenerate')}
          </button>
          <button
            data-rec-export
            type="button"
            className="geo-action"
            disabled={!shown.length}
            onClick={() =>
              download(
                new Blob(
                  [
                    JSON.stringify(
                      { exported_at: new Date().toISOString(), recommendations: shown },
                      null,
                      2,
                    ),
                  ],
                  { type: 'application/json' },
                ),
                'hodos-recommendations.json',
              )
            }
          >
            {t('projectExport', { format: 'JSON' })}
          </button>
        </div>
        {error && <p role="alert">{t(error, { defaultValue: t('request_failed') })}</p>}
        {ready && !shown.length && <p role="status">{t('recommendationNoMatch')}</p>}
      </section>
      {shown.map((row) => (
        <section key={row.id} className="panel" data-rec-rule={row.rule}>
          <h2>
            {t(`rec_${row.rule}`)} · {t(`rec_${row.state}`)}
          </h2>
          <p>{t(`rec_${row.category}`)}</p>
          <p>{t(`rec_${row.action}`)}</p>
          <p className="muted">{t(`rec_${row.trigger}`)}</p>
          {!!row.missing.length && (
            <p>
              {t('recommendationMissing')} ·{' '}
              {row.missing
                .map((key) =>
                  t(`geoReason_${key}`, {
                    defaultValue: t(`riskIndicator_${key}`, { defaultValue: key }),
                  }),
                )
                .join(', ')}
            </p>
          )}
          <details>
            <summary>{t('recommendationEvidence')}</summary>
            <p>
              SRRI ·{' '}
              {t(`geoState_${row.srri.segment_state}`, { defaultValue: row.srri.segment_state })} ·{' '}
              {row.srri.bounds?.map(number).join(' – ') ?? t('unknown')}
            </p>
            <p>
              {t('recommendationSources')} · {row.assessments.join(', ') || t('unknown')}
            </p>
            <ul>
              {row.indicators.map((item, index) => (
                <li key={item.observation + item.id + index}>
                  {t(`analyticsIndicator_${item.id}`, { defaultValue: item.id })} ·{' '}
                  {number(item.value ?? item.raw)} {item.unit} ·{' '}
                  {t(`evidence_${item.state}`, { defaultValue: item.state })}
                </li>
              ))}
            </ul>
            <ul>
              {row.observations.map((item) => (
                <li key={item.id}>
                  {item.reference} · <code>{item.id}</code>
                </li>
              ))}
            </ul>
            {Object.keys(row.dqi_components).length > 0 && <p>{t('recommendationQuality')}</p>}
            <ul>
              {Object.entries(row.dqi_components).flatMap(([assessment, components]) =>
                Object.entries(components).map(([key, value]) => (
                  <li key={assessment + key}>
                    {t(`riskQuality_${key}`, { defaultValue: key })} · {number(value.score)}
                  </li>
                )),
              )}
            </ul>
            <p>
              {row.geography.attribution} · {row.geography.source} · OSM {row.geography.osm_way_id}
            </p>
            <ul>
              {row.limitations.map((key) => (
                <li key={key}>{t(`rec_${key}`)}</li>
              ))}
            </ul>
            <p className="muted">
              {row.version} · <code>{row.id}</code>
            </p>
          </details>
        </section>
      ))}
    </div>
  );
}
