import axios, { AxiosError, AxiosInstance } from "axios";
import { appConfig } from "../config/env";
import type { NormalizedAPIError } from "../../types/api";

export class APIClientError extends Error {
  public readonly normalized: NormalizedAPIError;

  constructor(normalized: NormalizedAPIError) {
    super(normalized.message);
    this.name = "APIClientError";
    this.normalized = normalized;
  }
}

export function normalizeAxiosError(error: unknown): NormalizedAPIError {
  if (!axios.isAxiosError(error)) {
    return {
      status: null,
      code: "UNKNOWN_ERROR",
      message: "An unexpected client error occurred.",
      isNetworkError: false,
    };
  }

  const axiosErr = error as AxiosError<{ detail?: unknown; message?: string; error_code?: string }>;
  if (!axiosErr.response) {
    return {
      status: null,
      code: "NETWORK_ERROR",
      message: "Unable to reach FinResearch AI backend. Verify the FastAPI server is running.",
      isNetworkError: true,
    };
  }

  const status = axiosErr.response.status;
  const data = axiosErr.response.data;
  const serverMsg =
    typeof data?.detail === "string"
      ? data.detail
      : typeof data?.message === "string"
        ? data.message
        : null;

  const fallbackByStatus: Record<number, { code: string; message: string }> = {
    400: { code: "BAD_REQUEST", message: "Invalid request parameters." },
    404: { code: "NOT_FOUND", message: "Requested resource was not found." },
    422: { code: "VALIDATION_ERROR", message: "Request validation failed." },
    500: { code: "INTERNAL_SERVER_ERROR", message: "Backend server encountered an internal error." },
    502: { code: "BAD_GATEWAY", message: "Upstream model service returned an invalid response." },
    503: { code: "SERVICE_UNAVAILABLE", message: "Required database or local LLM service is unavailable." },
    504: { code: "GATEWAY_TIMEOUT", message: "Request timed out waiting for LLM generation." },
  };

  const mapped = fallbackByStatus[status] ?? {
    code: `HTTP_${status}`,
    message: "Backend request failed.",
  };

  return {
    status,
    code: data?.error_code ?? mapped.code,
    message: serverMsg ?? mapped.message,
    isNetworkError: false,
  };
}

export const apiClient: AxiosInstance = axios.create({
  baseURL: appConfig.apiBaseUrl,
  timeout: appConfig.apiTimeoutMs,
  headers: {
    "Content-Type": "application/json",
    Accept: "application/json",
  },
});

apiClient.interceptors.response.use(
  (response) => response,
  (error: unknown) => Promise.reject(new APIClientError(normalizeAxiosError(error)))
);
