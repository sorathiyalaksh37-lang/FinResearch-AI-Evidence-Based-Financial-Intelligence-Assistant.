export interface AppConfig {
  apiBaseUrl: string;
  apiTimeoutMs: number;
}

function validateUrl(raw: string | undefined): string {
  const value = (raw ?? "http://127.0.0.1:8000").trim().replace(/\/+$/, "");
  if (!value.startsWith("http://") && !value.startsWith("https://")) {
    throw new Error(
      `Invalid VITE_API_BASE_URL "${value}". Must start with http:// or https://.`
    );
  }
  return value;
}

function validateTimeout(raw: string | undefined): number {
  const parsed = Number(raw ?? "90000");
  if (!Number.isFinite(parsed) || parsed < 1000) {
    return 90000;
  }
  return parsed;
}

export const appConfig: AppConfig = {
  apiBaseUrl: validateUrl(import.meta.env.VITE_API_BASE_URL),
  apiTimeoutMs: validateTimeout(import.meta.env.VITE_API_TIMEOUT_MS),
};
