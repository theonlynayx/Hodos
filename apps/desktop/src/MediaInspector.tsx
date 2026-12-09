import { regionalLocale } from './preferences';
import { useEffect, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Action, Badge } from './Foundation';
import { isVideoMedia, MediaMetadata, useMediaPreview, type MediaDetails } from './MediaThumbnail';
import { sceneLabel, type ProjectMedia, type SegmentContext } from './ProjectWorkspace';
import { ViewTabs } from './WorkspaceUI';
import { StudyOverviewMap, type OverviewGeography } from './StudyOverviewMap';
import { readEngine } from './engine';
import type { AnalysisJob } from './analysis-types';

export type MediaAnalysisTarget = 'studio' | 'analytics' | 'risk';

function documentedSource(value: string) {
  const parts = value.split(' | ');
  if (parts.length !== 7 || !parts[2].startsWith('https://') || !parts[3].startsWith('https://'))
    return;
  return {
    name: parts[0],
    author: parts[1],
    source: parts[2],
    license: parts[3],
    terms: parts[5],
    transformations: parts[6],
  };
}

export function MediaInspector({
  item,
  details,
  analyses,
  onStudio,
  onReview,
  onMap,
  recovery,
  editSource,
}: {
  item: ProjectMedia;
  details?: MediaDetails;
  analyses: AnalysisJob[];
  onStudio: () => void;
  onReview?: (id: string, target: MediaAnalysisTarget) => void;
  onMap: (context?: SegmentContext) => void;
  recovery: ReactNode;
  editSource: ReactNode;
}) {
  const { t, i18n } = useTranslation();
  const [view, setView] = useState<'info' | 'location' | 'analyses' | 'provenance'>('info');
  const preview = useMediaPreview(item);
  const [selected, setSelected] = useState('');
  const association =
    item.associations.find((value) => value.id === selected) ?? item.associations[0];
  const site = association?.site;
  const snapshot = association?.snapshot;
  const [map, setMap] = useState<{
    site: string;
    snapshot?: string | null;
    result: OverviewGeography;
  }>();
  useEffect(() => {
    if (view !== 'location' || !site) return;
    const controller = new AbortController();
    void readEngine()
      .then((engine) =>
        engine?.geography<OverviewGeography>(
          `sites/${site}${snapshot ? `?snapshot=${snapshot}` : ''}`,
          controller.signal,
        ),
      )
      .then((result) => {
        if (result && !controller.signal.aborted) setMap({ site, snapshot, result });
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, [site, snapshot, view]);
  const source = documentedSource(item.source);
  const missing = t('analyticsUnavailable');
  const format = new Intl.NumberFormat(regionalLocale(i18n.language), { maximumFractionDigits: 5 });
  return (
    <section className="panel media-library-preview" data-library-media-inspector>
      <div className="panel-heading">
        <h2 className="ui-file-name" title={item.name}>
          {item.name}
        </h2>
        <Badge tone={item.state === 'verified' ? 'success' : 'warning'}>
          {t('media_' + item.state)}
        </Badge>
      </div>
      {preview &&
        (isVideoMedia(item) ? (
          <video src={preview} controls preload="metadata" />
        ) : (
          <img src={preview} alt={item.name} />
        ))}
      <ViewTabs
        tabs={(['info', 'location', 'analyses', 'provenance'] as const).map((value) => ({
          value,
          label: t('libraryMediaTab_' + value),
        }))}
        value={view}
        onChange={setView}
        label={t('studioPreview')}
        panel="library-media-panel"
      />
      <div
        id="library-media-panel"
        role="tabpanel"
        aria-labelledby={`library-media-panel-${view}`}
        data-media-inspector={view}
      >
        {view === 'info' && (
          <>
            <dl className="media-metadata">
              <div>
                <dt>{t('mediaKind')}</dt>
                <dd>{t(isVideoMedia(item) ? 'studio_video' : 'studio_image')}</dd>
              </div>
              <div>
                <dt>{t('mediaSize')}</dt>
                <dd>{format.format(item.size / 1_000_000)} MB</dd>
              </div>
              <div>
                <dt>{t('libraryStorage')}</dt>
                <dd>{t(item.embedded ? 'projectEmbedded' : 'projectLinked')}</dd>
              </div>
              <div>
                <dt>{t('libraryImportedAt')}</dt>
                <dd>{item.created_at ?? missing}</dd>
              </div>
            </dl>
            <MediaMetadata value={details} />
            <Action
              data-project-media-analyze
              disabled={item.state !== 'verified'}
              onClick={onStudio}
            >
              {t('studio')}
            </Action>
            {recovery}
          </>
        )}
        {view === 'location' && (
          <>
            <p>
              {t('libraryOriginalGps')} ·{' '}
              {details?.gps?.map((value) => format.format(value)).join(', ') || missing}
            </p>
            {!!item.associations.length && (
              <label className="studio-field">
                {t('geoObservation')}
                <select
                  value={association?.id ?? ''}
                  onChange={(event) => setSelected(event.target.value)}
                >
                  {item.associations.map((link) => (
                    <option key={link.id} value={link.id}>
                      {link.site_label} ·{' '}
                      {t('geoMethod_' + link.method, { defaultValue: link.method })}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {association && (
              <>
                <Badge
                  tone={
                    association.method === 'simulated'
                      ? 'simulation'
                      : association.confirmed
                        ? 'success'
                        : 'neutral'
                  }
                >
                  {t('geoMethod_' + association.method, { defaultValue: association.method })}
                </Badge>
                <p className="media-evidence-detail">
                  {t('geoSegment')} · {association.segments.join(', ') || missing}
                </p>
                {map && map.site === site && map.snapshot === snapshot && (
                  <StudyOverviewMap data={map.result} selected={association.segments[0]} />
                )}
              </>
            )}
            <Action
              onClick={() =>
                onMap(
                  association?.site
                    ? {
                        site: association.site,
                        snapshot: association.snapshot ?? '',
                        segment: association.segments[0] ?? '',
                        observation: association.id,
                      }
                    : undefined,
                )
              }
            >
              {t('map')}
            </Action>
          </>
        )}
        {view === 'analyses' && (
          <>
            {!analyses.length && <p>{t('libraryNoActivity')}</p>}
            <ul className="project-list">
              {[...analyses].reverse().map((job) => (
                <li key={job.id}>
                  <div>
                    <strong>{sceneLabel(job, i18n.language)}</strong>
                    <p>
                      {job.configuration.task} ·{' '}
                      {t('labState_' + job.status, { defaultValue: job.status })} · {job.model.id}
                    </p>
                    <div className="ui-toolbar">
                      {onReview &&
                        (['studio', 'analytics', 'risk'] as const).map((target) => (
                          <Action
                            variant="ghost"
                            key={target}
                            disabled={
                              !job.result_available ||
                              (target !== 'studio' && job.configuration.task !== 'scene')
                            }
                            onClick={() => onReview(job.id, target)}
                          >
                            {t(target)}
                          </Action>
                        ))}
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          </>
        )}
        {view === 'provenance' && (
          <>
            {source ? (
              <dl className="media-metadata media-evidence-detail">
                <div>
                  <dt>{t('projectMediaSource')}</dt>
                  <dd>{source.source}</dd>
                </div>
                <div>
                  <dt>{t('libraryAttribution')}</dt>
                  <dd>
                    {source.name} · {source.author}
                  </dd>
                </div>
                <div>
                  <dt>{t('libraryLicense')}</dt>
                  <dd>{source.license}</dd>
                </div>
                <div>
                  <dt>{t('libraryTerms')}</dt>
                  <dd>{source.terms}</dd>
                </div>
                <div>
                  <dt>{t('libraryTransformations')}</dt>
                  <dd>{source.transformations}</dd>
                </div>
              </dl>
            ) : (
              <p className="media-evidence-detail">{item.source || t('mediaProvenanceMissing')}</p>
            )}
            <p className="project-hash">
              SHA-256 · <code>{item.sha256}</code>
            </p>
            <p className="project-hash">{item.location || missing}</p>
            {editSource}
          </>
        )}
      </div>
    </section>
  );
}
