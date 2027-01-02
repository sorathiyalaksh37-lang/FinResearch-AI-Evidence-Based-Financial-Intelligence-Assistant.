import { useParams } from "react-router-dom";

export function CompanyDetailPage() {
  const { ticker } = useParams<{ ticker: string }>();

  return (
    <section className="space-y-3">
      <h1 className="text-2xl font-semibold text-slate-900">
        Company Detail: {ticker?.toUpperCase() ?? "Unknown"}
      </h1>
      <p className="text-sm text-slate-600">
        Placeholder detail page for <code>GET /api/v1/companies/{ticker ?? "{ticker}"}</code> and <code>GET /api/v1/metrics/{ticker ?? "{ticker}"}</code>.
      </p>
    </section>
  );
}
