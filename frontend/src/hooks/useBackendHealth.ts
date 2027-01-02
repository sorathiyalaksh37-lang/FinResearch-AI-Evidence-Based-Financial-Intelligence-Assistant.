import { useCallback, useEffect, useState } from "react";
import { fetchHealth } from "../lib/api/health.api";
import { APIClientError } from "../lib/api/client";
import type { HealthResponse } from "../types/api";

export interface BackendHealthState {
  loading: boolean;
  health: HealthResponse | null;
  error: string | null;
  refresh: () => void;
}

export function useBackendHealth(): BackendHealthState {
  const [loading, setLoading] = useState<boolean>(true);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchHealth();
      setHealth(data);
    } catch (err) {
      if (err instanceof APIClientError) {
        setError(err.normalized.message);
      } else {
        setError("Failed to check backend connectivity.");
      }
      setHealth(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return { loading, health, error, refresh: () => void load() };
}
