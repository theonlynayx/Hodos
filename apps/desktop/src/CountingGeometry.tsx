import { useTranslation } from 'react-i18next';
import type { CountingLine, CountingRegion, ScenePoint } from './analysis-types';

export interface GeometryDraft {
  kind: 'line' | 'region';
  id: string;
  points: ScenePoint[];
}

export function GeometryControls({
  lines,
  regions,
  draft,
  disabled,
  disabledReason,
  onDraft,
  onSave,
  onRemove,
}: {
  lines: CountingLine[];
  regions: CountingRegion[];
  draft: GeometryDraft | null;
  disabled: boolean;
  disabledReason: boolean;
  onDraft: (value: GeometryDraft | null) => void;
  onSave: () => void;
  onRemove: (id: string) => void;
}) {
  const { t } = useTranslation();
  function add(kind: GeometryDraft['kind']) {
    const used = new Set([...lines.map((line) => line.id), ...regions.map((area) => area.id)]);
    let number = 1;
    while (used.has(`${kind}-${number}`)) number++;
    onDraft({ kind, id: `${kind}-${number}`, points: [] });
  }
  const items = [
    ...lines.map(({ id, start, end }) => ({
      id,
      kind: 'line' as const,
      points: [start, end],
    })),
    ...regions.map(({ id, points }) => ({ id, kind: 'region' as const, points })),
  ];
  return (
    <fieldset className="studio-geometry-controls" disabled={disabled || disabledReason}>
      <legend>{t('studioGeometry')}</legend>
      <div className="studio-actions">
        <button
          type="button"
          className="studio-action"
          data-geometry-add="line"
          disabled={lines.length >= 8}
          onClick={() => add('line')}
        >
          {t('studioAddLine')}
        </button>
        <button
          type="button"
          className="studio-action"
          data-geometry-add="region"
          disabled={regions.length >= 8}
          onClick={() => add('region')}
        >
          {t('studioAddRegion')}
        </button>
      </div>
      {draft && (
        <div>
          <p className="muted">
            {t(draft.kind === 'line' ? 'studioDrawLine' : 'studioDrawRegion', {
              points: draft.points.length,
            })}
          </p>
          <div className="studio-actions">
            <button
              type="button"
              className="studio-action"
              data-geometry-save
              onClick={onSave}
              disabled={draft.points.length < (draft.kind === 'line' ? 2 : 3)}
            >
              {t('studioSaveGeometry')}
            </button>
            <button type="button" className="studio-action" onClick={() => onDraft(null)}>
              {t('studioCancel')}
            </button>
            <button
              type="button"
              className="studio-action"
              onClick={() => onDraft({ ...draft, points: [] })}
            >
              {t('studioClearGeometry')}
            </button>
          </div>
        </div>
      )}
      {items.map(({ id, kind, points }) => (
        <div className="studio-geometry-item" key={id}>
          <span>
            {t(kind === 'line' ? 'studioLine' : 'studioRegion')} · {id}
          </span>
          <button
            type="button"
            className="studio-action"
            onClick={() => onDraft({ id, kind, points })}
          >
            {t('studioEdit')}
          </button>
          <button type="button" className="studio-action" onClick={() => onRemove(id)}>
            {t('studioRemove')}
          </button>
        </div>
      ))}
    </fieldset>
  );
}
