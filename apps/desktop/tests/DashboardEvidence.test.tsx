import { describe, expect, it } from 'vitest';
import {
  coverageIntervals,
  eligiblePassageTotal,
  occupancyPoints,
} from '../src/analytics-evidence';

const bin = {
  start_seconds: 0,
  passages: 0,
  eligible_seconds: 4,
  object_seconds: 8,
  object_coverage_seconds: 4,
};

describe('Analytics observation windows', () => {
  it('distinguishes measured zero from unavailable passages', () => {
    expect(eligiblePassageTotal([bin])).toBe(0);
    expect(eligiblePassageTotal([{ ...bin, eligible_seconds: 0 }])).toBeNull();
  });

  it('shows the bins only over supported intervals and breaks at internal gaps', () => {
    expect(
      occupancyPoints(
        [bin],
        [
          [0, 2],
          [2, 3],
          [4, 5],
        ],
        5,
      ),
    ).toEqual([
      { x: 0, value: 2, breakBefore: true },
      { x: 3, value: 2 },
      { x: 4, value: 2, breakBefore: true },
      { x: 5, value: 2 },
    ]);
    expect(occupancyPoints([bin], [], 5)).toEqual([]);
  });

  it('preserves observed zero occupancy with explicit unavailable periods', () => {
    expect(occupancyPoints([{ ...bin, object_seconds: 0 }], [[0, 4]], 5)[0].value).toBe(0);
    expect(
      coverageIntervals(
        [
          [1, 2],
          [2, 3],
          [4, 5],
        ],
        6,
      ),
    ).toEqual([
      { start: 0, end: 1, available: false },
      { start: 1, end: 3, available: true },
      { start: 3, end: 4, available: false },
      { start: 4, end: 5, available: true },
      { start: 5, end: 6, available: false },
    ]);
  });
});
