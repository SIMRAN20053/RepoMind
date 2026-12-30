import { useMemo, useState } from 'react';
import { ShieldCheck } from 'lucide-react';
import { KpiCard, Pill } from '../components/KpiCard';
import type { AnalysisRecord } from '../types';

export function CodeReviewPage({ record }: { record: AnalysisRecord | null }) {
  const [sevFilter, setSevFilter] = useState<string[]>(['high', 'medium', 'low', 'info']);

  const issues = useMemo(() => record?.code_review?.issues ?? [], [record]);
  const counts = useMemo(() => {
    const c = { high: 0, medium: 0, low: 0, info: 0 };
    for (const it of issues) {
      if (it.severity in c) c[it.severity] += 1;
    }
    return c;
  }, [issues]);

  if (!record) {
    return (
      <div className="rm-card p-8 text-center text-sm text-slate-400">
        Analyze or select a repository first to inspect review observations.
      </div>
    );
  }

  const toggleSev = (s: string) =>
    setSevFilter((prev) => (prev.includes(s) ? prev.filter((x) => x !== s) : [...prev, s]));

  const filtered = issues.filter((i) => sevFilter.includes(i.severity));

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-2xl font-bold tracking-tight text-slate-50">
          Code Quality &amp; Security Review
        </h2>
        <p className="text-xs text-slate-400">Repository: {record.metadata.full_name}</p>
      </div>

      <div className="flex items-start gap-2.5 rounded-lg border border-sky-500/30 bg-sky-500/10 p-3.5 text-xs text-sky-200">
        <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" />
        <span>
          <strong>Preliminary AI-Assisted Review:</strong> This is NOT a substitute for
          comprehensive static analysis, dynamic testing, or formal security auditing. Secret-like
          strings are automatically redacted as <code>[REDACTED]</code>.
        </span>
      </div>

      {!record.code_review ? (
        <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-4 text-xs text-amber-200">
          AI code review was not generated for this run. Ensure <code>GEMINI_API_KEY</code> is set
          and re-analyze with AI Analysis enabled.
        </div>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard label="High Severity" value={counts.high} accent="rose" />
            <KpiCard label="Medium Severity" value={counts.medium} accent="amber" />
            <KpiCard label="Low Severity" value={counts.low} accent="emerald" />
            <KpiCard label="Informational" value={counts.info} accent="cyan" />
          </div>

          {record.code_review.summary && (
            <div className="rm-card p-4">
              <h4 className="mb-1 text-xs font-semibold uppercase tracking-wider text-slate-400">
                Executive Summary
              </h4>
              <p className="text-sm text-slate-300">{record.code_review.summary}</p>
            </div>
          )}

          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs text-slate-400">Filter severity:</span>
            {(['high', 'medium', 'low', 'info'] as const).map((s) => (
              <button
                key={s}
                onClick={() => toggleSev(s)}
                className={`rounded-full border px-3 py-1 text-xs font-semibold uppercase transition ${
                  sevFilter.includes(s)
                    ? 'border-indigo-500 bg-indigo-500/20 text-indigo-200'
                    : 'border-slate-700 bg-slate-900 text-slate-500'
                }`}
              >
                {s} ({counts[s]})
              </button>
            ))}
          </div>

          <div className="space-y-3">
            {filtered.map((issue, idx) => (
              <div key={idx} className="rm-card space-y-2 p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <Pill variant={issue.severity}>{issue.severity.toUpperCase()}</Pill>
                  <span className="font-semibold text-slate-100">{issue.title}</span>
                </div>
                <div className="text-xs text-slate-400">
                  Location:{' '}
                  <code className="rounded bg-slate-800 px-1.5 py-0.5 text-cyan-300">
                    {issue.file_path}
                    {issue.line_reference ? ` (${issue.line_reference})` : ''}
                  </code>{' '}
                  · Category: <strong className="text-slate-300">{issue.category}</strong> ·
                  Confidence: <strong className="text-slate-300">{issue.confidence}</strong>
                </div>
                <p className="text-xs leading-relaxed text-slate-300">
                  <strong className="text-slate-100">Explanation:</strong> {issue.explanation}
                </p>
                {issue.impact && (
                  <p className="text-xs text-slate-300">
                    <strong className="text-slate-100">Impact:</strong> {issue.impact}
                  </p>
                )}
                {issue.remediation && (
                  <p className="text-xs text-cyan-200">
                    <strong className="text-cyan-300">Remediation:</strong> {issue.remediation}
                  </p>
                )}
              </div>
            ))}
            {!filtered.length && (
              <div className="rm-card p-6 text-center text-sm text-slate-500">
                No issues match the selected filters.
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
