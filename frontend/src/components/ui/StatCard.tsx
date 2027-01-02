import type { LucideIcon } from "lucide-react";

export interface StatCardProps {
  title: string;
  value: string;
  subtitle?: string;
  icon: LucideIcon;
  tone?: "neutral" | "positive" | "warning" | "danger";
}

const TONE_STYLES: Record<NonNullable<StatCardProps["tone"]>, string> = {
  neutral: "bg-slate-100 text-slate-700",
  positive: "bg-emerald-50 text-emerald-700",
  warning: "bg-amber-50 text-amber-700",
  danger: "bg-rose-50 text-rose-700",
};

export function StatCard({ title, value, subtitle, icon: Icon, tone = "neutral" }: StatCardProps) {
  return (
    <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm flex items-start justify-between gap-4">
      <div className="min-w-0">
        <p className="text-xs font-medium uppercase tracking-wider text-slate-500">{title}</p>
        <p className="mt-2 text-2xl font-semibold text-slate-900 truncate">{value}</p>
        {subtitle && <p className="mt-1 text-xs text-slate-600">{subtitle}</p>}
      </div>
      <div className={`p-2.5 rounded-lg shrink-0 ${TONE_STYLES[tone]}`} aria-hidden="true">
        <Icon className="w-5 h-5" />
      </div>
    </div>
  );
}
