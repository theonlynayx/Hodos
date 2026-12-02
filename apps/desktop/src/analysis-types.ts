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
  tasks: AnalysisTask[];
}

export type AnalysisTask = 'detect' | 'track' | 'instance' | 'track_instance' | 'semantic';
export type CameraMode = 'stationary' | 'mobile' | 'unknown';
export type ScenePoint = [number, number];
export interface CountingLine {
  id: string;
  start: ScenePoint;
  end: ScenePoint;
}
export interface CountingRegion {
  id: string;
  points: ScenePoint[];
}
export interface Track {
  id: number;
  canonical_id: number;
  label: string;
  duration_seconds: number;
  mean_confidence: number;
  trajectory: Array<{ frame_index: number; anchor: ScenePoint; continuous: boolean }>;
  lifecycle: Array<{ state: string; seconds: number; reason: string | null }>;
  dwell_seconds: Record<string, number>;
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
  image_size?: number;
  task?: AnalysisTask;
  camera_mode?: CameraMode;
  tracking?: { lines: CountingLine[]; regions: CountingRegion[]; lost_seconds?: number };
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
    track_id?: number | null;
    mask?: ScenePoint[][] | null;
  }>;
  semantic?: {
    width: number;
    height: number;
    data: string;
    observed_canonical_ids: number[];
  } | null;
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
  configuration?: AnalysisConfig;
  semantic_taxonomy?: {
    version: string;
    unsupported: string[];
    classes?: Array<{ id: number; name: string; color?: string }>;
  } | null;
  tracking?: {
    camera_mode: CameraMode;
    counting_enabled: boolean;
    unique_tracks: Record<string, number>;
    passage_counts: Record<string, Record<string, Record<string, number>>>;
    tracks: Track[];
    events: Array<{
      track_id: number;
      geometry_id: string;
      canonical_id: number;
      kind: string;
      direction: string | null;
      seconds: number;
    }>;
  } | null;
}
