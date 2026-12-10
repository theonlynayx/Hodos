import { useEffect, useReducer, useState } from 'react';
import { EngineConnectionError, readEngine, recoverEngine } from './engine';
import type { Capabilities, EngineError } from './engine';

export type EngineStatus =
  | { status: 'checking' }
  | { status: 'unavailable'; reason: EngineError }
  | { status: 'connected'; version: string; capabilities?: Capabilities; probeFailed?: boolean };

export function useEngine() {
  const [state, setState] = useState<EngineStatus>({ status: 'checking' });
  const [attempt, retry] = useReducer((version: number) => version + 1, 0);

  function refresh() {
    void recoverEngine()
      .catch(() => undefined)
      .finally(retry);
  }

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    const started = Date.now();
    let timer: ReturnType<typeof setTimeout>;
    let wasConnected = false;

    async function poll() {
      try {
        const engine = await readEngine();
        if (signal.aborted) return;
        if (engine === null) {
          if (Date.now() - started > 20_000) throw new EngineConnectionError('startup_timeout');
          setState({ status: 'checking' });
          timer = setTimeout(() => void poll(), 250);
          return;
        }

        let version: string;
        try {
          version = await engine.verify(signal);
        } catch (error) {
          // Keep a brief retry window for transient startup connection errors.
          if (signal.aborted) return;
          if (
            !wasConnected &&
            Date.now() - started < 2_000 &&
            !(error instanceof EngineConnectionError && error.code === 'version_mismatch')
          ) {
            timer = setTimeout(() => void poll(), 200);
            return;
          }
          throw error;
        }
        if (signal.aborted) return;
        wasConnected = true;
        setState((last) => (last.status === 'connected' ? last : { status: 'connected', version }));
        try {
          const capabilities = await engine.capabilities(signal);
          if (!signal.aborted) setState({ status: 'connected', version, capabilities });
        } catch {
          if (!signal.aborted) setState({ status: 'connected', version, probeFailed: true });
        }
        if (!signal.aborted) timer = setTimeout(() => void poll(), 15_000);
      } catch (error) {
        if (!signal.aborted) {
          const reason = error instanceof EngineConnectionError ? error.code : 'request_failed';
          setState({ status: 'unavailable', reason });
        }
      }
    }

    void poll();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [attempt]);

  return { state, refresh };
}
