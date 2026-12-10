import { invoke, isTauri } from '@tauri-apps/api/core';
import type { AnalysisConfig, AnalysisJob, AnalysisResult, ModelChoice } from './analysis-types';

type Connection =
  | { status: 'starting' }
  | { status: 'unavailable'; reason: NativeError }
  | { status: 'ready'; port: number; token: string };

type NativeError =
  | 'interpreter_unavailable'
  | 'launch_failed'
  | 'startup_timeout'
  | 'startup_protocol'
  | 'exited';

export type EngineError = NativeError | 'desktop_required' | 'request_failed' | 'version_mismatch';

export class EngineConnectionError extends Error {
  constructor(readonly code: EngineError) {
    super(code);
  }
}

export class AnalysisRequestError extends Error {
  constructor(readonly code: string) {
    super(code);
  }
}

export interface Capabilities {
  os_name: string;
  os_release: string;
  architecture: string;
  python_version: string;
  logical_cpus: number | null;
  cpu_name?: string | null;
  memory_total_bytes: number;
  memory_available_bytes: number;
  gpu: {
    status: 'verified' | 'torch_not_installed' | 'cuda_unavailable' | 'probe_failed';
    torch_version: string | null;
    cuda_runtime: string | null;
    detail: string | null;
    devices: Array<{
      name: string;
      compute_capability: string;
      total_memory_bytes: number;
      free_memory_bytes: number;
      tensor_result: number;
    }>;
  };
}

type ResearchMetrics = Record<string, number>;

export interface ModelLabSummary {
  refinement?: Array<{
    id: string;
    source: string;
    family: 'detect' | 'instance' | 'semantic' | 'track';
    rows: Record<string, ResearchMetrics>;
  }>;
  datasets: Array<{
    id: string;
    name: string;
    status: string;
    splits: Record<string, number>;
    task: string;
    official_source: string;
    license: string;
    restrictions: string;
    annotation_format: string;
    limitations: string[];
    provenance: Record<string, unknown>;
    statistics: Record<string, unknown>;
  }>;
  models: Array<{
    id: string;
    architecture: string;
    status: string;
    evaluation_status: string;
    dataset_id: string | null;
    experiment_id: string | null;
    weight_sha256: string;
    license: string;
    restrictions: string;
    limitations: string[];
    metrics: ResearchMetrics;
    task: string;
    framework: string;
    initialization: Record<string, unknown>;
  }>;
  experiments: Array<{
    id: string;
    kind: string;
    status: string;
    dataset_id: string;
    created_at: string;
    metrics: ResearchMetrics;
    limitations?: string[];
    training?: Record<string, Array<[number, number]>>;
    per_class?: Record<string, Record<string, number>>;
    class_order?: string[];
    confusion_matrix?: number[][];
    architecture: string;
    configuration: Record<string, unknown>;
    observations: Record<string, unknown>;
    hardware: Record<string, unknown>;
    initialization: Record<string, unknown>;
    manifest_sha256: string;
    figures: string[];
    evaluation: Record<string, unknown>;
  }>;
  operational: Record<string, string>;
}

export async function readEngine() {
  if (!isTauri()) throw new EngineConnectionError('desktop_required');
  const connection = await invoke<Connection>('engine_connection');
  if (connection.status === 'unavailable') throw new EngineConnectionError(connection.reason);
  if (connection.status === 'starting') return null;

  const { port, token } = connection;
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    throw new EngineConnectionError('startup_protocol');
  }

  async function request<T>(
    path: string,
    signal: AbortSignal,
    options?: RequestInit,
    format: boolean | 'blob' = false,
  ) {
    const response = await fetch(`http://127.0.0.1:${port}/v1/${path}`, {
      ...options,
      headers: { ...options?.headers, Authorization: `Bearer ${token}` },
      cache: 'no-store',
      credentials: 'omit',
      redirect: 'error',
      signal: AbortSignal.any([signal, AbortSignal.timeout(options?.body ? 120_000 : 15_000)]),
    });
    if (
      !response.ok &&
      (path.startsWith('analysis') ||
        path.startsWith('geography') ||
        path.startsWith('projects') ||
        path === 'detection-models')
    ) {
      const error = (await response.json().catch(() => ({}))) as { detail?: unknown };
      throw new AnalysisRequestError(
        typeof error.detail === 'string' ? error.detail : 'request_failed',
      );
    }
    if (!response.ok) throw new EngineConnectionError('request_failed');
    if (format === 'blob') return (await response.blob()) as T;
    return (format ? await response.text() : await response.json()) as T;
  }

  return {
    async verify(signal: AbortSignal) {
      const [health, version] = await Promise.all([
        request<{ status: string }>('health', signal),
        request<{ engine: string; api: number }>('version', signal),
      ]);
      if (health.status !== 'ok' || version.api !== 1) {
        throw new EngineConnectionError('version_mismatch');
      }
      return version.engine;
    },
    capabilities(signal: AbortSignal) {
      return request<Capabilities>('capabilities', signal);
    },
    modelLab(signal: AbortSignal) {
      return request<ModelLabSummary>('model-lab', signal);
    },
    labFigure(experiment: string, figure: string, signal: AbortSignal) {
      return request<Blob>(
        `model-lab/${encodeURIComponent(experiment)}/figure/${encodeURIComponent(figure)}`,
        signal,
        undefined,
        'blob',
      );
    },
    localStorageStats(signal: AbortSignal) {
      return request<Record<string, number | null>>('local-storage', signal);
    },
    detectionModels: (signal: AbortSignal) => request<ModelChoice[]>('detection-models', signal),
    analysisJobs: (signal: AbortSignal) => request<AnalysisJob[]>('analysis', signal),
    startAnalysis: (
      file: File,
      configuration: AnalysisConfig,
      signal: AbortSignal,
      mediaId?: string,
      downstream = false,
    ) =>
      request<AnalysisJob>('analysis', signal, {
        method: 'POST',
        body: file,
        headers: {
          'Content-Type': 'application/octet-stream',
          'X-Hodos-Analysis': JSON.stringify(configuration),
          'X-Hodos-Media-Name': encodeURIComponent(file.name),
          ...(mediaId ? { 'X-Hodos-Media-Id': mediaId } : {}),
          ...(downstream ? { 'X-Hodos-Downstream': 'assessment' } : {}),
        },
      }),
    startBatch: (
      id: string,
      media: string[],
      configuration: AnalysisConfig,
      downstream: boolean,
      signal: AbortSignal,
    ) =>
      request<AnalysisJob[]>('analysis/batch', signal, {
        method: 'POST',
        body: JSON.stringify({ id, media, configuration, downstream }),
        headers: { 'Content-Type': 'application/json' },
      }),
    analysisEvents: (id: string, after: number, signal: AbortSignal) =>
      request<AnalysisJob[]>(`analysis/${id}/events?after=${after}`, signal),
    cancelAnalysis: (id: string, signal: AbortSignal) =>
      request<AnalysisJob>(`analysis/${id}/cancel`, signal, { method: 'POST' }),
    analysisResult: (id: string, signal: AbortSignal) =>
      request<AnalysisResult>(`analysis/${id}/result`, signal),
    project: <T>(
      path: string,
      signal: AbortSignal,
      options?: RequestInit,
      format: boolean | 'blob' = false,
    ) => request<T>(path ? `projects/${path}` : 'projects', signal, options, format),
    geography: <T>(path: string, signal: AbortSignal, options?: RequestInit, plain = false) =>
      request<T>(`geography/${path}`, signal, options, plain),
    assessmentMethod: <T>(signal: AbortSignal) => request<T>('assessment-method', signal),
    assess: <T>(id: string, body: object, signal: AbortSignal) =>
      request<T>(`analysis/${id}/assessment`, signal, {
        method: 'POST',
        body: JSON.stringify(body),
        headers: { 'Content-Type': 'application/json' },
      }),
    assessmentCsv: (id: string, body: object, signal: AbortSignal) =>
      request<string>(
        `analysis/${id}/assessment?csv=true`,
        signal,
        {
          method: 'POST',
          body: JSON.stringify(body),
          headers: { 'Content-Type': 'application/json' },
        },
        true,
      ),
    analytics: <T>(id: string, bin: number, signal: AbortSignal) =>
      request<T>(`analysis/${id}/analytics?bin_seconds=${bin}`, signal),
    analyticsCsv: (id: string, bin: number, signal: AbortSignal) =>
      request<string>(
        `analysis/${id}/analytics?bin_seconds=${bin}&csv=true`,
        signal,
        undefined,
        true,
      ),
  };
}

export async function recoverEngine() {
  if (isTauri()) await invoke('recover_engine');
}
