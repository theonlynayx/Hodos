import { regionalLocale } from './preferences';
import { WorkspaceEmpty } from './WorkspaceUI';
import { Action, Badge, SplitPane } from './Foundation';
import { DashboardKpi } from './AnalysisDashboard';
import { Bars } from './ScientificCharts';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { readEngine } from './engine';
import type { OverviewGeography } from './StudyOverviewMap';
import { StudyMap } from './StudyMap';
import { MediaThumbnail } from './MediaThumbnail';
import {
  body,
  download,
  projectError,
  projectRequest,
  type ProjectState,
  type ProjectMedia,
  type SegmentContext,
} from './ProjectWorkspace';

type GeographicStudy = Omit<OverviewGeography, 'roads'> & {
  assessments?: OverviewGeography['roads'];
  network: { id: string } | null;
  snapshots: Array<{ id: string; acquired_at: string }>;
  roads: {
    type: 'FeatureCollection';
    features: Array<
      OverviewGeography['roads']['features'][number] & {
        id: string;
        properties: { osm_way_id: number; length_m: number; osm_tags?: { name?: string } };
      }
    >;
  };
};
export type Recommendation = {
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
  observations: Array<{
    id: string;
    reference: string;
    method: string;
    media_sha256?: string;
    analysis: string;
  }>;
  srri: { segment_state: string; value: number | null; bounds: [number, number] | null };
  dqi_components: Record<
    string,
    Record<string, { state: string; score: number | null; reason: string }>
  >;
  geography: { source: string; attribution: string; osm_way_id: number };
  limitations: string[];
  simulated?: boolean;
};
type SiteReport = {
  site_id: string;
  snapshot_id: string;
  coverage: Record<
    'total' | 'observed' | 'unobserved' | 'complete' | 'partial' | 'unavailable',
    number
  >;
  groups: Array<{ category: string; rule: string; state: string; segment_ids: string[] }>;
  recommendations: Recommendation[];
  geography: object;
};

export default function RecommendationsWorkspace({
  state,
  selection,
  onProject,
  onMap,
  onRisk,
  onObservation,
  onContext,
}: {
  state: ProjectState | null;
  selection?: SegmentContext;
  onProject: () => void;
  onMap: (context: SegmentContext) => void;
  onRisk?: (context: SegmentContext) => void;
  onObservation?: (context: SegmentContext, id: string) => void;
  onContext?: (context: SegmentContext) => void;
}) {
  const { t, i18n } = useTranslation();
  const sites = state?.current?.sites ?? [];
  const [site, setSite] = useState(selection?.site ?? '');
  const [snapshot, setSnapshot] = useState(selection?.snapshot ?? '');
  const [study, setStudy] = useState<GeographicStudy | null>(null);
  const [segment, setSegment] = useState(selection?.segment ?? '');
  const [category, setCategory] = useState('');
  const [availability, setAvailability] = useState('');
  const [search, setSearch] = useState('');
  const [recommendation, setRecommendation] = useState(selection?.recommendation ?? '');
  const [results, setResults] = useState<Recommendation[]>([]);
  const [siteReport, setSiteReport] = useState<SiteReport | null>(null);
  const [group, setGroup] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);
  const [media, setMedia] = useState<ProjectMedia[]>([]);
  const projectId = state?.current?.id;
  useEffect(() => {
    if (!projectId) return;
    const controller = new AbortController();
    void projectRequest<ProjectMedia[]>('current/media', controller.signal)
      .then((rows) => {
        if (!controller.signal.aborted) setMedia(rows);
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, [projectId]);
  const activeSite = site || sites[0]?.id || '';
  const activeSnapshot = study?.network?.id ?? '';
  const format = new Intl.NumberFormat(regionalLocale(i18n.language), { maximumFractionDigits: 2 });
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
    if (!activeSnapshot) return;
    const controller = new AbortController();
    projectRequest<Recommendation[]>('current/recommendations', controller.signal)
      .then((rows) => {
        if (!controller.signal.aborted)
          setResults(
            rows.filter(
              (item) => item.site_id === activeSite && item.snapshot_id === activeSnapshot,
            ),
          );
      })
      .catch((err) => {
        if (!controller.signal.aborted) setError(projectError(err));
      });
    return () => controller.abort();
  }, [activeSite, activeSnapshot]);

  async function generate() {
    setError('');
    setBusy(true);
    try {
      const rows = await projectRequest<Recommendation[]>(
        'current/recommendations',
        new AbortController().signal,
        body({ site: activeSite, snapshot: activeSnapshot, segment }),
      );
      setResults((previous) => [
        ...new Map([...previous, ...rows].map((row) => [row.id, row])).values(),
      ]);
      setReady(true);
    } catch (error) {
      setError(projectError(error));
    } finally {
      setBusy(false);
    }
  }

  async function evaluateSite() {
    setError('');
    setBusy(true);
    try {
      const report = await projectRequest<SiteReport>(
        'current/recommendations/site',
        new AbortController().signal,
        body({ site: activeSite, snapshot: activeSnapshot }),
      );
      setSiteReport(report);
      setGroup('');
      setReady(false);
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
    setSiteReport(null);
    setGroup('');
    setRecommendation('');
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
  const records = siteReport?.recommendations ?? results;
  const roads = new Map(study?.roads.features.map((row) => [row.id, row]));
  const term = search.trim().toLocaleLowerCase(i18n.language);
  const filtered = records.filter((row) => {
    const road = roads.get(row.segment_id);
    return (
      (!category || row.category === category) &&
      (!availability || row.state === availability) &&
      `${t('rec_' + row.rule)} ${row.rule} ${row.segment_id} ${road?.properties.osm_tags?.name ?? ''}`
        .toLocaleLowerCase(i18n.language)
        .includes(term)
    );
  });
  const grouped = new Map<string, SiteReport['groups'][number]>();
  for (const row of filtered.filter((item) => item.category === 'further_study')) {
    const key = [row.category, row.rule, row.state].join('/');
    const entry = grouped.get(key) ?? {
      category: row.category,
      rule: row.rule,
      state: row.state,
      segment_ids: [],
    };
    if (!entry.segment_ids.includes(row.segment_id)) entry.segment_ids.push(row.segment_id);
    grouped.set(key, entry);
  }
  const groups = [...grouped.values()];
  const groupKey = (item: SiteReport['groups'][number]) =>
    [item.category, item.rule, item.state].join('/');
  const selectedGroup = groups.find((item) => groupKey(item) === group);
  const filteredSegments = selectedGroup ? new Set(selectedGroup.segment_ids) : null;
  const segmentRecords = filtered.filter((row) => row.segment_id === segment);
  const chosen = segmentRecords.find((row) => row.id === recommendation);
  const shown = chosen ? [chosen] : segmentRecords;
  function selectSegment(id: string, record?: string) {
    setSegment(id);
    setRecommendation(record ?? '');
    onContext?.({
      site: activeSite,
      snapshot: activeSnapshot,
      segment: id,
      recommendation: record,
    });
  }
  return (
    <div
      className="analytics-workspace project-workspace recommendation-layout"
      data-recommendations
    >
      <section className="panel recommendation-toolbar">
        <p className="muted">{t('recommendationScope')}</p>
        {!sites.length && <p>{t('recommendationNoSites')}</p>}
        <div className="analytics-controls">
          <label className="studio-field">
            {t('projectSites')}
            <select
              data-rec-site
              disabled={busy}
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
              disabled={busy}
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
              disabled={busy}
              value={segment}
              onChange={(e) => {
                selectSegment(e.target.value);
                setReady(false);
              }}
            >
              <option value="">{t('recommendationSelectSegment')}</option>
              {study?.roads.features
                .filter(({ id }) => !filteredSegments || filteredSegments.has(id))
                .map(({ id, properties }) => (
                  <option key={id} value={id}>
                    {properties.osm_tags?.name || `OSM ${properties.osm_way_id}`} ·{' '}
                    {number(properties.length_m)} m · {id.slice(0, 8)}
                  </option>
                ))}
            </select>
          </label>
          <label className="studio-field">
            {t('recommendationCategory')}
            <select
              value={category}
              onChange={(e) => {
                setCategory(e.target.value);
                setGroup('');
              }}
            >
              <option value="">{t('recommendationAll')}</option>
              {['inspection', 'further_study', 'candidate_intervention'].map((key) => (
                <option key={key} value={key}>
                  {t(`rec_${key}`)}
                </option>
              ))}
            </select>
          </label>
          <button
            data-rec-site-evaluate
            type="button"
            className="studio-action primary"
            disabled={!activeSnapshot || busy}
            onClick={() => void evaluateSite()}
          >
            {t('recommendationEvaluateSite')}
          </button>
          {!siteReport && (
            <button
              data-rec-generate
              type="button"
              className="geo-action"
              disabled={!segment || busy}
              onClick={() => void generate()}
            >
              {t('recommendationGenerate')}
            </button>
          )}
          <button
            type="button"
            className="geo-action"
            disabled={!activeSite || !activeSnapshot || !segment}
            onClick={() => onMap({ site: activeSite, snapshot: activeSnapshot, segment })}
          >
            {t('recommendationInspectMap')}
          </button>
          <button
            data-rec-export
            type="button"
            className="geo-action"
            disabled={!siteReport && !shown.length}
            onClick={() =>
              download(
                new Blob(
                  [
                    JSON.stringify(
                      siteReport ?? {
                        exported_at: new Date().toISOString(),
                        project_kind: state.current?.kind ?? 'research',
                        simulated: state.current?.kind === 'simulation',
                        recommendations: shown,
                      },
                      null,
                      2,
                    ),
                  ],
                  { type: 'application/json' },
                ),
                siteReport ? 'hodos-site-assessment.json' : 'hodos-recommendations.json',
              )
            }
          >
            {siteReport ? t('recommendationExportSite') : t('projectExport', { format: 'JSON' })}
          </button>
          {siteReport && (
            <button
              type="button"
              className="geo-action"
              data-rec-geojson
              onClick={() =>
                download(
                  new Blob([JSON.stringify(siteReport.geography, null, 2)], {
                    type: 'application/geo+json',
                  }),
                  'hodos-site-recommendations.geojson',
                )
              }
            >
              {t('projectExport', { format: 'GeoJSON' })}
            </button>
          )}
        </div>
        {busy && <p role="status">{t('recommendationEvaluating')}</p>}
        {error && <p role="alert">{t(error, { defaultValue: t('request_failed') })}</p>}
        {ready && !shown.length && <p role="status">{t('recommendationNoMatch')}</p>}
      </section>
      {study && (
        <section className="panel recommendation-distribution">
          <dl className="dashboard-kpis">
            <DashboardKpi label={t('recommendations')} value={number(records.length)} />
            {['further_study', 'inspection', 'candidate_intervention'].map((kind) => (
              <DashboardKpi
                key={kind}
                label={t('rec_' + kind)}
                value={number(records.filter((row) => row.category === kind).length)}
              />
            ))}
          </dl>
          <Bars
            title={t('polishRecommendationDistribution')}
            unit=""
            values={['further_study', 'inspection', 'candidate_intervention'].map(
              (category, index) => ({
                label: t('rec_' + category),
                value: records.filter((row) => row.category === category).length,
                color: ['var(--info)', 'var(--warning)', 'var(--accent)'][index],
              }),
            )}
          />
        </section>
      )}
      {study && (
        <SplitPane
          className="recommendation-split"
          label={t('territoryInspector')}
          initial={70}
          max={82}
          first={
            <SplitPane
              className="recommendation-map-split"
              label={t('recommendations')}
              initial={31}
              min={24}
              max={43}
              first={
                <section className="panel recommendation-list">
                  <h2>{t('recommendations')}</h2>
                  <label className="studio-field">
                    {t('territorySearchData')}
                    <input
                      type="search"
                      data-rec-search
                      value={search}
                      onChange={(event) => {
                        setSearch(event.target.value);
                        setGroup('');
                      }}
                    />
                  </label>
                  <label className="studio-field">
                    {t('territoryEvidenceState')}
                    <select
                      data-rec-availability
                      value={availability}
                      onChange={(event) => {
                        setAvailability(event.target.value);
                        setGroup('');
                      }}
                    >
                      <option value="">{t('recommendationAll')}</option>
                      {[...new Set(records.map((row) => row.state))].map((key) => (
                        <option key={key} value={key}>
                          {t('rec_' + key)}
                        </option>
                      ))}
                    </select>
                  </label>
                  {filtered
                    .filter((item) => item.category !== 'further_study')
                    .map((row) => (
                      <Action
                        key={row.id}
                        data-rec-item={row.rule}
                        aria-pressed={row.id === recommendation}
                        onClick={() => {
                          setGroup('');
                          selectSegment(row.segment_id, row.id);
                        }}
                      >
                        {t('rec_' + row.rule)} ·{' '}
                        {roads.get(row.segment_id)?.properties.osm_tags?.name ??
                          row.segment_id.slice(0, 8)}
                        <Badge
                          tone={row.category === 'candidate_intervention' ? 'success' : 'warning'}
                        >
                          {t('rec_' + row.category)}
                        </Badge>
                      </Action>
                    ))}
                  {groups.map((item) => (
                    <Action
                      key={groupKey(item)}
                      aria-pressed={group === groupKey(item)}
                      onClick={() => {
                        setGroup(group === groupKey(item) ? '' : groupKey(item));
                        if (group !== groupKey(item))
                          selectSegment(
                            item.segment_ids.includes(segment) ? segment : item.segment_ids[0],
                          );
                      }}
                    >
                      {t('rec_' + item.rule)} · {number(item.segment_ids.length)}
                    </Action>
                  ))}
                  {!filtered.length && <p>{t('recommendationNoMatch')}</p>}
                </section>
              }
              second={
                <section className="panel recommendation-map">
                  <h2>{t('map')}</h2>
                  <StudyMap
                    site={{ id: activeSite, ...study.site }}
                    area={study.area}
                    context={study.context ?? undefined}
                    roads={{
                      type: 'FeatureCollection',
                      features: [
                        ...(study.assessments ?? study.roads).features.filter(
                          (row) => row.properties.kind !== 'observation',
                        ),
                        ...study.roads.features.flatMap((road) => {
                          if (
                            road.geometry.type !== 'LineString' ||
                            !filtered.some(
                              (row) =>
                                row.segment_id === road.id && row.category !== 'further_study',
                            )
                          )
                            return [];
                          return [
                            {
                              type: 'Feature' as const,
                              id: `rec-${road.id}`,
                              geometry: {
                                type: 'Point' as const,
                                coordinates:
                                  road.geometry.coordinates[
                                    Math.floor(road.geometry.coordinates.length / 2)
                                  ],
                              },
                              properties: {
                                kind: 'observation',
                                method: 'recommendation',
                                marker: 'recommendation',
                              },
                            },
                          ];
                        }),
                      ],
                    }}
                    layer="coverage"
                    selected={segment}
                    choosing={false}
                    onSegment={selectSegment}
                    onObservation={(id) => {
                      const segmentId = id.slice(4);
                      const record = filtered.find(
                        (row) => row.segment_id === segmentId && row.category !== 'further_study',
                      );
                      selectSegment(segmentId, record?.id);
                    }}
                    recommendationMarkers={filtered.some((row) => row.category !== 'further_study')}
                    simulated={state.current.kind === 'simulation'}
                  />
                </section>
              }
            />
          }
          second={
            <div className="recommendation-inspector">
              {!shown.length && <p className="panel">{t('territorySelectRecommendation')}</p>}
              {shown.map((row) => (
                <section key={row.id} className="panel" data-rec-rule={row.rule}>
                  <h2>
                    {t(`rec_${row.rule}`)} · {t(`rec_${row.state}`)}
                  </h2>
                  <p>
                    {t(`rec_${row.category}`)} · {row.rule}
                  </p>
                  {row.simulated && <Badge tone="simulation">{t('geoMethod_simulated')}</Badge>}
                  <p>{roads.get(row.segment_id)?.properties.osm_tags?.name ?? row.segment_id}</p>
                  <p>{t(`rec_${row.action}`)}</p>
                  <p className="muted">{t(`rec_${row.trigger}`)}</p>
                  {onRisk && (
                    <Action
                      onClick={() =>
                        onRisk({
                          site: row.site_id,
                          snapshot: row.snapshot_id,
                          segment: row.segment_id,
                          recommendation: row.id,
                        })
                      }
                    >
                      {t('territoryMode_segment')}
                    </Action>
                  )}
                  {row.observations.slice(0, 3).map((item) => {
                    const asset = media.find(({ sha256 }) => sha256 === item.media_sha256);
                    return asset ? (
                      <div className="recommendation-evidence-thumb" key={item.id}>
                        <MediaThumbnail item={asset} />
                        <span title={asset.name}>{asset.name}</span>
                      </div>
                    ) : null;
                  })}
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
                      {t(`geoState_${row.srri.segment_state}`, {
                        defaultValue: row.srri.segment_state,
                      })}{' '}
                      · {row.srri.bounds?.map(number).join(' – ') ?? t('unknown')}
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
                          {t('geoMethod_' + item.method)} · {item.reference}
                          {onObservation && item.analysis && (
                            <Action
                              onClick={() =>
                                onObservation(
                                  {
                                    site: row.site_id,
                                    snapshot: row.snapshot_id,
                                    segment: row.segment_id,
                                    recommendation: row.id,
                                    observation: item.id,
                                  },
                                  item.analysis,
                                )
                              }
                            >
                              {t('territoryMode_observation')}
                            </Action>
                          )}
                        </li>
                      ))}
                    </ul>
                    {Object.keys(row.dqi_components).length > 0 && (
                      <p>{t('recommendationQuality')}</p>
                    )}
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
                      {row.geography.attribution} · {row.geography.source} · OSM{' '}
                      {row.geography.osm_way_id}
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
          }
        />
      )}
      {siteReport && (
        <section className="panel" data-rec-site-report>
          <h2>{t('recommendationSiteCoverage')}</h2>
          <dl className="recommendation-coverage">
            {Object.entries(siteReport.coverage).map(([key, count]) => (
              <div key={key}>
                <dt>
                  {t(
                    state.current?.kind === 'simulation' && key === 'unobserved'
                      ? 'recommendationCoverage_withoutSimulation'
                      : `recommendationCoverage_${key}`,
                  )}
                </dt>
                <dd>{number(count)}</dd>
              </div>
            ))}
          </dl>
        </section>
      )}
    </div>
  );
}
