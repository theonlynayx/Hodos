import { afterEach, describe, expect, it, vi } from 'vitest';
import { createElement } from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { comparisonCompatible, epochPoints } from '../src/ModelLab';
import { defaults, readDefaults, regionalLocale, writeDefaults } from '../src/preferences';
import type { ModelLabSummary } from '../src/engine';
import { EpochSeries } from '../src/ScientificCharts';

const base: ModelLabSummary['experiments'][number] = {
  id: 'baseline',
  kind: 'evaluation',
  status: 'completed',
  architecture: 'yolo11n',
  dataset_id: 'development',
  manifest_sha256: 'sha',
  created_at: '',
  configuration: { imgsz: 640 },
  observations: { evaluation_protocol: { conf: 0.001, iou: 0.7 } },
  evaluation: { measurements: { evaluated_images: 8 } },
  figures: [],
  hardware: {},
  metrics: {},
  initialization: {},
};

describe('registered scientific evidence', () => {
  it('draws separate traces across missing epochs and exposes visibility controls', () => {
    const toggle = vi.fn();
    const { container } = render(
      createElement(EpochSeries, {
        title: 'Recorded performance',
        timeUnit: 'Epoch',
        unit: 'Fraction',
        series: [
          {
            id: 'ap',
            label: 'AP',
            points: epochPoints([
              [1, 0],
              [2, 0.2],
              [4, 0.4],
            ]),
          },
          {
            id: 'recall',
            label: 'Recall',
            points: epochPoints([
              [1, 0.1],
              [2, 0.2],
            ]),
          },
        ],
        hidden: ['recall'],
        onToggle: toggle,
      }),
    );
    const trace = container.querySelector('[data-chart-series=ap] path')?.getAttribute('d');
    expect(trace?.match(/M/g)).toHaveLength(2);
    expect(container.querySelectorAll('[data-chart-series=ap] circle')).toHaveLength(3);
    expect(container.querySelector('[data-chart-series=recall]')).toBeNull();
    fireEvent.click(screen.getByRole('checkbox', { name: 'Recall' }));
    expect(toggle).toHaveBeenCalledWith('recall');
  });
  it('blocks differing data, thresholds and training-only records', () => {
    expect(comparisonCompatible(base, { ...base, id: 'candidate' })).toBe(true);
    expect(
      comparisonCompatible(base, { ...base, id: 'candidate', manifest_sha256: 'different' }),
    ).toBe(false);
    expect(comparisonCompatible(base, { ...base, id: 'candidate', kind: 'pilot' })).toBe(false);
    expect(
      comparisonCompatible(base, { ...base, id: 'candidate', configuration: { imgsz: 512 } }),
    ).toBe(false);
    expect(
      comparisonCompatible(base, {
        ...base,
        id: 'candidate',
        observations: { evaluation_protocol: { conf: 0.2, iou: 0.7 } },
      }),
    ).toBe(false);
  });
  it('breaks curves at missing epochs and retains measured zero', () => {
    expect(
      epochPoints([
        [5, 0.2],
        [1, 0],
        [2, 0.1],
      ]),
    ).toEqual([
      { x: 1, value: 0, breakBefore: false },
      { x: 2, value: 0.1, breakBefore: false },
      { x: 5, value: 0.2, breakBefore: true },
    ]);
  });
});

describe('application defaults', () => {
  afterEach(() => localStorage.clear());
  it('round trips defaults and keeps the language separate from regional formatting', () => {
    const original = {
      ...defaults,
      locale: 'ko' as const,
      analysis: { ...defaults.analysis, confidence: 0.47 },
    };
    writeDefaults(original);
    expect(readDefaults()).toEqual(original);
    expect(regionalLocale('fr')).toBe('ko');
  });
  it('normalizes impossible saved analysis configuration', () => {
    localStorage.setItem(
      'hodos.defaults',
      '{"analysis":{"task":"arbitrary","confidence":2,"sampling":0}}',
    );
    expect(readDefaults().analysis).toEqual(defaults.analysis);
  });
});
