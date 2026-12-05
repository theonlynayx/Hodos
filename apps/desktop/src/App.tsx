import { RecentProjects } from './RecentProjects';
import { WorkspaceNotice, WorkspaceTitle } from './WorkspaceUI';
import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import { AnalysisStudio } from './AnalysisStudio';
import { AnalyticsWorkspace } from './AnalyticsWorkspace';
import { RiskWorkspace } from './RiskWorkspace';
import { ModelLab } from './ModelLab';
import { GeographySettings } from './GeographySettings';
import { AnnotationWorkspace } from './AnnotationWorkspace';
import {
  body,
  chooseProjectPath,
  MediaWorkspace,
  projectRequest,
  ProjectWorkspace,
  type ProjectMedia,
  type ProjectState,
  type SegmentContext,
} from './ProjectWorkspace';
import { useTranslation } from 'react-i18next';
import {
  Activity,
  ArrowUpRight,
  ChevronLeft,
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

const links = [
  { page: 'project', text: 'projectStep', icon: FolderOpen },
  { page: 'media', text: 'mediaStep', icon: Clapperboard },
  { page: 'models', text: 'modelsStep', icon: FlaskConical },
] as const;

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
    <span className={`status-pill ${state.status}`} role="status">
      <i aria-hidden="true" />
      {t(state.status)}
    </span>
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
  const [theme, setTheme] = useState<Theme>(getTheme);
  const [language, setLanguage] = useState<Language>(getLanguage);
  const { state, refresh } = useEngine();
  const [projectState, setProjectState] = useState<ProjectState | null>(null);
  const [selectedMedia, setSelectedMedia] = useState<ProjectMedia>();
  const [roadContext, setRoadContext] = useState<SegmentContext>();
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
      setHistoryId(undefined);
      setSceneId(undefined);
      setLocationAnalysis(undefined);
      setRoadContext(undefined);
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
    } catch {
      setProjectError('project_open_failed');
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

  useEffect(() => applyTheme(theme), [theme]);
  useEffect(() => {
    applyLanguage(language);
    void i18n.changeLanguage(language);
  }, [language, i18n]);

  return (
    <div className={`desktop ${collapsed ? 'collapsed' : ''}`}>
      <a className="skip-workspace" href="#workspace-main">
        {t('skipWorkspace')}
      </a>
      <aside className="sidebar">
        <div className="brand">
          <img src="/hodos-mark.png" alt="" width="32" height="32" />
          <span>Hodos</span>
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
          <div className="breadcrumbs">
            {page !== 'home' && (
              <button
                type="button"
                className="icon-button"
                aria-label={t('home')}
                onClick={() => setPage('home')}
              >
                <ChevronLeft size={18} />
              </button>
            )}
            <ActiveIcon size={17} strokeWidth={1.7} />
            <span>{t(page)}</span>
            {projectState?.current ? (
              <button
                className="geo-action"
                type="button"
                data-active-project
                onClick={() => setPage('project')}
              >
                {projectState.current.metadata.name}
              </button>
            ) : (
              <span className="workspace-context muted">{t('workspaceScratch')}</span>
            )}
            {roadContext?.site && ['map', 'recommendations'].includes(page) && (
              <span className="workspace-context muted">
                {projectState?.current?.sites.find(({ id }) => id === roadContext.site)?.label}
              </span>
            )}
          </div>
          <Status state={state} />
        </header>

        <main className="workspace-body" id="workspace-main" tabIndex={-1}>
          {page === 'home' && (
            <>
              <section className="hero">
                <div className="hero-text">
                  <p className="eyebrow">{t('context')}</p>
                  <h1>{t('title')}</h1>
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
                  {t('projectCreate')}
                </button>
                <button
                  type="button"
                  className="studio-action"
                  disabled={homeBusy}
                  onClick={() => void pickOnHome('manifest')}
                >
                  {t('projectOpen')}
                </button>
                <button
                  type="button"
                  className="studio-action"
                  disabled={homeBusy}
                  onClick={() => void pickOnHome('archive')}
                >
                  {t('projectImport')}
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
                    {t('recentActive')} · {projectState.current.metadata.name}
                  </button>
                )}
              </div>
              {projectError && <WorkspaceNotice error>{t(projectError)}</WorkspaceNotice>}
              {projectState?.warning && <p role="alert">{t(projectState.warning)}</p>}
              <RecentProjects
                rows={projectState?.recent ?? []}
                active={projectState?.current?.path}
                onOpen={openRecent}
                onUpdate={updateProject}
              />
              <div className="home-columns">
                <section className="panel" aria-labelledby="workflow-heading">
                  <div className="panel-heading">
                    <h2 id="workflow-heading">{t('workflow')}</h2>
                  </div>
                  <ul className="workflow-list">
                    {links.map(({ page: target, text, icon: Icon }) => (
                      <li key={target}>
                        <button type="button" onClick={() => setPage(target)}>
                          <span className="workflow-icon">
                            <Icon size={19} />
                          </span>
                          <span className="workflow-text">{t(text)}</span>
                          <ArrowUpRight size={16} />
                        </button>
                      </li>
                    ))}
                  </ul>
                </section>
                <Diagnostics state={state} refresh={refresh} />
              </div>
            </>
          )}

          {page === 'settings' && (
            <>
              <WorkspaceTitle>{t('settings')}</WorkspaceTitle>
              <div className="home-columns">
                <section className="panel">
                  <div className="panel-heading">
                    <h2>{t('preferences')}</h2>
                  </div>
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
                  <GeographySettings />
                </section>
                <Diagnostics state={state} refresh={refresh} />
              </div>
            </>
          )}

          {page === 'models' && (
            <>
              <WorkspaceTitle>{t('models')}</WorkspaceTitle>
              <AnnotationWorkspace key={scope} projectId={projectState?.current?.id ?? null} />
              <div className="home-columns">
                <ModelLab />
                <Diagnostics state={state} refresh={refresh} />
              </div>
            </>
          )}

          {page === 'studio' && (
            <>
              <WorkspaceTitle>{t('studio')}</WorkspaceTitle>
              <AnalysisStudio
                key={scope + ':' + (selectedMedia?.id ?? '')}
                onMediaSelect={(media) => {
                  setSelectedMedia(media);
                  setHistoryId(undefined);
                  setSceneId(undefined);
                }}
                projectMedia={selectedMedia}
                initialJob={historyId}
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
                  setPage(target);
                }}
              />
            </>
          )}
          {page === 'analytics' && (
            <>
              <WorkspaceTitle>{t('analytics')}</WorkspaceTitle>
              <AnalyticsWorkspace key={scope} initialJob={sceneId} onSceneChange={setSceneId} />
            </>
          )}
          {page === 'risk' && (
            <>
              <WorkspaceTitle>{t('risk')}</WorkspaceTitle>
              <RiskWorkspace key={scope} initialJob={sceneId} onSceneChange={setSceneId} />
            </>
          )}
          {page === 'map' && (
            <>
              <WorkspaceTitle>{t('map')}</WorkspaceTitle>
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
              <WorkspaceTitle>{t('project')}</WorkspaceTitle>
              <ProjectWorkspace
                key={scope + (createRequested ? ':create' : '')}
                createRequested={createRequested}
                state={projectState}
                onState={updateProject}
                onMap={() => setPage('map')}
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
              <WorkspaceTitle>{t('media')}</WorkspaceTitle>
              <MediaWorkspace
                onProject={() => setPage('project')}
                key={scope}
                state={projectState}
                onMap={() => setPage('map')}
                onAnalyze={(media) => {
                  setSelectedMedia(media);
                  setHistoryId(undefined);
                  setSceneId(undefined);
                  setPage('studio');
                }}
              />
            </>
          )}
          {page === 'recommendations' && (
            <>
              <WorkspaceTitle>{t('recommendations')}</WorkspaceTitle>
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
                />
              </Suspense>
            </>
          )}
        </main>
      </div>
    </div>
  );
}
