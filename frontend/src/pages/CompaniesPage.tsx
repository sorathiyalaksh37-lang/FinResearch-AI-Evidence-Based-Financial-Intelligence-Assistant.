import { Link } from "react-router-dom";

const SAMPLE_TICKERS = ["AAPL", "MSFT", "RELIANCE", "TCS"];

export function CompaniesPage() {
  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-semibold text-slate-900">Company Explorer</h1>
      <p className="text-sm text-slate-600">
        Placeholder explorer for supported companies. Full metadata and metric views will be added in later Phase 7 steps.
      </p>
      <div className="flex flex-wrap gap-2">
        {SAMPLE_TICKERS.map((ticker) => (
          <Link
            key={ticker}
            to={`/companies/${ticker}`}
            className="px-3 py-1.5 rounded-lg bg-white border border-slate-200 text-sm font-medium text-slate-800 hover:bg-slate-100"
          >
            {ticker}
          </Link>
        ))}
      </div>
    </section>
  );
}
