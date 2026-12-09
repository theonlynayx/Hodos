import { regionalLocale } from './preferences';
import type { KeyboardEvent } from 'react';
import { useEffect, useRef, useState, type FormEvent, type MouseEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { body, download, projectRequest, type ProjectMedia } from './ProjectWorkspace';

type Point = [number, number];
type Region = { x1: number; y1: number; x2: number; y2: number };
type Task = 'surface' | 'passage';
type Line = { id: string; start: Point; end: Point };
type Panel = {
  id: string;
  title: string;
  media_id: string;
  media: { width: number; height: number; fps: number | null };
  reviewer: string;
  annotators: [string, string];
  origin: string;
  task: Task;
  split: string;
  start: number;
  end: number;
  frames: number[];
  line: Line | null;
  submitted_count: number;
  sealed_at: string | null;
};
type Preset = Pick<Panel, 'id' | 'title' | 'split' | 'task'>;
type Mark = {
  frame: number;
  state: string;
  visibility: string;
  comment: string;
  mark:
    | { task: 'surface'; label: string; region: Region }
    | {
        task: 'passage';
        direction: string;
        road_user: string;
        object_key: string | null;
        line_id: string;
      };
};
type Revision = { id: string; revision: number; observation: Mark };
type Comparison = { id: string; first: Revision | null; second: Revision | null; agrees: boolean };
type Work = {
  records?: Revision[];
  submitted?: boolean;
  items?: Comparison[];
  agreements?: Record<string, number | null | object>;
  resolutions?: Record<string, { choose: string; reason: string }>;
};

const base = 'current/annotations';
const states = ['certain', 'uncertain', 'unknown', 'unobservable'];
const surfaces = ['sidewalk', 'road', 'other', 'boundary', 'unknown'];
const directions = ['negative_to_positive', 'positive_to_negative', 'unknown'];
const users = ['person', 'bicycle', 'motorcycle', 'car', 'bus', 'truck', 'unknown'];

function Choices({
  name,
  values,
  selected,
  onChange,
}: {
  name: string;
  values: string[];
  selected?: string;
  onChange?: (value: string) => void;
}) {
  const { t } = useTranslation();
  return (
    <select
      name={name}
      data-annotation-field={name}
      value={selected}
      onChange={onChange ? (event) => onChange(event.target.value) : undefined}
    >
      {values.map((key) => (
        <option key={key} value={key}>
          {t(`annotation_${key}`)}
        </option>
      ))}
    </select>
  );
}

function useProjectBlob(path: string | null) {
  const [entry, setEntry] = useState<{ path: string; url: string } | null>(null);
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    let url: string | undefined;
    void projectRequest<Blob>(path, controller.signal, undefined, 'blob')
      .then((file) => {
        if (controller.signal.aborted) return;
        url = URL.createObjectURL(file);
        setEntry({ path, url });
      })
      .catch(() => {
        if (!controller.signal.aborted) setEntry({ path, url: '' });
      });
    return () => {
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [path]);
  return entry?.path === path ? entry?.url : undefined;
}

function CreatePanel({
  media,
  presets,
  busy,
  save,
}: {
  media: ProjectMedia[];
  presets: Preset[];
  busy: boolean;
  save: (input: object, preset: boolean) => Promise<void>;
}) {
  const { t } = useTranslation();
  const [preset, setPreset] = useState(presets[0]?.id ?? '');
  const [task, setTask] = useState<Task>('surface');
  function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const read = (key: string) => String(data.get(key) ?? '');
    const roles = { annotators: [read('a'), read('b')], reviewer: read('reviewer') };
    if (preset) {
      void save({ preset_id: preset, ...roles }, true);
      return;
    }
    void save(
      {
        ...roles,
        media_id: read('media'),
        title: read('title'),
        task,
        split: read('split'),
        origin: data.has('fixture') ? 'synthetic_fixture' : 'independent_human',
        start: Number(read('start')),
        end: Number(read('end')),
        stationary: data.has('stationary'),
        line:
          task === 'passage'
            ? {
                id: 'central',
                start: [Number(read('x1')), Number(read('y1'))],
                end: [Number(read('x2')), Number(read('y2'))],
              }
            : null,
        provenance: {
          creator: read('creator'),
          license: read('license'),
          source_url: read('url'),
          redistribution: read('rights'),
          acquisition_date: read('date'),
          camera_group: read('camera'),
          sequence_group: read('sequence'),
          geographic_description: read('place'),
        },
      },
      false,
    );
  }
  return (
    <details data-annotation-create>
      <summary>{t('annotationCreate')}</summary>
      <form className="annotation-fields" onSubmit={create}>
        {presets.length > 0 && (
          <label>
            {t('annotationPreset')}
            <select
              data-annotation-field="preset"
              value={preset}
              onChange={(e) => setPreset(e.target.value)}
            >
              <option value="">{t('annotationCustom')}</option>
              {presets.map((row) => (
                <option value={row.id} key={row.id}>
                  {row.title} · {t(`annotation_${row.split}`)} · {t(`annotation_${row.task}`)}
                </option>
              ))}
            </select>
          </label>
        )}
        <label>
          {t('annotationFirst')}
          <input name="a" required pattern="[A-Za-z0-9][A-Za-z0-9_\x2D]{0,39}" maxLength={40} />
        </label>
        <label>
          {t('annotationSecond')}
          <input name="b" required pattern="[A-Za-z0-9][A-Za-z0-9_\x2D]{0,39}" maxLength={40} />
        </label>
        <label>
          {t('annotationReviewer')}
          <input
            name="reviewer"
            required
            pattern="[A-Za-z0-9][A-Za-z0-9_\x2D]{0,39}"
            maxLength={40}
          />
        </label>
        {!preset && (
          <>
            <label>
              {t('annotationMedia')}
              <select name="media" required>
                <option value="">—</option>
                {media
                  .filter((row) => row.state === 'verified')
                  .map((row) => (
                    <option value={row.id} key={row.id}>
                      {row.name}
                    </option>
                  ))}
              </select>
            </label>
            <label>
              {t('annotationTitle')}
              <input name="title" required maxLength={100} />
            </label>
            <label>
              {t('annotationSplit')}
              <Choices name="split" values={['pilot', 'development', 'confirmation']} />
            </label>
            <label>
              {t('annotationTask')}
              <Choices
                name="task"
                values={['surface', 'passage']}
                selected={task}
                onChange={(value) => setTask(value === 'passage' ? 'passage' : 'surface')}
              />
            </label>
            <label>
              {t('annotationStart')}
              <input type="number" name="start" defaultValue={0} min={0} max={17999} required />
            </label>
            <label>
              {t('annotationEnd')}
              <input type="number" name="end" defaultValue={0} min={0} max={17999} required />
            </label>
            <label>
              {t('annotationSource')}
              <input type="url" name="url" required />
            </label>
            <label>
              {t('annotationCreator')}
              <input name="creator" required maxLength={160} />
            </label>
            <label>
              {t('annotationLicense')}
              <input name="license" required maxLength={200} />
            </label>
            <label>
              {t('annotationRights')}
              <input name="rights" required maxLength={500} />
            </label>
            <label>
              {t('annotationAcquired')}
              <input type="date" name="date" required />
            </label>
            <label>
              {t('annotationCamera')}
              <input name="camera" required maxLength={40} />
            </label>
            <label>
              {t('annotationSequence')}
              <input name="sequence" required maxLength={40} />
            </label>
            <label>
              {t('annotationPlace')}
              <input name="place" maxLength={200} />
            </label>
            {task === 'passage' && (
              <>
                <label>
                  <input type="checkbox" name="stationary" required /> {t('annotationFixed')}
                </label>
                <fieldset className="annotation-fields">
                  <legend>{t('annotationLine')}</legend>
                  {(
                    [
                      ['x1', 0.5],
                      ['y1', 0.4],
                      ['x2', 0.5],
                      ['y2', 0.99],
                    ] as const
                  ).map(([axis, value]) => (
                    <label key={axis}>
                      {axis}
                      <input
                        type="number"
                        name={axis}
                        min={0}
                        max={1}
                        step="any"
                        defaultValue={value}
                        required
                      />
                    </label>
                  ))}
                </fieldset>
              </>
            )}
            <label>
              <input type="checkbox" name="fixture" /> {t('annotation_synthetic_fixture')}
            </label>
          </>
        )}
        <button data-annotation-action="create" className="studio-action" disabled={busy}>
          {t('annotationCreate')}
        </button>
      </form>
    </details>
  );
}

function AnnotationPanel({
  panel,
  busy,
  update,
  fail,
}: {
  panel: Panel;
  busy: boolean;
  update: (action: string, input: object) => Promise<boolean>;
  fail: (value: boolean) => void;
}) {
  const { t, i18n } = useTranslation();
  const [actor, setActor] = useState('');
  const [frame, setFrame] = useState(panel.start);
  const [work, setWork] = useState<Work | null>(null);
  const [refresh, setRefresh] = useState(0);
  const [draft, setDraft] = useState<Region | null>(null);
  const [first, setFirst] = useState<Point | null>(null);
  const [cursor, setCursor] = useState<Point | null>(null);
  const [corner, setCorner] = useState<'first' | 'second' | null>(null);
  const keyboardPoint: Point = cursor ?? [0.5, 0.5];
  const [editing, setEditing] = useState<Revision | null>(null);
  const [caseId, setCase] = useState('');
  const [inspected, setInspected] = useState(false);
  const [state, setState] = useState('certain');
  const [label, setLabel] = useState('sidewalk');
  const [form, setForm] = useState(0);
  const [player, setPlayer] = useState(false);
  const video = useRef<HTMLVideoElement>(null);
  const isReviewer = actor === panel.reviewer;
  const canDraw = !!work && !isReviewer && !work.submitted && panel.task === 'surface';
  const path = `${base}/${panel.id}`;
  const frameUrl = useProjectBlob(actor ? `${path}/frame/${frame}` : null);
  const mediaUrl = useProjectBlob(
    player && actor && panel.media.fps ? `current/media/${panel.media_id}/content` : null,
  );
  const frames = panel.task === 'surface' ? panel.frames : null;
  const number = new Intl.NumberFormat(regionalLocale(i18n.language), { maximumFractionDigits: 3 });

  useEffect(() => {
    if (!actor || (isReviewer && panel.submitted_count < 2)) return;
    const controller = new AbortController();
    void projectRequest<Work>(`${path}/work?actor=${encodeURIComponent(actor)}`, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setWork(data);
      })
      .catch(() => {
        if (!controller.signal.aborted) fail(true);
      });
    return () => controller.abort();
  }, [actor, isReviewer, panel.submitted_count, path, refresh, fail]);

  function clear() {
    setDraft(null);
    setFirst(null);
    setCursor(null);
    setCorner(null);
    setEditing(null);
    setState('certain');
    setLabel('sidewalk');
    setForm((value) => value + 1);
  }

  function move(value: number) {
    setFrame(value);
    setFirst(null);
    setCursor(null);
    setCorner(null);
    if (!editing) setDraft(null);
  }

  function markRegion(event: MouseEvent<HTMLButtonElement>) {
    if (!frameUrl || !canDraw) return;
    if (!event.detail && corner) return;
    const rect = event.currentTarget.getBoundingClientRect();
    if (event.detail) {
      setCursor(null);
      setCorner(null);
    }
    placeCorner(
      event.detail
        ? [(event.clientX - rect.left) / rect.width, (event.clientY - rect.top) / rect.height]
        : keyboardPoint,
    );
  }

  function handleGeometryKey(event: KeyboardEvent<HTMLButtonElement>) {
    if (!canDraw || !frameUrl) return;
    if (event.key === 'Escape') {
      event.preventDefault();
      clear();
      return;
    }
    if (draft && (event.key === '1' || event.key === '2')) {
      event.preventDefault();
      const second = event.key === '2';
      setCorner(second ? 'second' : 'first');
      setCursor(second ? [draft.x2, draft.y2] : [draft.x1, draft.y1]);
      return;
    }
    const direction = {
      ArrowLeft: [-1, 0],
      ArrowRight: [1, 0],
      ArrowUp: [0, -1],
      ArrowDown: [0, 1],
    }[event.key];
    if (!direction) return;
    event.preventDefault();
    const increment = event.shiftKey ? 0.05 : 0.01;
    const limit = (value: number) => Math.min(1, Math.max(0, value));
    const point: Point = [
      limit(keyboardPoint[0] + direction[0] * increment),
      limit(keyboardPoint[1] + direction[1] * increment),
    ];
    if (draft && corner) {
      if (corner === 'first') {
        point[0] = Math.max(0, Math.min(point[0], draft.x2 - 0.0001));
        point[1] = Math.max(0, Math.min(point[1], draft.y2 - 0.0001));
        setDraft({ ...draft, x1: point[0], y1: point[1] });
      } else {
        point[0] = Math.min(1, Math.max(point[0], draft.x1 + 0.0001));
        point[1] = Math.min(1, Math.max(point[1], draft.y1 + 0.0001));
        setDraft({ ...draft, x2: point[0], y2: point[1] });
      }
    }
    setCursor(point);
  }

  function placeCorner(point: Point) {
    if (!first) {
      setFirst(point);
      return;
    }
    setDraft({
      x1: Math.min(first[0], point[0]),
      y1: Math.min(first[1], point[1]),
      x2: Math.max(first[0], point[0]),
      y2: Math.max(first[1], point[1]),
    });
    setFirst(null);
  }

  async function perform(action: string, value: object) {
    if (await update(action, value)) {
      setRefresh((old) => old + 1);
      if (action === 'mark') clear();
    }
  }

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const read = (key: string) => String(data.get(key) ?? '');
    const mark =
      panel.task === 'surface'
        ? { task: 'surface', label, region: draft }
        : {
            task: 'passage',
            line_id: panel.line?.id,
            direction: read('direction'),
            road_user: read('road_user'),
            object_key: read('object_key') || null,
          };
    void perform('mark', {
      annotator: actor,
      frame,
      state,
      visibility: state === 'unobservable' ? state : read('visibility'),
      comment: read('comment'),
      mark,
      annotation_id: editing?.id ?? null,
      previous_revision: editing?.revision ?? null,
    });
  }

  async function getExport(format: 'json' | 'csv') {
    try {
      const data = await projectRequest<Blob>(
        `${path}/export?actor=${encodeURIComponent(actor)}&format=${format}`,
        new AbortController().signal,
        undefined,
        'blob',
      );
      download(data, `annotation-${panel.id}.${format}`);
    } catch {
      fail(true);
    }
  }

  function selectedMark(record: Revision) {
    clear();
    move(record.observation.frame);
    setEditing(record);
    setState(record.observation.state);
    if (record.observation.mark.task === 'surface') {
      setDraft(record.observation.mark.region);
      setLabel(record.observation.mark.label);
    }
  }

  function describe(record: Revision | null) {
    if (!record) return t('annotationNoMatch');
    const item = record.observation;
    const labelId = item.mark.task === 'surface' ? item.mark.label : item.mark.road_user;
    return [
      number.format(item.frame),
      t(`annotation_${labelId}`),
      item.mark.task === 'passage' ? t(`annotation_${item.mark.direction}`) : '',
      t(`annotation_${item.state}`),
      t(`annotation_${item.visibility}`),
      item.comment,
    ]
      .filter(Boolean)
      .join(' · ');
  }

  const step = frames?.indexOf(frame) ?? frame;
  const low = frames ? 0 : panel.start;
  const high = frames ? frames.length - 1 : panel.end;
  const activeCase = work?.items?.find((row) => row.id === caseId);
  const regions = [
    draft,
    ...[activeCase?.first, activeCase?.second].map((record) =>
      record?.observation.frame === frame && record.observation.mark.task === 'surface'
        ? record.observation.mark.region
        : null,
    ),
  ];
  return (
    <>
      <div className="annotation-toolbar">
        <strong>
          {t(`annotation_${panel.task}`)} · {t(`annotation_${panel.origin}`)}
        </strong>
        <label>
          {t('annotationActor')}
          <select
            data-annotation-field="actor"
            value={actor}
            onChange={(event) => {
              setActor(event.target.value);
              setWork(null);
              setInspected(false);
              setCase('');
              clear();
              fail(false);
            }}
          >
            <option value="">—</option>
            {[...panel.annotators, panel.reviewer].map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </label>
      </div>
      {actor && (
        <div className="annotation-grid">
          <div>
            <p className="muted">{t('annotationBlind')}</p>
            {canDraw && (
              <p className="muted" id="annotation-keyboard-help">
                {t('annotationKeyboard')}
              </p>
            )}
            <div className="annotation-toolbar">
              <button
                type="button"
                data-annotation-action="previous"
                disabled={step <= low}
                onClick={() => move(frames?.[step - 1] ?? frame - 1)}
              >
                {t('annotationPrevious')}
              </button>
              <label>
                {t(frames ? 'annotationSample' : 'annotationFrame')}{' '}
                <input
                  type="number"
                  data-annotation-field="frame"
                  min={low}
                  max={high}
                  value={step}
                  onChange={(e) => {
                    const index = Number(e.target.value);
                    if (e.target.value && Number.isInteger(index) && index >= low && index <= high)
                      move(frames?.[index] ?? index);
                  }}
                />
              </label>
              <button
                type="button"
                data-annotation-action="next"
                disabled={step >= high}
                onClick={() => move(frames?.[step + 1] ?? frame + 1)}
              >
                {t('annotationNext')}
              </button>
              <span>
                {t('annotationTimestamp', {
                  frame: number.format(frame),
                  time: number.format(panel.media.fps ? frame / panel.media.fps : 0),
                })}
              </span>
            </div>
            {frameUrl === '' && <p role="alert">{t('annotationFrameUnavailable')}</p>}
            {frameUrl && (
              <button
                type="button"
                className="annotation-canvas"
                aria-label={t('annotationMarkContact')}
                aria-describedby={canDraw ? 'annotation-keyboard-help' : undefined}
                onClick={markRegion}
                onKeyDown={handleGeometryKey}
                data-annotation-frame-image
              >
                <img src={frameUrl} alt={t('annotationSourceFrame')} />
                <svg viewBox="0 0 1 1" preserveAspectRatio="none" aria-hidden="true">
                  {panel.line && (
                    <g>
                      <line
                        x1={panel.line.start[0]}
                        y1={panel.line.start[1]}
                        x2={panel.line.end[0]}
                        y2={panel.line.end[1]}
                      />
                      <circle cx={panel.line.end[0]} cy={panel.line.end[1]} r="0.012" />
                    </g>
                  )}
                  {canDraw && (
                    <circle
                      className="annotation-cursor"
                      cx={keyboardPoint[0]}
                      cy={keyboardPoint[1]}
                      r="0.012"
                    />
                  )}
                  {first && <circle cx={first[0]} cy={first[1]} r="0.008" />}
                  {regions.map(
                    (region, i) =>
                      region && (
                        <rect
                          key={i}
                          className={`annotation-region-${i}`}
                          x={region.x1}
                          y={region.y1}
                          width={region.x2 - region.x1}
                          height={region.y2 - region.y1}
                        />
                      ),
                  )}
                </svg>
              </button>
            )}
            {canDraw && (
              <p className="annotation-coordinate-status muted" role="status">
                {t(
                  corner === 'first' || (!corner && !first)
                    ? 'annotationFirstCorner'
                    : 'annotationSecondCorner',
                )}
                {' · '}
                {number.format(keyboardPoint[0])}, {number.format(keyboardPoint[1])}
              </p>
            )}
            {panel.media.fps !== null && (
              <details onToggle={(e) => setPlayer(e.currentTarget.open)}>
                <summary>{t('annotationPlayback')}</summary>
                {mediaUrl && <video src={mediaUrl} ref={video} controls preload="metadata" />}
                {panel.task === 'passage' && (
                  <button
                    type="button"
                    onClick={() => {
                      if (!video.current || !panel.media.fps) return;
                      move(
                        Math.min(
                          panel.end,
                          Math.max(
                            panel.start,
                            Math.round(video.current.currentTime * panel.media.fps),
                          ),
                        ),
                      );
                    }}
                  >
                    {t('annotationUsePlaybackTime')}
                  </button>
                )}
              </details>
            )}
          </div>
          <div>
            {isReviewer && panel.submitted_count < 2 && (
              <p role="status">{t('annotationWaiting')}</p>
            )}
            {!isReviewer && work && !work.submitted && (
              <form onSubmit={save} className="annotation-fields" key={form}>
                {panel.task === 'surface' ? (
                  <>
                    <p>{t('annotationContactHelp')}</p>
                    <label>
                      {t('annotationLabel')}
                      <Choices
                        name="surface"
                        values={surfaces}
                        selected={label}
                        onChange={setLabel}
                      />
                    </label>
                    <details>
                      <summary>{t('annotationCoordinates')}</summary>
                      <div className="annotation-fields">
                        {(['x1', 'y1', 'x2', 'y2'] as const).map((axis) => (
                          <label key={axis}>
                            {axis}
                            <input
                              type="number"
                              min={0}
                              max={1}
                              step="any"
                              value={draft?.[axis] ?? 0}
                              onChange={(e) =>
                                setDraft({
                                  ...{ x1: 0, y1: 0, x2: 0, y2: 0 },
                                  ...draft,
                                  [axis]: Number(e.target.value),
                                })
                              }
                            />
                          </label>
                        ))}
                      </div>
                    </details>
                  </>
                ) : (
                  <>
                    <label>
                      {t('annotationDirection')}
                      <select
                        name="direction"
                        data-annotation-field="direction"
                        defaultValue={
                          editing?.observation.mark.task === 'passage'
                            ? editing.observation.mark.direction
                            : directions[0]
                        }
                      >
                        {directions.map((entry) => (
                          <option key={entry} value={entry}>
                            {t(`annotation_${entry}`)}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label>
                      {t('annotationRoadUser')}
                      <select
                        name="road_user"
                        data-annotation-field="road_user"
                        defaultValue={
                          editing?.observation.mark.task === 'passage'
                            ? editing.observation.mark.road_user
                            : users[0]
                        }
                      >
                        {users.map((entry) => (
                          <option key={entry} value={entry}>
                            {t(`annotation_${entry}`)}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label>
                      {t('annotationObjectKey')}
                      <input
                        name="object_key"
                        maxLength={40}
                        defaultValue={
                          editing?.observation.mark.task === 'passage'
                            ? (editing.observation.mark.object_key ?? '')
                            : ''
                        }
                      />
                    </label>
                  </>
                )}
                <label>
                  {t('annotationCertainty')}
                  <Choices
                    name="state"
                    values={states}
                    selected={state}
                    onChange={(value) => {
                      setState(value);
                      if (value === 'unobservable' || value === 'unknown') setLabel('unknown');
                    }}
                  />
                </label>
                <label>
                  {t('annotationVisibility')}
                  <select
                    name="visibility"
                    disabled={state === 'unobservable'}
                    defaultValue={
                      editing?.observation.visibility === 'partial' ? 'partial' : 'visible'
                    }
                  >
                    <option value="visible">{t('annotation_visible')}</option>
                    <option value="partial">{t('annotation_partial')}</option>
                  </select>
                </label>
                <label>
                  {t('annotationComment')}
                  <textarea
                    name="comment"
                    maxLength={500}
                    defaultValue={editing?.observation.comment}
                  />
                </label>
                <button
                  className="studio-action"
                  data-annotation-action="save"
                  disabled={
                    busy ||
                    !frameUrl ||
                    (panel.task === 'surface' &&
                      (!draft || draft.x1 >= draft.x2 || draft.y1 >= draft.y2))
                  }
                >
                  {t(editing ? 'annotationSaveRevision' : 'annotationSave')}
                </button>
                {(editing || draft || first) && (
                  <button type="button" onClick={clear}>
                    {t('annotationCancelEdit')}
                  </button>
                )}
              </form>
            )}
            {work?.records && (
              <div>
                {work.records.map((record) => (
                  <p key={record.id}>
                    <button
                      type="button"
                      data-annotation-record
                      onClick={() => selectedMark(record)}
                    >
                      {describe(record)}
                    </button>
                  </p>
                ))}
                {!work.submitted && (
                  <>
                    <label>
                      <input
                        type="checkbox"
                        data-annotation-field="inspected"
                        checked={inspected}
                        onChange={(event) => setInspected(event.target.checked)}
                      />{' '}
                      {t('annotationInspected')}
                    </label>
                    <button
                      type="button"
                      data-annotation-action="submit"
                      className="studio-action"
                      disabled={busy || !inspected}
                      onClick={() => void perform('submit', { actor, inspected: true })}
                    >
                      {t('annotationSubmit')}
                    </button>
                  </>
                )}
              </div>
            )}
            {work?.items && (
              <>
                <dl className="annotation-scores">
                  {Object.entries(work.agreements ?? {}).map(([key, value]) =>
                    typeof value !== 'object' || value === null ? (
                      <div key={key}>
                        <dt>{t(`annotation_metric_${key}`)}</dt>
                        <dd>{value === null ? '—' : number.format(value)}</dd>
                      </div>
                    ) : null,
                  )}
                </dl>
                {work.items.map((row) => (
                  <details
                    key={row.id}
                    className="annotation-case"
                    data-annotation-case
                    onToggle={(event) => {
                      if (event.currentTarget.open) {
                        setCase(row.id);
                        const target = row.first ?? row.second;
                        if (target) move(target.observation.frame);
                      }
                    }}
                  >
                    <summary>
                      {t(row.agrees ? 'annotationAgreement' : 'annotationDisagreement')}
                      {work.resolutions?.[row.id] ? ` · ${t('annotationResolved')}` : ''}
                    </summary>
                    <p>
                      {t('annotationFirst')} — {describe(row.first)}
                    </p>
                    <p>
                      {t('annotationSecond')} — {describe(row.second)}
                    </p>
                    {work.resolutions?.[row.id] && (
                      <p>
                        {t(`annotation_${work.resolutions[row.id].choose}`)} ·{' '}
                        {work.resolutions[row.id].reason}
                      </p>
                    )}
                    {!panel.sealed_at && (
                      <form
                        className="annotation-fields"
                        onSubmit={(event) => {
                          event.preventDefault();
                          const data = new FormData(event.currentTarget);
                          void perform('resolve', {
                            reviewer: actor,
                            item: row.id,
                            choose: String(data.get('choose')),
                            reason: String(data.get('reason')),
                          });
                        }}
                      >
                        <label>
                          {t('annotationDecision')}
                          <Choices
                            name="choose"
                            values={[
                              ...(row.first ? ['first'] : []),
                              ...(row.second ? ['second'] : []),
                              'exclude',
                            ]}
                          />
                        </label>
                        <label>
                          {t('annotationReason')}
                          <input name="reason" maxLength={500} required />
                        </label>
                        <button data-annotation-action="resolve" disabled={busy}>
                          {t('annotationResolve')}
                        </button>
                      </form>
                    )}
                  </details>
                ))}
                {!panel.sealed_at && (
                  <button
                    type="button"
                    className="studio-action"
                    data-annotation-action="seal"
                    disabled={busy || work.items.some((item) => !work.resolutions?.[item.id])}
                    onClick={() => void perform('seal', { actor })}
                  >
                    {t('annotationSeal')}
                  </button>
                )}
              </>
            )}
            {(work?.submitted || (isReviewer && panel.sealed_at)) && (
              <div className="annotation-toolbar">
                {(['json', 'csv'] as const).map((format) => (
                  <button
                    type="button"
                    data-annotation-export={format}
                    key={format}
                    onClick={() => void getExport(format)}
                  >
                    {t('annotationExport', { format: format.toUpperCase() })}
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </>
  );
}

export function AnnotationWorkspace({ projectId }: { projectId: string | null }) {
  const { t } = useTranslation();
  const [panels, setPanels] = useState<Panel[]>([]);
  const [presets, setPresets] = useState<Preset[]>([]);
  const [media, setMedia] = useState<ProjectMedia[]>([]);
  const [panelId, setPanelId] = useState('');
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    if (!projectId) return;
    const controller = new AbortController();
    void Promise.all([
      projectRequest<Panel[]>(base, controller.signal),
      projectRequest<Preset[]>(`${base}/catalog`, controller.signal),
      projectRequest<ProjectMedia[]>('current/media', controller.signal),
    ])
      .then(([items, catalog, sources]) => {
        if (controller.signal.aborted) return;
        setPanels(items);
        setPresets(catalog);
        setMedia(sources);
        setPanelId(items[0]?.id ?? '');
        setLoaded(true);
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [projectId]);

  async function request<T>(url: string, value: object, inspect = false) {
    const signal = new AbortController().signal;
    setBusy(true);
    setFailed(false);
    try {
      const result = await projectRequest<T>(url, signal, body(value), !inspect);
      setPanels(await projectRequest<Panel[]>(base, signal));
      return { ok: true, result };
    } catch {
      setFailed(true);
      return { ok: false };
    } finally {
      setBusy(false);
    }
  }

  const panel = panels.find(({ id }) => id === panelId);
  return (
    <section className="panel annotation-workspace" data-annotation-workspace>
      <h2>{t('annotationHeading')}</h2>
      {!projectId ? (
        <p>{t('annotationOpenProject')}</p>
      ) : (
        <>
          {failed && <p role="alert">{t('annotationFailed')}</p>}
          {loaded && (
            <CreatePanel
              key={panels.length}
              media={media}
              presets={presets}
              busy={busy}
              save={async (value, preset) => {
                const answer = await request<Panel>(
                  preset ? `${base}/catalog` : base,
                  { ...value, project_id: projectId },
                  true,
                );
                if (answer.result) setPanelId(answer.result.id);
              }}
            />
          )}
          <label>
            {t('annotationPanel')}{' '}
            <select
              data-annotation-field="panel"
              value={panelId}
              onChange={(e) => setPanelId(e.target.value)}
            >
              <option value="">—</option>
              {panels.map((item) => (
                <option value={item.id} key={item.id}>
                  {item.title} · {t(`annotation_${item.task}`)}
                </option>
              ))}
            </select>
          </label>
          {panel && (
            <AnnotationPanel
              key={panel.id}
              panel={panel}
              busy={busy}
              fail={setFailed}
              update={async (action, value) =>
                (await request(`${base}/${panel.id}/${action}`, value)).ok
              }
            />
          )}
        </>
      )}
    </section>
  );
}
