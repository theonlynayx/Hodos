import { regionalLocale } from './preferences';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { DashboardKpi } from './AnalysisDashboard';
import { readEngine } from './engine';
import { Action, Badge, SplitPane } from './Foundation';
import { projectRequest, type ProjectState, type SegmentContext } from './ProjectWorkspace';
import { Bars, ScenarioInterval } from './ScientificCharts';
import { StudyMap } from './StudyMap';
import type { GeographicStudy } from './SpatialWorkspace';
import type { Recommendation } from './RecommendationsWorkspace';

export function territorialCounts(segments: GeographicStudy['segments']) {
  const confirmed = segments.filter((row) => row.observations.length > 0).length;
  const simulated = segments.filter((row) => row.simulated_observations?.length).length;
  return {
    total: segments.length,
    associated: segments.filter(
      (row) => row.observations.length > 0 || row.simulated_observations?.length,
    ).length,
    confirmed,
    simulated,
    complete: segments.filter((row) => row.state === 'complete').length,
    partial: segments.filter((row) => row.state === 'partial').length,
    unavailable: segments.filter((row) => row.srri_bounds == null).length,
  };
}

export default function TerritorialRisk({
  state,
  context,
  onContext,
  mode,
  onMode,
  onMap,
  onRecommendations,
  onObservation,
}: {
  state: ProjectState | null;
  context?: SegmentContext;
  onContext: (context: SegmentContext) => void;
  mode: 'site' | 'segment';
  onMode: (mode: 'site' | 'segment') => void;
  onMap: (context: SegmentContext) => void;
  onRecommendations: (context: SegmentContext) => void;
  onObservation: (id: string) => void;
}) {
  const { t, i18n } = useTranslation();
  const sites = state?.current?.sites ?? [];
  const site = sites.some((row) => row.id === context?.site) ? context!.site : (sites[0]?.id ?? '');
  const snapshot = context?.site === site ? (context?.snapshot ?? '') : '';
  const requestedSegment = context?.site === site ? (context?.segment ?? '') : '';
  const [result, setResult] = useState<{
    site: string;
    snapshot: string;
    study: GeographicStudy;
    records: Recommendation[] | null;
  }>();
  const [failed, setFailed] = useState('');
  const [segmentFilter, setSegmentFilter] = useState('');
  const [segmentPage, setSegmentPage] = useState(0);
  const requestKey = `${site}/${snapshot}`;
  useEffect(() => {
    if (!site) return;
    const controller = new AbortController();
    const signal = controller.signal;
    void (async () => {
      const engine = await readEngine();
      if (!engine) throw new Error();
      const study = await engine.geography<GeographicStudy>(
        `sites/${site}${snapshot ? `?snapshot=${snapshot}` : ''}`,
        signal,
      );
      const records = await projectRequest<Recommendation[]>(
        'current/recommendations',
        signal,
      ).catch(() => null);
      if (!signal.aborted) setResult({ site, snapshot, study, records });
    })().catch(() => {
      if (!signal.aborted) setFailed(requestKey);
    });
    return () => controller.abort();
  }, [site, snapshot, requestKey]);
  const current = result?.site === site && result.snapshot === snapshot ? result : undefined;
  const study = current?.study;
  const number = new Intl.NumberFormat(regionalLocale(i18n.language), { maximumFractionDigits: 2 });
  const show = (value?: number | null) =>
    value == null ? t('analyticsUnavailable') : number.format(value);
  if (!site) return <p className="panel">{t('territoryNoSite')}</p>;
  const segment = study?.segments.find((row) => row.segment_id === requestedSegment);
  const road = study?.roads.features.find((row) => row.id === segment?.segment_id);
  const tags = road?.properties.osm_tags as Record<string, string> | undefined;
  const records = current?.records?.filter(
    (row) => row.site_id === site && row.snapshot_id === study?.network?.id,
  );
  const observations = study?.observations.filter(
    (row) =>
      segment?.observations.includes(row.id) ||
      segment?.simulated_observations?.includes(row.id) ||
      segment?.illustrative_observations.includes(row.id) ||
      segment?.excluded_observations.includes(row.id),
  );
  const counts = study && territorialCounts(study.segments);
  const segmentsById = new Map(study?.segments.map((row) => [row.segment_id, row]));
  const missingByIndicator = new Map<string, number>();
  for (const row of study?.segments ?? []) {
    for (const key of new Set(row.missing_indicators)) {
      missingByIndicator.set(key, (missingByIndicator.get(key) ?? 0) + 1);
    }
  }
  const missing = [...missingByIndicator].sort(([, left], [, right]) => right - left);
  const segmentRoads = (study?.roads.features ?? []).filter(
    (row): row is typeof row & { id: string } => !!row.id && segmentsById.has(row.id),
  );
  const normalizedFilter = segmentFilter.trim().toLocaleLowerCase();
  const matchingRoads = segmentRoads.filter((row) => {
    const name = (row.properties.osm_tags as Record<string, string> | undefined)?.name;
    return `${name ?? ''} ${row.id} ${row.properties.osm_way_id}`
      .toLocaleLowerCase()
      .includes(normalizedFilter);
  });
  const pageSize = 12;
  const offset = Math.min(segmentPage, Math.max(0, Math.ceil(matchingRoads.length / pageSize) - 1));
  const simulation = study?.project_kind === 'simulation';
  const select = (id: string) => {
    onContext({ site, snapshot: study?.network?.id ?? '', segment: id });
    onMode('segment');
  };
  const contextFor = (id: string) => ({ site, snapshot: study?.network?.id ?? '', segment: id });
  return (
    <section className="territorial-workspace" data-territorial-risk={mode}>
      <div className="panel dashboard-toolbar">
        <label className="studio-field">
          {t('geoSite')}
          <select
            value={site}
            onChange={(event) => onContext({ site: event.target.value, snapshot: '', segment: '' })}
          >
            {sites.map((row) => (
              <option key={row.id} value={row.id}>
                {row.label}
              </option>
            ))}
          </select>
        </label>
        {study?.network && (
          <label className="studio-field">
            {t('geoSnapshot')}
            <select
              value={study.network.id}
              onChange={(event) => onContext({ site, snapshot: event.target.value, segment: '' })}
            >
              {study.snapshots.map((row) => (
                <option key={row.id} value={row.id}>
                  {row.acquired_at.slice(0, 16)} · {row.segments}
                </option>
              ))}
            </select>
          </label>
        )}
        {mode === 'segment' && study?.network && (
          <label className="studio-field">
            {t('geoSegment')}
            <select
              value={segment?.segment_id ?? ''}
              data-territorial-segment
              onChange={(event) => select(event.target.value)}
            >
              <option value="">{t('geoChoose')}</option>
              {segmentRoads.map((row) => {
                const tags = row.properties.osm_tags as Record<string, string> | undefined;
                return (
                  <option key={row.id} value={row.id}>
                    {String(tags?.name ?? row.properties.osm_way_id)} · {row.id?.slice(0, 8)}
                  </option>
                );
              })}
            </select>
          </label>
        )}
        {simulation && <Badge tone="simulation">{t('geoMethod_simulated')}</Badge>}
      </div>
      {!study && (
        <p role={failed === requestKey ? 'alert' : 'status'}>
          {t(failed === requestKey ? 'geoError_request_failed' : 'geoLoading')}
        </p>
      )}
      {study && !study.network && <p className="panel">{t('territoryNoNetwork')}</p>}
      {study && counts && (
        <>
          {mode === 'site' && (
            <section className="panel">
              <dl className="dashboard-kpis">
                <DashboardKpi
                  label={t('recommendationCoverage_total')}
                  value={show(counts.total)}
                />
                <DashboardKpi label={t('territoryAssociated')} value={show(counts.associated)} />
                <DashboardKpi label={t('territoryConfirmed')} value={show(counts.confirmed)} />
                {simulation && (
                  <DashboardKpi
                    label={t('recommendationCoverage_simulated')}
                    value={show(counts.simulated)}
                  />
                )}
                <DashboardKpi label={t('recommendations')} value={show(records?.length)} />
              </dl>
            </section>
          )}
          <SplitPane
            className="territorial-split"
            label={t('territoryInspector')}
            initial={63}
            max={78}
            first={
              <StudyMap
                site={study.site}
                area={study.area}
                context={study.context ?? undefined}
                roads={study.assessments}
                layer="srri"
                selected={segment?.segment_id ?? ''}
                simulated={simulation}
                choosing={false}
                onSegment={select}
                onObservation={(id) => {
                  const observation = study.observations.find((row) => row.id === id);
                  if (observation) onObservation(observation.assessment.source_analysis_id);
                }}
              />
            }
            second={
              <section className="panel">
                {mode === 'site' ? (
                  <>
                    <h2>{t('territoryDistribution')}</h2>
                    <p className="muted">{t('territoryScope')}</p>
                    <Bars
                      title={t('territoryDistribution')}
                      unit=""
                      values={[
                        {
                          label: t('recommendationCoverage_complete'),
                          value: counts.complete,
                          color: 'var(--success)',
                        },
                        {
                          label: t('recommendationCoverage_partial'),
                          value: counts.partial,
                          color: 'var(--warning)',
                        },
                        {
                          label: t('recommendationCoverage_unavailable'),
                          value: counts.unavailable,
                          color: 'var(--unavailable)',
                        },
                      ]}
                    />
                    {records && (
                      <Bars
                        title={t('polishRecommendationDistribution')}
                        unit=""
                        values={['further_study', 'inspection', 'candidate_intervention'].map(
                          (category) => ({
                            label: t('rec_' + category),
                            value: records.filter((row) => row.category === category).length,
                          }),
                        )}
                      />
                    )}
                    {missing.length > 0 && (
                      <section>
                        <h3>{t('polishMissingSegments')}</h3>
                        <table className="analytics-table">
                          <tbody>
                            {missing.slice(0, 6).map(([key, count]) => (
                              <tr key={key}>
                                <th scope="row">
                                  {t('riskIndicator_' + key, {
                                    defaultValue: t('metric_' + key, { defaultValue: key }),
                                  })}
                                </th>
                                <td>{show(count)}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </section>
                    )}
                    {study.network && (
                      <details className="territorial-road-list">
                        <summary>
                          {t('geoSegment')} · {show(segmentRoads.length)}
                        </summary>
                        <label className="studio-field">
                          {t('polishFindSegment')}
                          <input
                            type="search"
                            value={segmentFilter}
                            onChange={(event) => {
                              setSegmentFilter(event.target.value);
                              setSegmentPage(0);
                            }}
                          />
                        </label>
                        {!matchingRoads.length && <p>{t('recommendationNoMatch')}</p>}
                        {matchingRoads
                          .slice(offset * pageSize, (offset + 1) * pageSize)
                          .map((row) => (
                            <div className="lab-role" key={row.id}>
                              <Action onClick={() => select(row.id)}>
                                {(row.properties.osm_tags as Record<string, string> | undefined)
                                  ?.name ?? `OSM ${row.properties.osm_way_id}`}{' '}
                                · {row.id.slice(0, 8)}
                              </Action>
                              {segmentsById.has(row.id) &&
                                t('geoState_' + segmentsById.get(row.id)?.state)}
                            </div>
                          ))}
                        <div className="ui-toolbar">
                          <Action disabled={!offset} onClick={() => setSegmentPage(offset - 1)}>
                            {t('polishPrevious')}
                          </Action>
                          <Action
                            disabled={(offset + 1) * pageSize >= matchingRoads.length}
                            onClick={() => setSegmentPage(offset + 1)}
                          >
                            {t('polishNext')}
                          </Action>
                        </div>
                      </details>
                    )}
                    <Action onClick={() => onRecommendations(contextFor(''))}>
                      {t('recommendations')}
                    </Action>
                  </>
                ) : !segment ? (
                  <p>{t(requestedSegment ? 'territoryRemoved' : 'recommendationSelectSegment')}</p>
                ) : (
                  <>
                    <h2>{tags?.name ?? t('geoSegment')}</h2>
                    <p className="muted">
                      {segment.segment_id} · {tags?.highway ?? t('unknown')} ·{' '}
                      {show(Number(road?.properties.length_m))} m
                    </p>
                    <p>
                      {t('geoState_' + segment.state)} · {t('geoObservation')}{' '}
                      {show(observations?.length)}
                    </p>
                    <ScenarioInterval
                      title="SRRI"
                      bounds={segment.srri_bounds}
                      scale={100}
                      unit=""
                    />
                    <ScenarioInterval title="DQI" bounds={segment.dqi_bounds} scale={100} unit="" />
                    <p>
                      {t('analyticsEligible')} · {show(segment.eligible_seconds)} s
                    </p>
                    <p>
                      {t('riskMissing')} ·{' '}
                      {segment.missing_indicators
                        .map((key) =>
                          t('riskIndicator_' + key, {
                            defaultValue: t('metric_' + key, { defaultValue: key }),
                          }),
                        )
                        .join(', ') || t('dashboardNoMissing')}
                    </p>
                    {segment.reasons.map((key) => (
                      <p key={key}>{t('geoReason_' + key, { defaultValue: key })}</p>
                    ))}
                    {Object.entries(segment.pooled).map(([key, row]) => (
                      <p key={key}>
                        {t('riskIndicator_' + key, {
                          defaultValue: t('metric_' + key, { defaultValue: key }),
                        })}{' '}
                        · {show(row.value)} {row.unit} · {show(row.numerator)} /{' '}
                        {show(row.denominator)}
                      </p>
                    ))}
                    {observations?.map((row) => (
                      <p key={row.id}>
                        <Action onClick={() => onObservation(row.assessment.source_analysis_id)}>
                          {row.reference}
                        </Action>{' '}
                        {t('geoMethod_' + row.method)}
                      </p>
                    ))}
                    <div className="ui-toolbar">
                      <Action onClick={() => onMap(contextFor(segment.segment_id))}>
                        {t('geoMap')}
                      </Action>
                      <Action onClick={() => onRecommendations(contextFor(segment.segment_id))}>
                        {t('recommendations')} ·{' '}
                        {show(
                          records?.filter((row) => row.segment_id === segment.segment_id).length,
                        )}
                      </Action>
                    </div>
                  </>
                )}
              </section>
            }
          />
        </>
      )}
    </section>
  );
}
