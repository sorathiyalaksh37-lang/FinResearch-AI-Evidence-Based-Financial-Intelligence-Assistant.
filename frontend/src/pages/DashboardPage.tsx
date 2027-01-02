import { Building2, Cpu, Database, Layers } from "lucide-react";
import { useBackendHealthContext } from "../app/providers/BackendHealthProvider";
import { StatCard, type StatCardProps } from "../components/ui/StatCard";
import { CompanyOverviewSection } from "../features/dashboard/CompanyOverviewSection";
import { DashboardHeader } from "../features/dashboard/DashboardHeader";
import { ResearchEntryCard } from "../features/dashboard/ResearchEntryCard";
import { SystemHealthOverview } from "../features/dashboard/SystemHealthOverview";
import { useCompanies } from "../hooks/useCompanies";

function normalizeStatus(raw: string | undefined): {
  label: string;
  tone: StatCardProps["tone"];
} {
  if (!raw) return { label: "Unavailable", tone: "danger" };
  const low = raw.toLowerCase();
  if (low === "healthy") return { label: "Healthy", tone: "positive" };
  if (low === "degraded") return { label: "Degraded", tone: "warning" };
  return { label: "Unavailable", tone: "danger" };
}

export function DashboardPage() {
  const {
    loading: healthLoading,
    health,
    error: healthError,
    refresh: refreshHealth,
  } = useBackendHealthContext();
  const {
    loading: companiesLoading,
    companies,
    error: companiesError,
    refresh: refreshCompanies,
  } = useCompanies();

  const dbDetails = health?.database.details ?? {};
  const counts = (dbDetails.record_counts ?? {}) as Record<string, unknown>;
  const chunkCount =
    typeof counts.document_chunks === "number" ? counts.document_chunks : null;
  const embCount =
    typeof counts.chunk_embeddings === "number" ? counts.chunk_embeddings : null;

  const ollamaDetails = health?.ollama.details ?? {};
  const ollamaModels = Array.isArray(ollamaDetails.available_models)
    ? ollamaDetails.available_models.filter((m): m is string => typeof m === "string")
    : [];

  const backendStatusLabel =
    healthLoading && !health
      ? "Checking backend..."
      : healthError && !health
        ? "Backend Offline"
        : `Backend: ${normalizeStatus(health?.status).label}`;

  const dbStatus = healthLoading && !health
    ? { label: "Checking...", tone: "neutral" as const }
    : normalizeStatus(health?.database.status);

  const ollamaStatus = healthLoading && !health
    ? { label: "Checking...", tone: "neutral" as const }
    : normalizeStatus(health?.ollama.status);

  const companiesValue = companiesLoading
    ? "Loading..."
    : companiesError
      ? "Unavailable"
      : String(companies.length);

  const chunksValue =
    healthLoading && !health
      ? "Loading..."
      : chunkCount !== null
        ? chunkCount.toLocaleString()
        : "Unavailable";

  return (
    <div className="space-y-6">
      <DashboardHeader backendStatusLabel={backendStatusLabel} />

      <section aria-label="Overview Statistics" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          title="Available Companies"
          value={companiesValue}
          subtitle={
            companiesError
              ? "Company registry unavailable"
              : companiesLoading
                ? "Fetching registered filings..."
                : "Registered issuers"
          }
          icon={Building2}
          tone={companiesError ? "danger" : "neutral"}
        />
        <StatCard
          title="Indexed Document Chunks"
          value={chunksValue}
          subtitle={
            embCount !== null
              ? `${embCount.toLocaleString()} vector embeddings`
              : "From PostgreSQL + pgvector"
          }
          icon={Layers}
          tone={chunkCount !== null ? "positive" : "neutral"}
        />
        <StatCard
          title="Database Status"
          value={dbStatus.label}
          subtitle={
            dbDetails.pgvector_installed
              ? `PostgreSQL • pgvector ${typeof dbDetails.pgvector_version === "string" ? dbDetails.pgvector_version : "ready"}`
              : "PostgreSQL + pgvector"
          }
          icon={Database}
          tone={dbStatus.tone}
        />
        <StatCard
          title="Local Ollama LLM"
          value={ollamaStatus.label}
          subtitle={
            ollamaModels.length > 0
              ? `${ollamaModels.length} model${ollamaModels.length === 1 ? "" : "s"} (${ollamaModels[0]})`
              : "Local inference runtime"
          }
          icon={Cpu}
          tone={ollamaStatus.tone}
        />
      </section>

      <SystemHealthOverview
        loading={healthLoading}
        health={health}
        error={healthError}
        onRetry={refreshHealth}
      />

      <CompanyOverviewSection
        loading={companiesLoading}
        companies={companies}
        error={companiesError}
        onRetry={refreshCompanies}
      />

      <ResearchEntryCard />
    </div>
  );
}
