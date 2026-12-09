import { regionalLocale } from './preferences';
import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { Badge } from './Foundation';
import type { AnalysisResult } from './analysis-types';

const colors: Record<string, string> = {
  person: '#20e1d0',
  car: '#f5bf43',
  bicycle: '#a58af5',
  bus: '#83bdf4',
  truck: '#81d5ad',
  motorcycle: '#ff8190',
};

export function studioClassColor(label: string) {
  return colors[label] ?? '#9db6c3';
}

export function summarizeStudio(result: AnalysisResult) {
  const classes = new Map<string, number>();
  let fresh = 0;
  let reused = 0;
  for (const frame of result.frames) {
    for (const item of frame.detections)
      classes.set(item.label, (classes.get(item.label) ?? 0) + 1);
    if (frame.scene?.semantic.status === 'current' || (!frame.scene && frame.semantic)) fresh++;
    if (frame.scene?.semantic.status === 'aged') reused++;
  }
  const elapsed = (Date.parse(result.completed_at) - Date.parse(result.started_at)) / 1000;
  const counting = result.tracking?.counting_enabled ? result.tracking : null;
  return {
    classes: [...classes].sort((first, second) => second[1] - first[1]),
    detections: [...classes.values()].reduce((sum, count) => sum + count, 0),
    elapsed: Number.isFinite(elapsed) && elapsed >= 0 ? elapsed : null,
    fresh,
    reused,
    directions: counting
      ? Object.entries(counting.passage_counts).flatMap(([line, directions]) =>
          Object.entries(directions).map(([direction, classes]) => ({
            line,
            direction,
            count: Object.values(classes).reduce((sum, count) => sum + count, 0),
          })),
        )
      : null,
    zones:
      counting && result.configuration?.tracking?.regions.length
        ? counting.events.filter(({ kind }) => kind !== 'crossing').length
        : null,
  };
}

export function StudioSummary({
  result,
  compact = false,
  objectCoverage = null,
}: {
  result: AnalysisResult;
  compact?: boolean;
  objectCoverage?: number | null;
}) {
  const { t, i18n } = useTranslation();
  const number = new Intl.NumberFormat(regionalLocale(i18n.language), { maximumFractionDigits: 2 });
  const value = (count: number | null) =>
    count === null ? t('analyticsUnavailable') : number.format(count);
  const summary = useMemo(() => summarizeStudio(result), [result]);
  const detectionCount = result.configuration?.task === 'semantic' ? null : summary.detections;
  if (compact)
    return (
      <ul className="studio-kpis" aria-label={t('studioClassTotals')}>
        <li>
          <strong>{value(detectionCount)}</strong>
          <span>{t('studioDetectionTotal')}</span>
        </li>
        {summary.classes.map(([label, count]) => (
          <li key={label} style={{ borderBlockStartColor: studioClassColor(label) }}>
            <strong>{value(count)}</strong>
            <span>{t(`class_${label}`, { defaultValue: label })}</span>
          </li>
        ))}
      </ul>
    );
  const video = result.configuration?.kind === 'video';
  const experimental = Object.values(result.scene?.models ?? { main: result.model }).some(
    (model) => model && model.lifecycle !== 'production_approved',
  );
  const semantic = Boolean(result.scene || result.semantic_taxonomy);
  return (
    <section data-studio-summary>
      {experimental && <Badge tone="experimental">{t('dsExperimental')}</Badge>}
      <dl className="studio-result-metrics">
        <div>
          <dt>{t('coverage_sampled_frames')}</dt>
          <dd>{value(result.frames.length)}</dd>
        </div>
        <div>
          <dt>{t('studioDetectionTotal')}</dt>
          <dd>{value(detectionCount)}</dd>
        </div>
        <div>
          <dt>{t('studioProcessingDuration')}</dt>
          <dd>{summary.elapsed === null ? value(null) : `${value(summary.elapsed)} s`}</dd>
        </div>
        <div>
          <dt>{t('studioDevice')}</dt>
          <dd>{result.configuration?.device?.toUpperCase() ?? value(null)}</dd>
        </div>
        {video && (
          <>
            {result.scene && (
              <div>
                <dt>{t('coverage_objects_seconds')}</dt>
                <dd>{value(objectCoverage)}</dd>
              </div>
            )}
            <div>
              <dt>{t('studioSampleCoverage')}</dt>
              <dd>
                {value(result.frames.length)} / {value(result.decoded_frames ?? null)}
              </dd>
            </div>
            <div>
              <dt>{t('studioTrackTotal')}</dt>
              <dd>{value(result.tracking?.tracks.length ?? null)}</dd>
            </div>
            <div>
              <dt>{t('studioPassages')}</dt>
              <dd>{value(summary.directions?.reduce((sum, row) => sum + row.count, 0) ?? null)}</dd>
            </div>
            <div>
              <dt>{t('studioZoneTotal')}</dt>
              <dd>{value(summary.zones)}</dd>
            </div>
          </>
        )}
        {semantic && (
          <div>
            <dt>{t('coverage_fresh_masks')}</dt>
            <dd>{value(summary.fresh)}</dd>
          </div>
        )}
        {semantic && video && (
          <div>
            <dt>{t('coverage_reused_masks')}</dt>
            <dd>{value(summary.reused)}</dd>
          </div>
        )}
      </dl>
      {summary.directions?.length ? (
        <details>
          <summary>{t('studioPassages')}</summary>
          <ul>
            {summary.directions.map(({ line, direction, count }) => (
              <li key={`${line}/${direction}`}>
                {line} · {t(`studioDirection_${direction}`, { defaultValue: direction })} ·{' '}
                {value(count)}
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </section>
  );
}
