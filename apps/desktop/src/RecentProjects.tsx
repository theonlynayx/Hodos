import { regionalLocale } from './preferences';
import { invoke } from '@tauri-apps/api/core';
import { useEffect, useMemo, useRef, useState } from 'react';
import { FolderOpen, Pin, Search } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { body, projectError, projectRequest, type ProjectState } from './ProjectWorkspace';
import { WorkspaceNotice } from './WorkspaceUI';
import { Badge } from './Foundation';
import { readDefaults } from './preferences';

type Recent = ProjectState['recent'][number];

export function RecentCover({ path }: { path: string }) {
  const node = useRef<HTMLSpanElement>(null);
  const [visible, setVisible] = useState(false);
  const [image, setImage] = useState<string>();
  useEffect(() => {
    if (!node.current || visible) return;
    if (typeof IntersectionObserver !== 'function') return;
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting)) setVisible(true);
    });
    observer.observe(node.current);
    return () => observer.disconnect();
  }, [visible]);
  useEffect(() => {
    if (!visible) return;
    const controller = new AbortController();
    let url: string | undefined;
    void projectRequest<Blob>('recent/thumbnail', controller.signal, body({ path }), 'blob')
      .then((blob) => {
        if (controller.signal.aborted) return;
        url = URL.createObjectURL(blob);
        setImage(url);
      })
      .catch(() => undefined);
    return () => {
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [path, visible]);
  return (
    <span className="recent-cover" ref={node}>
      {image ? <img src={image} alt="" /> : <FolderOpen size={19} aria-hidden="true" />}
    </span>
  );
}

export function RecentProjects({
  rows,
  active,
  onOpen,
  onUpdate,
}: {
  rows: Recent[];
  active?: string;
  onOpen: (path: string) => Promise<void>;
  onUpdate: (state: ProjectState) => void;
}) {
  const { t, i18n } = useTranslation();
  const [query, setQuery] = useState('');
  const [sort, setSort] = useState<'recent' | 'name'>(() => readDefaults().recentSort);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const date = useMemo(
    () =>
      new Intl.DateTimeFormat(regionalLocale(i18n.language), {
        dateStyle: 'medium',
        timeStyle: 'short',
      }),
    [i18n.language],
  );
  const matches = rows
    .filter(({ name, path, description }) =>
      `${name} ${description ?? ''} ${path}`
        .toLocaleLowerCase(i18n.language)
        .includes(query.trim().toLocaleLowerCase(i18n.language)),
    )
    .sort((a, b) =>
      sort === 'name'
        ? a.name.localeCompare(b.name, i18n.language)
        : b.opened_at.localeCompare(a.opened_at),
    );

  async function action(action: string, value: object) {
    setBusy(true);
    setError('');
    try {
      onUpdate(
        await projectRequest<ProjectState>(
          `recent/${action}`,
          AbortSignal.timeout(15000),
          body(value),
        ),
      );
    } catch (failure) {
      setError(projectError(failure));
    } finally {
      setBusy(false);
    }
  }

  function onDate(value?: string | null) {
    const time = Date.parse(value ?? '');
    return Number.isFinite(time) ? date.format(time) : t('analyticsUnavailable');
  }

  function list(items: Recent[]) {
    return (
      <ul className="recent-list">
        {items.map((item) => (
          <li key={item.path} className="recent-item">
            <button
              type="button"
              className="recent-open"
              disabled={!item.available || busy}
              onClick={() => {
                void (async () => {
                  setBusy(true);
                  try {
                    await onOpen(item.path);
                  } finally {
                    setBusy(false);
                  }
                })();
              }}
            >
              {item.available ? <RecentCover path={item.path} /> : <FolderOpen size={16} />}
              <span className="recent-project-details">
                <strong>{item.name}</strong>
                {item.description && <small title={item.description}>{item.description}</small>}
                <small className="recent-metrics">
                  {item.pinned && <Pin size={12} aria-label={t('recentPinned')} />}
                  {item.overview &&
                    t('libraryAnalyzedAssets', {
                      complete: item.overview.analyzed_media ?? 0,
                      total: item.overview.media,
                    })}
                </small>
              </span>
            </button>
            <span className="recent-date">
              <small>{t('recentOpened')}</small>
              {onDate(item.opened_at)}
            </span>
            <span className="recent-state">
              {item.kind && item.kind !== 'research' && (
                <Badge
                  tone={
                    item.kind === 'simulation' || item.kind === 'synthetic' ? 'simulation' : 'info'
                  }
                >
                  {t('projectKind_' + item.kind)}
                </Badge>
              )}
              {item.path === active && <Badge tone="success">{t('recentActive')}</Badge>}
              {!item.available && t('recentMissing')}
            </span>
            <details className="recent-menu">
              <summary>{t('recentActions')}</summary>
              <p>
                {t('recentModified')} · {onDate(item.modified_at)}
              </p>
              <p className="recent-techpath">{item.path}</p>
              {item.available && (
                <button
                  type="button"
                  className="geo-action"
                  disabled={busy}
                  onClick={() => {
                    setError('');
                    void invoke('show_project_folder', { path: item.path }).catch(
                      (error: unknown) =>
                        setError(typeof error === 'string' ? error : 'project_picker_failed'),
                    );
                  }}
                >
                  {t('recentShowFolder')}
                </button>
              )}

              <button
                type="button"
                className="geo-action"
                disabled={busy}
                onClick={() => void action('pin', { path: item.path, pinned: !item.pinned })}
              >
                {t(item.pinned ? 'recentUnpin' : 'recentPin')}
              </button>
              <button
                type="button"
                className="geo-action"
                disabled={busy}
                onClick={() => void action('remove', { path: item.path })}
              >
                {t('recentRemove')}
              </button>
            </details>
          </li>
        ))}
      </ul>
    );
  }

  const pinned = matches.filter(
    (item) => item.available && item.pinned && item.kind !== 'synthetic',
  );
  const recent = matches.filter(
    (item) => item.available && !item.pinned && item.kind !== 'synthetic',
  );
  const synthetic = matches.filter((item) => item.available && item.kind === 'synthetic');
  const missing = matches.filter((item) => !item.available);
  return (
    <section className="panel" data-project-recent>
      <div className="panel-heading">
        <h2>{t('projectRecent')}</h2>
      </div>
      <div className="recent-toolbar">
        <label className="recent-search">
          <Search size={16} />
          <input
            type="search"
            value={query}
            aria-label={t('recentSearch')}
            placeholder={t('recentSearch')}
            onChange={(event) => setQuery(event.target.value)}
          />
        </label>
        <select
          aria-label={t('recentSort')}
          value={sort}
          onChange={(event) => setSort(event.target.value === 'name' ? 'name' : 'recent')}
        >
          <option value="recent">{t('recentNewest')}</option>
          <option value="name">{t('projectName')}</option>
        </select>
        <button
          className="geo-action"
          type="button"
          disabled={busy || !rows.some(({ pinned }) => !pinned)}
          onClick={() => void action('clear', {})}
        >
          {t('recentClear')}
        </button>
      </div>
      {error && (
        <WorkspaceNotice error>{t(error, { defaultValue: t('request_failed') })}</WorkspaceNotice>
      )}
      {pinned.length > 0 && (
        <>
          <h3>{t('recentPinned')}</h3>
          {list(pinned)}
        </>
      )}
      {recent.length > 0 && list(recent)}
      {!pinned.length && !recent.length && <p className="muted">{t('recentEmpty')}</p>}
      {synthetic.length > 0 && (
        <details className="recent-unavailable">
          <summary>{t('libraryVerificationProjects')}</summary>
          {list(synthetic)}
        </details>
      )}
      {missing.length > 0 && (
        <details className="recent-unavailable">
          <summary>{t('recentUnavailable', { count: missing.length })}</summary>
          {list(missing)}
        </details>
      )}
    </section>
  );
}
