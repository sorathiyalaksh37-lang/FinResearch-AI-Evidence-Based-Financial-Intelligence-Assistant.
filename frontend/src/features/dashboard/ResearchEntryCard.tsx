import { ArrowRight, FileSearch, ShieldCheck } from "lucide-react";
import { Link } from "react-router-dom";

export function ResearchEntryCard() {
  return (
    <section
      aria-label="Financial Research Entry"
      className="bg-slate-900 text-slate-100 rounded-xl p-6 shadow-sm flex flex-col md:flex-row md:items-center md:justify-between gap-4"
    >
      <div className="space-y-1.5">
        <div className="inline-flex items-center gap-1.5 text-xs font-medium text-emerald-300">
          <ShieldCheck className="w-4 h-4" aria-hidden="true" />
          SQL-Grounded Metrics • Citation Verification • Safety Guardrails
        </div>
        <h2 className="text-lg font-semibold text-white">
          Ask Evidence-Based Financial Research Questions
        </h2>
        <p className="text-sm text-slate-300 max-w-2xl">
          Query annual reports, compare financial scope across US GAAP and Ind AS filings, and inspect source-level citations.
        </p>
      </div>
      <Link
        to="/research"
        className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg bg-white text-slate-900 text-sm font-semibold hover:bg-slate-100 shrink-0 focus:outline-none focus:ring-2 focus:ring-white focus:ring-offset-2 focus:ring-offset-slate-900"
      >
        <FileSearch className="w-4 h-4" />
        Open Research Workspace
        <ArrowRight className="w-4 h-4" />
      </Link>
    </section>
  );
}
