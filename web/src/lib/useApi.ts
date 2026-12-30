"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { apiFetch, ApiRequestError } from "./api";

interface ApiState<T> {
  data: T | null;
  loading: boolean;
  error: ApiRequestError | null;
  reload: () => Promise<void>;
}

/** Fetch JSON from the API with first-class loading, error and empty handling. */
export function useApi<T>(path: string | null, deps: unknown[] = []): ApiState<T> {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<ApiRequestError | null>(null);
  const latest = useRef(0);

  const load = useCallback(async () => {
    if (!path) {
      setLoading(false);
      return;
    }
    const ticket = ++latest.current;
    setLoading(true);
    setError(null);
    try {
      const result = await apiFetch<T>(path, { onUnauthorized: () => undefined });
      if (ticket === latest.current) setData(result);
    } catch (err) {
      if (ticket === latest.current) setError(err instanceof ApiRequestError ? err : new ApiRequestError(0, null, String(err)));
    } finally {
      if (ticket === latest.current) setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, ...deps]);

  useEffect(() => {
    void load();
  }, [load]);

  return { data, loading, error, reload: load };
}
