import { FolderOpen, Trash2 } from 'lucide-react';
import { Pill } from '../components/KpiCard';
import type { AnalysisSummaryItem } from '../types';

export function HistoryPage({
  summaries,
  onOpen,
  onDelete,
}: {
  summaries: AnalysisSummaryItem[];
  onOpen: (id: string) => void;
  onDelete: (id: string) => void;
}) {
  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-2xl font-bold tracking-tight text-slate-50">Recent Analyses</h2>
        <p className="text-xs text-slate-400">{summaries.length} repositories analyzed</p>
      </div>

      {!summaries.length ? (
        <div className="rm-card p-8 text-center text-sm text-slate-400">
          No repositories have been analyzed yet. Start from the Dashboard.
        </div>
      ) : (
        <div className="space-y-3">
          {summaries.map((item) => (
            <div
              key={item.analysis_id}
              className="rm-card flex flex-wrap items-center justify-between gap-4 p-4"
            >
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold text-slate-100">{item.full_name}</span>
                  <Pill variant="cyan">{item.primary_language}</Pill>
                  <Pill variant={item.status === 'completed' ? 'low' : 'info'}>{item.status}</Pill>
                </div>
                <p className="mt-1 text-xs text-slate-400">
                  {item.total_files_analyzed} files · {item.chunks_indexed} chunks ·{' '}
                  {item.analyzed_at.slice(0, 19).replace('T', ' ')} UTC
                </p>
                <p className="mt-0.5 font-mono text-[11px] text-slate-500">
                  ID: {item.analysis_id}
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button onClick={() => onOpen(item.analysis_id)} className="rm-btn-primary py-2 text-xs">
                  <FolderOpen className="h-3.5 w-3.5" />
                  Open
                </button>
                <button
                  onClick={() => onDelete(item.analysis_id)}
                  className="rm-btn-secondary border-red-500/30 py-2 text-xs text-red-300 hover:bg-red-500/15"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  Delete
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
