import { ArrowRight, FileSearch } from "lucide-react";
import { Link } from "react-router-dom";

export interface DashboardHeaderProps {
  backendStatusLabel: string;
}

export function DashboardHeader({ backendStatusLabel }: DashboardHeaderProps) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-2 border-b border-slate-200">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Financial Research Dashboard
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Evidence-grounded corporate filing intelligence across SEC Form 10-K and Indian integrated annual reports.
        </p>
      </div>
      <div className="flex items-center gap-3 shrink-0">
        <span className="text-xs font-medium text-slate-600 bg-slate-100 px-3 py-1.5 rounded-lg border border-slate-200">
          {backendStatusLabel}
        </span>
        <Link
          to="/research"
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-slate-900 text-white text-sm font-medium hover:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-slate-500 focus:ring-offset-2 transition-colors"
        >
          <FileSearch className="w-4 h-4" />
          Start Research
          <ArrowRight className="w-4 h-4" />
        </Link>
      </div>
    </div>
  );
}
