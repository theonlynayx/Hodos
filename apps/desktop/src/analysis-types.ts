export interface AnalysisModel {
  id: string;
  version: string;
  architecture: string;
  lifecycle: string;
  checkpoint_sha256: string;
}

export interface ModelChoice {
  model: AnalysisModel;
  classes: Array<{ id: number; name: string; model_id: number }>;
}

export type AnalysisStatus =
  | 'pending'
  | 'running'
  | 'cancelling'
  | 'cancelled'
  | 'completed'
  | 'failed'
  | 'interrupted';

export interface AnalysisConfig {
  model_id: string;
  kind: 'image' | 'video';
  extension: string;
  confidence: number;
  classes: number[];
  sample_hz: number;
  device: 'cuda' | 'cpu';
  allow_experimental: boolean;
}

export interface AnalysisJob {
  id: string;
  status: AnalysisStatus;
  configuration: AnalysisConfig;
  model: AnalysisModel;
  progress: {
    sequence: number;
    decoded_frames: number;
    analyzed_frames: number;
    total_frames: number | null;
    detections: number;
  };
  result_available: boolean;
  waiting_for_gpu: boolean;
  error: string | null;
}

export interface DetectionFrame {
  frame_index: number;
  timestamp_seconds: number | null;
  width: number;
  height: number;
  detections: Array<{
    canonical_id: number;
    model_class_id: number;
    label: string;
    confidence: number;
    box: { x1: number; y1: number; x2: number; y2: number };
  }>;
}

export interface AnalysisResult {
  id: string;
  status: AnalysisStatus;
  source: {
    width: number;
    height: number;
    bytes: number;
    sha256: string;
    duration_seconds: number | null;
    format: string;
  } | null;
  frames: DetectionFrame[];
  warnings: string[];
}
