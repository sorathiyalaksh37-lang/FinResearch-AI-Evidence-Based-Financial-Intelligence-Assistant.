import { apiClient } from "./client";
import type { ResearchQueryAPIRequest, ResearchQueryAPIResponse } from "../../types/api";

export async function submitResearchQuery(
  payload: ResearchQueryAPIRequest
): Promise<ResearchQueryAPIResponse> {
  const { data } = await apiClient.post<ResearchQueryAPIResponse>("/api/v1/research/query", payload);
  return data;
}
