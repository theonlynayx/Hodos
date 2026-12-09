import { regionalLocale } from './preferences';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { DashboardKpi } from './AnalysisDashboard';
import { Action, Badge } from './Foundation';
import { StudyOverviewMap } from './StudyOverviewMap';
import {
  projectRequest,
  sceneLabel,
  type ProjectState,
  type SegmentContext,
} from './ProjectWorkspace';
import { readEngine } from './engine';
import type { GeographicStudy } from './SpatialWorkspace';

type Current = NonNullable<ProjectState['current']>;
type Activity = {
  id: string;
  category: string;
  label: string | null;
  at: string | null;
  analysis: string | null;
};

export function ProjectActivity({
  project,
  limit = 120,
  onResult,
}: {
  project: Current;
  limit?: number;
  onResult: (id: string) => void;
}) {
  const { t, i18n } = useTranslation();
  const [result, setResult] = useState<Activity[]>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    void projectRequest<Activity[]>('current/activity', controller.signal)
      .then((events) => {
        if (!controller.signal.aborted) setResult(events);
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [project.id]);
  const jobs = new Map(project.analyses.map((job) => [job.id, job]));
  const format = new Intl.DateTimeFormat(regionalLocale(i18n.language), {
    dateStyle: 'medium',
    timeStyle: 'short',
  });
  return (
    <section className="panel recorded-activity" data-library-activity>
      <h2>{t('libraryActivity')}</h2>
      {!result && (
        <p role={failed ? 'alert' : 'status'}>{t(failed ? 'request_failed' : 'geoLoading')}</p>
      )}
      {result?.length === 0 && <p>{t('libraryNoActivity')}</p>}
      {!!result?.length && (
        <ul className="project-list" data-project-history>
          {result.slice(0, limit).map((event) => {
            const job = event.analysis ? jobs.get(event.analysis) : undefined;
            const timestamp = Date.parse(event.at ?? '');
            return (
              <li key={event.category + event.id}>
                <div>
                  <strong>{t('libraryEvent_' + event.category)}</strong>
                  {job && event.category === 'analysis' && (
                    <small> · {t('labState_' + job.status, { defaultValue: job.status })}</small>
                  )}
                  {event.category !== 'analysis' && event.label && <div>{event.label}</div>}
                  {job && (
                    <Action variant="ghost" onClick={() => onResult(job.id)}>
                      {sceneLabel(job, i18n.language)}
                    </Action>
                  )}
                </div>
                {Number.isFinite(timestamp) && (
                  <time dateTime={event.at!}>{format.format(timestamp)}</time>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

export function ProjectDashboard({
  project,
  mode,
  onMap,
  onResult,
  onWorkspace,
}: {
  project: Current;
  mode: 'overview' | 'sites';
  onMap: (context?: SegmentContext) => void;
  onResult: (id: string) => void;
  onWorkspace?: (workspace: 'media' | 'studio' | 'risk' | 'recommendations') => void;
}) {
  const { t, i18n } = useTranslation();
  const [picked, setPicked] = useState('');
  const [result, setResult] = useState<GeographicStudy>();
  const site = picked || project.sites[0]?.id;
  const study = result?.site.id === site ? result : undefined;
  useEffect(() => {
    if (!site) return;
    const controller = new AbortController();
    void readEngine()
      .then((engine) => engine?.geography<GeographicStudy>(`sites/${site}`, controller.signal))
      .then((data) => {
        if (!controller.signal.aborted) setResult(data);
      })
      .catch(() => {
        if (!controller.signal.aborted) setResult(undefined);
      });
    return () => controller.abort();
  }, [site]);
  const openMap = () =>
    onMap(site ? { site, snapshot: study?.network?.id ?? '', segment: '' } : undefined);
  const number = new Intl.NumberFormat(regionalLocale(i18n.language));
  const show = (value?: number) =>
    value === undefined ? t('analyticsUnavailable') : number.format(value);
  const completed = project.analyses.filter((job) => job.status === 'completed').length;
  const summary = project.overview;
  const confirmed = study?.segments.filter((row) => row.observations.length).length;
  const placed = study?.segments.filter((row) => row.simulated_observations?.length).length;
  const partial = study?.segments.filter((row) => row.state === 'partial').length;
  const unavailableDqi = study?.segments.filter((row) => row.dqi_bounds == null).length;
  const alerts = [
    [project.sites.length === 0, 'polishNoStudy', undefined, openMap],
    [!!study?.segments.length && confirmed === 0, 'polishNoConfirmed', undefined, openMap],
    [
      summary?.media !== undefined &&
        summary.analyzed_media !== undefined &&
        summary.media > summary.analyzed_media,
      'polishUnanalyzed',
      (summary?.media ?? 0) - (summary?.analyzed_media ?? 0),
      () => onWorkspace?.('media'),
    ],
    [Boolean(partial), 'polishPartialRoads', partial, () => onWorkspace?.('risk')],
    [Boolean(unavailableDqi), 'polishMissingDqi', unavailableDqi, () => onWorkspace?.('risk')],
  ] as const;
  const links = [
    ['projectSites', project.sites.length, openMap],
    ['media', summary?.media, () => onWorkspace?.('media')],
    ['studio', completed, () => onWorkspace?.('studio')],
    ['risk', summary?.evaluations, () => onWorkspace?.('risk')],
    ['geoObservation', study ? (confirmed ?? 0) + (placed ?? 0) : undefined, openMap],
    ['recommendations', summary?.recommendations, () => onWorkspace?.('recommendations')],
  ] as const;
  if (mode === 'sites')
    return (
      <section className="panel project-study-detail" data-library-study-sites>
        <h2>{t('projectSites')}</h2>
        {!!project.sites.length && (
          <label className="studio-field">
            {t('geoSite')}
            <select value={site} onChange={(event) => setPicked(event.target.value)}>
              {project.sites.map((row) => (
                <option key={row.id} value={row.id}>
                  {row.label}
                </option>
              ))}
            </select>
          </label>
        )}
        {study && (
          <>
            <StudyOverviewMap data={study} />
            <p>
              {study.site.radius_m} m · {study.site.metric_crs} · {study.site.source}
            </p>
            <p>
              {t('recommendationCoverage_total')} · {show(study.segments.length)}
            </p>
          </>
        )}
        <Action onClick={openMap}>{t('map')}</Action>
      </section>
    );
  return (
    <div className="project-dashboard" data-library-project-overview>
      <section className="panel project-overview">
        <div className="panel-heading">
          <div>
            <h2>{project.metadata.name}</h2>
            <Badge>{t('projectKind_' + (project.kind ?? 'research'))}</Badge>
            {project.metadata.description && <p>{project.metadata.description}</p>}
          </div>
          <Action onClick={openMap}>{t('map')}</Action>
        </div>
        {study && <StudyOverviewMap data={study} />}
      </section>
      <section className="panel project-coverage-card">
        <h2>{t('libraryProjectCoverage')}</h2>
        <dl className="dashboard-kpis">
          <DashboardKpi label={t('media')} value={show(summary?.media)} />
          <DashboardKpi label={t('projectCompleted')} value={show(completed)} />
          <DashboardKpi
            label={t('libraryDistinctAnalyzed')}
            value={
              summary?.analyzed_media === undefined
                ? t('analyticsUnavailable')
                : `${show(summary.analyzed_media)} / ${show(summary.media)}`
            }
          />
          <DashboardKpi label={t('risk')} value={show(summary?.evaluations)} />
          <DashboardKpi label={t('recommendations')} value={show(summary?.recommendations)} />
          <DashboardKpi
            label={t('recommendationCoverage_total')}
            value={show(study?.segments.length)}
          />
          <DashboardKpi label={t('territoryConfirmed')} value={show(confirmed)} />
          {project.kind === 'simulation' && (
            <DashboardKpi label={t('recommendationCoverage_simulated')} value={show(placed)} />
          )}
        </dl>
        {!!study?.segments.length && (
          <div className="project-observation-meter">
            <label>
              {t('territoryConfirmed')} · {show(confirmed)} / {show(study.segments.length)}
              <meter min={0} max={study.segments.length} value={confirmed ?? 0} />
            </label>
            {project.kind === 'simulation' && (
              <label>
                {t('recommendationCoverage_simulated')} · {show(placed)} /{' '}
                {show(study.segments.length)}
                <meter min={0} max={study.segments.length} value={placed ?? 0} />
              </label>
            )}
          </div>
        )}
      </section>
      <section className="panel project-progression">
        <h2>{t('libraryStudyProgression')}</h2>
        <ol data-library-progression>
          {links.map(([title, count, navigate]) => (
            <li key={title} data-has-evidence={Boolean(count)}>
              <Action onClick={navigate}>{t(title)}</Action>
              <small>{show(count)}</small>
            </li>
          ))}
        </ol>
      </section>
      {alerts.some(([show]) => show) && (
        <section className="panel project-next-actions">
          <h2>{t('polishNextActions')}</h2>
          <ul>
            {alerts
              .filter(([show]) => show)
              .map(([, label, count, follow]) => (
                <li key={label}>
                  <Action onClick={follow}>
                    {t(label)}
                    {count === undefined ? '' : ' · ' + show(count)}
                  </Action>
                </li>
              ))}
          </ul>
        </section>
      )}
      <ProjectActivity project={project} limit={5} onResult={onResult} />
    </div>
  );
}
