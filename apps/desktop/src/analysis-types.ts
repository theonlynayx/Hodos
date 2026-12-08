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
  preferred?: boolean;
}

export type AnalysisTask =
  | 'detect'
  | 'track'
  | 'instance'
  | 'track_instance'
  | 'semantic'
  | 'scene';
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
  scene?: {
    semantic_model_id: string;
    detector_model_id?: string;
    semantic_interval_seconds: number;
    semantic_max_age_seconds: number;
  };
}

export interface AnalysisJob {
  id: string;
  media_name?: string | null;
  media_id?: string | null;
  batch_id?: string | null;
  downstream?: 'pending' | 'ready' | 'error' | 'skipped' | null;
  status: AnalysisStatus;
  configuration: AnalysisConfig;
  model: AnalysisModel;
  progress: {
    sequence: number;
    updated_at?: string;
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
    mask_raster?: {
      encoding: 'row-rle-v1';
      width: number;
      height: number;
      counts: number[];
    } | null;
  }>;
  semantic?: {
    width: number;
    height: number;
    data: string;
    observed_canonical_ids: number[];
  } | null;
  scene?: SceneFrame | null;
}

export type SceneState =
  | 'observed'
  | 'uncertain'
  | 'not_detected'
  | 'unknown'
  | 'unsupported'
  | 'not_applicable';
export interface SceneObservation {
  id: string;
  kind: string;
  state: SceneState;
  completeness: 'complete' | 'partial' | 'unavailable';
  object_ids: number[];
  track_ids: number[];
  models: string[];
  region: string | null;
  reasons: string[];
  surface?: {
    label: string | null;
    fraction: number | null;
    sample_box: [number, number, number, number];
    anchor: ScenePoint;
  } | null;
}
export interface SceneFrame {
  identity: { index: number; seconds: number | null };
  stages: Record<string, { status: string; code?: string | null }>;
  semantic: { status: 'current' | 'aged' | 'unavailable'; age_seconds: number | null };
  objects: Array<{ id: number; association: string; track_id: number | null }>;
  observations: SceneObservation[];
}
export interface SceneResult {
  models: Record<string, AnalysisModel & { limits: string[]; reliability: Record<string, number> }>;
  capabilities: Record<string, SceneState>;
  events: Array<{
    id: number;
    kind: string;
    state: SceneState;
    start_seconds: number;
    end_seconds: number;
    duration_seconds: number;
    track_ids: number[];
  }>;
  limits: string[];
}

export interface AnalysisResult {
  id: string;
  status: AnalysisStatus;
  model: AnalysisModel;
  started_at: string;
  completed_at: string;
  decoded_frames: number;
  source: {
    width: number;
    height: number;
    bytes: number;
    sha256: string;
    duration_seconds: number | null;
    fps?: number | null;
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
  scene?: SceneResult | null;
}
