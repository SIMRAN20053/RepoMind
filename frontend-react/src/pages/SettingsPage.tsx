import { AlertTriangle, CheckCircle2, Server } from 'lucide-react';
import type { ConfigStatusResponse } from '../types';

export function SettingsPage({
  config,
  backendOnline,
}: {
  config: ConfigStatusResponse | null;
  backendOnline: boolean;
}) {
  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-2xl font-bold tracking-tight text-slate-50">
          Settings &amp; System Diagnostics
        </h2>
        <p className="text-xs text-slate-400">
          Live configuration reported by the FastAPI backend (credentials are never exposed).
        </p>
      </div>

      {!backendOnline || !config ? (
        <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-300">
          Backend is currently offline. Start it with:
          <pre className="mt-2 rounded bg-slate-950 p-3 font-mono text-xs text-slate-200">
            .\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload
          </pre>
        </div>
      ) : (
        <>
          <div className="grid gap-4 md:grid-cols-2">
            <div className="rm-card space-y-2.5 p-5 text-sm">
              <h3 className="flex items-center gap-2 font-semibold text-slate-100">
                <Server className="h-4 w-4 text-indigo-400" />
                AI &amp; Model Configuration
              </h3>
              <Row
                label="Gemini API Key"
                value={config.gemini_configured ? 'Configured' : 'Missing GEMINI_API_KEY'}
                ok={config.gemini_configured}
              />
              <Row label="Gemini Model" value={config.chat_model} />
              <Row label="Embedding Provider" value={config.embedding_provider} />
              <Row label="Embedding Model" value={config.embedding_model} />
              <Row label="Embedding Device / Dim" value={`${config.embedding_device} / ${config.embedding_dimension}-dim`} />
              <Row label="Vector Store Backend" value={config.vector_backend} />
              <Row label="Default RAG top-k" value={String(config.rag_top_k)} />
            </div>

            <div className="rm-card space-y-2.5 p-5 text-sm">
              <h3 className="font-semibold text-slate-100">Ingestion &amp; Limits</h3>
              <Row
                label="Default GitHub Token"
                value={config.github_token_configured ? 'Configured' : 'Not set (public repos)'}
                ok={config.github_token_configured}
              />
              <Row label="Max File Size" value={`${config.max_file_size_kb} KB`} />
              <Row label="Max Files Analyzed" value={String(config.max_files_analyzed)} />
              <Row label="Backend Version" value={`v${config.version}`} />
            </div>
          </div>

          {!config.gemini_configured && (
            <div className="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 p-4 text-xs text-amber-200">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>
                Gemini-powered summaries, architecture analysis, code reviews, documentation, and
                RAG chat answers require a Gemini API key. Local embeddings &amp; vector indexing
                work with zero API key. Copy <code>.env.example</code> to <code>.env</code>, set{' '}
                <code>GEMINI_API_KEY</code>, and restart the backend.
              </span>
            </div>
          )}
        </>
      )}

      <div className="rm-card p-5">
        <h3 className="mb-2 text-sm font-semibold text-slate-100">Local Startup Commands</h3>
        <pre className="overflow-x-auto rounded-lg border border-slate-800 bg-slate-950 p-4 font-mono text-xs text-slate-300">{`# Terminal 1 – FastAPI Backend (:8000)
.\\.venv\\Scripts\\python.exe -m uvicorn backend.main:app --reload

# Terminal 2 – React Frontend (:5173)
cd frontend-react
npm run dev`}</pre>
      </div>
    </div>
  );
}

function Row({ label, value, ok }: { label: string; value: string; ok?: boolean }) {
  return (
    <div className="flex items-center justify-between gap-2 border-b border-slate-800/70 pb-2 text-xs last:border-0 last:pb-0">
      <span className="text-slate-400">{label}</span>
      <span className="inline-flex items-center gap-1.5 font-mono text-slate-200">
        {ok !== undefined &&
          (ok ? (
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
          ) : (
            <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />
          ))}
        {value}
      </span>
    </div>
  );
}
