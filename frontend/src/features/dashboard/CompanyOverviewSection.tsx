import { ArrowRight, Building2, RefreshCw } from "lucide-react";
import { Link } from "react-router-dom";
import type { CompanySummary } from "../../types/api";

export interface CompanyOverviewSectionProps {
  loading: boolean;
  companies: CompanySummary[];
  error: string | null;
  onRetry: () => void;
}

export function CompanyOverviewSection({
  loading,
  companies,
  error,
  onRetry,
}: CompanyOverviewSectionProps) {
  return (
    <section aria-label="Registered Companies" className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Available Companies</h2>
          <p className="text-xs text-slate-600">
            Indexed annual reports and SEC Form 10-K filings registered in the backend.
          </p>
        </div>
        <Link
          to="/companies"
          className="text-xs font-medium text-slate-700 hover:text-slate-900 inline-flex items-center gap-1"
        >
          View Explorer
          <ArrowRight className="w-3.5 h-3.5" />
        </Link>
      </div>

      {loading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((idx) => (
            <div key={idx} className="h-28 rounded-lg border border-slate-200 bg-slate-50 animate-pulse" />
          ))}
        </div>
      ) : error ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <p className="text-sm text-rose-800">{error}</p>
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border border-rose-300 bg-white text-xs font-medium text-rose-800 hover:bg-rose-100"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Retry Companies
          </button>
        </div>
      ) : companies.length === 0 ? (
        <div className="rounded-lg border border-slate-200 bg-slate-50 p-6 text-center space-y-2">
          <p className="text-sm font-medium text-slate-800">No companies available</p>
          <p className="text-xs text-slate-600">
            The backend returned an empty company registry.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {companies.map((company) => (
            <Link
              key={company.ticker}
              to={`/companies/${company.ticker}`}
              className="group rounded-lg border border-slate-200 p-4 hover:border-slate-400 hover:bg-slate-50/70 transition-colors flex flex-col justify-between gap-3 focus:outline-none focus:ring-2 focus:ring-slate-500"
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 text-xs font-semibold px-2 py-0.5 rounded bg-slate-900 text-white">
                    <Building2 className="w-3 h-3" aria-hidden="true" />
                    {company.ticker}
                  </span>
                  <span className="text-xs font-medium text-slate-600">
                    {company.default_currency}
                  </span>
                </div>
                <h3 className="mt-2.5 text-sm font-semibold text-slate-900 group-hover:text-slate-700">
                  {company.company_name}
                </h3>
                <p className="mt-1 text-xs text-slate-600">
                  {company.accounting_standard}
                </p>
              </div>
              <div className="text-xs text-slate-500 border-t border-slate-100 pt-2 flex items-center justify-between">
                <span className="truncate">{company.fiscal_year_rule}</span>
                <ArrowRight className="w-3.5 h-3.5 shrink-0 text-slate-400 group-hover:text-slate-700" />
              </div>
            </Link>
          ))}
        </div>
      )}
    </section>
  );
}
