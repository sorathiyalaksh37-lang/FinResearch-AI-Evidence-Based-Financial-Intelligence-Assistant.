import { apiClient } from "./client";
import type { FinancialMetricRetrievalResponse } from "../../types/api";

export interface MetricsQueryParams {
  fiscal_year?: string;
  reporting_basis?: "CONSOLIDATED" | "STANDALONE";
  metric_code?: string;
  limit?: number;
}

export async function fetchCompanyMetrics(
  ticker: string,
  params?: MetricsQueryParams
): Promise<FinancialMetricRetrievalResponse> {
  const norm = ticker.trim().toUpperCase();
  const { data } = await apiClient.get<FinancialMetricRetrievalResponse>(
    `/api/v1/metrics/${encodeURIComponent(norm)}`,
    { params }
  );
  return data;
}
