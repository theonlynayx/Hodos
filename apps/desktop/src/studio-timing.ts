import type { DetectionFrame } from './analysis-types';

export function alignedStudioFrame(
  frame: DetectionFrame | undefined,
  time: number,
  tolerance: number,
  { video, verified, seeking }: { video: boolean; verified: boolean; seeking: boolean },
): DetectionFrame | undefined {
  if (!frame || !verified || seeking) return undefined;
  if (
    video &&
    (frame.timestamp_seconds === null || Math.abs(frame.timestamp_seconds - time) > tolerance)
  )
    return undefined;
  return frame;
}
