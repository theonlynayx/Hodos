import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Action, Badge } from './Foundation';
import { projectRequest, type ProjectSite, type SegmentContext } from './ProjectWorkspace';
import { readEngine } from './engine';

export type EvidenceTarget = 'studio' | 'analytics' | 'map' | 'recommendations';
type Association = {
  id: string;
  method: string;
  confirmed: boolean;
  segment_ids: string[];
  snapshot_id: string | null;
  assessment: { source_analysis_id: string };
  site: ProjectSite;
};

export function RiskSourceLinks({
  job,
  sites,
  onNavigate,
}: {
  job: string;
  sites?: ProjectSite[];
  onNavigate?: (target: EvidenceTarget, id: string, segment?: SegmentContext) => void;
}) {
  const { t } = useTranslation();
  const [rows, setRows] = useState<{
    job: string;
    items: Association[];
    recommended: Set<string>;
  }>();
  useEffect(() => {
    if (!sites?.length || !job) return;
    const controller = new AbortController();
    const signal = controller.signal;
    void readEngine()
      .then(async (engine) => {
        if (!engine) return;
        const related = await Promise.allSettled(
          sites.map(async (site) => {
            const data = await engine.geography<{ observations: Omit<Association, 'site'>[] }>(
              `sites/${site.id}`,
              signal,
            );
            return data.observations
              .filter((observation) => observation.assessment.source_analysis_id === job)
              .map((observation) => ({ ...observation, site }));
          }),
        );
        const items = related.flatMap((entry) => (entry.status === 'fulfilled' ? entry.value : []));
        const recommended = new Set<string>();
        if (items.length) {
          const records = await projectRequest<
            { site_id: string; snapshot_id: string; segment_id: string }[]
          >('current/recommendations', signal).catch(() => []);
          records.forEach((record) =>
            recommended.add(`${record.site_id}/${record.snapshot_id}/${record.segment_id}`),
          );
        }
        if (!signal.aborted) setRows({ job, items, recommended });
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, [job, sites]);
  if (!onNavigate) return null;
  const current = rows?.job === job ? rows : undefined;
  return (
    <section className="panel risk-context" data-risk-context>
      <h2>{t('dashboardSourceEvidence')}</h2>
      <div className="ui-toolbar">
        <Action onClick={() => onNavigate('studio', job)}>{t('dashboardOriginalMedia')}</Action>
        <Action onClick={() => onNavigate('analytics', job)}>{t('analytics')}</Action>
        {sites && <Action onClick={() => onNavigate('map', job)}>{t('geoObservation')}</Action>}
      </div>
      {current?.items.map((association) => (
        <div
          key={association.id}
          className="risk-association"
          data-risk-association={association.method}
        >
          <strong>{association.site.label}</strong>
          <Badge
            tone={
              association.method === 'simulated'
                ? 'simulation'
                : association.confirmed
                  ? 'success'
                  : 'neutral'
            }
          >
            {t('geoMethod_' + association.method)}
          </Badge>
          {association.snapshot_id &&
            association.segment_ids.map((segment) => {
              const target = {
                site: association.site.id,
                snapshot: association.snapshot_id!,
                segment,
              };
              return (
                <div className="ui-toolbar" key={segment}>
                  <Action
                    variant="ghost"
                    title={segment}
                    onClick={() => onNavigate('map', job, target)}
                  >
                    {t('recommendationSegment')}
                  </Action>
                  {current.recommended.has(`${target.site}/${target.snapshot}/${segment}`) && (
                    <Action
                      variant="ghost"
                      onClick={() => onNavigate('recommendations', job, target)}
                    >
                      {t('recommendations')}
                    </Action>
                  )}
                </div>
              );
            })}
        </div>
      ))}
    </section>
  );
}
