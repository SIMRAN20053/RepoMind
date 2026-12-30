import { MermaidDiagram } from '../components/MermaidDiagram';
import { MarkdownView } from '../components/MarkdownView';
import { Pill } from '../components/KpiCard';
import type { AnalysisRecord } from '../types';

export function ArchitecturePage({ record }: { record: AnalysisRecord | null }) {
  if (!record) {
    return (
      <div className="rm-card p-8 text-center text-sm text-slate-400">
        Analyze or select a repository first to inspect its architecture.
      </div>
    );
  }

  const arch = record.architecture;

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-2xl font-bold tracking-tight text-slate-50">Architecture Analysis</h2>
        <p className="text-xs text-slate-400">Repository: {record.metadata.full_name}</p>
      </div>

      {!arch ? (
        <div className="space-y-4">
          <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-4 text-xs text-amber-200">
            AI architecture analysis is not available for this run. Ensure{' '}
            <code className="rounded bg-slate-900 px-1 py-0.5">GEMINI_API_KEY</code> is configured
            and re-analyze with AI Analysis enabled.
          </div>
          <div className="rm-card p-4">
            <h4 className="mb-2 text-sm font-semibold text-slate-200">Directory Structure</h4>
            <pre className="max-h-96 overflow-auto rounded-lg bg-slate-950 p-4 font-mono text-xs text-slate-300">
              {record.analysis.directory_tree}
            </pre>
          </div>
        </div>
      ) : (
        <>
          <div className="rm-card p-5">
            <h3 className="mb-2 text-sm font-semibold text-slate-100">Architectural Overview</h3>
            <MarkdownView content={arch.overview || arch.raw_markdown} />
            {arch.project_purpose && (
              <p className="mt-3 text-xs text-slate-300">
                <strong className="text-slate-100">Project Purpose:</strong> {arch.project_purpose}
              </p>
            )}
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <LayerCard title="Frontend / Backend Separation" body={arch.frontend_backend_separation} />
            <LayerCard title="API Communication Flow" body={arch.api_communication_flow} />
            <LayerCard title="Database & Persistence" body={arch.database_integrations} />
            <LayerCard title="External Service Integrations" body={arch.external_services} />
          </div>

          {arch.mermaid_diagram && (
            <div className="rm-card space-y-3 p-5">
              <h3 className="text-sm font-semibold text-slate-100">Architecture Diagram</h3>
              <MermaidDiagram code={arch.mermaid_diagram} />
              <details className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                <summary className="cursor-pointer text-xs font-medium text-slate-400">
                  View Mermaid source
                </summary>
                <pre className="mt-2 overflow-x-auto font-mono text-xs text-slate-300">
                  {arch.mermaid_diagram}
                </pre>
              </details>
            </div>
          )}

          {arch.major_components.length > 0 && (
            <div className="space-y-3">
              <h3 className="text-sm font-semibold text-slate-200">Major Components</h3>
              <div className="grid gap-3 md:grid-cols-2">
                {arch.major_components.map((c, i) => (
                  <div key={i} className="rm-card p-4">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-slate-100">{c.name}</span>
                      {c.path && <Pill variant="cyan">{c.path}</Pill>}
                    </div>
                    <p className="mt-2 text-xs leading-relaxed text-slate-300">
                      {c.responsibility}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="grid gap-4 md:grid-cols-2">
            <div className="rm-card p-4">
              <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-amber-300">
                Potential Design Weaknesses
              </h4>
              <ul className="space-y-1.5 text-xs text-slate-300">
                {arch.weaknesses.length ? (
                  arch.weaknesses.map((w, i) => <li key={i}>• {w}</li>)
                ) : (
                  <li className="text-slate-500">None identified.</li>
                )}
              </ul>
            </div>
            <div className="rm-card p-4">
              <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-emerald-300">
                Recommendations
              </h4>
              <ul className="space-y-1.5 text-xs text-slate-300">
                {arch.recommendations.length ? (
                  arch.recommendations.map((r, i) => <li key={i}>• {r}</li>)
                ) : (
                  <li className="text-slate-500">None identified.</li>
                )}
              </ul>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

function LayerCard({ title, body }: { title: string; body: string }) {
  return (
    <div className="rm-card p-4">
      <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-indigo-300">
        {title}
      </div>
      <p className="text-xs leading-relaxed text-slate-300">
        {body || 'Not detected in analyzed files.'}
      </p>
    </div>
  );
}
