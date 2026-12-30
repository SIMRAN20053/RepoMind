import { FormEvent, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Code2,
  Database,
  ExternalLink,
  FileText,
  GitBranch,
  Layers,
  Loader2,
  Sparkles,
  Star,
} from 'lucide-react';
import { api, APIClientError } from '../api/client';
import { DirectoryStatsChart, ExtensionBarChart, LanguagePieChart } from '../components/Charts';
import { FileExplorer } from '../components/FileExplorer';
import { KpiCard, Pill } from '../components/KpiCard';
import { MarkdownView } from '../components/MarkdownView';
import type { AnalysisRecord } from '../types';

interface DashboardPageProps {
  record: AnalysisRecord | null;
  onAnalysisComplete: (analysisId: string) => void;
}

type TabKey = 'overview' | 'analytics' | 'meta' | 'files';

export function DashboardPage({ record, onAnalysisComplete }: DashboardPageProps) {
  const [repoUrl, setRepoUrl] = useState('');
  const [githubToken, setGithubToken] = useState('');
  const [runAi, setRunAi] = useState(true);
  const [buildRag, setBuildRag] = useState(true);
  const [showForm, setShowForm] = useState(!record);
  const [submitting, setSubmitting] = useState(false);
  const [progress, setProgress] = useState<{ pct: number; step: string; error?: string } | null>(
    null
  );
  const [formError, setFormError] = useState('');
  const [tab, setTab] = useState<TabKey>('overview');

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setFormError('');
    if (!repoUrl.trim()) {
      setFormError('Please enter a GitHub repository URL.');
      return;
    }

    setSubmitting(true);
    setProgress({ pct: 5, step: 'Validating URL and queuing analysis…' });
    try {
      const { analysis_id } = await api.startAnalysis({
        repo_url: repoUrl.trim(),
        github_token: githubToken.trim() || undefined,
        run_ai_analysis: runAi,
        build_rag_index: buildRag,
      });

      for (let i = 0; i < 240; i++) {
        await new Promise((r) => setTimeout(r, 1000));
        const st = await api.getStatus(analysis_id);
        setProgress({ pct: st.progress_percent, step: st.current_step });

        if (st.status === 'completed') {
          setSubmitting(false);
          setShowForm(false);
          setProgress(null);
          onAnalysisComplete(analysis_id);
          return;
        }
        if (st.status === 'failed') {
          setSubmitting(false);
          setProgress({
            pct: st.progress_percent,
            step: 'Analysis failed',
            error: st.error_message || 'Unknown error',
          });
          return;
        }
      }
      setSubmitting(false);
      onAnalysisComplete(analysis_id);
    } catch (err) {
      setSubmitting(false);
      setProgress(null);
      setFormError(err instanceof APIClientError ? err.message : 'Failed to start analysis.');
    }
  }

  return (
    <div className="space-y-6">
      {/* Hero */}
      <div className="relative overflow-hidden rounded-2xl border border-indigo-500/30 bg-gradient-to-br from-indigo-500/15 via-slate-900/90 to-cyan-500/10 p-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-extrabold tracking-tight text-slate-50 sm:text-3xl">
              RepoMind
            </h1>
            <p className="mt-1 max-w-2xl text-sm text-slate-300">
              AI-powered GitHub repository intelligence — AST inspection, architecture diagrams,
              grounded RAG Q&amp;A, and developer documentation.
            </p>
          </div>
          {record && (
            <button onClick={() => setShowForm((s) => !s)} className="rm-btn-secondary">
              <Sparkles className="h-4 w-4 text-cyan-400" />
              {showForm ? 'Hide Form' : 'Analyze New Repo'}
            </button>
          )}
        </div>
      </div>

      {/* Ingestion Form */}
      {(showForm || !record) && (
        <form onSubmit={handleSubmit} className="rm-card space-y-4 p-5">
          <div className="text-sm font-semibold text-slate-100">Analyze a GitHub Repository</div>
          <div className="grid gap-3 md:grid-cols-12">
            <div className="md:col-span-7">
              <label className="mb-1.5 block text-xs font-medium text-slate-400">
                GitHub Repository URL
              </label>
              <input
                type="url"
                className="rm-input"
                placeholder="https://github.com/owner/repository"
                value={repoUrl}
                onChange={(e) => setRepoUrl(e.target.value)}
                disabled={submitting}
              />
            </div>
            <div className="md:col-span-5">
              <label className="mb-1.5 block text-xs font-medium text-slate-400">
                GitHub Access Token (optional, private repos)
              </label>
              <input
                type="password"
                className="rm-input"
                placeholder="ghp_... or github_pat_..."
                value={githubToken}
                onChange={(e) => setGithubToken(e.target.value)}
                disabled={submitting}
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex flex-wrap items-center gap-5 text-xs text-slate-300">
              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  checked={runAi}
                  onChange={(e) => setRunAi(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-600 bg-slate-800 accent-indigo-500"
                  disabled={submitting}
                />
                Run AI Analysis (Overview, Architecture, Review)
              </label>
              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  checked={buildRag}
                  onChange={(e) => setBuildRag(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-600 bg-slate-800 accent-indigo-500"
                  disabled={submitting}
                />
                Build RAG Vector Index
              </label>
            </div>
            <button type="submit" disabled={submitting} className="rm-btn-primary">
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Analyzing…
                </>
              ) : (
                <>
                  <Sparkles className="h-4 w-4" />
                  Analyze Repository
                </>
              )}
            </button>
          </div>

          {formError && (
            <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-xs text-red-300">
              {formError}
            </div>
          )}

          {progress && (
            <div className="space-y-2 rounded-lg border border-slate-800 bg-slate-950/70 p-4">
              <div className="flex items-center justify-between text-xs">
                <span className="font-medium text-slate-200">{progress.step}</span>
                <span className="font-mono text-cyan-400">{progress.pct}%</span>
              </div>
              <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
                <div
                  className={`h-full transition-all duration-300 ${
                    progress.error
                      ? 'bg-red-500'
                      : 'bg-gradient-to-r from-indigo-500 to-cyan-400'
                  }`}
                  style={{ width: `${Math.min(100, Math.max(4, progress.pct))}%` }}
                />
              </div>
              {progress.error && <p className="text-xs text-red-300">{progress.error}</p>}
            </div>
          )}
        </form>
      )}

      {!record ? (
        <div className="rm-card p-6 text-center">
          <p className="text-sm font-medium text-slate-200">Ready to explore a codebase</p>
          <p className="mx-auto mt-1 max-w-xl text-xs text-slate-400">
            Submit any public GitHub URL (or a private repo URL with a personal access token) above.
            RepoMind safely clones, filters, redacts secrets, analyzes AST &amp; manifests, indexes
            embeddings, and generates grounded insights.
          </p>
        </div>
      ) : (
        <div className="space-y-5">
          {/* Active Repo Header */}
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="flex items-center gap-2 text-xl font-bold text-slate-50">
                {record.metadata.full_name}
                <a
                  href={record.metadata.repo_url}
                  target="_blank"
                  rel="noreferrer"
                  className="text-slate-500 hover:text-cyan-400"
                >
                  <ExternalLink className="h-4 w-4" />
                </a>
              </h2>
              <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-slate-400">
                {record.metadata.default_branch && (
                  <span className="inline-flex items-center gap-1">
                    <GitBranch className="h-3.5 w-3.5" />
                    {record.metadata.default_branch}
                  </span>
                )}
                {record.metadata.stars !== null && record.metadata.stars !== undefined && (
                  <span className="inline-flex items-center gap-1">
                    <Star className="h-3.5 w-3.5 text-amber-400" />
                    {record.metadata.stars.toLocaleString()}
                  </span>
                )}
                {record.metadata.license_name && <span>License: {record.metadata.license_name}</span>}
                <Pill variant={record.status === 'completed' ? 'low' : 'info'}>{record.status}</Pill>
              </div>
              {record.metadata.description && (
                <p className="mt-2 text-sm text-slate-300">{record.metadata.description}</p>
              )}
            </div>
          </div>

          {record.error_message && (
            <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-xs text-red-300">
              {record.error_message}
            </div>
          )}
          {record.warnings.map((w, i) => (
            <div
              key={i}
              className="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200"
            >
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{w}</span>
            </div>
          ))}

          {/* KPI Cards */}
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <KpiCard
              label="Primary Language"
              value={record.analysis.stats.primary_language}
              subtitle={`${Object.keys(record.analysis.stats.language_breakdown).length} languages detected`}
              icon={<Code2 className="h-5 w-5" />}
              accent="indigo"
            />
            <KpiCard
              label="Files Analyzed"
              value={record.analysis.stats.total_files_analyzed.toLocaleString()}
              subtitle={`${record.analysis.stats.skipped_files} skipped / ${record.analysis.stats.total_files_scanned} scanned`}
              icon={<FileText className="h-5 w-5" />}
              accent="cyan"
            />
            <KpiCard
              label="Lines of Code"
              value={record.analysis.stats.total_lines.toLocaleString()}
              subtitle={`${(record.analysis.stats.total_bytes / 1024).toFixed(1)} KB source text`}
              icon={<Layers className="h-5 w-5" />}
              accent="emerald"
            />
            <KpiCard
              label="Chunks Indexed"
              value={record.analysis.stats.chunks_indexed.toLocaleString()}
              subtitle={`Completed in ${record.analysis.stats.analysis_duration_seconds.toFixed(2)}s`}
              icon={<Database className="h-5 w-5" />}
              accent="amber"
            />
          </div>

          {/* Sub-Tabs */}
          <div className="flex flex-wrap gap-1 border-b border-slate-800 pb-2">
            {(
              [
                ['overview', 'Overview & Insights'],
                ['analytics', 'Analytics Dashboard'],
                ['meta', 'Dependencies & APIs'],
                ['files', 'File Explorer'],
              ] as Array<[TabKey, string]>
            ).map(([k, label]) => (
              <button
                key={k}
                onClick={() => setTab(k)}
                className={`rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
                  tab === k
                    ? 'bg-indigo-500/20 text-indigo-200 border border-indigo-500/35'
                    : 'text-slate-400 hover:bg-slate-800/60 hover:text-slate-200 border border-transparent'
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {/* Tab Content */}
          {tab === 'overview' && (
            <div className="space-y-4">
              {record.overview ? (
                <div className="space-y-4">
                  <div className="rm-card p-5">
                    <h3 className="mb-2 text-sm font-semibold text-slate-100">
                      AI Repository Summary
                    </h3>
                    <MarkdownView content={record.overview.summary || record.overview.raw_markdown} />
                    {record.overview.purpose && (
                      <p className="mt-3 text-xs text-slate-300">
                        <strong className="text-slate-100">Purpose:</strong>{' '}
                        {record.overview.purpose}
                      </p>
                    )}
                  </div>
                  {record.overview.readme_summary && (
                    <div className="rm-card border-cyan-500/30 bg-cyan-500/5 p-4">
                      <h4 className="mb-1 text-xs font-semibold uppercase tracking-wider text-cyan-300">
                        README Summary
                      </h4>
                      <p className="text-sm text-slate-300">{record.overview.readme_summary}</p>
                    </div>
                  )}
                  <div className="grid gap-4 md:grid-cols-2">
                    <ListCard title="Key Components" items={record.overview.key_components} />
                    <ListCard title="Verified Facts" items={record.overview.verified_facts} ok />
                    <ListCard title="Gaps & Uncertainties" items={record.overview.assumptions_and_gaps} />
                    <ListCard title="Recommendations" items={record.overview.recommendations} />
                  </div>
                </div>
              ) : (
                <div className="rm-card p-5">
                  <p className="text-sm text-slate-400">
                    AI overview was not generated for this run. Configure{' '}
                    <code className="rounded bg-slate-800 px-1.5 py-0.5 text-xs text-cyan-300">
                      GEMINI_API_KEY
                    </code>{' '}
                    and re-analyze with AI Analysis enabled.
                  </p>
                  {record.analysis.readme_excerpt && (
                    <div className="mt-4 border-t border-slate-800 pt-4">
                      <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                        README Excerpt
                      </h4>
                      <MarkdownView content={record.analysis.readme_excerpt} />
                    </div>
                  )}
                </div>
              )}

              <div className="grid gap-4 md:grid-cols-2">
                <div className="rm-card p-4">
                  <h4 className="mb-2.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Frameworks &amp; Libraries
                  </h4>
                  <div className="flex flex-wrap gap-1.5">
                    {record.analysis.frameworks_detected.length ? (
                      record.analysis.frameworks_detected.map((f) => (
                        <Pill key={f} variant="cyan">
                          {f}
                        </Pill>
                      ))
                    ) : (
                      <span className="text-xs text-slate-500">None detected.</span>
                    )}
                  </div>
                </div>
                <div className="rm-card p-4">
                  <h4 className="mb-2.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Entry Points
                  </h4>
                  <div className="flex flex-wrap gap-1.5">
                    {record.analysis.entry_points.length ? (
                      record.analysis.entry_points.map((ep) => (
                        <Pill key={ep} variant="indigo">
                          {ep}
                        </Pill>
                      ))
                    ) : (
                      <span className="text-xs text-slate-500">None identified.</span>
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}

          {tab === 'analytics' && (
            <div className="space-y-4">
              <div className="grid gap-4 lg:grid-cols-2">
                <LanguagePieChart data={record.analysis.stats.language_breakdown} />
                <ExtensionBarChart data={record.analysis.stats.extension_breakdown} />
              </div>
              <DirectoryStatsChart data={record.analysis.stats.directory_stats} />
              {record.analysis.stats.directory_stats.length > 0 && (
                <div className="rm-card overflow-x-auto p-4">
                  <h4 className="mb-3 text-sm font-semibold text-slate-200">Directory Breakdown</h4>
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-800 text-slate-400">
                        <th className="py-2 pr-4">Directory</th>
                        <th className="py-2 pr-4 text-right">Files</th>
                        <th className="py-2 pr-4 text-right">Lines</th>
                        <th className="py-2 text-right">Size (KB)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {record.analysis.stats.directory_stats.map((d) => (
                        <tr key={d.directory} className="hover:bg-slate-800/40">
                          <td className="py-2 pr-4 font-mono text-slate-200">{d.directory}</td>
                          <td className="py-2 pr-4 text-right text-slate-300">{d.file_count}</td>
                          <td className="py-2 pr-4 text-right text-slate-300">
                            {d.total_lines.toLocaleString()}
                          </td>
                          <td className="py-2 text-right text-slate-400">
                            {(d.total_bytes / 1024).toFixed(1)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {tab === 'meta' && (
            <div className="space-y-4">
              <div className="rm-card overflow-x-auto p-4">
                <h4 className="mb-3 text-sm font-semibold text-slate-200">
                  Detected Dependencies ({record.analysis.dependencies.length})
                </h4>
                {record.analysis.dependencies.length ? (
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-800 text-slate-400">
                        <th className="py-2 pr-4">Package</th>
                        <th className="py-2 pr-4">Version</th>
                        <th className="py-2 pr-4">Ecosystem</th>
                        <th className="py-2">Source File</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {record.analysis.dependencies.map((d, i) => (
                        <tr key={`${d.name}-${i}`} className="hover:bg-slate-800/40">
                          <td className="py-1.5 pr-4 font-mono text-indigo-300">{d.name}</td>
                          <td className="py-1.5 pr-4 text-slate-300">{d.version || '—'}</td>
                          <td className="py-1.5 pr-4 text-slate-400">{d.ecosystem}</td>
                          <td className="py-1.5 font-mono text-slate-400">{d.source_file}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <p className="text-xs text-slate-500">No dependency manifests parsed.</p>
                )}
              </div>

              <div className="rm-card overflow-x-auto p-4">
                <h4 className="mb-3 text-sm font-semibold text-slate-200">
                  Detected API Endpoints ({record.analysis.api_endpoints.length})
                </h4>
                {record.analysis.api_endpoints.length ? (
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-800 text-slate-400">
                        <th className="py-2 pr-4">Method</th>
                        <th className="py-2 pr-4">Path</th>
                        <th className="py-2 pr-4">Handler</th>
                        <th className="py-2 pr-4">Framework</th>
                        <th className="py-2">Location</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {record.analysis.api_endpoints.map((ep, i) => (
                        <tr key={i} className="hover:bg-slate-800/40">
                          <td className="py-1.5 pr-4">
                            <Pill variant="cyan">{ep.method}</Pill>
                          </td>
                          <td className="py-1.5 pr-4 font-mono text-slate-200">{ep.path}</td>
                          <td className="py-1.5 pr-4 font-mono text-slate-400">
                            {ep.handler || '—'}
                          </td>
                          <td className="py-1.5 pr-4 text-slate-400">{ep.framework}</td>
                          <td className="py-1.5 font-mono text-slate-400">
                            {ep.file_path}:{ep.line_number}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <p className="text-xs text-slate-500">No API routes detected.</p>
                )}
              </div>

              <div className="rm-card overflow-x-auto p-4">
                <h4 className="mb-3 text-sm font-semibold text-slate-200">
                  Python AST Symbols ({record.analysis.python_symbols.length})
                </h4>
                {record.analysis.python_symbols.length ? (
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-800 text-slate-400">
                        <th className="py-2 pr-4">Kind</th>
                        <th className="py-2 pr-4">Name</th>
                        <th className="py-2 pr-4">Location</th>
                        <th className="py-2">Docstring / Methods</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {record.analysis.python_symbols.slice(0, 120).map((s, i) => (
                        <tr key={i} className="hover:bg-slate-800/40">
                          <td className="py-1.5 pr-4">
                            <Pill variant={s.kind === 'class' ? 'indigo' : 'info'}>{s.kind}</Pill>
                          </td>
                          <td className="py-1.5 pr-4 font-mono text-slate-100">{s.name}</td>
                          <td className="py-1.5 pr-4 font-mono text-slate-400">
                            {s.file_path}:{s.start_line}-{s.end_line}
                          </td>
                          <td className="py-1.5 text-slate-400">
                            {s.docstring || (s.methods.length ? `Methods: ${s.methods.join(', ')}` : '—')}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <p className="text-xs text-slate-500">No Python symbols extracted.</p>
                )}
              </div>
            </div>
          )}

          {tab === 'files' && <FileExplorer record={record} />}
        </div>
      )}
    </div>
  );
}

function ListCard({ title, items, ok }: { title: string; items: string[]; ok?: boolean }) {
  if (!items.length) return null;
  return (
    <div className="rm-card p-4">
      <h4 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-300">
        {ok && <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />}
        {title}
      </h4>
      <ul className="space-y-1.5 text-xs leading-relaxed text-slate-300">
        {items.map((it, idx) => (
          <li key={idx} className="flex gap-2">
            <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-indigo-400" />
            <span>{it}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
