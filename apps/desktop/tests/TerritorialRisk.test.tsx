import { describe, expect, it, vi } from 'vitest';
import type { GeographicStudy } from '../src/SpatialWorkspace';
import { territorialCounts } from '../src/TerritorialRisk';

vi.mock('../src/StudyMap', () => ({ StudyMap: () => null }));

const segment = (
  overrides: Partial<GeographicStudy['segments'][number]>,
): GeographicStudy['segments'][number] => ({
  segment_id: 'segment',
  state: 'unobserved',
  observations: [],
  illustrative_observations: [],
  excluded_observations: [],
  srri: null,
  srri_bounds: null,
  dqi: null,
  dqi_bounds: null,
  eligible_seconds: null,
  coverage: null,
  completeness: null,
  reasons: [],
  missing_indicators: [],
  capture_dates: [],
  camera_modes: [],
  pooled: {},
  ...overrides,
});

describe('Territorial coverage', () => {
  it('keeps confirmed and simulated links separate and counts only available bounds', () => {
    expect(
      territorialCounts([
        segment({ state: 'complete', observations: ['confirmed'], srri_bounds: [0, 0] }),
        segment({ state: 'partial', simulated_observations: ['a', 'b'], srri_bounds: [15, 70] }),
        segment({ state: 'incomparable', observations: ['c', 'd'] }),
        segment({ illustrative_observations: ['excluded'] }),
      ]),
    ).toEqual({
      total: 4,
      associated: 3,
      confirmed: 2,
      simulated: 1,
      complete: 1,
      partial: 1,
      unavailable: 2,
    });
  });
});
