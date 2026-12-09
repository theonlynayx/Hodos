import { render, screen, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { RecentProjects } from '../src/RecentProjects';
import { ProjectDashboard } from '../src/ProjectDashboard';
import type { ProjectState } from '../src/ProjectWorkspace';
import i18n from '../src/i18n';

beforeEach(async () => {
  await i18n.changeLanguage('en');
});

describe('library workspace provenance and coverage', () => {
  it('keeps synthetic and missing projects in separate sections', () => {
    const rows: ProjectState['recent'] = [
      { path: '/research', name: 'Same name', opened_at: '', available: true, kind: 'research' },
      { path: '/synthetic', name: 'Same name', opened_at: '', available: true, kind: 'synthetic' },
      { path: '/missing', name: 'Unavailable study', opened_at: '', available: false },
    ];
    render(<RecentProjects rows={rows} onOpen={vi.fn()} onUpdate={vi.fn()} />);
    const synthetic = screen.getByText('Synthetic verification projects').closest('details')!;
    expect(within(synthetic).getByText('Same name')).toBeInTheDocument();
    const recovery = screen.getByText(/unavailable projects/i).closest('details')!;
    expect(within(recovery).getByText('Unavailable study')).toBeInTheDocument();
    expect(screen.getAllByText('Same name')).toHaveLength(2);
  });

  it('uses the persisted media inventory as the analysis coverage denominator', () => {
    render(
      <ProjectDashboard
        mode="overview"
        project={{
          id: 'sample',
          path: '/project',
          metadata: { name: 'Coverage study', description: '' },
          database_version: 2,
          sites: [],
          analyses: [],
          overview: { media: 9, analyzed_media: 3, evaluations: 2, recommendations: 0 },
        }}
        onMap={vi.fn()}
        onResult={vi.fn()}
      />,
    );
    expect(screen.getByText('Distinct media analyzed')).toBeInTheDocument();
    expect(screen.getByText('3 / 9')).toBeVisible();
  });
});
