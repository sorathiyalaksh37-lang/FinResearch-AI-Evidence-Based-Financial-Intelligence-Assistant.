import { apiClient } from "./client";
import type { CompanyListResponse, CompanySummary } from "../../types/api";

export async function fetchCompanies(): Promise<CompanyListResponse> {
  const { data } = await apiClient.get<CompanyListResponse>("/api/v1/companies");
  return data;
}

export async function fetchCompanyByTicker(ticker: string): Promise<CompanySummary> {
  const norm = ticker.trim().toUpperCase();
  const { data } = await apiClient.get<CompanySummary>(`/api/v1/companies/${encodeURIComponent(norm)}`);
  return data;
}
