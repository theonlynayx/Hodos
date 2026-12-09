import { useEffect, useState, type ReactNode } from 'react';
import { getVersion } from '@tauri-apps/api/app';
import { invoke, isTauri } from '@tauri-apps/api/core';
import {
  Activity,
  Archive,
  Cpu,
  FlaskConical,
  FolderOpen,
  Gauge,
  Globe,
  Info,
  Map,
  Palette,
  Shield,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Action, Badge, ConfirmAction } from './Foundation';
import { body, chooseProjectPath, projectRequest, type ProjectState } from './ProjectWorkspace';
import { GeographySettings } from './GeographySettings';
import { readEngine } from './engine';
import type { ModelChoice } from './analysis-types';
import type { EngineStatus } from './use-engine';
import {
  readDefaults,
  writeDefaults,
  defaults,
  regionalLocale,
  themes,
  languages,
  type AppDefaults,
  type Theme,
  type Language,
} from './preferences';

const sections = [
  ['general', Globe],
  ['appearance', Palette],
  ['analysis', FlaskConical],
  ['performance', Gauge],
  ['cartography', Map],
  ['storage', Archive],
  ['projects', FolderOpen],
  ['privacy', Shield],
  ['about', Info],
] as const;
type View = (typeof sections)[number][0];
const values = {
  general: ['language', 'setLocale', 'setStartup', 'setReopen'],
  appearance: ['theme', 'setDensity'],
  analysis: [
    'studioTask',
    'studioModel',
    'studioDevice',
    'studioConfidence',
    'setSampling',
    'setSemanticInterval',
  ],
  performance: ['engine', 'gpu', 'cuda', 'memory', 'logicalCpus'],
  cartography: ['geoSettingsOnline', 'geoLayer', 'setRadius', 'geoOfflineContext'],
  storage: ['media', 'labCheckpoint', 'labDatasets', 'setFreeDisk'],
  projects: ['projectChooseLocation', 'projectMediaEmbed', 'recentSort', 'projectBackup'],
  privacy: ['geoSettingsOnline'],
  about: ['version', 'labLicense', 'documentation'],
};
function Setting({ text, children }: { text: string; children: ReactNode }) {
  return (
    <label className="settings-field">
      <span>{text}</span>
      {children}
    </label>
  );
}
function Storage({ project }: { project: ProjectState['current'] }) {
  const { t, i18n } = useTranslation();
  const [stats, setStats] = useState<Record<string, number | null>>();
  const [failed, setFailed] = useState(false);
  const [attempt, refresh] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    void readEngine()
      .then((engine) => engine?.localStorageStats(controller.signal))
      .then((data) => {
        if (!controller.signal.aborted) setStats(data);
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [attempt]);
  const number = new Intl.NumberFormat(regionalLocale(i18n.language), { maximumFractionDigits: 2 });
  return (
    <section className="panel">
      <div className="panel-heading">
        <h2>{t('setCategory_storage')}</h2>
        <Action
          onClick={() => {
            setFailed(false);
            refresh(attempt + 1);
          }}
        >
          {t('retry')}
        </Action>
      </div>
      {failed && <p role="alert">{t('request_failed')}</p>}
      {!stats && !failed && <p role="status">{t('checking')}</p>}
      {stats && (
        <dl className="lab-values">
          {['free', 'total', 'checkpoint', 'project', 'dataset', 'cache'].map((key) => (
            <div key={key}>
              <dt>{t('setStorage_' + key)}</dt>
              <dd>
                {typeof stats[key + '_bytes'] === 'number'
                  ? number.format(Number(stats[key + '_bytes']) / 1024 ** 3) + ' GiB'
                  : t('analyticsUnavailable')}
              </dd>
            </div>
          ))}
          <div>
            <dt>{t('media')}</dt>
            <dd>{project?.overview?.media ?? t('analyticsUnavailable')}</dd>
          </div>
        </dl>
      )}
      {project && (
        <Action
          onClick={() => {
            void invoke('show_project_folder', { path: project.path }).catch(() => setFailed(true));
          }}
        >
          {t('recentShowFolder')}
        </Action>
      )}
    </section>
  );
}
export function SettingsWorkspace({
  language,
  theme,
  onLanguage,
  onTheme,
  diagnostics,
  engine,
  project,
  onProject,
}: {
  language: Language;
  theme: Theme;
  onLanguage: (value: Language) => void;
  onTheme: (value: Theme) => void;
  diagnostics: ReactNode;
  engine: EngineStatus;
  project: ProjectState['current'];
  onProject: () => void;
}) {
  const { t, i18n } = useTranslation();
  const [view, setView] = useState<View>('general');
  const [query, setQuery] = useState('');
  const [local, setLocal] = useState(readDefaults);
  const [models, setModels] = useState<ModelChoice[]>([]);
  const [version, setVersion] = useState('');
  const [reopen, setReopen] = useState<boolean>();
  const [failed, setFailed] = useState(false);
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    void projectRequest<{ reopen: boolean }>('startup', controller.signal)
      .then((value) => {
        if (!controller.signal.aborted) setReopen(value.reopen);
      })
      .catch(() => undefined);
    void readEngine()
      .then((engine) => engine?.detectionModels(controller.signal))
      .then((values) => {
        if (values && !controller.signal.aborted) setModels(values);
      })
      .catch(() => undefined);
    if (isTauri())
      void getVersion()
        .then((text) => {
          if (!controller.signal.aborted) setVersion(text);
        })
        .catch(() => {});
    return () => controller.abort();
  }, [engine.status]);
  function commit(value: AppDefaults) {
    writeDefaults(value);
    setLocal(value);
  }
  function edit<K extends keyof AppDefaults>(key: K, value: AppDefaults[K]) {
    commit({ ...local, [key]: value });
  }
  function analysis<K extends keyof AppDefaults['analysis']>(
    key: K,
    value: AppDefaults['analysis'][K],
  ) {
    edit('analysis', { ...local.analysis, [key]: value });
  }
  async function setAutoReopen(value: boolean) {
    setSaving(true);
    setFailed(false);
    try {
      const saved = await projectRequest<{ reopen: boolean }>(
        'startup',
        AbortSignal.timeout(6000),
        body({ reopen: value }),
      );
      setReopen(saved.reopen);
    } catch {
      setFailed(true);
    } finally {
      setSaving(false);
    }
  }
  const normalized = query.trim().toLocaleLowerCase(i18n.language);
  const found = sections.filter(([key]) =>
    [t('setCategory_' + key), ...values[key].map((name) => t(name))].some((label) =>
      label.toLocaleLowerCase(i18n.language).includes(normalized),
    ),
  );
  const active = found.some(([key]) => key === view) ? view : found[0]?.[0];
  const compatibility = models.filter((item) => item.tasks.includes(local.analysis.task));
  const selected = compatibility.find((item) => item.model.id === local.analysis.model);
  const preference = (
    key: 'confidence' | 'sampling' | 'semanticInterval',
    min: number,
    max: number,
    step: number,
    label: string,
  ) => (
    <Setting text={t(label)}>
      <input
        data-setting={key}
        type="number"
        min={min}
        max={max}
        step={step}
        value={local.analysis[key]}
        onChange={(event) => {
          const value = event.target.valueAsNumber;
          if (Number.isFinite(value) && value >= min && value <= max) analysis(key, value);
        }}
      />
    </Setting>
  );
  return (
    <div className="settings-layout laboratory-settings">
      <nav className="settings-nav" aria-label={t('settings')}>
        <input
          type="search"
          data-settings-search
          aria-label={t('searchSettings')}
          placeholder={t('searchSettings')}
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
        {found.map(([key, Icon]) => (
          <button
            type="button"
            className="panel"
            key={key}
            data-settings-category={key}
            aria-label={t('setCategory_' + key)}
            aria-describedby={
              ['appearance', 'analysis', 'projects'].includes(key)
                ? 'setting-scope-' + key
                : undefined
            }
            aria-current={key === active ? 'true' : undefined}
            onClick={() => setView(key)}
          >
            <Icon size={18} />
            <span>
              {t('setCategory_' + key)}
              {['appearance', 'analysis', 'projects'].includes(key) && (
                <small id={'setting-scope-' + key}>
                  {t(
                    key === 'analysis'
                      ? 'polishApplyFuture'
                      : key === 'projects'
                        ? 'polishApplyProject'
                        : 'polishApplyNow',
                  )}
                </small>
              )}
            </span>
          </button>
        ))}
        {!found.length && <p>{t('labEmpty')}</p>}
      </nav>
      {active && (
        <div className="settings-panels" data-settings-view={active}>
          <h2>{t('setCategory_' + active)}</h2>
          {active === 'general' && (
            <div className="settings-card-grid">
              <section className="panel">
                <h3>
                  <Globe size={18} />
                  {t('setRegional')}
                </h3>
                <Setting text={t('language')}>
                  <select
                    id="language"
                    value={language}
                    onChange={(e) => onLanguage(e.target.value as Language)}
                  >
                    {languages.map((key) => (
                      <option key={key} value={key}>
                        {t('language_' + key)}
                      </option>
                    ))}
                  </select>
                </Setting>
                <Setting text={t('setLocale')}>
                  <select
                    value={local.locale}
                    onChange={(event) =>
                      edit('locale', event.target.value as AppDefaults['locale'])
                    }
                  >
                    <option value="interface">{t('setInterfaceLocale')}</option>
                    {languages.map((key) => (
                      <option key={key} value={key}>
                        {t('language_' + key)}
                      </option>
                    ))}
                  </select>
                </Setting>
              </section>
              <section className="panel">
                <h3>
                  <Activity size={18} />
                  {t('setStartup')}
                </h3>
                <Setting text={t('setStartup')}>
                  <select
                    value={local.startup}
                    data-setting="startup"
                    onChange={(e) => edit('startup', e.target.value as AppDefaults['startup'])}
                  >
                    <option value="home">{t('home')}</option>
                    <option value="project">{t('project')}</option>
                  </select>
                </Setting>
                <Setting text={t('setReopen')}>
                  <input
                    data-setting="reopen"
                    type="checkbox"
                    disabled={reopen === undefined || saving}
                    checked={reopen === true}
                    onChange={(event) => void setAutoReopen(event.target.checked)}
                  />
                </Setting>
                {failed && <p role="alert">{t('request_failed')}</p>}
                <p className="muted">{t('polishApplyRestart')}</p>
              </section>
            </div>
          )}
          {active === 'appearance' && (
            <section className="panel">
              <h3>
                <Palette size={18} />
                {t('setCategory_appearance')}
              </h3>
              <Setting text={t('theme')}>
                <select id="theme" value={theme} onChange={(e) => onTheme(e.target.value as Theme)}>
                  {themes.map((key) => (
                    <option key={key} value={key}>
                      {t(key)}
                    </option>
                  ))}
                </select>
              </Setting>
              <Setting text={t('setDensity')}>
                <select
                  data-setting="density"
                  value={local.density}
                  onChange={(e) => edit('density', e.target.value as AppDefaults['density'])}
                >
                  <option value="normal">{t('setNormal')}</option>
                  <option value="compact">{t('setCompact')}</option>
                </select>
              </Setting>
            </section>
          )}
          {active === 'analysis' && (
            <div className="settings-card-grid">
              <section className="panel">
                <h3>
                  <Cpu size={18} />
                  {t('setAnalysisDefaults')}
                </h3>
                <p>{t('setNewOnly')}</p>
                <Setting text={t('studioTask')}>
                  <select
                    data-setting="task"
                    value={local.analysis.task}
                    onChange={(e) =>
                      edit('analysis', {
                        ...local.analysis,
                        task: e.target.value as AppDefaults['analysis']['task'],
                        model: '',
                      })
                    }
                  >
                    {['detect', 'instance', 'semantic', 'scene'].map((key) => (
                      <option key={key} value={key}>
                        {t('studioTask_' + key)}
                      </option>
                    ))}
                  </select>
                </Setting>
                <Setting text={t('studioModel')}>
                  <select
                    data-setting="model"
                    value={selected?.model.id ?? ''}
                    onChange={(e) => analysis('model', e.target.value)}
                  >
                    <option value="">{t('labOperational')}</option>
                    {compatibility.map((row) => (
                      <option key={row.model.id} value={row.model.id}>
                        {row.model.id}
                      </option>
                    ))}
                  </select>
                </Setting>
                {selected && selected.model.lifecycle !== 'production_approved' && (
                  <Badge tone="warning">{t('setExperimental')}</Badge>
                )}
                <Setting text={t('studioDevice')}>
                  <select
                    data-setting="device"
                    value={local.analysis.device}
                    onChange={(e) => analysis('device', e.target.value as 'cpu' | 'cuda')}
                  >
                    <option value="cuda">CUDA</option>
                    <option value="cpu">CPU</option>
                  </select>
                </Setting>
                {engine.status === 'connected' &&
                  engine.capabilities &&
                  engine.capabilities.gpu.status !== 'verified' && <p>{t('setCudaUnavailable')}</p>}
              </section>
              <section className="panel">
                <h3>{t('setSampling')}</h3>
                {preference('confidence', 0.01, 1, 0.01, 'setConfidence')}
                {preference('sampling', 0.1, 30, 0.1, 'setSampling')}
                {preference('semanticInterval', 0, 30, 0.1, 'setSemanticInterval')}
              </section>
            </div>
          )}
          {active === 'performance' && diagnostics}
          {active === 'cartography' && (
            <div className="settings-card-grid">
              <section className="panel">
                <h3>{t('setCategory_cartography')}</h3>
                <GeographySettings />
              </section>
              <section className="panel">
                <h3>{t('setMapDefaults')}</h3>
                <Setting text={t('setRadius')}>
                  <input
                    type="number"
                    min={50}
                    max={2000}
                    value={local.radius}
                    onChange={(e) => {
                      const value = e.target.valueAsNumber;
                      if (value >= 50 && value <= 2000) edit('radius', value);
                    }}
                  />
                </Setting>
                <Setting text={t('geoLayer')}>
                  <select
                    value={local.layer}
                    onChange={(e) => edit('layer', e.target.value as AppDefaults['layer'])}
                  >
                    {['srri', 'dqi', 'coverage', 'metadata'].map((key) => (
                      <option key={key} value={key}>
                        {t('geoLayer_' + key)}
                      </option>
                    ))}
                  </select>
                </Setting>
                <Setting text={t('geoOfflineContext')}>
                  <input
                    type="checkbox"
                    checked={local.offlineContext}
                    onChange={(e) => edit('offlineContext', e.target.checked)}
                  />
                </Setting>
                <p>{t('setNewOnly')}</p>
              </section>
            </div>
          )}
          {active === 'storage' && <Storage project={project} />}
          {active === 'projects' && (
            <div className="settings-card-grid">
              <section className="panel">
                <h3>{t('setCategory_projects')}</h3>
                <p>{local.projectFolder || t('projectDefaultLocation')}</p>
                <Action
                  onClick={() => {
                    void chooseProjectPath('folder', t('projectChooseLocation'))
                      .then((path) => {
                        if (path) edit('projectFolder', path);
                      })
                      .catch(() => setFailed(true));
                  }}
                >
                  {t('projectChooseLocation')}
                </Action>
                {failed && <p role="alert">{t('project_picker_failed')}</p>}
                <Setting text={t('projectMediaEmbed')}>
                  <input
                    type="checkbox"
                    checked={local.embedded}
                    onChange={(e) => edit('embedded', e.target.checked)}
                  />
                </Setting>
                <Setting text={t('recentSort')}>
                  <select
                    value={local.recentSort}
                    onChange={(e) =>
                      edit('recentSort', e.target.value as AppDefaults['recentSort'])
                    }
                  >
                    <option value="recent">{t('recentNewest')}</option>
                    <option value="name">{t('projectName')}</option>
                  </select>
                </Setting>
              </section>
              <section className="panel">
                <h3>{t('projectBackup')}</h3>
                <p>{t('setManualBackup')}</p>
                {project && <Action onClick={onProject}>{t('project')}</Action>}
              </section>
            </div>
          )}
          {active === 'privacy' && (
            <section className="panel">
              <h3>{t('setCategory_privacy')}</h3>
              <p>{t('setPrivacyText')}</p>
              <GeographySettings />
            </section>
          )}
          {active === 'about' && (
            <div className="settings-card-grid">
              <section className="panel">
                <h3>
                  <Info size={18} />
                  Hodos
                </h3>
                <p>{t('tagline')}</p>
                <dl className="lab-values">
                  <div>
                    <dt>{t('setDesktopBuild')}</dt>
                    <dd>{version || t('analyticsUnavailable')}</dd>
                  </div>
                  <div>
                    <dt>{t('engine')}</dt>
                    <dd>
                      {engine.status === 'connected' ? engine.version : t('analyticsUnavailable')}
                    </dd>
                  </div>
                </dl>
                <p>{t('setProjectLicense')}</p>
                <p>
                  <a
                    href="https://github.com/theonlynayx/Hodos/tree/dev/docs"
                    target="_blank"
                    rel="noreferrer"
                  >
                    {t('documentation')}
                  </a>
                </p>
                <p>
                  <a
                    href="https://github.com/theonlynayx/Hodos/tree/dev/docs/experiments"
                    target="_blank"
                    rel="noreferrer"
                  >
                    {t('labExperiments')}
                  </a>
                </p>
              </section>
              <section className="panel">
                <h3>{t('setDependencies')}</h3>
                <dl className="lab-values">
                  <div>
                    <dt>React</dt>
                    <dd>MIT</dd>
                  </div>
                  <div>
                    <dt>Tauri</dt>
                    <dd>MIT / Apache-2.0</dd>
                  </div>
                  <div>
                    <dt>MapLibre GL JS</dt>
                    <dd>BSD-3-Clause</dd>
                  </div>
                  <div>
                    <dt>OpenStreetMap</dt>
                    <dd>ODbL</dd>
                  </div>
                </dl>
              </section>
            </div>
          )}
          <section className="panel settings-footer">
            <span className="muted">{t('setScope')}</span>
            <ConfirmAction
              label={t('setReset')}
              description={t('setResetScope')}
              onConfirm={() => {
                commit(defaults);
                onTheme('system');
              }}
            />
          </section>
        </div>
      )}
    </div>
  );
}
