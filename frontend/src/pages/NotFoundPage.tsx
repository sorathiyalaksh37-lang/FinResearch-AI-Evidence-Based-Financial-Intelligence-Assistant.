import { Link } from "react-router-dom";

export function NotFoundPage() {
  return (
    <section className="space-y-3">
      <h1 className="text-2xl font-semibold text-slate-900">Page Not Found</h1>
      <p className="text-sm text-slate-600">The requested route does not exist.</p>
      <Link to="/" className="inline-block text-sm font-medium text-blue-600 hover:underline">
        Return to Dashboard
      </Link>
    </section>
  );
}
