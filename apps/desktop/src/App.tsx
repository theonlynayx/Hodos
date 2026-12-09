import { RecentCover, RecentProjects } from './RecentProjects';
import { ProjectActivity } from './ProjectDashboard';
import { ViewTabs, WorkspaceNotice, WorkspaceTitle } from './WorkspaceUI';
import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import { AnalysisStudio } from './AnalysisStudio';
import { AnalyticsWorkspace } from './AnalyticsWorkspace';
import { RiskWorkspace } from './RiskWorkspace';
import { ModelLab } from './ModelLab';
import { useMediaPreview } from './MediaThumbnail';
import { GeographySettings } from './GeographySettings';
import { AnnotationWorkspace } from './AnnotationWorkspace';
import {
  body,
  chooseProjectPath,
  MediaWorkspace,
  projectError as projectErrorCode,
  projectRequest,
  ProjectWorkspace,
  type ProjectMedia,
  type ProjectState,
  type SegmentContext,
} from './ProjectWorkspace';
import { isVideoMedia } from './MediaThumbnail';
import { useTranslation } from 'react-i18next';
import { Badge, Banner, Breadcrumbs, IconAction } from './Foundation';
import {
  Activity,
  Archive,
  ChevronRight,
  Clapperboard,
  FlaskConical,
  FolderOpen,
  Gauge,
  House,
  Map,
  PanelLeftClose,
  PanelLeftOpen,
  RefreshCw,
  Play,
  Plus,
  BookOpen,
  ScanLine,
  Settings,
  ShieldAlert,
  Signpost,
} from 'lucide-react';
import { applyLanguage, applyTheme, getLanguage, getTheme, languages, themes } from './preferences';
import { useEngine } from './use-engine';
import type { Language, Theme } from './preferences';
import type { EngineStatus } from './use-engine';
import type { Capabilities } from './engine';

const SpatialWorkspace = lazy(() => import('./SpatialWorkspace'));
const RecommendationsWorkspace = lazy(() => import('./RecommendationsWorkspace'));
const TerritorialRisk = lazy(() => import('./TerritorialRisk'));
const riskModes = ['site', 'segment', 'observation', 'scenarios'] as const;

const items = [
  { id: 'home', icon: House },
  { id: 'project', icon: FolderOpen },
  { id: 'media', icon: Clapperboard },
  { id: 'studio', icon: ScanLine },
  { id: 'analytics', icon: Activity },
  { id: 'risk', icon: ShieldAlert },
  { id: 'map', icon: Map },
  { id: 'recommendations', icon: Signpost },
  { id: 'models', icon: FlaskConical },
  { id: 'settings', icon: Settings },
] as const;

type Page = (typeof items)[number]['id'];

const quickAccess = items.filter(({ id }) => !['home', 'project', 'settings'].includes(id));
const settingsSections = [
  { id: 'preferences', icon: Settings },
  { id: 'theme', icon: House },
  { id: 'map', icon: Map },
  { id: 'engine', icon: Gauge },
] as const;

function ProjectHeroImage({ projectId }: { projectId: string }) {
  const [asset, setAsset] = useState<ProjectMedia>();
  useEffect(() => {
    const controller = new AbortController();
    void projectRequest<ProjectMedia[]>('current/media', controller.signal)
      .then((rows) => {
        if (!controller.signal.aborted)
          setAsset(
            rows.find(
              (row) =>
                row.state === 'verified' &&
                !isVideoMedia(row) &&
                /crossing|intersection|road|street/i.test(row.name),
            ),
          );
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, [projectId]);
  const preview = useMediaPreview(asset);
  return preview && asset ? (
    <figure className="hero-image">
      <img src={preview} alt="" />
      <figcaption>{asset.name}</figcaption>
    </figure>
  ) : null;
}

function CapabilitiesList({ data }: { data: Capabilities }) {
  const { t, i18n } = useTranslation();
  const number = new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 1 });
  const gib = (bytes: number) => `${number.format(bytes / 1024 ** 3)} GiB`;

  return (
    <dl className="details">
      <div>
        <dt>{t('os')}</dt>
        <dd>
          {data.os_name} {data.os_release} · {data.architecture}
        </dd>
      </div>
      <div>
        <dt>{t('python')}</dt>
        <dd>{data.python_version}</dd>
      </div>
      <div>
        <dt>{t('cpu')}</dt>
        <dd>{data.logical_cpus === null ? t('unknown') : number.format(data.logical_cpus)}</dd>
      </div>
      <div>
        <dt>{t('memory')}</dt>
        <dd>
          {t('memoryValue', {
            available: gib(data.memory_available_bytes),
            total: gib(data.memory_total_bytes),
          })}
        </dd>
      </div>
      <div>
        <dt>{t('gpu')}</dt>
        <dd>{t(data.gpu.status)}</dd>
      </div>
      {data.gpu.devices.map((device) => (
        <div key={device.name + device.compute_capability}>
          <dt>{device.name}</dt>
          <dd>{gib(device.total_memory_bytes)}</dd>
        </div>
      ))}
      {data.gpu.torch_version && (
        <p className="muted gpu-detail">
          {t('cudaDetails', {
            torch: data.gpu.torch_version,
            cuda: data.gpu.cuda_runtime ?? t('unknown'),
          })}
        </p>
      )}
    </dl>
  );
}

function Status({ state }: { state: EngineStatus }) {
  const { t } = useTranslation();
  return (
    <Badge
      tone={
        state.status === 'connected'
          ? 'success'
          : state.status === 'unavailable'
            ? 'error'
            : 'neutral'
      }
      className={`status-pill ${state.status}`}
      role="status"
    >
      <i aria-hidden="true" />
      {t(state.status)}
    </Badge>
  );
}

function Diagnostics({ state, refresh }: { state: EngineStatus; refresh: () => void }) {
  const { t } = useTranslation();
  return (
    <section className="panel" aria-labelledby="engine-heading">
      <div className="panel-heading">
        <h2 id="engine-heading">
          <Gauge size={19} />
          {t('engine')}
        </h2>
        <button
          type="button"
          className="icon-button"
          aria-label={t('retry')}
          title={t('retry')}
          onClick={refresh}
        >
          <RefreshCw size={17} />
        </button>
      </div>
      {state.status === 'checking' && <p className="muted">{t('checking')}…</p>}
      {state.status === 'unavailable' && <p className="muted">{t(state.reason)}</p>}
      {state.status === 'connected' && (
        <>
          <dl className="details">
            <div>
              <dt>{t('version')}</dt>
              <dd>{state.version}</dd>
            </div>
          </dl>
          {state.capabilities ? (
            <CapabilitiesList data={state.capabilities} />
          ) : (
            <p className="muted">
              {t(state.probeFailed ? 'capabilitiesFailed' : 'capabilitiesLoading')}
            </p>
          )}
        </>
      )}
    </section>
  );
}

export function App() {
  const { t, i18n } = useTranslation();
  const [page, setPage] = useState<Page>('home');
  const [createRequested, setCreateRequested] = useState(false);
  const [homeBusy, setHomeBusy] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [labView, setLabView] = useState<'models' | 'labAnnotations' | 'engine'>('models');
  const [settingsView, setSettingsView] =
    useState<(typeof settingsSections)[number]['id']>('preferences');
  const [settingsQuery, setSettingsQuery] = useState('');
  const [theme, setTheme] = useState<Theme>(getTheme);
  const [language, setLanguage] = useState<Language>(getLanguage);
  const { state, refresh } = useEngine();
  const [projectState, setProjectState] = useState<ProjectState | null>(null);
  const [selectedMedia, setSelectedMedia] = useState<ProjectMedia>();
  const [mediaBatch, setMediaBatch] = useState<string[]>();
  const [roadContext, setRoadContext] = useState<SegmentContext>();
  const [riskMode, setRiskMode] = useState<(typeof riskModes)[number]>('observation');
  const [historyId, setHistoryId] = useState<string>();
  const [sceneId, setSceneId] = useState<string>();
  const [locationAnalysis, setLocationAnalysis] = useState<string>();
  const projectRevision = useRef(0);
  const activePath = useRef<string | undefined>(undefined);
  const [projectError, setProjectError] = useState('');
  const scope = projectState?.current?.path ?? 'scratch';
  const connected = state.status === 'connected';

  useEffect(() => {
    if (!connected) return;
    const controller = new AbortController();
    const revision = projectRevision.current;
    projectRequest<ProjectState>('', controller.signal)
      .then((data) => {
        if (!controller.signal.aborted && revision === projectRevision.current) applyProject(data);
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, [connected, page]);

  function applyProject(data: ProjectState) {
    const path = data.current?.path;
    if (path !== activePath.current) {
      activePath.current = path;
      setSelectedMedia(undefined);
      setMediaBatch(undefined);
      setHistoryId(undefined);
      setSceneId(undefined);
      setLocationAnalysis(undefined);
      setRoadContext(undefined);
      setRiskMode(data.current?.sites?.length ? 'site' : 'observation');
    }
    setProjectState(data);
  }

  function updateProject(data: ProjectState) {
    projectRevision.current++;
    setCreateRequested(false);
    applyProject(data);
  }

  async function openRecent(path: string) {
    setProjectError('');
    try {
      updateProject(
        await projectRequest<ProjectState>(
          'lifecycle/open',
          new AbortController().signal,
          body({ path }),
        ),
      );
      setPage('project');
    } catch (error) {
      setProjectError(
        projectErrorCode(error) === 'project_busy' ? 'project_busy' : 'project_open_failed',
      );
    }
  }
  async function pickOnHome(kind: 'folder' | 'manifest' | 'archive') {
    setHomeBusy(true);
    setProjectError('');
    try {
      const path = await chooseProjectPath(
        kind,
        t(kind === 'archive' ? 'projectBrowseArchive' : 'projectOpen'),
      );
      if (!path) return;
      if (kind === 'archive') {
        updateProject(
          await projectRequest<ProjectState>(
            'lifecycle/import',
            AbortSignal.timeout(120000),
            body({ path }),
          ),
        );
        setPage('project');
      } else await openRecent(path);
    } catch (error) {
      setProjectError(error instanceof Error ? error.message : 'project_picker_failed');
    } finally {
      setHomeBusy(false);
    }
  }
  const ActiveIcon = items.find((item) => item.id === page)?.icon ?? House;
  const heading = (
    <WorkspaceTitle
      icon={<ActiveIcon size={32} strokeWidth={1.65} />}
      description={t(`workspaceDescription_${page}`)}
    >
      {t(page)}
    </WorkspaceTitle>
  );

  useEffect(() => applyTheme(theme), [theme]);
  useEffect(() => {
    applyLanguage(language);
    void i18n.changeLanguage(language);
  }, [language, i18n]);

  return (
    <div className={`desktop ${collapsed ? 'collapsed' : ''}`} data-page={page}>
      <a className="skip-workspace" href="#workspace-main">
        {t('skipWorkspace')}
      </a>
      <aside className="sidebar">
        <div className="brand">
          <img src="/hodos-mark.svg" alt="" width="42" height="42" />
          <div>
            <span>Hodos</span>
            <small>{t('tagline')}</small>
          </div>
        </div>
        <div className="sidebar-body">
          <p className="sidebar-label">{t('workspace')}</p>
          <nav aria-label={t('workspace')}>
            {items.map(({ id, icon: Icon }) => (
              <button
                key={id}
                type="button"
                className={`nav-item ${page === id ? 'active' : ''}`}
                title={collapsed ? t(id) : undefined}
                aria-label={t(id)}
                aria-current={page === id ? 'page' : undefined}
                data-workspace={id}
                onClick={() => {
                  setCreateRequested(false);
                  setPage(id);
                }}
              >
                <Icon size={18} strokeWidth={1.8} />
                <span>{t(id)}</span>
                {page === id && <ChevronRight className="nav-arrow" size={15} />}
              </button>
            ))}
          </nav>
        </div>
        {projectState?.current && (
          <button className="sidebar-project" type="button" onClick={() => setPage('project')}>
            <FolderOpen size={19} aria-hidden="true" />
            <span>
              <small>{t('recentActive')}</small>
              <strong>{projectState.current.metadata.name}</strong>
            </span>
            <ChevronRight size={14} aria-hidden="true" />
          </button>
        )}
        <button
          type="button"
          className="collapse-button"
          onClick={() => setCollapsed((value) => !value)}
          aria-label={t(collapsed ? 'expand' : 'collapse')}
          title={t(collapsed ? 'expand' : 'collapse')}
        >
          {collapsed ? <PanelLeftOpen size={18} /> : <PanelLeftClose size={18} />}
          <span>{t('collapse')}</span>
        </button>
      </aside>

      <div className="workspace">
        <header className="topbar">
          <Breadcrumbs label={t('dsBreadcrumb')}>
            {page !== 'home' && (
              <IconAction
                label={t('project')}
                icon={<FolderOpen size={17} aria-hidden="true" />}
                onClick={() => setPage('project')}
              />
            )}
            {projectState?.current ? (
              <button
                className="geo-action"
                type="button"
                data-active-project
                title={projectState.current.metadata.name}
                onClick={() => setPage('project')}
              >
                {projectState.current.metadata.name}
              </button>
            ) : (
              <span className="workspace-context muted">{t('workspaceScratch')}</span>
            )}
            <ChevronRight size={13} aria-hidden="true" />
            <span aria-current="page">{t(page)}</span>
            {roadContext?.site && ['map', 'recommendations'].includes(page) && (
              <span className="workspace-context muted">
                {projectState?.current?.sites.find(({ id }) => id === roadContext.site)?.label}
              </span>
            )}
          </Breadcrumbs>
          <div className="shell-status">
            {projectState?.current?.kind && projectState.current.kind !== 'research' && (
              <Badge
                tone={
                  ['simulation', 'synthetic'].includes(projectState.current.kind)
                    ? 'simulation'
                    : 'info'
                }
                data-project-kind={projectState.current.kind}
              >
                {t(`projectKind_${projectState.current.kind}`)}
              </Badge>
            )}
            <Status state={state} />
          </div>
        </header>

        <main className="workspace-body" id="workspace-main" tabIndex={-1}>
          {projectState?.current?.kind === 'synthetic' && (
            <Banner tone="simulation" data-synthetic-warning>
              {t('librarySyntheticWarning')}
            </Banner>
          )}
          {projectState?.current?.kind === 'simulation' &&
            ['project', 'map', 'recommendations', 'risk'].includes(page) && (
              <Banner tone="simulation" data-simulation-warning>
                {t('simulationWarning')}
              </Banner>
            )}
          {page === 'home' && (
            <>
              <section className="hero">
                <div className="hero-mark" aria-hidden="true">
                  <img src="/hodos-mark.svg" alt="" />
                </div>
                {projectState?.current && projectState.current.kind !== 'synthetic' && (
                  <ProjectHeroImage key={scope} projectId={projectState.current.id} />
                )}
                <div className="hero-text">
                  <h1>Hodos</h1>
                  <p className="tagline">{t('tagline')}</p>
                  <p className="hero-description">{t('heroText')}</p>
                </div>
              </section>
              <div className="analytics-controls home-project-actions">
                <button
                  type="button"
                  className="studio-action primary"
                  disabled={homeBusy}
                  onClick={() => {
                    setCreateRequested(true);
                    setPage('project');
                  }}
                >
                  <Plus size={23} aria-hidden="true" /> {t('projectCreate')}
                </button>
                <button
                  type="button"
                  className="studio-action"
                  disabled={homeBusy}
                  onClick={() => void pickOnHome('manifest')}
                >
                  <FolderOpen size={23} aria-hidden="true" /> {t('projectOpen')}
                </button>
                <button
                  type="button"
                  className="studio-action"
                  disabled={homeBusy}
                  onClick={() => void pickOnHome('archive')}
                >
                  <Archive size={23} aria-hidden="true" /> {t('projectImport')}
                </button>
                {projectState?.current && (
                  <button
                    type="button"
                    className="studio-action"
                    onClick={() => {
                      setCreateRequested(false);
                      setPage('project');
                    }}
                  >
                    <Play size={23} aria-hidden="true" /> {t('recentActive')} ·{' '}
                    {projectState.current.metadata.name}
                  </button>
                )}
              </div>
              {projectError && <WorkspaceNotice error>{t(projectError)}</WorkspaceNotice>}
              {projectState?.warning && <p role="alert">{t(projectState.warning)}</p>}
              <div className="home-dashboard">
                <div className="home-research">
                  <RecentProjects
                    rows={projectState?.recent ?? []}
                    active={projectState?.current?.path}
                    onOpen={openRecent}
                    onUpdate={updateProject}
                  />
                  <section className="panel" aria-labelledby="workflow-heading">
                    <div className="panel-heading">
                      <h2 id="workflow-heading">{t('workflow')}</h2>
                    </div>
                    <ul className="workflow-list">
                      {quickAccess.map(({ id: target, icon: Icon }) => (
                        <li key={target}>
                          <button
                            type="button"
                            aria-label={t('quickOpen', { workspace: t(target) })}
                            onClick={() => setPage(target)}
                          >
                            <span className="workflow-icon">
                              <Icon size={19} />
                            </span>
                            <span className="workflow-text">{t(target)}</span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  </section>
                </div>
                <aside className="home-status">
                  {Boolean(
                    projectState?.recent.some(
                      (row) =>
                        row.available &&
                        (row.kind === 'benchmark' ||
                          row.kind === 'simulation' ||
                          row.demonstration),
                    ),
                  ) && (
                    <section className="panel home-demonstrations">
                      <h2>{t('libraryDemonstrations')}</h2>
                      {(projectState?.recent ?? [])
                        .filter(
                          (row) =>
                            row.available &&
                            (row.kind === 'benchmark' ||
                              row.kind === 'simulation' ||
                              row.demonstration),
                        )
                        .map((item) => (
                          <button
                            className="home-demo-card"
                            type="button"
                            key={item.path}
                            onClick={() => void openRecent(item.path)}
                          >
                            <RecentCover path={item.path} />
                            <span>
                              <strong>{item.name}</strong>
                              <small>
                                {t(
                                  item.kind === 'simulation' || item.kind === 'benchmark'
                                    ? 'projectKind_' + item.kind
                                    : 'libraryDemonstration',
                                )}
                              </small>
                            </span>
                          </button>
                        ))}
                    </section>
                  )}
                  {projectState?.current && (
                    <ProjectActivity
                      key={scope}
                      project={projectState.current}
                      limit={4}
                      onResult={(id) => {
                        setSelectedMedia(undefined);
                        setMediaBatch(undefined);
                        setHistoryId(id);
                        setPage('studio');
                      }}
                    />
                  )}
                  <section className="panel">
                    <h2>
                      <BookOpen size={17} aria-hidden="true" /> {t('documentation')}
                    </h2>
                    <a
                      href="https://github.com/theonlynayx/Hodos/tree/dev/docs/user-guide"
                      target="_blank"
                      rel="noreferrer"
                    >
                      {t('userGuide')}
                    </a>
                  </section>
                </aside>
              </div>
            </>
          )}

          {page === 'settings' && (
            <>
              {heading}
              {import.meta.env.DEV && (
                <a className="ui-action" data-variant="secondary" href="/?design-system">
                  {t('dsTitle')}
                </a>
              )}
              <div className="settings-layout">
                <nav className="settings-nav" aria-label={t('settings')}>
                  <input
                    type="search"
                    value={settingsQuery}
                    onChange={(event) => setSettingsQuery(event.target.value)}
                    aria-label={t('searchSettings')}
                    placeholder={t('searchSettings')}
                  />
                  {settingsSections
                    .filter(({ id }) =>
                      t(id)
                        .toLocaleLowerCase(i18n.language)
                        .includes(settingsQuery.trim().toLocaleLowerCase(i18n.language)),
                    )
                    .map(({ id, icon: Icon }) => (
                      <button
                        className="panel"
                        key={id}
                        type="button"
                        aria-current={settingsView === id ? 'true' : undefined}
                        onClick={() => setSettingsView(id)}
                      >
                        <Icon size={21} />
                        {t(id)}
                      </button>
                    ))}
                </nav>
                <div className="settings-panels">
                  {settingsView === 'preferences' && (
                    <section className="panel">
                      <h2>{t('preferences')}</h2>
                      <div className="preference">
                        <label htmlFor="language">{t('language')}</label>
                        <select
                          id="language"
                          value={language}
                          onChange={(event) => setLanguage(event.target.value as Language)}
                        >
                          {languages.map((option) => (
                            <option key={option} value={option}>
                              {t(`language_${option}`)}
                            </option>
                          ))}
                        </select>
                      </div>
                    </section>
                  )}
                  {(settingsView === 'preferences' || settingsView === 'theme') && (
                    <section className="panel">
                      <h2>{t('theme')}</h2>
                      <div className="preference">
                        <label htmlFor="theme">{t('theme')}</label>
                        <select
                          id="theme"
                          value={theme}
                          onChange={(event) => setTheme(event.target.value as Theme)}
                        >
                          {themes.map((option) => (
                            <option key={option} value={option}>
                              {t(option)}
                            </option>
                          ))}
                        </select>
                      </div>
                    </section>
                  )}
                  {(settingsView === 'preferences' || settingsView === 'map') && (
                    <section className="panel">
                      <h2>{t('map')}</h2>
                      <GeographySettings />
                    </section>
                  )}
                  {(settingsView === 'preferences' || settingsView === 'engine') && (
                    <Diagnostics state={state} refresh={refresh} />
                  )}
                </div>
              </div>
            </>
          )}

          {page === 'models' && (
            <>
              {heading}
              <ViewTabs
                tabs={(['models', 'labAnnotations', 'engine'] as const).map((value) => ({
                  value,
                  label: t(value),
                }))}
                value={labView}
                onChange={setLabView}
                label={t('models')}
                panel="lab-view"
              />
              <div id="lab-view" role="tabpanel" aria-labelledby={`lab-view-${labView}`}>
                {labView === 'models' && <ModelLab />}
                {labView === 'labAnnotations' && (
                  <AnnotationWorkspace key={scope} projectId={projectState?.current?.id ?? null} />
                )}
                {labView === 'engine' && <Diagnostics state={state} refresh={refresh} />}
              </div>
            </>
          )}

          {page === 'studio' && (
            <>
              {heading}
              <AnalysisStudio
                key={scope + ':' + (selectedMedia?.id ?? '') + ':' + (mediaBatch?.join(',') ?? '')}
                onMediaSelect={(media) => {
                  setSelectedMedia(media);
                  setHistoryId(
                    projectState?.current?.analyses.findLast(
                      (job) =>
                        job.media_id === media.id &&
                        job.status === 'completed' &&
                        job.result_available,
                    )?.id,
                  );
                  setSceneId(undefined);
                }}
                projectMedia={selectedMedia}
                initialJob={historyId}
                initialBatch={mediaBatch}
                projectId={projectState?.current?.id}
                onRelink={() => setPage('media')}
                onLocate={
                  projectState?.current
                    ? (id) => {
                        setLocationAnalysis(id);
                        setPage('map');
                      }
                    : undefined
                }
                onReview={(id, target) => {
                  setSceneId(id);
                  setHistoryId(id);
                  if (target === 'risk') setRiskMode('observation');
                  setPage(target);
                }}
              />
            </>
          )}
          {page === 'analytics' && (
            <>
              {heading}
              <AnalyticsWorkspace
                key={scope}
                initialJob={sceneId}
                onSceneChange={setSceneId}
                onStudio={(id) => {
                  setSelectedMedia(undefined);
                  setHistoryId(id);
                  setSceneId(id);
                  setPage('studio');
                }}
              />
            </>
          )}
          {page === 'risk' && (
            <>
              {heading}
              <ViewTabs
                tabs={riskModes.map((value) => ({ value, label: t('territoryMode_' + value) }))}
                value={riskMode}
                onChange={setRiskMode}
                label={t('risk')}
                panel="risk-mode"
              />
              <div
                id="risk-mode"
                role="tabpanel"
                aria-labelledby={`risk-mode-${riskMode}`}
                className={riskMode === 'scenarios' ? 'territorial-scenarios' : undefined}
              >
                {riskMode === 'site' || riskMode === 'segment' ? (
                  <Suspense fallback={<WorkspaceNotice>{t('geoLoading')}</WorkspaceNotice>}>
                    <TerritorialRisk
                      key={scope}
                      state={projectState}
                      context={roadContext}
                      mode={riskMode}
                      onMode={setRiskMode}
                      onContext={setRoadContext}
                      onMap={(context) => {
                        setRoadContext(context);
                        setPage('map');
                      }}
                      onRecommendations={(context) => {
                        setRoadContext(context);
                        setPage('recommendations');
                      }}
                      onObservation={(id) => {
                        setSceneId(id);
                        setRiskMode('observation');
                      }}
                    />
                  </Suspense>
                ) : (
                  <RiskWorkspace
                    key={scope}
                    initialJob={sceneId}
                    onSceneChange={setSceneId}
                    sites={projectState?.current?.sites}
                    onNavigate={(target, id, segment) => {
                      setSceneId(id);
                      if (target === 'studio') {
                        setSelectedMedia(undefined);
                        setHistoryId(id);
                      }
                      if (target === 'map') setLocationAnalysis(id);
                      if (segment || target === 'map') setRoadContext(segment);
                      setPage(target);
                    }}
                  />
                )}
              </div>
            </>
          )}
          {page === 'map' && (
            <>
              {heading}
              <Suspense fallback={<WorkspaceNotice>{t('geoLoading')}</WorkspaceNotice>}>
                <SpatialWorkspace
                  key={scope}
                  initial={roadContext}
                  initialAnalysis={locationAnalysis}
                  onInspect={(id) => {
                    setSelectedMedia(undefined);
                    setLocationAnalysis(undefined);
                    setSceneId(id);
                    setHistoryId(id);
                    setPage('studio');
                  }}
                  onContextChange={setRoadContext}
                  onRisk={(context, id) => {
                    setRoadContext(context);
                    setSceneId(id);
                    setRiskMode(id ? 'observation' : 'segment');
                    setPage('risk');
                  }}
                  onAnalytics={(id) => {
                    setSceneId(id);
                    setPage('analytics');
                  }}
                  onMedia={(media) => {
                    setSelectedMedia(media);
                    setPage('media');
                  }}
                  onRecommend={
                    projectState?.current
                      ? (selection) => {
                          setRoadContext(selection);
                          setPage('recommendations');
                        }
                      : undefined
                  }
                />
              </Suspense>
            </>
          )}
          {page === 'project' && (
            <>
              {heading}
              <ProjectWorkspace
                key={scope + (createRequested ? ':create' : '')}
                createRequested={createRequested}
                state={projectState}
                onState={updateProject}
                onMap={(context) => {
                  if (context) setRoadContext(context);
                  setPage('map');
                }}
                onWorkspace={(target) => {
                  if (target === 'risk') setRiskMode('site');
                  setPage(target);
                }}
                onHistory={(id) => {
                  setSelectedMedia(undefined);
                  setHistoryId(id);
                  setSceneId(id);
                  setPage('studio');
                }}
              />
            </>
          )}
          {page === 'media' && (
            <>
              {heading}
              <MediaWorkspace
                onProject={() => setPage('project')}
                key={scope}
                state={projectState}
                initialMedia={selectedMedia?.id}
                onMap={(context) => {
                  if (context) setRoadContext(context);
                  setPage('map');
                }}
                onFocus={setSelectedMedia}
                onBatch={(ids) => {
                  setSelectedMedia(undefined);
                  setHistoryId(undefined);
                  setMediaBatch(ids);
                  setPage('studio');
                }}
                onReview={(id, target) => {
                  setMediaBatch(undefined);
                  setSceneId(id);
                  setHistoryId(id);
                  if (target === 'risk') setRiskMode('observation');
                  setPage(target);
                }}
                onAnalyze={(media) => {
                  setMediaBatch(undefined);
                  setSelectedMedia(media);
                  setHistoryId(
                    projectState?.current?.analyses.findLast(
                      (job) =>
                        job.media_id === media.id &&
                        job.status === 'completed' &&
                        job.result_available,
                    )?.id,
                  );
                  setSceneId(undefined);
                  setPage('studio');
                }}
              />
            </>
          )}
          {page === 'recommendations' && (
            <>
              {heading}
              <Suspense fallback={<WorkspaceNotice>{t('geoLoading')}</WorkspaceNotice>}>
                <RecommendationsWorkspace
                  key={scope}
                  state={projectState}
                  selection={roadContext}
                  onProject={() => setPage('project')}
                  onMap={(selection) => {
                    setRoadContext(selection);
                    setPage('map');
                  }}
                  onContext={setRoadContext}
                  onRisk={(selection) => {
                    setRoadContext(selection);
                    setRiskMode('segment');
                    setPage('risk');
                  }}
                  onObservation={(selection, id) => {
                    setRoadContext(selection);
                    setSceneId(id);
                    setRiskMode('observation');
                    setPage('risk');
                  }}
                />
              </Suspense>
            </>
          )}
        </main>
      </div>
    </div>
  );
}
