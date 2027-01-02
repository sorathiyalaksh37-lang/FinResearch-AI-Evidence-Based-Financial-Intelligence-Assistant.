import { AlertTriangle, CheckCircle2, Cpu, Database, RefreshCw, Server, XCircle } from "lucide-react";
import type { HealthResponse } from "../../types/api";

export interface SystemHealthOverviewProps {
  loading: boolean;
  health: HealthResponse | null;
  error: string | null;
  onRetry: () => void;
}

function formatStatusLabel(raw: string | undefined): "Healthy" | "Degraded" | "Unavailable" | "Unknown" {
  if (!raw) return "Unknown";
  const low = raw.toLowerCase();
  if (low === "healthy") return "Healthy";
  if (low === "degraded") return "Degraded";
  if (low === "unhealthy" || low === "unavailable" || low === "not_configured") return "Unavailable";
  return "Unknown";
}

function StatusBadge({ label }: { label: "Healthy" | "Degraded" | "Unavailable" | "Unknown" }) {
  const styles =
    label === "Healthy"
      ? "bg-emerald-50 text-emerald-700 border-emerald-200"
      : label === "Degraded"
        ? "bg-amber-50 text-amber-700 border-amber-200"
        : label === "Unavailable"
          ? "bg-rose-50 text-rose-700 border-rose-200"
          : "bg-slate-100 text-slate-700 border-slate-200";

  const Icon =
    label === "Healthy"
      ? CheckCircle2
      : label === "Degraded"
        ? AlertTriangle
        : XCircle;

  return (
    <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full border text-xs font-medium ${styles}`}>
      <Icon className="w-3.5 h-3.5" aria-hidden="true" />
      {label}
    </span>
  );
}

export function SystemHealthOverview({
  loading,
  health,
  error,
  onRetry,
}: SystemHealthOverviewProps) {
  if (loading && !health) {
    return (
      <section aria-label="System Health" className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900">System Health</h2>
        <p className="mt-2 text-sm text-slate-500">Checking backend, PostgreSQL, and Ollama status...</p>
      </section>
    );
  }

  if (error && !health) {
    return (
      <section aria-label="System Health" className="bg-white rounded-xl border border-rose-200 p-5 shadow-sm">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-slate-900">System Health</h2>
            <p className="mt-1 text-sm text-rose-700">{error}</p>
          </div>
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-sm font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-slate-500"
          >
            <RefreshCw className="w-4 h-4" />
            Retry Health Check
          </button>
        </div>
      </section>
    );
  }

  const dbDetails = health?.database.details ?? {};
  const pgvectorInstalled = Boolean(dbDetails.pgvector_installed);
  const pgvectorVersion = typeof dbDetails.pgvector_version === "string" ? dbDetails.pgvector_version : null;
  const counts = (dbDetails.record_counts ?? {}) as Record<string, unknown>;
  const chunkCount = typeof counts.document_chunks === "number" ? counts.document_chunks : null;
  const embCount = typeof counts.chunk_embeddings === "number" ? counts.chunk_embeddings : null;

  const ollamaDetails = health?.ollama.details ?? {};
  const models = Array.isArray(ollamaDetails.available_models)
    ? ollamaDetails.available_models.filter((m): m is string => typeof m === "string")
    : [];

  return (
    <section aria-label="System Health" className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-base font-semibold text-slate-900">System Health</h2>
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-slate-900 focus:outline-none focus:underline"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="rounded-lg border border-slate-200 p-4 space-y-2">
          <div className="flex items-center justify-between">
            <span className="inline-flex items-center gap-2 text-sm font-medium text-slate-800">
              <Server className="w-4 h-4 text-slate-500" aria-hidden="true" />
              Backend API
            </span>
            <StatusBadge label={formatStatusLabel(health?.status)} />
          </div>
          <p className="text-xs text-slate-600">
            {health ? `${health.application} v${health.version} (${health.environment})` : "Unavailable"}
          </p>
        </div>

        <div className="rounded-lg border border-slate-200 p-4 space-y-2">
          <div className="flex items-center justify-between">
            <span className="inline-flex items-center gap-2 text-sm font-medium text-slate-800">
              <Database className="w-4 h-4 text-slate-500" aria-hidden="true" />
              PostgreSQL & pgvector
            </span>
            <StatusBadge label={formatStatusLabel(health?.database.status)} />
          </div>
          <p className="text-xs text-slate-600">
            {pgvectorInstalled
              ? `pgvector ${pgvectorVersion ?? "enabled"}`
              : "pgvector status unavailable"}
            {chunkCount !== null && embCount !== null
              ? ` • ${chunkCount.toLocaleString()} chunks / ${embCount.toLocaleString()} embeddings`
              : ""}
          </p>
        </div>

        <div className="rounded-lg border border-slate-200 p-4 space-y-2">
          <div className="flex items-center justify-between">
            <span className="inline-flex items-center gap-2 text-sm font-medium text-slate-800">
              <Cpu className="w-4 h-4 text-slate-500" aria-hidden="true" />
              Local Ollama LLM
            </span>
            <StatusBadge label={formatStatusLabel(health?.ollama.status)} />
          </div>
          <p className="text-xs text-slate-600">
            {models.length > 0
              ? `Available model(s): ${models.join(", ")}`
              : "No active local model reported"}
          </p>
        </div>
      </div>
    </section>
  );
}
