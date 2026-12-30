import {
  BookOpen,
  History,
  LayoutDashboard,
  MessageSquareCode,
  Network,
  Settings,
  ShieldAlert,
} from 'lucide-react';
import type { AnalysisSummaryItem, NavPage } from '../types';

interface SidebarProps {
  page: NavPage;
  onNavigate: (page: NavPage) => void;
  summaries: AnalysisSummaryItem[];
  activeId: string | null;
  onSelectRepo: (id: string) => void;
  backendOnline: boolean;
  geminiReady: boolean;
}

const NAV_ITEMS: Array<{ id: NavPage; label: string; icon: typeof LayoutDashboard }> = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'architecture', label: 'Architecture', icon: Network },
  { id: 'chat', label: 'Repository Chat', icon: MessageSquareCode },
  { id: 'review', label: 'Code Review', icon: ShieldAlert },
  { id: 'documentation', label: 'Documentation', icon: BookOpen },
  { id: 'history', label: 'Recent Analyses', icon: History },
  { id: 'settings', label: 'Settings', icon: Settings },
];

export function Sidebar({
  page,
  onNavigate,
  summaries,
  activeId,
  onSelectRepo,
  backendOnline,
  geminiReady,
}: SidebarProps) {
  return (
    <aside className="flex w-64 shrink-0 flex-col border-r border-slate-800/90 bg-[#0D1322]/95 p-4">
      <div className="mb-6 flex items-center gap-3 px-1">
        <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-cyan-400 text-sm font-extrabold text-white shadow-lg shadow-indigo-500/30">
          RM
        </div>
        <div>
          <div className="text-base font-bold leading-tight tracking-tight text-slate-50">
            RepoMind
          </div>
          <div className="text-[11px] text-slate-400">GitHub Repo Intelligence</div>
        </div>
      </div>

      <nav className="space-y-1">
        {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
          const active = page === id;
          return (
            <button
              key={id}
              onClick={() => onNavigate(id)}
              className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
                active
                  ? 'bg-indigo-500/15 text-indigo-200 border border-indigo-500/30'
                  : 'text-slate-400 hover:bg-slate-800/60 hover:text-slate-100 border border-transparent'
              }`}
            >
              <Icon className={`h-4 w-4 ${active ? 'text-indigo-400' : 'text-slate-500'}`} />
              {label}
            </button>
          );
        })}
      </nav>

      <div className="my-5 border-t border-slate-800" />

      <div className="mb-2 px-1 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
        Active Repository
      </div>
      {summaries.length > 0 ? (
        <select
          value={activeId ?? ''}
          onChange={(e) => onSelectRepo(e.target.value)}
          className="rm-input py-2 text-xs"
        >
          {summaries.map((s) => (
            <option key={s.analysis_id} value={s.analysis_id} className="bg-slate-900">
              {s.full_name} ({s.primary_language})
            </option>
          ))}
        </select>
      ) : (
        <p className="px-1 text-xs text-slate-500">No analyzed repositories yet.</p>
      )}

      <div className="mt-auto space-y-2 border-t border-slate-800 pt-4 text-xs">
        <div className="flex items-center gap-2 text-slate-400">
          <span
            className={`h-2 w-2 rounded-full ${backendOnline ? 'bg-emerald-400' : 'bg-rose-500'}`}
          />
          {backendOnline ? 'Backend Online' : 'Backend Offline'}
        </div>
        <div className="flex items-center gap-2 text-slate-400">
          <span
            className={`h-2 w-2 rounded-full ${geminiReady ? 'bg-emerald-400' : 'bg-amber-400'}`}
          />
          {geminiReady ? 'Gemini Configured' : 'Gemini Key Missing'}
        </div>
      </div>
    </aside>
  );
}
