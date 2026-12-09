import { isVideoMedia, MediaMetadata, MediaThumbnail, useMediaPreview } from './MediaThumbnail';
import { invoke, isTauri } from '@tauri-apps/api/core';
import { getCurrentWebview } from '@tauri-apps/api/webview';
import { ViewTabs, WorkspaceEmpty } from './WorkspaceUI';
import { StudyOverviewMap, type OverviewGeography } from './StudyOverviewMap';
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { AnalysisRequestError, readEngine } from './engine';
import type { AnalysisJob } from './analysis-types';

export type ProjectSite = { id: string; label: string; radius_m: number };
export type ProjectKind = 'research' | 'benchmark' | 'simulation';
export type ProjectState = {
  current: {
    id: string;
    path: string;
    kind?: ProjectKind;
    metadata: { name: string; description: string };
    database_version: number;
    sites: ProjectSite[];
    analyses: AnalysisJob[];
    overview?: { media: number; evaluations: number; recommendations: number };
  } | null;
  recent: Array<{
    path: string;
    name: string;
    opened_at: string;
    available: boolean;
    pinned?: boolean;
    modified_at?: string | null;
  }>;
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
  analysis_states?: string[];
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

export type SegmentContext = {
  site: string;
  snapshot: string;
  segment: string;
  observation?: string;
  recommendation?: string;
};

export async function chooseProjectPaths(
  kind: 'folder' | 'manifest' | 'archive' | 'media',
  label: string,
) {
  try {
    return await invoke<string[]>('pick_project_path', { kind, label });
  } catch (error) {
    throw new AnalysisRequestError(
      error === 'project_picker_unavailable'
        ? 'project_picker_unavailable'
        : 'project_picker_failed',
    );
  }
}

export async function chooseProjectPath(kind: 'folder' | 'manifest' | 'archive', label: string) {
  return (await chooseProjectPaths(kind, label))[0] ?? null;
}

type ProjectProps = {
  state: ProjectState | null;
  onState: (state: ProjectState) => void;
  onMap: () => void;
  onHistory: (id: string) => void;
  createRequested?: boolean;
};

export function ProjectWorkspace({
  state,
  onState,
  onMap,
  onHistory,
  createRequested = false,
}: ProjectProps) {
  const { t, i18n } = useTranslation();
  const current = state?.current;
  const creating = !current || createRequested;
  const [name, setName] = useState(creating ? '' : (current?.metadata.name ?? ''));
  const [description, setDescription] = useState(
    creating ? '' : (current?.metadata.description ?? ''),
  );
  const [path, setPath] = useState('');
  const [createFolder, setCreateFolder] = useState('');
  const [kind, setKind] = useState<ProjectKind>('research');
  const [archivePath, setArchivePath] = useState('');
  const [includeEmbedded, setIncludeEmbedded] = useState(false);
  const [available, setAvailable] = useState<{ sites: ProjectSite[]; analyses: AnalysisJob[] }>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [projectView, setProjectView] = useState<'overview' | 'management'>('overview');
  const siteId = current?.sites[0]?.id;
  const [siteOverview, setSiteOverview] = useState<OverviewGeography>();

  useEffect(() => {
    if (!siteId || creating) return;
    const controller = new AbortController();
    void readEngine()
      .then((engine) => engine?.geography<OverviewGeography>(`sites/${siteId}`, controller.signal))
      .then((data) => {
        if (!controller.signal.aborted) setSiteOverview(data);
      })
      .catch(() => {
        if (!controller.signal.aborted) setSiteOverview(undefined);
      });
    return () => controller.abort();
  }, [creating, siteId]);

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

  function pick(kind: 'folder' | 'manifest' | 'archive', mode: 'create' | 'open' | 'import') {
    void run(async (signal) => {
      const selected = await chooseProjectPath(
        kind,
        t(kind === 'archive' ? 'projectBrowseArchive' : 'projectOpen'),
      );
      if (!selected) return;
      if (mode === 'create') {
        setCreateFolder(selected);
        return;
      }
      onState(
        await projectRequest<ProjectState>(`lifecycle/${mode}`, signal, body({ path: selected })),
      );
      setMessage('projectUpdated');
    });
  }

  function save(event: FormEvent) {
    event.preventDefault();
    if (creating)
      return lifecycle('create', { name, description, kind, parent: createFolder || null });
    void run(async (signal) => {
      onState(
        await projectRequest<ProjectState>('current/save', signal, body({ name, description })),
      );
      setMessage('projectUpdated');
    });
  }

  function reportToFolder(format: string) {
    void run(async (signal) => {
      const path = await chooseProjectPath('folder', t('projectReportDestination'));
      if (!path) return;
      await projectRequest('current/report-to', signal, body({ path, format }));
      setMessage('projectReportFolderSaved');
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
      className="analytics-workspace project-workspace project-dashboard"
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
      {current && !creating && (
        <div className="project-view-tabs">
          <ViewTabs
            tabs={[
              { value: 'overview', label: t('projectOverview') },
              { value: 'management', label: t('projectManagement') },
            ]}
            value={projectView}
            onChange={setProjectView}
            label={t('project')}
            panel="project-view"
          />
        </div>
      )}
      <div
        id="project-view"
        role={current && !creating ? 'tabpanel' : undefined}
        aria-labelledby={current && !creating ? `project-view-${projectView}` : undefined}
        className="project-view-content"
      >
        {current?.overview && !creating && projectView === 'overview' && (
          <section className="panel project-overview">
            <div className="panel-heading">
              <h2>{current.metadata.name}</h2>
              <button type="button" className="geo-action" onClick={onMap}>
                {t('map')}
              </button>
            </div>
            {current.metadata.description && (
              <p className="muted">{current.metadata.description}</p>
            )}
            {siteOverview && <StudyOverviewMap data={siteOverview} />}
            <dl className="analytics-metrics project-metrics">
              <div>
                <dt>{t('projectSites')}</dt>
                <dd>{current.sites.length}</dd>
              </div>
              <div>
                <dt>{t('media')}</dt>
                <dd>{current.overview.media}</dd>
              </div>
              <div>
                <dt>{t('projectCompleted')}</dt>
                <dd>{current.analyses.filter((item) => item.status === 'completed').length}</dd>
              </div>
              <div>
                <dt>{t('risk')}</dt>
                <dd>{current.overview.evaluations}</dd>
              </div>
              <div>
                <dt>{t('recommendations')}</dt>
                <dd>{current.overview.recommendations}</dd>
              </div>
            </dl>
            {current.analyses.length > 0 && (
              <div className="project-progress">
                <label htmlFor="project-analysis-progress">{t('projectAnalysisProgress')}</label>
                <strong>
                  {current.analyses.filter((job) => job.status === 'completed').length} /{' '}
                  {current.analyses.length}
                </strong>
                <progress
                  id="project-analysis-progress"
                  value={current.analyses.filter(({ status }) => status === 'completed').length}
                  max={current.analyses.length}
                />
              </div>
            )}
          </section>
        )}
        <section
          className="panel project-metadata"
          hidden={!creating && projectView !== 'management'}
        >
          <h2>{t(creating ? 'projectCreate' : 'projectMetadata')}</h2>
          <form className="analytics-controls" onSubmit={save}>
            {creating && (
              <label className="studio-field">
                {t('projectKind')}
                <select
                  value={kind}
                  onChange={(event) => setKind(event.target.value as ProjectKind)}
                >
                  {(['research', 'benchmark', 'simulation'] as const).map((mode) => (
                    <option key={mode} value={mode}>
                      {t(`projectKind_${mode}`)}
                    </option>
                  ))}
                </select>
              </label>
            )}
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
            {creating && (
              <div className="studio-field">
                <button
                  type="button"
                  className="geo-action"
                  disabled={busy}
                  onClick={() => pick('folder', 'create')}
                >
                  {t('projectChooseLocation')}
                </button>
                <small>{createFolder || t('projectDefaultLocation')}</small>
              </div>
            )}
            <button data-project-save type="submit" className="geo-action" disabled={busy}>
              {t(creating ? 'projectCreate' : 'projectSave')}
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
        <section className="panel project-open" hidden={!creating && projectView !== 'management'}>
          <h2>{t('projectOpen')}</h2>
          <div className="analytics-controls">
            <button
              type="button"
              className="geo-action"
              disabled={busy}
              onClick={() => pick('folder', 'open')}
            >
              {t('projectChooseFolder')}
            </button>
            <button
              type="button"
              className="geo-action"
              disabled={busy}
              onClick={() => pick('manifest', 'open')}
            >
              {t('projectChooseManifest')}
            </button>
          </div>
          <details>
            <summary>{t('projectManualPath')}</summary>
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
          </details>
        </section>
        <section className="panel project-files" hidden={!creating && projectView !== 'management'}>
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
          <button
            type="button"
            className="geo-action"
            disabled={busy}
            onClick={() => pick('archive', 'import')}
          >
            {t('projectBrowseArchive')}
          </button>
          <details>
            <summary>{t('projectManualPath')}</summary>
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
          </details>
        </section>
        {current && !creating && projectView === 'overview' && (
          <section className="panel project-research">
            <h2>{t('projectResearch')}</h2>
            <details>
              <summary>{t('projectExports')}</summary>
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
              <details>
                <summary>{t('projectReportDestination')}</summary>
                <div className="analytics-controls">
                  {['json', 'csv', 'md'].map((format) => (
                    <button
                      key={format}
                      type="button"
                      className="geo-action"
                      disabled={busy}
                      onClick={() => reportToFolder(format)}
                    >
                      {t('projectExport', { format: format.toUpperCase() })}
                    </button>
                  ))}
                </div>
              </details>
            </details>
            <h3>{t('projectSites')}</h3>
            <ul>
              {current.sites.map((site) => (
                <li key={site.id}>
                  {site.label} · {site.radius_m} m
                </li>
              ))}
            </ul>
            <h3>{t('projectHistory')}</h3>
            <ul className="project-list project-activity-list" data-project-history>
              {[...current.analyses].reverse().map((job) => (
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
    </div>
  );
}

export function MediaWorkspace({
  state,
  initialMedia,
  onAnalyze,
  onMap,
  onProject,
}: {
  state: ProjectState | null;
  initialMedia?: string;
  onAnalyze: (media: ProjectMedia) => void;
  onProject: () => void;
  onMap: () => void;
}) {
  const { t, i18n } = useTranslation();
  const [items, setItems] = useState<ProjectMedia[]>([]);
  const [path, setPath] = useState('');
  const [reference, setReference] = useState('');
  const [embedded, setEmbedded] = useState(false);
  const [relink, setRelink] = useState<Record<string, string>>({});
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState(initialMedia ?? '');
  const [query, setQuery] = useState('');
  const [view, setView] = useState<'grid' | 'list'>('grid');
  const [kind, setKind] = useState('all');
  const [geo, setGeo] = useState('all');
  const [analyzed, setAnalyzed] = useState('all');
  const [sort, setSort] = useState('name');
  const [selectedOnly, setSelectedOnly] = useState(false);
  const [marked, setMarked] = useState<string[]>([]);
  const [importProgress, setImportProgress] = useState<{ done: number; total: number }>();
  const [importSummary, setImportSummary] = useState<{
    imported: number;
    duplicate: number;
    failed: number;
  }>();
  const [failures, setFailures] = useState<Array<{ name: string; code: string }>>([]);
  const [dropActive, setDropActive] = useState(false);
  const importLock = useRef(false);
  const lifecycle = useRef<AbortController | null>(null);
  const active = items.find((item) => item.id === selected);
  const preview = useMediaPreview(active);
  const mediaSize = new Intl.NumberFormat(i18n.language, {
    style: 'unit',
    unit: 'megabyte',
    maximumFractionDigits: 2,
  });
  const visible = items
    .filter((item) => {
      const video = isVideoMedia(item);
      const matchingKind = kind === 'all' || (kind === 'video' ? video : !video);
      const matchingLocation =
        geo === 'all' || (geo === 'linked') === Boolean(item.associations.length);
      return (
        (!selectedOnly || marked.includes(item.id)) &&
        matchingKind &&
        matchingLocation &&
        (analyzed === 'all' ||
          (analyzed === 'completed') === !!item.analysis_states?.includes('completed')) &&
        item.name
          .toLocaleLowerCase(i18n.language)
          .includes(query.trim().toLocaleLowerCase(i18n.language))
      );
    })
    .sort((a, b) =>
      sort === 'size' ? b.size - a.size : a.name.localeCompare(b.name, i18n.language),
    );
  const current = state?.current?.id;

  useEffect(() => {
    if (!current) return;
    const controller = new AbortController();
    lifecycle.current = controller;
    projectRequest<ProjectMedia[]>('current/media', controller.signal)
      .then((rows) => {
        if (!controller.signal.aborted) {
          setItems(rows);
          setSelected((old) => old || rows[0]?.id || '');
        }
      })
      .catch((err) => {
        if (!controller.signal.aborted) setError(projectError(err));
      });
    return () => controller.abort();
  }, [current]);

  const importPaths = useCallback(
    async (paths: string[]) => {
      const signal = lifecycle.current?.signal;
      if (!paths.length || importLock.current || !signal || signal.aborted) return;
      importLock.current = true;
      setBusy(true);
      setError('');
      setMessage('');
      setImportSummary(undefined);
      setFailures([]);
      const unique = [...new Set(paths)].slice(0, 250);
      if (paths.length > 250) setError('mediaBatchLimit');
      let imported = 0;
      let duplicate = 0;
      const failed: Array<{ name: string; code: string }> = [];
      setImportProgress({ done: 0, total: unique.length });
      try {
        for (const [index, path] of unique.entries()) {
          if (signal.aborted) return;
          try {
            const result = await projectRequest<{ duplicate: boolean }>(
              'current/media',
              signal,
              body({ path, embedded, reference }),
            );
            if (result.duplicate) duplicate++;
            else imported++;
          } catch (failure) {
            failed.push({ name: path.split(/[/\\]/).at(-1) ?? path, code: projectError(failure) });
          }
          if (signal.aborted) return;
          setImportProgress({ done: index + 1, total: unique.length });
        }
        const rows = await projectRequest<ProjectMedia[]>('current/media', signal);
        if (signal.aborted) return;
        setItems(rows);
        setSelected((old) => old || rows[0]?.id || '');
        setFailures(failed);
        setImportSummary({ imported, duplicate, failed: failed.length });
      } catch (failure) {
        if (!signal.aborted) setError(projectError(failure));
      } finally {
        importLock.current = false;
        if (!signal.aborted) {
          setBusy(false);
          setImportProgress(undefined);
        }
      }
    },
    [embedded, reference],
  );

  useEffect(() => {
    if (!current || !isTauri()) return;
    let disposed = false;
    let unlisten: (() => void) | undefined;
    void getCurrentWebview()
      .onDragDropEvent(({ payload }) => {
        if (disposed) return;
        if (payload.type === 'enter') setDropActive(true);
        if (payload.type === 'drop' || payload.type === 'leave') setDropActive(false);
        if (payload.type === 'drop') void importPaths(payload.paths);
      })
      .then((stop) => {
        if (disposed) stop();
        else unlisten = stop;
      })
      .catch(() => undefined);
    return () => {
      disposed = true;
      unlisten?.();
    };
  }, [current, importPaths]);

  async function chooseMedia(folder: boolean) {
    const signal = lifecycle.current?.signal;
    if (!signal || importLock.current) return;
    try {
      if (!folder) {
        await importPaths(await chooseProjectPaths('media', t('mediaPickFiles')));
        return;
      }
      const path = await chooseProjectPath('folder', t('mediaPickFolder'));
      if (!path) return;
      const listing = await projectRequest<{ paths: string[]; bounded: boolean }>(
        'current/media/list-folder',
        signal,
        body({ path }),
      );
      await importPaths(listing.paths);
      if (listing.bounded && !signal.aborted) setError('mediaBatchLimit');
      if (!listing.paths.length && !signal.aborted) setMessage('mediaFolderEmpty');
    } catch (failure) {
      if (!signal.aborted) setError(projectError(failure));
    }
  }

  async function removeSelected() {
    const signal = lifecycle.current?.signal;
    if (!signal || signal.aborted || !marked.length || busy || importLock.current) return;
    if (!window.confirm(t('mediaRemoveConfirm', { count: marked.length }))) return;
    setBusy(true);
    setError('');
    try {
      await projectRequest('current/media/remove', signal, body({ ids: marked }));
      if (signal.aborted) return;
      setItems((rows) => rows.filter((item) => !marked.includes(item.id)));
      setSelected((id) => (marked.includes(id) ? '' : id));
      setMarked([]);
      setSelectedOnly(false);
      setMessage('mediaRemoved');
    } catch (failure) {
      if (!signal.aborted) setError(projectError(failure));
    } finally {
      if (!signal.aborted) setBusy(false);
    }
  }

  async function saveSource(item: ProjectMedia, reference: string) {
    const signal = lifecycle.current?.signal;
    if (!signal || signal.aborted || importLock.current) return;
    setBusy(true);
    setError('');
    try {
      await projectRequest(`current/media/${item.id}/source`, signal, body({ reference }));
      if (!signal.aborted) {
        setItems((rows) =>
          rows.map((row) => (row.id === item.id ? { ...row, source: reference } : row)),
        );
        setMessage('projectUpdated');
      }
    } catch (failure) {
      if (!signal.aborted) setError(projectError(failure));
    } finally {
      if (!signal.aborted) setBusy(false);
    }
  }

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
      <WorkspaceEmpty
        action={
          <button type="button" className="studio-action primary" onClick={onProject}>
            {t('project')}
          </button>
        }
      >
        {t('project_required')}
      </WorkspaceEmpty>
    );
  return (
    <div className="analytics-workspace project-workspace media-workspace">
      <section className="panel media-toolbar">
        <h2>{t('projectMediaImport')}</h2>
        <div className={`media-import-area ${dropActive ? 'media-drop-active' : ''}`}>
          <div className="analytics-controls">
            <button
              type="button"
              className="studio-action primary"
              onClick={() => void chooseMedia(false)}
              disabled={busy}
            >
              {t('mediaPickFiles')}
            </button>
            <button
              type="button"
              className="studio-action"
              onClick={() => void chooseMedia(true)}
              disabled={busy}
            >
              {t('mediaPickFolder')}
            </button>
          </div>
          <p className="muted">{t('mediaDropHint')}</p>
        </div>
        {importProgress && (
          <p role="status">
            {t('mediaImportProgress', importProgress)}
            <progress
              value={importProgress.done}
              max={importProgress.total}
              aria-label={t('projectMediaImport')}
            />
          </p>
        )}
        {importSummary && <p role="status">{t('mediaImportResult', importSummary)}</p>}
        {!!failures.length && (
          <details>
            <summary>{t('mediaImportFailures')}</summary>
            <ul>
              {failures.map(({ name, code }, index) => (
                <li key={index}>
                  {name} · {t(code, { defaultValue: t('request_failed') })}
                </li>
              ))}
            </ul>
          </details>
        )}

        <details>
          <summary>{t('projectManualPath')}</summary>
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
        </details>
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
      <div className="media-library-shell">
        <div className="panel media-library-controls">
          <label className="studio-field">
            {t('mediaSearch')}
            <input type="search" value={query} onChange={(event) => setQuery(event.target.value)} />
          </label>
          <ViewTabs
            tabs={[
              { value: 'grid', label: t('mediaGrid') },
              { value: 'list', label: t('mediaList') },
            ]}
            value={view}
            onChange={setView}
            label={t('mediaView')}
            panel="media-collection"
          />
          <label className="studio-field">
            {t('mediaKind')}
            <select value={kind} onChange={(event) => setKind(event.target.value)}>
              <option value="all">{t('mediaAll')}</option>
              <option value="image">{t('studio_image')}</option>
              <option value="video">{t('studio_video')}</option>
            </select>
          </label>
          <label className="studio-field">
            {t('map')}
            <select value={geo} onChange={(event) => setGeo(event.target.value)}>
              <option value="all">{t('mediaAll')}</option>
              <option value="linked">{t('mediaGeographic')}</option>
              <option value="unlinked">{t('mediaNonGeographic')}</option>
            </select>
          </label>
          <label className="studio-field">
            {t('studio')}
            <select value={analyzed} onChange={(event) => setAnalyzed(event.target.value)}>
              <option value="all">{t('mediaAll')}</option>
              <option value="completed">{t('labState_completed')}</option>
              <option value="pending">{t('mediaWithoutComplete')}</option>
            </select>
          </label>
          <label className="studio-check">
            <input
              type="checkbox"
              checked={selectedOnly}
              onChange={(event) => setSelectedOnly(event.target.checked)}
            />
            {t('mediaSelectedOnly', { count: marked.length })}
          </label>
          {marked.length > 0 && (
            <button
              type="button"
              className="geo-action"
              disabled={busy}
              onClick={() => void removeSelected()}
            >
              {t('mediaRemoveSelection')}
            </button>
          )}
          <label className="studio-field">
            {t('mediaSort')}
            <select value={sort} onChange={(event) => setSort(event.target.value)}>
              <option value="name">{t('mediaName')}</option>
              <option value="size">{t('mediaSize')}</option>
            </select>
          </label>
        </div>
        {active && (
          <section
            key={active.id}
            className="panel media-library-preview"
            aria-label={t('studioPreview')}
          >
            <h2>{active.name}</h2>
            {preview &&
              (isVideoMedia(active) ? (
                <video src={preview} controls preload="metadata" />
              ) : (
                <img src={preview} alt={active.name} />
              ))}
            <MediaMetadata key={active.id} item={active} />
            <details>
              <summary>{t('mediaTechDetails')}</summary>
              <p className="project-hash">
                <code>{active.sha256}</code>
              </p>
              <p className="muted project-hash">{active.location}</p>
            </details>
            <p>
              {active.source === 'adopted_analysis'
                ? t('projectAdopted')
                : active.source === 'analysis_upload'
                  ? t('studio')
                  : active.source || t('mediaProvenanceMissing')}
            </p>
            <details>
              <summary>{t('projectMediaSource')}</summary>
              <form
                onSubmit={(event) => {
                  event.preventDefault();
                  const value = new FormData(event.currentTarget).get('reference');
                  if (typeof value === 'string') void saveSource(active, value);
                }}
              >
                <label className="studio-field">
                  {t('projectMediaSource')}
                  <textarea
                    name="reference"
                    maxLength={2000}
                    defaultValue={
                      active.source === 'analysis_upload' || active.source === 'adopted_analysis'
                        ? ''
                        : active.source
                    }
                  />
                </label>
                <button type="submit" className="geo-action" disabled={busy}>
                  {t('projectSave')}
                </button>
              </form>
            </details>
            <div className="analytics-controls">
              <button
                type="button"
                className="geo-action"
                data-project-media-analyze
                disabled={active.state !== 'verified'}
                onClick={() => onAnalyze(active)}
              >
                {t('studio')}
              </button>
              {!!active.associations.length && (
                <button type="button" className="geo-action" onClick={onMap}>
                  {t('map')}
                </button>
              )}
            </div>
            {active.associations.length > 0 && (
              <ul>
                {active.associations.map((link) => (
                  <li key={link.id}>
                    {link.site_label} ·{' '}
                    {t(`geoMethod_${link.method}`, { defaultValue: link.method })}
                  </li>
                ))}
              </ul>
            )}
            <details open={active.state !== 'verified'}>
              <summary>{t('projectMediaRelink')}</summary>
              <form
                className="analytics-controls"
                onSubmit={(event) => {
                  event.preventDefault();
                  void change(active.id);
                }}
              >
                <label className="studio-field">
                  {t('projectMediaPath')}
                  <input
                    data-project-relink-path
                    value={relink[active.id] ?? ''}
                    onChange={(e) => setRelink({ ...relink, [active.id]: e.target.value })}
                    required
                  />
                </label>
                <button
                  data-project-media-relink
                  type="submit"
                  className="geo-action"
                  disabled={busy}
                >
                  {t('projectMediaRelink')}
                </button>
              </form>
            </details>
          </section>
        )}
      </div>
      {!visible.length && <WorkspaceEmpty>{t('mediaNoMatches')}</WorkspaceEmpty>}
      <div
        className={`media-library media-library-${view}`}
        id="media-collection"
        role="tabpanel"
        aria-labelledby={`media-collection-${view}`}
      >
        {visible.map((item) => (
          <section key={item.id} className="panel media-card" data-project-media-state={item.state}>
            <button
              type="button"
              className="media-select"
              aria-pressed={item.id === selected}
              onClick={() => setSelected(item.id)}
            >
              <MediaThumbnail item={item} />
              <strong title={item.name}>{item.name}</strong>
            </button>
            <label className="studio-check">
              <input
                type="checkbox"
                checked={marked.includes(item.id)}
                onChange={(event) =>
                  setMarked((ids) =>
                    event.target.checked ? [...ids, item.id] : ids.filter((id) => id !== item.id),
                  )
                }
              />
              {t('mediaSelectItem')}
            </label>
            <p>
              {t(`media_${item.state}`)} · {t(item.embedded ? 'projectEmbedded' : 'projectLinked')}{' '}
              · {mediaSize.format(item.size / 1_000_000)}
            </p>
            {item.analysis_states?.includes('completed') && (
              <small className="media-analysis-state">{t('labState_completed')}</small>
            )}
          </section>
        ))}
      </div>
    </div>
  );
}
