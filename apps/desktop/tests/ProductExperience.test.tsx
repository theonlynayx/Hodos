import { AnalyticsWorkspace } from '../src/AnalyticsWorkspace';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import i18n from '../src/i18n';
import { RiskWorkspace } from '../src/RiskWorkspace';
import { AnalysisStudio } from '../src/AnalysisStudio';
import { AnalysisRequestError, readEngine } from '../src/engine';
import type { AnalysisJob } from '../src/analysis-types';

vi.mock('../src/engine', async (importOriginal) => {
  const original = await importOriginal<typeof import('../src/engine')>();
  return { ...original, readEngine: vi.fn() };
});

const job = {
  id: 'saved-scene',
  status: 'completed',
  configuration: { task: 'scene', kind: 'image' },
  model: { id: 'registered-fixture' },
  result_available: true,
  waiting_for_gpu: false,
  progress: { sequence: 1, decoded_frames: 1, analyzed_frames: 1, total_frames: 1, detections: 0 },
} as AnalysisJob;

const complete = {
  state: 'complete',
  value: 0,
  known_points: 0,
  available_weight: 1,
  lower: 0,
  upper: 0,
};
const unavailable = {
  state: 'unavailable',
  value: null,
  known_points: 0,
  available_weight: 0,
  lower: 0,
  upper: 100,
};

beforeEach(async () => {
  vi.mocked(readEngine).mockReset();
  await i18n.changeLanguage('en');
});

describe('assessment evidence presentation', () => {
  it.each(['complete', 'partial', 'unavailable'])(
    'labels the %s assessability state',
    async (state) => {
      const partial = { ...unavailable, state: 'partial', available_weight: 0.55, upper: 45 };
      const overall = state === 'complete' ? complete : state === 'partial' ? partial : unavailable;
      vi.mocked(readEngine).mockResolvedValue({
        analysisJobs: async () => [job],
        assessmentMethod: vi.fn().mockResolvedValue({
          configuration: {
            dimension_weights: { T: 0.25, I: 0.25, E: 0.25, C: 0.25 },
            indicator_weights: { motor_flow: 0.5 },
            normalizers: {},
            minimum_coverage: { motor_flow: 0.5 },
            missing_scenario: 0.5,
          },
          registry: {},
        }),
        assess: vi.fn().mockResolvedValue({
          srri: overall,
          dqi: complete,
          dimensions: {
            T: complete,
            I: state === 'complete' ? complete : unavailable,
            E: state === 'complete' ? complete : unavailable,
            C: state === 'complete' ? complete : unavailable,
          },
          dimension_contributions: {
            T: 0,
            I: 0,
            E: 0,
            C: 0,
          },
          missing_indicators: state === 'complete' ? [] : ['reviewed_visibility'],
          priority_drivers: [],
          contributions: [
            {
              id: 'reviewed_visibility',
              dimension: 'E',
              input_state: 'unsupported',
              state: 'unsupported',
              source: 'unsupported',
              raw: null,
              score: null,
              weight: 1,
              points: null,
              coverage: null,
              eligible_seconds: null,
              inputs: [],
              evidence: [],
            },
          ],
          models: {},
          sensitivity: [],
          quality: {},
        }),
      } as unknown as Awaited<ReturnType<typeof readEngine>>);
      const { container } = render(<RiskWorkspace />);
      fireEvent.click(await screen.findByRole('button', { name: 'Calculate assessment' }));
      await screen.findByText('SRRI · Intervention priority');
      const missing = container.querySelector('[data-risk-dimension-state="unavailable"]');
      if (state === 'complete') {
        expect(missing).toBeNull();
        expect(
          within(container.querySelector('[data-risk-summary]')!).getByText(/0 \/ 100/),
        ).toBeVisible();
      } else {
        expect(missing).toBeVisible();
        expect(missing?.querySelector('[data-risk-known-points]')).toBeNull();
        expect(screen.getByText(/A complete score is unavailable/)).toBeVisible();
        expect(
          within(container.querySelector('[data-risk-quality]')!).getByText(/0 \/ 100/),
        ).toBeVisible();
      }
      expect(
        container.querySelector('[data-risk-dimension-state="complete"] [data-risk-known-points]'),
      ).toHaveTextContent('0');
      expect(container.querySelector('[data-risk-indicator-state="unsupported"]')).toBeVisible();
    },
  );
});

describe('studio job bar and resume', () => {
  it('recovers active jobs, exposes real frame progress, and requests cancellation', async () => {
    const running = { ...job, status: 'running', result_available: false } as AnalysisJob;
    const cancelAnalysis = vi.fn().mockResolvedValue({ ...running, status: 'cancelling' });
    vi.mocked(readEngine).mockResolvedValue({
      analysisJobs: async () => [running],
      detectionModels: async () => [],
      analysisEvents: vi.fn().mockResolvedValue([]),
      cancelAnalysis,
    } as unknown as Awaited<ReturnType<typeof readEngine>>);
    render(<AnalysisStudio />);
    const bar = screen.getByRole('region', { name: 'Analysis job' });
    expect(await within(bar).findByText('Running')).toBeVisible();
    expect(within(bar).getByRole('progressbar')).toHaveAttribute('value', '1');
    fireEvent.click(within(bar).getByRole('button', { name: 'Cancel' }));
    expect(await within(bar).findByText('Cancelling')).toBeVisible();
    expect(cancelAnalysis).toHaveBeenCalledWith(job.id, expect.any(AbortSignal));
  });

  it.each(['media_missing', 'media_changed'])(
    'preserves a reopened result when restoration reports %s',
    async (code) => {
      const source = { width: 25, height: 25, format: 'jpeg', sha256: 'a'.repeat(64), bytes: 20 };
      const project = vi.fn((path: string) =>
        path.endsWith('/media') && path.includes('/analyses/')
          ? Promise.resolve({
              id: 'verified-media',
              sha256: source.sha256,
              size: 20,
              name: 'original.jpg',
            })
          : Promise.reject(new AnalysisRequestError(code)),
      );
      vi.mocked(readEngine).mockResolvedValue({
        analysisJobs: async () => [job],
        detectionModels: async () => [],
        analysisEvents: async () => [job],
        analysisResult: async () => ({
          id: job.id,
          source,
          frames: [],
          warnings: [],
          configuration: job.configuration,
        }),
        project,
      } as unknown as Awaited<ReturnType<typeof readEngine>>);
      const { container } = render(
        <AnalysisStudio projectId="project" initialJob={job.id} onRelink={vi.fn()} />,
      );
      expect(await screen.findByRole('button', { name: 'Open Media to relink' })).toBeVisible();
      expect(container.querySelector(`[data-studio-restore="${code}"]`)).toBeVisible();
      expect(container.querySelector('.studio-media img, .studio-media video')).toBeNull();
      expect(container.querySelector('[data-analysis-status="completed"]')).toBeVisible();
      await waitFor(() =>
        expect(project).toHaveBeenCalledWith(
          'current/media/verified-media/content',
          expect.any(AbortSignal),
          undefined,
          'blob',
        ),
      );
    },
  );
});

describe('project scene context', () => {
  it('opens an eligible saved scene and publishes a different selection', async () => {
    const earlier = { ...job, id: 'earlier', media_name: 'Earlier clip' };
    const selected = { ...job, id: 'preferred', media_name: 'Preferred clip' };
    const analytics = vi.fn().mockRejectedValue(new Error('fixture has no analytics report'));
    vi.mocked(readEngine).mockResolvedValue({
      analysisJobs: vi.fn().mockResolvedValue([earlier, selected]),
      analytics,
    } as unknown as Awaited<ReturnType<typeof readEngine>>);
    const change = vi.fn();
    render(<AnalyticsWorkspace initialJob={selected.id} onSceneChange={change} />);
    const scene = await screen.findByRole('option', { name: /Preferred clip/ });
    expect(scene).toBeVisible();
    const selector = scene.closest('select')!;
    await waitFor(() => expect(selector).toHaveValue(selected.id));
    expect(analytics).toHaveBeenCalledWith(
      selected.id,
      expect.any(Number),
      expect.any(AbortSignal),
    );
    fireEvent.change(selector, { target: { value: earlier.id } });
    expect(change).toHaveBeenCalledWith(earlier.id);
  });

  it('ignores a scene that is absent from the current project listing', async () => {
    const analytics = vi.fn().mockRejectedValue(new Error('fixture has no analytics report'));
    vi.mocked(readEngine).mockResolvedValue({
      analysisJobs: vi.fn().mockResolvedValue([job]),
      analytics,
    } as unknown as Awaited<ReturnType<typeof readEngine>>);
    render(<AnalyticsWorkspace initialJob="old-project-scene" />);
    await waitFor(() =>
      expect(analytics).toHaveBeenCalledWith(job.id, expect.any(Number), expect.any(AbortSignal)),
    );
    expect(analytics).not.toHaveBeenCalledWith(
      'old-project-scene',
      expect.anything(),
      expect.anything(),
    );
  });
});

it('charts eligible passage counts while preserving missing intervals as gaps', async () => {
  vi.mocked(readEngine).mockResolvedValue({
    analysisJobs: vi.fn().mockResolvedValue([job]),
    analytics: vi.fn().mockResolvedValue({
      source_analysis_id: job.id,
      camera_mode: 'stationary',
      methodology: 'fixture',
      coverage: {
        sampled_frames: 5,
        processed_frames: 5,
        objects_seconds: 4,
        semantic_available_seconds: 2,
      },
      indicators: [],
      models: {},
      trajectories: [],
      heatmap: [],
      regions: {},
      geometry: { regions: [], lines: [] },
      bins: [
        {
          start_seconds: 0,
          passages: 0,
          eligible_seconds: 4,
          object_seconds: 6,
          object_coverage_seconds: 4,
        },
        {
          start_seconds: 5,
          passages: 0,
          eligible_seconds: 0,
          object_seconds: 0,
          object_coverage_seconds: 0,
        },
        {
          start_seconds: 10,
          passages: 3,
          eligible_seconds: 4,
          object_seconds: 3,
          object_coverage_seconds: 4,
        },
      ],
    }),
  } as unknown as Awaited<ReturnType<typeof readEngine>>);
  const { container } = render(<AnalyticsWorkspace />);
  const figure = await screen.findByRole('group', { name: 'Measured passages over time' });
  expect(figure.querySelectorAll('.chart-bar')).toHaveLength(2);
  expect(figure.querySelectorAll('.chart-gap')).toHaveLength(1);
  const rows = container.querySelectorAll<HTMLTableRowElement>(
    '[data-analytics-timeline] tbody tr',
  );
  expect(rows[0].cells[1]).toHaveTextContent('0');
  expect(rows[1].cells[1]).toHaveTextContent('Unavailable');
});
