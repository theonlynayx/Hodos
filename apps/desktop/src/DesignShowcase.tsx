import { CircleHelp, FileText, FolderOpen, Plus, RefreshCw } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Action,
  ActionMenu,
  Badge,
  Banner,
  Breadcrumbs,
  ConfirmAction,
  Field,
  FileField,
  IconAction,
  Metric,
  Panel,
  SplitPane,
  Toggle,
  Toolbar,
  TooltipAction,
} from './Foundation';
import {
  Bars,
  Chart,
  ChartLegend,
  Contributions,
  CoverageTimeline,
  DonutPlot,
  ScenarioInterval,
  Trend,
} from './ScientificCharts';
import { ViewTabs, WorkspaceEmpty, WorkspaceNotice, WorkspaceTitle } from './WorkspaceUI';
import {
  applyLanguage,
  applyTheme,
  getTheme,
  languages,
  themes,
  type Language,
  type Theme,
} from './preferences';

const points = [0, 12, 23, null, 9, 18, 22, 16].map((value, x) => ({ x, value }));
const tabs = [
  { value: 'controls', label: 'dsControls' },
  { value: 'charts', label: 'dsCharts' },
  { value: 'layout', label: 'dsLayout' },
] as const;

export function DesignShowcase() {
  const { t, i18n } = useTranslation();
  const [tab, setTab] = useState<(typeof tabs)[number]['value']>('controls');
  const [theme, setTheme] = useState(getTheme);
  const [feedback, setFeedback] = useState('');
  const [level, setLevel] = useState(55);
  const press = () => setFeedback(t('dsFeedback'));
  const values = [
    { label: t('class_person'), value: 28, color: 'var(--accent)' },
    { label: t('class_car'), value: 14, color: 'var(--info)' },
    { label: t('class_bicycle'), value: 0, color: 'var(--warning)' },
    { label: t('class_bus'), value: null },
  ];
  const shares = values.map((row) => ({
    ...row,
    value: row.value === null ? null : row.value / 42,
  }));
  const intervals = [
    { label: '0–2 s', duration: 2, available: true },
    { label: '2–3 s', duration: 1, available: false },
    { label: '3–8 s', duration: 5, available: true },
  ];

  return (
    <div className="desktop ds-showcase" data-design-showcase>
      <aside className="sidebar">
        <div className="brand">
          <img src="/hodos-mark.svg" alt="" width="38" height="38" />
          <div>
            <span>Hodos</span>
            <small>{t('tagline')}</small>
          </div>
        </div>
        <div className="sidebar-body">
          <p className="sidebar-label">{t('dsTitle')}</p>
          <a href="/" className="nav-item">
            <FolderOpen aria-hidden="true" size={16} />
            {t('dsOpenApp')}
          </a>
        </div>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <Breadcrumbs label={t('dsBreadcrumb')}>
            <span>Hodos</span>
            <span aria-hidden="true">/</span>
            <span aria-current="page">{t('dsTitle')}</span>
          </Breadcrumbs>
          <Badge tone="simulation">{t('dsDevelopment')}</Badge>
        </header>
        <main className="workspace-body">
          <WorkspaceTitle
            icon={<CircleHelp aria-hidden="true" size={24} />}
            description={t('dsGuide')}
          >
            {t('dsTitle')}
          </WorkspaceTitle>
          <Banner tone="simulation">{t('dsSynthetic')}</Banner>
          <Toolbar label={t('settings')}>
            <Field label={t('theme')}>
              <select
                value={theme}
                onChange={(event) => {
                  const value = event.target.value as Theme;
                  applyTheme(value);
                  setTheme(value);
                }}
              >
                {themes.map((key) => (
                  <option value={key} key={key}>
                    {t(key)}
                  </option>
                ))}
              </select>
            </Field>
            <Field label={t('language')}>
              <select
                value={i18n.language}
                onChange={(event) => {
                  const value = event.target.value as Language;
                  applyLanguage(value);
                  void i18n.changeLanguage(value);
                  setFeedback('');
                }}
              >
                {languages.map((key) => (
                  <option value={key} key={key}>
                    {t('language_' + key)}
                  </option>
                ))}
              </select>
            </Field>
          </Toolbar>
          <ViewTabs
            tabs={tabs.map(({ value, label }) => ({ value, label: t(label) }))}
            value={tab}
            onChange={setTab}
            label={t('dsTitle')}
            panel="ds-view"
          />
          <div id="ds-view" role="tabpanel" aria-labelledby={`ds-view-${tab}`}>
            {tab === 'controls' && (
              <div className="ds-controls">
                <Panel title={t('dsActions')}>
                  <Toolbar label={t('dsActions')}>
                    <Action variant="primary" icon={<Plus aria-hidden="true" />} onClick={press}>
                      {t('dsPrimary')}
                    </Action>
                    <Action onClick={press}>{t('dsSecondary')}</Action>
                    <Action variant="ghost" onClick={press}>
                      {t('dsGhost')}
                    </Action>
                    <ConfirmAction
                      label={t('dsRemove')}
                      description={t('dsConfirmText')}
                      onConfirm={press}
                    />
                    <IconAction
                      label={t('dsRefresh')}
                      icon={<RefreshCw aria-hidden="true" />}
                      onClick={press}
                    />
                  </Toolbar>
                  <Toolbar label={t('dsActions')}>
                    <ActionMenu
                      label={t('dsOptions')}
                      items={[
                        { label: t('dsPrimary'), onSelect: press },
                        { label: t('dsDisabled'), onSelect: press, disabled: true },
                      ]}
                    />
                    <TooltipAction hint={t('dsTooltip')} onClick={press}>
                      {t('dsHelp')}
                    </TooltipAction>
                    <Action disabled>{t('dsDisabled')}</Action>
                    <Action loading>{t('dsLoading')}</Action>
                  </Toolbar>
                  <fieldset className="ds-fieldset">
                    <legend>{t('dsInputs')}</legend>
                    <Field label={t('dsName')}>
                      <input defaultValue={t('dsSample')} />
                    </Field>
                    <Field label={t('dsSearch')}>
                      <input type="search" placeholder={t('dsSearch')} />
                    </Field>
                    <Field label={t('dsThreshold')}>
                      <input
                        type="number"
                        min="0"
                        max="100"
                        value={level}
                        onChange={(e) => setLevel(Number(e.target.value))}
                      />
                    </Field>
                    <Field label={t('dsOptions')}>
                      <select>
                        <option>{t('dsSample')}</option>
                        <option>{t('dsSecondary')}</option>
                      </select>
                    </Field>
                    <Field label={`${t('dsThreshold')} · ${level}%`}>
                      <input
                        type="range"
                        min="0"
                        max="100"
                        value={level}
                        onChange={(e) => setLevel(Number(e.target.value))}
                      />
                    </Field>
                    <FileField label={t('dsFile')} accept="image/*,video/*" />
                  </fieldset>
                  <Toolbar label={t('dsInputs')}>
                    <label className="ui-label-choice">
                      <input type="checkbox" defaultChecked />
                      {t('dsShow')}
                    </label>
                    <label className="ui-label-choice">
                      <input type="radio" name="view" defaultChecked />
                      {t('dsGrid')}
                    </label>
                    <label className="ui-label-choice">
                      <input type="radio" name="view" />
                      {t('dsList')}
                    </label>
                    <label className="ui-label-choice">
                      <Toggle defaultChecked />
                      {t('dsOverlay')}
                    </label>
                  </Toolbar>
                </Panel>
                <Panel
                  title={t('dsEvidence')}
                  actions={<Badge tone="experimental">{t('dsExperimental')}</Badge>}
                >
                  <div className="ds-metrics">
                    <Metric label={t('dsMeasuredZero')} value={0} state="observed" />
                    <Metric label={t('dsSample')} value={29.4} unit="%" state="observed" />
                    <Metric label={t('dsSample')} value={12} state="uncertain" />
                    <Metric label={t('dsEvidence')} value={null} state="partial" />
                    <Metric label={t('dsEvidence')} value={null} state="unavailable" />
                    <Metric label={t('dsEvidence')} value={null} state="unsupported" />
                    <Metric label={t('dsEvidence')} value={null} state="inapplicable" />
                    <Metric label={t('map')} value={null} state="simulated" />
                  </div>
                  <details>
                    <summary>{t('dsProvenance')}</summary>
                    <p>{t('dsSynthetic')}</p>
                  </details>
                </Panel>
                <Panel title={t('dsFeedbackTitle')}>
                  <WorkspaceEmpty>{t('dsEmpty')}</WorkspaceEmpty>
                  <WorkspaceNotice>{t('dsLoading')}</WorkspaceNotice>
                  <WorkspaceNotice error>{t('dsError')}</WorkspaceNotice>
                </Panel>
              </div>
            )}
            {tab === 'charts' && (
              <div className="ui-grid ds-charts">
                <div className="panel">
                  <Trend title={t('dsTrend')} points={points} unit="%" timeUnit="s" />
                </div>
                <div className="panel">
                  <Trend title={t('dsArea')} variant="area" points={points} unit="%" timeUnit="s" />
                </div>
                <div className="panel">
                  <Trend
                    title={t('dsSpark')}
                    variant="sparkline"
                    points={points}
                    unit="%"
                    timeUnit="s"
                  />
                  <CoverageTimeline title={t('dsCoverage')} intervals={intervals} />
                </div>
                <div className="panel">
                  <Bars title={t('dsBars')} values={values} unit="" vertical />
                </div>
                <div className="panel">
                  <Bars title={t('dsHorizontal')} values={values} unit="" />
                </div>
                <div className="panel">
                  <Chart title={t('dsDonut')}>
                    <DonutPlot values={shares} />
                    <ChartLegend
                      values={shares.map((row) => ({
                        ...row,
                        value: row.value === null ? null : row.value * 100,
                      }))}
                      unit="%"
                    />
                  </Chart>
                </div>
                <div className="panel">
                  <ScenarioInterval
                    title={t('dsScenario')}
                    bounds={[21.16, 66.16]}
                    scale={100}
                    unit="/ 100"
                  />
                </div>
                <div className="panel">
                  <Contributions title={t('dsContribution')} scale={100} values={values} unit="%" />
                </div>
              </div>
            )}
            {tab === 'layout' && (
              <Panel
                title={t('dsLayout')}
                actions={
                  <Action icon={<FileText aria-hidden="true" />} onClick={press}>
                    {t('dsPrimary')}
                  </Action>
                }
              >
                <SplitPane
                  label={t('dsResize')}
                  first={
                    <>
                      <header>
                        <Toolbar label={t('dsLibrary')}>
                          <Action variant="primary" onClick={press}>
                            {t('dsPrimary')}
                          </Action>
                          <Action onClick={press}>{t('dsSecondary')}</Action>
                        </Toolbar>
                      </header>
                      <table className="ds-table">
                        <caption>{t('dsLibrary')}</caption>
                        <thead>
                          <tr>
                            <th scope="col">{t('dsName')}</th>
                            <th scope="col">{t('dsEvidence')}</th>
                          </tr>
                        </thead>
                        <tbody>
                          {Array.from({ length: 15 }, (_, index) => {
                            const name = `${t('dsSample')}-${index + 1}-${index === 0 ? '00000000-00000000-00000000-00000000-00000000' : '000'}.jpg`;
                            return (
                              <tr key={index}>
                                <th scope="row" className="ui-file-name" title={name}>
                                  {name}
                                </th>
                                <td>
                                  <Badge tone="success">{t('dsState_observed')}</Badge>
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </>
                  }
                  second={
                    <>
                      <header>
                        <strong>{t('dsInspector')}</strong>
                      </header>
                      <Banner tone="info">{t('dsResizeGuide')}</Banner>
                      <ScenarioInterval
                        title={t('dsScenario')}
                        bounds={[21.16, 66.16]}
                        scale={100}
                        unit="/ 100"
                      />
                      <details>
                        <summary>{t('dsProvenance')}</summary>
                        <p>{t('dsSynthetic')}</p>
                      </details>
                    </>
                  }
                />
              </Panel>
            )}
          </div>
          {feedback && (
            <Banner className="ui-toast" role="status" tone="success">
              {feedback}
            </Banner>
          )}
        </main>
      </div>
    </div>
  );
}
