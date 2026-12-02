import { fireEvent, render, screen, waitFor } from '@testing-library/react';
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
    expect(
      await screen.findByText('Open Hodos in the desktop application to connect to its engine.'),
    ).toBeVisible();
    expect(screen.getByRole('status')).toHaveTextContent('Unavailable');
    fireEvent.click(screen.getByRole('button', { name: 'Check again' }));
    await waitFor(() => expect(readEngine).toHaveBeenCalledTimes(2));
  });

  it('navigates to a planned workflow and collapses the navigation with accessible labels', async () => {
    render(<App />);
    await screen.findByText('Open Hodos in the desktop application to connect to its engine.');
    fireEvent.click(screen.getByRole('button', { name: 'Collapse navigation' }));
    expect(screen.getByRole('button', { name: 'Expand navigation' })).toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: 'Model Lab' }));
    expect(screen.getByRole('heading', { name: 'Model Lab' })).toBeVisible();
    expect(screen.getByText(/no eligible production models/)).toBeVisible();
  });

  it('changes and persists locale and appearance', async () => {
    render(<App />);
    fireEvent.click(screen.getByRole('button', { name: 'Settings' }));
    fireEvent.change(screen.getByLabelText('Appearance'), { target: { value: 'dark' } });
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
    });
    render(<App />);
    expect(await screen.findByText('PyTorch not installed')).toBeVisible();
    expect(screen.getByRole('status')).toHaveTextContent('Connected');
    expect(screen.getByText('0.1.0.dev0')).toBeVisible();
    expect(screen.getByText('8 GiB of 32 GiB')).toBeVisible();
  });
});
