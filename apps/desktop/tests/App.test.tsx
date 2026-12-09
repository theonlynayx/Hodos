import { RecentProjects } from '../src/RecentProjects';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import i18n from '../src/i18n';
import { App } from '../src/App';
import { EngineConnectionError, readEngine } from '../src/engine';

vi.mock('../src/engine', async (importOriginal) => {
  const original = await importOriginal<typeof import('../src/engine')>();
  return { ...original, readEngine: vi.fn() };
});

beforeEach(async () => {
  localStorage.clear();
  await i18n.changeLanguage('en');
  vi.mocked(readEngine).mockReset();
  vi.mocked(readEngine).mockRejectedValue(new EngineConnectionError('desktop_required'));
});

describe('desktop shell', () => {
  it('shows the real unavailable state and offers diagnostics', async () => {
    render(<App />);
    fireEvent.click(screen.getByRole('button', { name: 'Settings' }));
    fireEvent.click(screen.getByRole('button', { name: 'Performance' }));
    expect(
      await screen.findByText('Open Hodos in the desktop application to connect to its engine.'),
    ).toBeVisible();
    expect(screen.getByRole('status')).toHaveTextContent('Unavailable');
    const probes = vi.mocked(readEngine).mock.calls.length;
    fireEvent.click(screen.getByRole('button', { name: 'Check again' }));
    await waitFor(() => expect(vi.mocked(readEngine).mock.calls.length).toBeGreaterThan(probes));
  });

  it('keeps Risk unavailable when the local assessment engine cannot be reached', async () => {
    render(<App />);
    fireEvent.click(screen.getByRole('button', { name: 'Risk Assessment' }));
    expect(
      await screen.findByText('Assessment unavailable. Check the saved scene and configuration.'),
    ).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Calculate assessment' })).not.toBeInTheDocument();
  });

  it('shows geographic service failure without enabling online acquisition', async () => {
    render(<App />);
    fireEvent.click(screen.getByRole('button', { name: 'Spatial Map' }));
    expect(
      await screen.findByText('The geographic operation could not be completed.'),
    ).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Load roads' })).not.toBeInTheDocument();
  });

  it('exposes local project actions and requires an active project for its media', async () => {
    render(<App />);
    fireEvent.click(screen.getByRole('button', { name: 'Project' }));
    expect(screen.getByRole('button', { name: 'Create project' })).toBeVisible();
    expect(screen.getByRole('button', { name: 'Choose project manifest' })).toBeVisible();
    expect(screen.getByRole('button', { name: 'Choose project folder' })).toBeVisible();
    expect(screen.getByRole('button', { name: 'Choose archive file' })).toBeVisible();
    expect(screen.getByRole('button', { name: 'Open project' })).not.toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: 'Media' }));
    expect(screen.getByText('Open or create a project first.')).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Import media' })).not.toBeInTheDocument();
  });

  it('navigates to a planned workflow and collapses the navigation with accessible labels', async () => {
    render(<App />);
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Unavailable'));
    fireEvent.click(screen.getByRole('button', { name: 'Collapse navigation' }));
    expect(screen.getByRole('button', { name: 'Expand navigation' })).toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: 'Model Lab' }));
    expect(screen.getByRole('heading', { name: 'Model Lab' })).toBeVisible();
    expect(await screen.findByText(/Research records are unavailable/)).toBeVisible();
  });

  it('changes and persists locale and appearance', async () => {
    render(<App />);
    fireEvent.click(screen.getByRole('button', { name: 'Settings' }));
    const categories = within(screen.getByRole('navigation', { name: 'Settings' }));
    fireEvent.click(categories.getByRole('button', { name: 'Appearance' }));
    fireEvent.change(screen.getByRole('combobox', { name: 'Appearance' }), {
      target: { value: 'dark' },
    });
    fireEvent.click(categories.getByRole('button', { name: 'General' }));
    fireEvent.change(screen.getByLabelText('Language'), { target: { value: 'fr' } });
    expect(await screen.findByRole('heading', { name: 'Paramètres' })).toBeVisible();
    expect(document.documentElement).toHaveAttribute('lang', 'fr');
    expect(document.documentElement).toHaveAttribute('data-theme', 'dark');
    expect(localStorage.getItem('hodos.theme')).toBe('dark');
    fireEvent.change(screen.getByLabelText('Langue'), { target: { value: 'ko' } });
    expect(await screen.findByRole('heading', { name: '설정' })).toBeVisible();
    expect(localStorage.getItem('hodos.language')).toBe('ko');
  });

  it('presents data returned by the engine without assuming GPU readiness', async () => {
    vi.mocked(readEngine).mockResolvedValue({
      detectionModels: vi.fn(),
      analysisJobs: vi.fn().mockResolvedValue([]),
      startAnalysis: vi.fn(),
      startBatch: vi.fn(),
      analysisEvents: vi.fn(),
      cancelAnalysis: vi.fn(),
      analysisResult: vi.fn(),
      analytics: vi.fn(),
      analyticsCsv: vi.fn(),
      assessmentMethod: vi.fn(),
      assess: vi.fn(),
      assessmentCsv: vi.fn(),
      geography: vi.fn(),
      project: vi.fn().mockResolvedValue({ current: null, recent: [], warning: null }),
      verify: async () => '0.1.0.dev0',
      capabilities: async () => ({
        os_name: 'Windows',
        os_release: '11',
        architecture: 'AMD64',
        python_version: '3.12.14',
        logical_cpus: 12,
        memory_total_bytes: 32 * 1024 ** 3,
        memory_available_bytes: 8 * 1024 ** 3,
        gpu: {
          status: 'torch_not_installed',
          torch_version: null,
          cuda_runtime: null,
          detail: null,
          devices: [],
        },
      }),
      modelLab: async () => ({ datasets: [], models: [], experiments: [], operational: {} }),
      labFigure: vi.fn(),
      localStorageStats: vi.fn(),
    });
    render(<App />);
    fireEvent.click(screen.getByRole('button', { name: 'Settings' }));
    fireEvent.click(screen.getByRole('button', { name: 'Performance' }));
    expect(await screen.findByText('PyTorch not installed')).toBeVisible();
    expect(screen.getByRole('status')).toHaveTextContent('Connected');
    expect(screen.getByText('0.1.0.dev0')).toBeVisible();
    expect(screen.getByText('8 GiB of 32 GiB')).toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: 'Analytics' }));
    expect(await screen.findByText('Complete a scene analysis in Analysis Studio.')).toBeVisible();
  });

  it('shows registered research records, lifecycle status and reported metrics', async () => {
    vi.mocked(readEngine).mockResolvedValue({
      detectionModels: vi.fn(),
      analysisJobs: vi.fn(),
      startAnalysis: vi.fn(),
      startBatch: vi.fn(),
      analysisEvents: vi.fn(),
      cancelAnalysis: vi.fn(),
      analysisResult: vi.fn(),
      analytics: vi.fn(),
      analyticsCsv: vi.fn(),
      assessmentMethod: vi.fn(),
      assess: vi.fn(),
      assessmentCsv: vi.fn(),
      geography: vi.fn(),
      project: vi.fn().mockResolvedValue({ current: null, recent: [], warning: null }),
      verify: async () => '0.2.0.dev0',
      capabilities: async () => {
        throw new Error('no capability fixture');
      },
      modelLab: async () => ({
        operational: {},
        datasets: [
          {
            id: 'fixture-data',
            name: 'Fixture dataset',
            status: 'validated',
            splits: { train: 3, val: 2 },
            task: 'detect',
            official_source: '',
            license: '',
            restrictions: '',
            annotation_format: '',
            limitations: [],
            provenance: {},
            statistics: {},
          },
        ],
        models: [
          {
            id: 'fixture-model',
            architecture: 'yolo11n',
            status: 'pilot_trained',
            evaluation_status: 'evaluated',
            dataset_id: 'fixture-data',
            experiment_id: 'fixture-run',
            weight_sha256: 'a'.repeat(64),
            license: 'fixture-license',
            restrictions: 'fixture-restrictions',
            limitations: [],
            metrics: { 'metrics/mAP50(B)': 0.42 },
            task: 'detect',
            framework: 'Ultralytics',
            initialization: {},
          },
        ],
        experiments: [
          {
            id: 'fixture-run',
            kind: 'pilot',
            status: 'completed',
            dataset_id: 'fixture-data',
            created_at: '2026-12-02Z',
            metrics: {},
            architecture: 'yolo11n',
            configuration: {},
            initialization: {},
            observations: {},
            hardware: {},
            manifest_sha256: '',
            figures: [],
            evaluation: {},
          },
        ],
      }),
      labFigure: vi.fn(),
      localStorageStats: vi.fn(),
    });
    render(<App />);
    fireEvent.click(screen.getByRole('button', { name: 'Model Lab' }));
    fireEvent.click(screen.getByRole('tab', { name: 'Models' }));
    expect(await screen.findByText(/Pilot-trained/)).toBeVisible();
    expect(screen.getByText('0.42')).toBeVisible();
    fireEvent.click(screen.getByRole('tab', { name: 'Datasets' }));
    expect(screen.getAllByText('Fixture dataset')).toHaveLength(2);
    fireEvent.click(screen.getByRole('tab', { name: 'Experiments' }));
    expect(screen.getByText('fixture-run')).toBeVisible();
  });
});

describe('recent project list', () => {
  it('supports text filtering and keeps missing locations in the secondary list', () => {
    const onOpen = vi.fn().mockResolvedValue(undefined);
    render(
      <RecentProjects
        rows={[
          {
            path: 'C:/work/good',
            name: 'High street',
            available: true,
            opened_at: '2026-12-04T12:00:00Z',
          },
          {
            path: 'D:/away',
            name: 'Old school',
            available: false,
            pinned: true,
            opened_at: '2026-12-04T12:10:00Z',
          },
        ]}
        onOpen={onOpen}
        onUpdate={vi.fn()}
      />,
    );
    expect(screen.getByRole('button', { name: /High street/ })).toBeVisible();
    expect(screen.getByText('Old school')).not.toBeVisible();
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'high street' } });
    expect(screen.queryByText('Old school')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /High street/ }));
    expect(onOpen).toHaveBeenCalledWith('C:/work/good');
  });
});
