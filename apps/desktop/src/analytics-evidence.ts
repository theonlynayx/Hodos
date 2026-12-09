export type Interval = [start: number, end: number];
export type AnalyticsBin = {
  start_seconds: number;
  passages: number;
  eligible_seconds: number;
  object_seconds: number;
  object_coverage_seconds: number;
};
type Point = [number, number];
export type AnalyticsReport = {
  source: {
    sha256: string;
    width: number;
    height: number;
    kind: string;
    duration_seconds?: number | null;
  } | null;
  source_analysis_id: string;
  methodology: string;
  camera_mode: string;
  coverage: Record<string, number | null>;
  models: Record<string, { id: string; checkpoint_sha256: string }>;
  indicators: {
    id: string;
    definition: string;
    unit: string;
    value: number | null;
    state: string;
    numerator: number | null;
    denominator: number | null;
    eligible_seconds: number;
    coverage: number | null;
    evidence: string[];
    limitations: string[];
  }[];
  bins: AnalyticsBin[];
  heatmap: number[][];
  trajectories: { track_id: number; label: string; start: Point; end: Point; seconds: number }[];
  geometry: {
    regions: { id: string; points: Point[] }[];
    lines: { id: string; start: Point; end: Point }[];
  };
  regions: Record<string, { group_seconds?: number }>;
  eligibility?: Record<string, Interval[]>;
};

export function mergeIntervals(intervals: Interval[]): Interval[] {
  const merged: Interval[] = [];
  for (const [start, end] of [...intervals].sort(([a], [b]) => a - b)) {
    if (end <= start) continue;
    const last = merged.at(-1);
    if (last && start <= last[1]) last[1] = Math.max(last[1], end);
    else merged.push([start, end]);
  }
  return merged;
}

export function coverageIntervals(intervals: Interval[], end: number) {
  const rows: { start: number; end: number; available: boolean }[] = [];
  let cursor = 0;
  for (const [start, finish] of mergeIntervals(intervals)) {
    if (start > cursor) rows.push({ start: cursor, end: start, available: false });
    rows.push({ start, end: finish, available: true });
    cursor = finish;
  }
  if (end > cursor) rows.push({ start: cursor, end, available: false });
  return rows;
}

export function occupancyPoints(bins: AnalyticsBin[], intervals: Interval[], width: number) {
  const coverage = mergeIntervals(intervals);
  return bins.flatMap<{ x: number; value: number | null; breakBefore?: boolean }>((bin) => {
    if (bin.object_coverage_seconds <= 0) return [{ x: bin.start_seconds, value: null }];
    const value = bin.object_seconds / bin.object_coverage_seconds;
    return coverage.flatMap(([start, end]) => {
      const left = Math.max(start, bin.start_seconds);
      const right = Math.min(end, bin.start_seconds + width);
      return right <= left
        ? []
        : [
            { x: left, value, breakBefore: true },
            { x: right, value },
          ];
    });
  });
}

export function eligiblePassageTotal(bins: AnalyticsBin[]): number | null {
  const eligible = bins.filter(({ eligible_seconds }) => eligible_seconds > 0);
  return eligible.length ? eligible.reduce((count, row) => count + row.passages, 0) : null;
}
