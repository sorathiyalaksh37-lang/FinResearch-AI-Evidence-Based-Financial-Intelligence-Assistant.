import { useBackendHealth } from "../hooks/useBackendHealth";

export function DashboardPage() {
  const { health, error, loading } = useBackendHealth();

  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-semibold text-slate-900">Dashboard</h1>
      <p className="text-sm text-slate-600">
        FinResearch AI frontend foundation. Use this workspace to verify backend connectivity and navigate to research or company views.
      </p>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-xs font-medium text-slate-500 uppercase">Backend API</div>
          <div className="mt-1 text-lg font-semibold text-slate-900">
            {loading ? "Checking..." : error ? "Offline" : health?.status ?? "Unknown"}
          </div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-xs font-medium text-slate-500 uppercase">PostgreSQL + pgvector</div>
          <div className="mt-1 text-lg font-semibold text-slate-900">
            {loading ? "Checking..." : health?.database.status ?? "Unavailable"}
          </div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-xs font-medium text-slate-500 uppercase">Local Ollama LLM</div>
          <div className="mt-1 text-lg font-semibold text-slate-900">
            {loading ? "Checking..." : health?.ollama.status ?? "Unavailable"}
          </div>
        </div>
      </div>
    </section>
  );
}
