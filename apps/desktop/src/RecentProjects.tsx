import { invoke } from '@tauri-apps/api/core';
import { useMemo, useState } from 'react';
import { FolderOpen, Pin, Search } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { body, projectError, projectRequest, type ProjectState } from './ProjectWorkspace';
import { WorkspaceNotice } from './WorkspaceUI';

type Recent = ProjectState['recent'][number];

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
  const [sort, setSort] = useState<'recent' | 'name'>('recent');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const date = useMemo(
    () => new Intl.DateTimeFormat(i18n.language, { dateStyle: 'medium', timeStyle: 'short' }),
    [i18n.language],
  );
  const matches = rows
    .filter(({ name, path }) =>
      `${name} ${path}`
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
              {item.pinned ? <Pin size={16} /> : <FolderOpen size={16} />}
              <span>
                <strong>{item.name}</strong>
                <small title={item.path}>{item.path}</small>
              </span>
            </button>
            <span className="recent-date">
              <small>{t('recentOpened')}</small>
              {onDate(item.opened_at)}
            </span>
            <span className="recent-state">
              {t(
                item.path === active
                  ? 'recentActive'
                  : item.available
                    ? 'recentAvailable'
                    : 'recentMissing',
              )}
            </span>
            <details className="recent-menu">
              <summary>{t('recentActions')}</summary>
              <p>
                {t('recentModified')} · {onDate(item.modified_at)}
              </p>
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

  const pinned = matches.filter((item) => item.available && item.pinned);
  const recent = matches.filter((item) => item.available && !item.pinned);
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
      {missing.length > 0 && (
        <details className="recent-unavailable">
          <summary>{t('recentUnavailable', { count: missing.length })}</summary>
          {list(missing)}
        </details>
      )}
    </section>
  );
}
