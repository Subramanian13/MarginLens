import { useCallback, useEffect, useRef, useState } from "react";
import { ServiceError } from "./api";

export function useTask<T>() {
  const [state, setState] = useState<{ data?: T; busy?: boolean; error?: string }>({});
  const current = useRef<AbortController | null>(null);
  const cancel = useCallback(() => {
    current.current?.abort();
    current.current = null;
    setState({});
  }, []);
  useEffect(() => () => { current.current?.abort(); }, []);
  const run = useCallback(async (load: (signal: AbortSignal) => Promise<T>) => {
    current.current?.abort();
    const controller = new AbortController();
    current.current = controller;
    setState({ busy: true });
    try {
      const data = await load(controller.signal);
      if (controller.signal.aborted) return;
      setState({ data });
      return data;
    } catch (error) {
      if (controller.signal.aborted) return;
      setState({ error: error instanceof ServiceError ? error.code : "network" });
    } finally {
      if (current.current === controller) current.current = null;
    }
  }, []);
  return { ...state, run, cancel };
}
