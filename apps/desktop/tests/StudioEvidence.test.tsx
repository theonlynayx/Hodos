import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { StudioSummary, summarizeStudio } from '../src/StudioSummary';
import { alignedStudioFrame } from '../src/studio-timing';
import type { AnalysisResult, DetectionFrame } from '../src/analysis-types';
import i18n from '../src/i18n';

const frame: DetectionFrame = {
  frame_index: 1,
  timestamp_seconds: 2,
  width: 640,
  height: 480,
  detections: [
    {
      canonical_id: 0,
      model_class_id: 0,
      label: 'person',
      confidence: 0.8,
      box: { x1: 10, x2: 20, y1: 10, y2: 20 },
    },
  ],
};
const photo = {
  configuration: { kind: 'image', device: 'cuda' },
  started_at: '2026-12-08T12:00:00Z',
  completed_at: '2026-12-08T12:00:03Z',
  frames: [frame],
  decoded_frames: 1,
} as AnalysisResult;

describe('Studio evidence', () => {
  it('rejects stale predictions while seeking and outside the analyzed frame tolerance', () => {
    const options = { video: true, verified: true, seeking: false };
    expect(alignedStudioFrame(frame, 2, 0.02, options)).toBe(frame);
    expect(alignedStudioFrame(frame, 2.2, 0.02, options)).toBeUndefined();
    expect(alignedStudioFrame(frame, 2, 0.02, { ...options, seeking: true })).toBeUndefined();
    expect(alignedStudioFrame(frame, 2, 0.02, { ...options, verified: false })).toBeUndefined();
  });

  it('counts frame-level detections without treating them as tracks or passages', () => {
    const scene = summarizeStudio({ ...photo, frames: [frame, { ...frame, frame_index: 2 }] });
    expect(scene.classes).toEqual([['person', 2]]);
    expect(scene.detections).toBe(2);
    expect(scene.directions).toBeNull();
    expect(scene.elapsed).toBe(3);
  });

  it('omits temporal and tracking metrics in a photograph summary', async () => {
    await i18n.changeLanguage('en');
    render(<StudioSummary result={photo} />);
    expect(screen.getByText('Frame-level detections')).toBeVisible();
    expect(screen.queryByText('Analyzed / decoded frames')).not.toBeInTheDocument();
    expect(screen.queryByText('Tracks')).not.toBeInTheDocument();
  });
});
