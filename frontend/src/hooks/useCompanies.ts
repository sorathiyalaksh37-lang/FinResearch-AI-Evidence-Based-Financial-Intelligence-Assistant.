import { useCallback, useEffect, useRef, useState } from "react";
import { APIClientError } from "../lib/api/client";
import { fetchCompanies } from "../lib/api/companies.api";
import type { CompanySummary } from "../types/api";

export interface CompaniesState {
  loading: boolean;
  companies: CompanySummary[];
  error: string | null;
  refresh: () => void;
}

export function useCompanies(): CompaniesState {
  const [loading, setLoading] = useState<boolean>(true);
  const [companies, setCompanies] = useState<CompanySummary[]>([]);
  const [error, setError] = useState<string | null>(null);
  const requestIdRef = useRef<number>(0);

  const load = useCallback(async () => {
    const reqId = ++requestIdRef.current;
    setLoading(true);
    setError(null);
    try {
      const data = await fetchCompanies();
      if (reqId !== requestIdRef.current) return;
      setCompanies(data.companies);
    } catch (err) {
      if (reqId !== requestIdRef.current) return;
      if (err instanceof APIClientError) {
        setError(err.normalized.message);
      } else {
        setError("Unable to load registered companies.");
      }
    } finally {
      if (reqId === requestIdRef.current) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    void load();
    return () => {
      requestIdRef.current += 1;
    };
  }, [load]);

  return { loading, companies, error, refresh: () => void load() };
}
