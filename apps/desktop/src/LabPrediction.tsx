import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Action } from './Foundation';
import { readEngine } from './engine';
import { projectRequest, type ProjectMedia, type ProjectState } from './ProjectWorkspace';
import { isVideoMedia, useMediaPreview } from './MediaThumbnail';
import type { AnalysisResult } from './analysis-types';

export function LabPrediction({
  project,
  onStudio,
}: {
  project: ProjectState['current'];
  onStudio: (id: string) => void;
}) {
  const { t } = useTranslation();
  const [media, setMedia] = useState<ProjectMedia>();
  const [result, setResult] = useState<AnalysisResult>();
  const [overlay, setOverlay] = useState(true);
  const preview = useMediaPreview(media);
  useEffect(() => {
    if (!project || project.kind === 'synthetic') return;
    const controller = new AbortController();
    const signal = controller.signal;
    void (async () => {
      const assets = await projectRequest<ProjectMedia[]>('current/media', signal);
      const byId = new Map(
        assets
          .filter(
            (row) =>
              row.state === 'verified' &&
              !isVideoMedia(row) &&
              /creativecommons\.org\/(licenses|publicdomain)\//i.test(row.source),
          )
          .map((row) => [row.id, row]),
      );
      const job = project.analyses.find(
        (row) => row.result_available && row.media_id && byId.has(row.media_id),
      );
      if (!job?.media_id || signal.aborted) return;
      const engine = await readEngine();
      const result = await engine?.analysisResult(job.id, signal);
      const asset = byId.get(job.media_id);
      if (!signal.aborted && result?.source?.sha256 === asset?.sha256 && result?.frames.length) {
        setMedia(asset);
        setResult(result);
      }
    })().catch(() => undefined);
    return () => controller.abort();
  }, [project]);
  const frame = result?.frames[0];
  return (
    <section className="panel lab-prediction" data-lab-prediction>
      <h2>{t('labPrediction')}</h2>
      {preview && media && frame && result ? (
        <>
          <svg viewBox={`0 0 ${frame.width} ${frame.height}`} role="img" aria-label={media.name}>
            <image href={preview} width={frame.width} height={frame.height} />
            {overlay &&
              frame.detections.map(({ box }, index) => (
                <rect
                  key={index}
                  x={box.x1}
                  y={box.y1}
                  width={box.x2 - box.x1}
                  height={box.y2 - box.y1}
                  fill="none"
                  stroke="#20e7d2"
                  strokeWidth={2}
                  vectorEffect="non-scaling-stroke"
                />
              ))}
          </svg>
          <p>
            {media.name} · {t('labQualitative')}
          </p>
          {frame.detections.length > 0 && (
            <label className="studio-check">
              <input
                type="checkbox"
                checked={overlay}
                onChange={(event) => setOverlay(event.target.checked)}
              />
              {t('labSavedOverlay')}
            </label>
          )}
          <Action onClick={() => onStudio(result.id)}>{t('studio')}</Action>
          <details>
            <summary>{t('labProvenance')}</summary>
            <p>{media.source}</p>
          </details>
        </>
      ) : (
        <p>{t('analyticsUnavailable')}</p>
      )}
    </section>
  );
}
