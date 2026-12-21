import { useEffect, useEffectEvent, useState } from "react";

interface State<T> {
  key: string;
  revision: number;
  data?: T;
  error: boolean;
}

/** Keeps current data during a refresh, while hiding previous selections immediately. */
export function useResource<T>(
  key: string | null, load: (signal: AbortSignal) => Promise<T>, delay = 0,
) {
  const [revision, setRevision] = useState(0);
  const [state, setState] = useState<State<T>>();
  const run = useEffectEvent(load);

  useEffect(() => {
    if (key === null) return;
    const controller = new AbortController();
    async function start() {
      if (key === null || controller.signal.aborted) return;
      try {
        const data = await run(controller.signal);
        if (!controller.signal.aborted) setState({ key, revision, data, error: false });
      } catch {
        if (!controller.signal.aborted) {
          setState((previous) => ({ key, revision, data: previous?.key === key ? previous.data : undefined, error: true }));
        }
      }
    }
    const timer = delay > 0 ? window.setTimeout(start, delay) : undefined;
    if (timer === undefined) void start();
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [key, revision, delay]);

  const current = state?.key === key ? state : undefined;
  const loading = key !== null && current?.revision !== revision;
  return {
    data: current?.data,
    error: !loading && Boolean(current?.error),
    loading,
    retry: () => setRevision((value) => value + 1),
  };
}
