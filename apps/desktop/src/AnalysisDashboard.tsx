import { regionalLocale } from './preferences';
import { Search } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Badge } from './Foundation';
import { sceneLabel } from './ProjectWorkspace';
import type { AnalysisJob } from './analysis-types';

export function AnalysisPicker({
  jobs,
  value,
  onChange,
  attribute,
  disabled = false,
}: {
  jobs: AnalysisJob[];
  value: string;
  onChange: (id: string) => void;
  attribute: 'data-analytics-job' | 'data-risk-job';
  disabled?: boolean;
}) {
  const { t, i18n } = useTranslation();
  const [query, setQuery] = useState('');
  const labels = jobs.map((job) => ({ id: job.id, label: sceneLabel(job, i18n.language) }));
  const term = query.trim().toLocaleLowerCase(i18n.language);
  return (
    <div className="dashboard-picker">
      <label className="dashboard-search">
        <Search size={15} aria-hidden="true" />
        <input
          type="search"
          aria-label={t('studioSearchHistory')}
          placeholder={t('studioSearchHistory')}
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
      </label>
      <select
        aria-label={t('analyticsAnalysis')}
        {...{ [attribute]: true }}
        value={value}
        disabled={disabled}
        onChange={(event) => onChange(event.target.value)}
      >
        {!value && <option value="">{t('analyticsUnavailable')}</option>}
        {labels
          .filter(
            (entry) =>
              entry.id === value || entry.label.toLocaleLowerCase(i18n.language).includes(term),
          )
          .map((entry) => (
            <option key={entry.id} value={entry.id} title={entry.label}>
              {entry.label}
            </option>
          ))}
      </select>
    </div>
  );
}

export function DashboardKpi({
  label,
  value,
  unit,
  icon,
}: {
  label: string;
  value: string;
  unit?: string;
  icon?: React.ReactNode;
}) {
  return (
    <div className="dashboard-kpi">
      <dt>
        {icon}
        {label}
      </dt>
      <dd>
        {value}
        {unit && <small>{unit}</small>}
      </dd>
    </div>
  );
}

export function AnalysisContext({
  job,
  source,
  camera,
}: {
  job?: AnalysisJob;
  source?: { width: number; height: number; duration_seconds?: number | null } | null;
  camera?: string;
}) {
  const { t, i18n } = useTranslation();
  if (!job) return null;
  const number = new Intl.NumberFormat(regionalLocale(i18n.language), { maximumFractionDigits: 2 });
  return (
    <div className="dashboard-context">
      <strong className="ui-file-name" title={job.media_name ?? job.id}>
        {job.media_name ?? job.id}
      </strong>
      <Badge tone={job.status === 'completed' ? 'success' : 'neutral'}>
        {t(`labState_${job.status}`)}
      </Badge>
      <span>
        {t(`studio_${job.configuration.kind}`)}
        {camera &&
          job.configuration.kind === 'video' &&
          ` · ${t(`camera_${camera}`, { defaultValue: camera })}`}
        {source && ` · ${source.width} × ${source.height}`}
        {source?.duration_seconds != null && ` · ${number.format(source.duration_seconds)} s`}
      </span>
    </div>
  );
}
