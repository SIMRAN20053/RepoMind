import React from 'react';

interface KpiCardProps {
  label: string;
  value: string | number;
  subtitle?: string;
  icon?: React.ReactNode;
  accent?: 'indigo' | 'cyan' | 'emerald' | 'amber' | 'rose';
}

const ACCENT_MAP: Record<NonNullable<KpiCardProps['accent']>, string> = {
  indigo: 'text-indigo-400 bg-indigo-500/10 border-indigo-500/25',
  cyan: 'text-cyan-400 bg-cyan-500/10 border-cyan-500/25',
  emerald: 'text-emerald-400 bg-emerald-500/10 border-emerald-500/25',
  amber: 'text-amber-400 bg-amber-500/10 border-amber-500/25',
  rose: 'text-rose-400 bg-rose-500/10 border-rose-500/25',
};

export function KpiCard({ label, value, subtitle, icon, accent = 'indigo' }: KpiCardProps) {
  return (
    <div className="rm-card p-4">
      <div className="flex items-start justify-between gap-2">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            {label}
          </p>
          <p className="mt-1.5 text-2xl font-bold tracking-tight text-slate-50">{value}</p>
          {subtitle && <p className="mt-1 text-xs text-slate-500">{subtitle}</p>}
        </div>
        {icon && (
          <div className={`rounded-lg border p-2 ${ACCENT_MAP[accent]}`}>{icon}</div>
        )}
      </div>
    </div>
  );
}

export function Pill({
  children,
  variant = 'indigo',
}: {
  children: React.ReactNode;
  variant?: 'indigo' | 'cyan' | 'high' | 'medium' | 'low' | 'info';
}) {
  const styles: Record<typeof variant, string> = {
    indigo: 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30',
    cyan: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30',
    high: 'bg-red-500/15 text-red-300 border-red-500/35',
    medium: 'bg-amber-500/15 text-amber-300 border-amber-500/35',
    low: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
    info: 'bg-sky-500/15 text-sky-300 border-sky-500/30',
  };
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${styles[variant]}`}
    >
      {children}
    </span>
  );
}
