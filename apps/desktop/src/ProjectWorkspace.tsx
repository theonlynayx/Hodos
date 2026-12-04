import { useEffect, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { AnalysisRequestError, readEngine } from './engine';
import type { AnalysisJob } from './analysis-types';

export type ProjectSite = { id: string; label: string; radius_m: number };
export type ProjectState = {
  current: {
    id: string;
    path: string;
    metadata: { name: string; description: string };
    database_version: number;
    sites: ProjectSite[];
    analyses: AnalysisJob[];
  } | null;
  recent: Array<{ path: string; name: string; opened_at: string; available: boolean }>;
  warning: string | null;
};
export type ProjectMedia = {
  id: string;
  name: string;
  size: number;
  sha256: string;
  location: string | null;
  embedded: boolean;
  source: string;
  state: 'verified' | 'missing' | 'changed';
  associations: Array<{ id: string; site_label: string; segments: string[]; method: string }>;
};

export async function projectRequest<T>(
  path: string,
  signal: AbortSignal,
  options?: RequestInit,
  format: boolean | 'blob' = false,
) {
  const engine = await readEngine();
  if (!engine) throw new AnalysisRequestError('request_failed');
  return engine.project<T>(path, signal, options, format);
}

export const body = (value: object): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(value),
});

export function download(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function projectError(error: unknown) {
  return error instanceof AnalysisRequestError ? error.code : 'request_failed';
}

export function sceneLabel(job: AnalysisJob, language: string) {
  const updated = Date.parse(job.progress.updated_at ?? '');
  const time = Number.isFinite(updated)
    ? new Intl.DateTimeFormat(language, { dateStyle: 'short', timeStyle: 'short' }).format(updated)
    : '';
  return [job.media_name || job.id.slice(0, 12), time].filter(Boolean).join(' · ');
}

export type SegmentContext = { site: string; snapshot: string; segment: string };

type ProjectProps = {
  state: ProjectState | null;
  onState: (state: ProjectState) => void;
  onMap: () => void;
  onHistory: (id: string) => void;
};

export function ProjectWorkspace({ state, onState, onMap, onHistory }: ProjectProps) {
  const { t, i18n } = useTranslation();
  const current = state?.current;
  const [name, setName] = useState(current?.metadata.name ?? '');
  const [description, setDescription] = useState(current?.metadata.description ?? '');
  const [path, setPath] = useState('');
  const [archivePath, setArchivePath] = useState('');
  const [includeEmbedded, setIncludeEmbedded] = useState(false);
  const [available, setAvailable] = useState<{ sites: ProjectSite[]; analyses: AnalysisJob[] }>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');

  async function run(action: (signal: AbortSignal) => Promise<void>) {
    setBusy(true);
    setError('');
    setMessage('');
    try {
      await action(new AbortController().signal);
    } catch (error) {
      setError(projectError(error));
    } finally {
      setBusy(false);
    }
  }

  function lifecycle(route: string, payload: object = {}) {
    void run(async (signal) => {
      onState(await projectRequest<ProjectState>(`lifecycle/${route}`, signal, body(payload)));
      setMessage('projectUpdated');
    });
  }

  function save(event: FormEvent) {
    event.preventDefault();
    if (!current) return lifecycle('create', { name, description });
    void run(async (signal) => {
      onState(
        await projectRequest<ProjectState>('current/save', signal, body({ name, description })),
      );
      setMessage('projectUpdated');
    });
  }

  function archive(backup: boolean) {
    void run(async (signal) => {
      const file = await projectRequest<Blob>(
        'current/archive',
        signal,
        body({ include_embedded: includeEmbedded, backup }),
        'blob',
      );
      download(file, `hodos-${backup ? 'backup' : 'portable'}.hodos.zip`);
      setMessage(backup ? 'projectBackupSaved' : 'projectArchiveSaved');
    });
  }

  function report(format: string) {
    void run(async (signal) => {
      download(
        await projectRequest<Blob>(`current/report?format=${format}`, signal, undefined, 'blob'),
        `hodos-research.${format}`,
      );
      setMessage('projectReportSaved');
    });
  }

  function adopt(type: 'site' | 'analysis', id: string) {
    void run(async (signal) => {
      await projectRequest(`current/adopt-${type}/${id}`, signal, body({}));
      onState(await projectRequest<ProjectState>('', signal));
      setMessage('projectUpdated');
    });
  }

  useEffect(() => {
    if (!current?.id) return;
    const controller = new AbortController();
    projectRequest<typeof available>('current/available', controller.signal)
      .then(setAvailable)
      .catch(() => undefined);
    return () => controller.abort();
  }, [current?.id]);

  return (
    <div
      className="analytics-workspace project-workspace"
      data-project-state={current?.id ?? 'closed'}
    >
      {state?.warning && <p role="alert">{t(state.warning)}</p>}
      {error && (
        <p role="alert" data-project-error>
          {t(error, { defaultValue: t('request_failed') })}
        </p>
      )}
      {message && (
        <p role="status" data-project-message={message}>
          {t(message)}
        </p>
      )}
      <section className="panel">
        <h2>{t(current ? 'projectMetadata' : 'projectCreate')}</h2>
        <form className="analytics-controls" onSubmit={save}>
          <label className="studio-field">
            {t('projectName')}
            <input
              data-project-name
              maxLength={160}
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
          </label>
          <label className="studio-field">
            {t('projectDescription')}
            <input
              maxLength={2000}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </label>
          <button data-project-save type="submit" className="geo-action" disabled={busy}>
            {t(current ? 'projectSave' : 'projectCreate')}
          </button>
        </form>
        {current && (
          <>
            <p data-project-path className="muted">
              {current.path} · SQLite {current.database_version}
            </p>
            <div className="analytics-controls">
              <button
                type="button"
                className="geo-action"
                data-project-close
                onClick={() => lifecycle('close')}
                disabled={busy}
              >
                {t('projectClose')}
              </button>
              <button type="button" className="geo-action" onClick={onMap}>
                {t('map')}
              </button>
            </div>
          </>
        )}
      </section>
      <section className="panel">
        <h2>{t('projectOpen')}</h2>
        <form
          className="analytics-controls"
          onSubmit={(event) => {
            event.preventDefault();
            lifecycle('open', { path });
          }}
        >
          <label className="studio-field">
            {t('projectFilePath')}
            <input
              data-project-open-path
              value={path}
              onChange={(e) => setPath(e.target.value)}
              required
            />
          </label>
          <button data-project-open type="submit" className="geo-action" disabled={busy}>
            {t('projectOpen')}
          </button>
        </form>
        <h3>{t('projectRecent')}</h3>
        <ul className="project-list">
          {state?.recent.map((item) => (
            <li key={item.path}>
              <button
                type="button"
                className="geo-action"
                title={item.path}
                onClick={() => lifecycle('open', { path: item.path })}
                disabled={busy || !item.available}
              >
                {item.name}
              </button>
              {!item.available && <span className="muted">{t('projectRelocated')}</span>}
            </li>
          ))}
        </ul>
      </section>
      <section className="panel">
        <h2>{t('projectPortability')}</h2>
        {current && (
          <>
            <label className="studio-check">
              <input
                type="checkbox"
                checked={includeEmbedded}
                onChange={(e) => setIncludeEmbedded(e.target.checked)}
              />
              {t('projectIncludeEmbedded')}
            </label>
            <div className="analytics-controls">
              <button
                data-project-archive
                type="button"
                className="geo-action"
                onClick={() => archive(false)}
                disabled={busy}
              >
                {t('projectArchive')}
              </button>
              <button
                data-project-backup
                type="button"
                className="geo-action"
                onClick={() => archive(true)}
                disabled={busy}
              >
                {t('projectBackup')}
              </button>
              <button
                data-project-duplicate
                type="button"
                className="geo-action"
                onClick={() => lifecycle('duplicate', { include_embedded: includeEmbedded })}
                disabled={busy}
              >
                {t('projectDuplicate')}
              </button>
            </div>
          </>
        )}
        <form
          className="analytics-controls"
          onSubmit={(event) => {
            event.preventDefault();
            lifecycle('import', { path: archivePath });
          }}
        >
          <label className="studio-field">
            {t('projectArchivePath')}
            <input
              data-project-archive-path
              value={archivePath}
              onChange={(e) => setArchivePath(e.target.value)}
              required
            />
          </label>
          <button data-project-import type="submit" className="geo-action" disabled={busy}>
            {t('projectImport')}
          </button>
          <label className="studio-file">
            {t('projectBrowseArchive')}
            <input
              data-project-upload
              type="file"
              accept=".zip"
              disabled={busy}
              onChange={(event) => {
                const file = event.target.files?.[0];
                event.target.value = '';
                if (!file) return;
                void run(async (signal) => {
                  onState(
                    await projectRequest<ProjectState>('lifecycle/upload', signal, {
                      method: 'POST',
                      body: file,
                      headers: { 'Content-Type': 'application/zip' },
                    }),
                  );
                  setMessage('projectUpdated');
                });
              }}
            />
          </label>
        </form>
      </section>
      {current && (
        <section className="panel">
          <h2>{t('projectResearch')}</h2>
          <div className="analytics-controls">
            {['json', 'csv', 'md'].map((format) => (
              <button
                key={format}
                data-project-report={format}
                type="button"
                className="geo-action"
                disabled={busy}
                onClick={() => report(format)}
              >
                {t('projectExport', { format: format.toUpperCase() })}
              </button>
            ))}
          </div>
          <h3>{t('projectSites')}</h3>
          <ul>
            {current.sites.map((site) => (
              <li key={site.id}>
                {site.label} · {site.radius_m} m
              </li>
            ))}
          </ul>
          <h3>{t('projectHistory')}</h3>
          <ul className="project-list" data-project-history>
            {current.analyses.map((job) => (
              <li key={job.id}>
                <button type="button" className="geo-action" onClick={() => onHistory(job.id)}>
                  {sceneLabel(job, i18n.language)}
                </button>
                <span>{t(`labState_${job.status}`, { defaultValue: job.status })}</span>
              </li>
            ))}
          </ul>
          {available && (available.sites.length > 0 || available.analyses.length > 0) && (
            <details>
              <summary>{t('projectReuse')}</summary>
              <ul className="project-list">
                {available.sites
                  .filter((site) => !current.sites.some(({ id }) => id === site.id))
                  .map((site) => (
                    <li key={site.id}>
                      <button
                        className="geo-action"
                        type="button"
                        data-project-adopt-site={site.id}
                        disabled={busy}
                        onClick={() => adopt('site', site.id)}
                      >
                        {site.label}
                      </button>
                    </li>
                  ))}
                {available.analyses
                  .filter((job) => !current.analyses.some(({ id }) => id === job.id))
                  .map((job) => (
                    <li key={job.id}>
                      <button
                        className="geo-action"
                        type="button"
                        data-project-adopt-analysis={job.id}
                        disabled={busy}
                        onClick={() => adopt('analysis', job.id)}
                      >
                        {sceneLabel(job, i18n.language)} · {job.model.id}
                      </button>
                    </li>
                  ))}
              </ul>
            </details>
          )}
        </section>
      )}
    </div>
  );
}

export function MediaWorkspace({
  state,
  onAnalyze,
  onMap,
  onProject,
}: {
  state: ProjectState | null;
  onAnalyze: (media: ProjectMedia) => void;
  onProject: () => void;
  onMap: () => void;
}) {
  const { t } = useTranslation();
  const [items, setItems] = useState<ProjectMedia[]>([]);
  const [path, setPath] = useState('');
  const [reference, setReference] = useState('');
  const [embedded, setEmbedded] = useState(false);
  const [relink, setRelink] = useState<Record<string, string>>({});
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const current = state?.current?.id;

  useEffect(() => {
    if (!current) return;
    const controller = new AbortController();
    projectRequest<ProjectMedia[]>('current/media', controller.signal)
      .then(setItems)
      .catch((err) => {
        if (!controller.signal.aborted) setError(projectError(err));
      });
    return () => controller.abort();
  }, [current]);

  async function change(key?: string) {
    setBusy(true);
    setError('');
    setMessage('');
    const signal = new AbortController().signal;
    try {
      const result = await projectRequest<{ duplicate?: boolean }>(
        key ? `current/media/${key}/relink` : 'current/media',
        signal,
        body(key ? { path: relink[key] } : { path, embedded, reference }),
      );
      setItems(await projectRequest<ProjectMedia[]>('current/media', signal));
      setMessage(result.duplicate ? 'projectMediaDuplicate' : 'projectUpdated');
      if (!key) setPath('');
    } catch (error) {
      setError(projectError(error));
    } finally {
      setBusy(false);
    }
  }

  if (!current)
    return (
      <section className="panel">
        <p>{t('project_required')}</p>
        <button type="button" className="geo-action" onClick={onProject}>
          {t('project')}
        </button>
      </section>
    );
  return (
    <div className="analytics-workspace project-workspace">
      <section className="panel">
        <h2>{t('projectMediaImport')}</h2>
        <form
          className="analytics-controls"
          onSubmit={(event) => {
            event.preventDefault();
            void change();
          }}
        >
          <label className="studio-field">
            {t('projectMediaPath')}
            <input
              data-project-media-path
              value={path}
              onChange={(e) => setPath(e.target.value)}
              required
            />
          </label>
          <label className="studio-field">
            {t('projectMediaSource')}
            <input
              data-project-media-source
              value={reference}
              onChange={(e) => setReference(e.target.value)}
            />
          </label>
          <label className="studio-check">
            <input
              type="checkbox"
              checked={embedded}
              onChange={(e) => setEmbedded(e.target.checked)}
            />
            {t('projectMediaEmbed')}
          </label>
          <button data-project-media-import type="submit" className="geo-action" disabled={busy}>
            {t('projectMediaImport')}
          </button>
        </form>
        {error && (
          <p role="alert" data-project-error>
            {t(error, { defaultValue: t('request_failed') })}
          </p>
        )}
        {message && (
          <p role="status" data-project-message={message}>
            {t(message)}
          </p>
        )}
      </section>
      {items.map((item) => (
        <section key={item.id} className="panel" data-project-media-state={item.state}>
          <h2>{item.name}</h2>
          <p>
            {t(`media_${item.state}`)} · {t(item.embedded ? 'projectEmbedded' : 'projectLinked')} ·{' '}
            {new Intl.NumberFormat().format(item.size)} B
          </p>
          <p className="project-hash">
            <code>{item.sha256}</code>
          </p>
          <p className="muted project-hash">{item.location}</p>
          {item.source && (
            <p>
              {item.source === 'adopted_analysis'
                ? t('projectAdopted')
                : item.source === 'analysis_upload'
                  ? t('studio')
                  : item.source}
            </p>
          )}
          <div className="analytics-controls">
            <button
              type="button"
              className="geo-action"
              data-project-media-analyze
              disabled={item.state !== 'verified'}
              onClick={() => onAnalyze(item)}
            >
              {t('studio')}
            </button>
            <button type="button" className="geo-action" onClick={onMap}>
              {t('map')}
            </button>
          </div>
          {!!item.associations.length && (
            <ul>
              {item.associations.map((link) => (
                <li key={link.id}>
                  {link.site_label} · {t(`geoMethod_${link.method}`, { defaultValue: link.method })}{' '}
                  · {link.segments.join(', ')}
                </li>
              ))}
            </ul>
          )}
          <form
            className="analytics-controls"
            onSubmit={(event) => {
              event.preventDefault();
              void change(item.id);
            }}
          >
            <label className="studio-field">
              {t('projectMediaPath')}
              <input
                data-project-relink-path
                value={relink[item.id] ?? ''}
                onChange={(e) => setRelink({ ...relink, [item.id]: e.target.value })}
                required
              />
            </label>
            <button data-project-media-relink type="submit" className="geo-action" disabled={busy}>
              {t('projectMediaRelink')}
            </button>
          </form>
        </section>
      ))}
    </div>
  );
}
