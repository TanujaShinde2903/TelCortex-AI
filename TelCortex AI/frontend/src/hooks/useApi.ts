"use client";

import { useState, useCallback } from "react";
import { apiFetch } from "@/lib/utils";

interface UseApiState<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
}

export function useApi<T = unknown>() {
  const [state, setState] = useState<UseApiState<T>>({
    data: null,
    loading: false,
    error: null,
  });

  const execute = useCallback(async (path: string, options?: RequestInit) => {
    setState((prev) => ({ ...prev, loading: true, error: null }));
    try {
      const response = await apiFetch<T>(path, options);
      setState({ data: response.data, loading: false, error: null });
      return response.data;
    } catch (err) {
      const message = err instanceof Error ? err.message : "Unknown error";
      setState((prev) => ({ ...prev, loading: false, error: message }));
      return undefined;
    }
  }, []);

  const reset = useCallback(() => {
    setState({ data: null, loading: false, error: null });
  }, []);

  return { ...state, execute, reset };
}
