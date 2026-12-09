import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import type { ModelLabSummary } from './engine';
import { regionalLocale } from './preferences';

type Panel = NonNullable<ModelLabSummary['refinement']>[number];

export function HistoricalComparisons({ panels }: { panels: Panel[] }) {
  const { t, i18n } = useTranslation();
  const [selected, setSelected] = useState('');
  const [arms, setArms] = useState(['', '']);
  const panel = panels.find((item) => item.id === selected) ?? panels[0];
  const number = new Intl.NumberFormat(regionalLocale(i18n.language), { maximumFractionDigits: 5 });
  if (!panel) return null;
  const names = Object.keys(panel.rows);
  const left = names.includes(arms[0]) ? arms[0] : names[0];
  const right = names.includes(arms[1]) ? arms[1] : names[1];
  const metricKeys = [
    ...new Set([...Object.keys(panel.rows[left]), ...Object.keys(panel.rows[right])]),
  ];
  const format = (value?: number) =>
    value === undefined ? t('analyticsUnavailable') : number.format(value);
  return (
    <section className="panel historical-comparison" data-historical-comparison={panel.id}>
      <h2>{t('polishHistorical')}</h2>
      <div className="ui-toolbar">
        <label className="studio-field">
          {t('labMode_evaluation')}
          <select
            value={panel.id}
            onChange={(event) => {
              setSelected(event.target.value);
              setArms(['', '']);
            }}
          >
            {panels.map((item) => (
              <option key={item.id} value={item.id}>
                {t('polishPanel_' + item.id)}
              </option>
            ))}
          </select>
        </label>
        {[left, right].map((arm, index) => (
          <label className="studio-field" key={index}>
            {t(index === 0 ? 'polishFirstArm' : 'polishSecondArm')}
            <select
              value={arm}
              onChange={(event) =>
                setArms(index === 0 ? [event.target.value, right] : [left, event.target.value])
              }
            >
              {names.map((name) => (
                <option key={name}>{name}</option>
              ))}
            </select>
          </label>
        ))}
      </div>
      <p className="muted">{t('polishProtocol_' + panel.id)}</p>
      <details>
        <summary>{t('geoSource')}</summary>
        <code>{panel.source}</code>
      </details>
      {left === right ? (
        <p>{t('labComparisonBlocked')}</p>
      ) : (
        <div className="timeline-scroll">
          <table className="analytics-table">
            <thead>
              <tr>
                <th scope="col">{t('labMetric')}</th>
                <th scope="col">{left}</th>
                <th scope="col">{right}</th>
                <th scope="col">Δ</th>
              </tr>
            </thead>
            <tbody>
              {metricKeys.map((key) => {
                const before = panel.rows[left][key];
                const after = panel.rows[right][key];
                return (
                  <tr key={key}>
                    <th scope="row">
                      {t('polishMetric_' + key, { defaultValue: key.replaceAll('_', ' ') })}
                    </th>
                    <td>{format(before)}</td>
                    <td>{format(after)}</td>
                    <td>
                      {format(
                        before === undefined || after === undefined ? undefined : after - before,
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
