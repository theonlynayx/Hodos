import { invoke, isTauri } from '@tauri-apps/api/core';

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

export interface Capabilities {
  os_name: string;
  os_release: string;
  architecture: string;
  python_version: string;
  logical_cpus: number | null;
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
  datasets: Array<{ id: string; name: string; status: string; splits: Record<string, number> }>;
  models: Array<{
    id: string;
    architecture: string;
    status: string;
    evaluation_status: string;
    dataset_id: string | null;
    metrics: ResearchMetrics;
  }>;
  experiments: Array<{
    id: string;
    kind: string;
    status: string;
    dataset_id: string;
    created_at: string;
    metrics: ResearchMetrics;
  }>;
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
    path: 'health' | 'version' | 'capabilities' | 'model-lab',
    signal: AbortSignal,
  ) {
    const response = await fetch(`http://127.0.0.1:${port}/v1/${path}`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: 'no-store',
      credentials: 'omit',
      redirect: 'error',
      signal: AbortSignal.any([signal, AbortSignal.timeout(15_000)]),
    });
    if (!response.ok) throw new EngineConnectionError('request_failed');
    return (await response.json()) as T;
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
  };
}
