import { regionalLocale } from './preferences';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import type { SceneFrame, SceneObservation, SceneResult } from './analysis-types';

export function SceneEvidence({
  frame,
  scene,
  selected,
  onSelect,
  onSeek,
}: {
  frame: SceneFrame | null | undefined;
  scene: SceneResult;
  selected: SceneObservation | undefined;
  onSelect: (id: string) => void;
  onSeek: (seconds: number) => void;
}) {
  const { t, i18n } = useTranslation();
  const [allStates, setAllStates] = useState(false);
  const format = new Intl.NumberFormat(regionalLocale(i18n.language), { maximumFractionDigits: 2 });
  const observations =
    frame?.observations.filter(
      ({ state }) => allStates || ['observed', 'uncertain', 'unknown'].includes(state),
    ) ?? [];
  return (
    <section
      className="scene-evidence"
      data-scene-evidence
      aria-labelledby="scene-evidence-heading"
    >
      <h3 id="scene-evidence-heading">{t('sceneEvidence')}</h3>
      {frame && (
        <>
          <p className="muted" data-scene-mask={frame.semantic.status}>
            {t('sceneFrame', { frame: frame.identity.index })}
            {frame.identity.seconds !== null ? ` · ${format.format(frame.identity.seconds)} s` : ''}
            {' · '}
            {t(`sceneMask_${frame.semantic.status}`, {
              seconds: format.format(frame.semantic.age_seconds ?? 0),
            })}
          </p>
          {Object.entries(frame.stages)
            .filter(([, value]) => value.status === 'failed')
            .map(([role, value]) => (
              <p className="studio-error" key={role}>
                {t('sceneStageFailed', { model: t(`sceneRole_${role}`) })} {value.code}
              </p>
            ))}
          <label className="studio-check">
            <input
              type="checkbox"
              checked={allStates}
              onChange={(event) => setAllStates(event.target.checked)}
            />
            {t('sceneAllStates')}
          </label>
          {observations.length === 0 && <p className="muted">{t('sceneNoObservations')}</p>}
          {observations.length > 0 && (
            <label className="studio-field">
              {t('sceneRelationship')}
              <select
                data-scene-observation
                value={selected?.id ?? ''}
                onChange={(event) => onSelect(event.target.value)}
              >
                <option value="">—</option>
                {observations.map((item) => (
                  <option value={item.id} key={item.id}>
                    {t(`sceneObs_${item.kind}`)} · {t(`sceneState_${item.state}`)}
                    {item.track_ids.length ? ` · #${item.track_ids.join(', #')}` : ''}
                  </option>
                ))}
              </select>
            </label>
          )}
          {selected && (
            <div className="scene-observation" data-scene-observation-detail>
              <strong>{t(`sceneObs_${selected.kind}`)}</strong>
              <p>
                {t(`sceneState_${selected.state}`)} · {t(`sceneCoverage_${selected.completeness}`)}
              </p>
              {selected.region && (
                <p>
                  {t('studioRegion')} · {selected.region}
                </p>
              )}
              {selected.surface?.label && (
                <p>
                  {t(`class_${selected.surface.label}`)} ·{' '}
                  {t('sceneSurfaceShare', {
                    percent: format.format((selected.surface.fraction ?? 0) * 100),
                  })}
                </p>
              )}
              {selected.models.length > 0 && (
                <p className="muted">
                  {selected.models
                    .map((role) => scene.models[role]?.id)
                    .filter(Boolean)
                    .join(' · ')}
                </p>
              )}
              {selected.reasons.length > 0 && (
                <p className="muted">
                  {selected.reasons.map((reason) => t(`sceneReason_${reason}`)).join(' · ')}
                </p>
              )}
            </div>
          )}
        </>
      )}
      {scene.events.length > 0 && (
        <label className="studio-field">
          {t('scenePersistence', { count: scene.events.length })}
          <select
            data-scene-event
            defaultValue=""
            onChange={(event) => {
              const row = scene.events.find((item) => item.id === Number(event.target.value));
              if (row) onSeek(row.start_seconds);
            }}
          >
            <option value="">—</option>
            {scene.events.map((item) => (
              <option key={item.id} value={item.id}>
                {t(`sceneObs_${item.kind}`)} · {format.format(item.start_seconds)}–
                {format.format(item.end_seconds)} s · {t(`sceneState_${item.state}`)}
              </option>
            ))}
          </select>
        </label>
      )}
      <details>
        <summary>{t('sceneModelsAndLimits')}</summary>
        {Object.entries(scene.models).map(([role, model]) => (
          <p className="muted" key={role} title={model.checkpoint_sha256}>
            {t(`sceneRole_${role}`)} · {model.id} · {model.version} · SHA-256{' '}
            {model.checkpoint_sha256.slice(0, 12)}
          </p>
        ))}
        <ul>
          {scene.limits.map((limit) => (
            <li key={limit}>{t(`sceneLimit_${limit}`)}</li>
          ))}
        </ul>
      </details>
    </section>
  );
}
