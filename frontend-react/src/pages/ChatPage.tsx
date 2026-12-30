import { FormEvent, useRef, useState } from 'react';
import {
  AlertTriangle,
  Bot,
  ChevronDown,
  Database,
  Loader2,
  RefreshCw,
  Send,
  Trash2,
  User,
} from 'lucide-react';
import { api, APIClientError } from '../api/client';
import { MarkdownView } from '../components/MarkdownView';
import type { AnalysisRecord, ChatMessage } from '../types';

const SUGGESTED = [
  'Explain the architecture of this repository.',
  'What are the main entry points and how does the application start?',
  'Which APIs or endpoints are exposed?',
  'Where is configuration or database connectivity handled?',
  'Where is authentication implemented?',
  'How can I add a new feature to this codebase?',
];

export function ChatPage({
  record,
  embeddingModel,
  onIndexBuilt,
}: {
  record: AnalysisRecord | null;
  embeddingModel?: string;
  onIndexBuilt: (analysisId: string) => void;
}) {
  const [histories, setHistories] = useState<Record<string, ChatMessage[]>>({});
  const [input, setInput] = useState('');
  const [topK, setTopK] = useState(8);
  const [loading, setLoading] = useState(false);
  const [indexing, setIndexing] = useState(false);
  const [indexMessage, setIndexMessage] = useState('');
  const [indexError, setIndexError] = useState('');
  const bottomRef = useRef<HTMLDivElement>(null);

  if (!record) {
    return (
      <div className="rm-card p-8 text-center text-sm text-slate-400">
        Analyze or select a repository first to chat with its codebase.
      </div>
    );
  }

  const aid = record.analysis_id;
  const messages = histories[aid] ?? [];
  const activeEmbModel = record.embedding_model || embeddingModel || 'sentence-transformers/all-MiniLM-L6-v2';

  async function handleBuildIndex() {
    if (indexing) return;
    setIndexing(true);
    setIndexError('');
    setIndexMessage('');
    try {
      const res = await api.buildIndex(aid);
      setIndexMessage(res.message);
      onIndexBuilt(aid);
    } catch (err) {
      setIndexError(
        err instanceof APIClientError ? err.message : 'Failed to build vector index.'
      );
    } finally {
      setIndexing(false);
    }
  }

  async function ask(question: string) {
    const q = question.trim();
    if (!q || loading || !record) return;

    const prior = messages.slice(-6).map((m) => ({ role: m.role, content: m.content }));
    const nextUser: ChatMessage[] = [...messages, { role: 'user', content: q }];
    setHistories((h) => ({ ...h, [aid]: nextUser }));
    setInput('');
    setLoading(true);

    try {
      const resp = await api.chat(aid, q, topK, prior);
      setHistories((h) => ({
        ...h,
        [aid]: [
          ...nextUser,
          {
            role: 'assistant',
            content: resp.answer,
            sources: resp.sources,
            insufficient_evidence: resp.insufficient_evidence,
          },
        ],
      }));
    } catch (err) {
      setHistories((h) => ({
        ...h,
        [aid]: [
          ...nextUser,
          {
            role: 'assistant',
            content: `Error: ${err instanceof APIClientError ? err.message : 'Unable to answer.'}`,
          },
        ],
      }));
    } finally {
      setLoading(false);
      setTimeout(() => bottomRef.current?.scrollIntoView({ behavior: 'smooth' }), 50);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void ask(input);
  }

  return (
    <div className="flex h-[calc(100vh-5rem)] flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-bold tracking-tight text-slate-50">Repository RAG Chat</h2>
          <p className="text-xs text-slate-400">
            <strong>{record.metadata.full_name}</strong> ·{' '}
            <span className="font-mono text-cyan-300">
              {record.analysis.stats.chunks_indexed} chunks indexed
            </span>{' '}
            · local embeddings: <code className="text-slate-300">{activeEmbModel}</code>
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <button
            onClick={() => void handleBuildIndex()}
            disabled={indexing}
            className="rm-btn-secondary py-1.5 text-xs"
            title="Build or rebuild vector index using local Hugging Face embeddings"
          >
            {indexing ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin text-cyan-400" />
                Indexing…
              </>
            ) : (
              <>
                <RefreshCw className="h-3.5 w-3.5 text-cyan-400" />
                {record.rag_index_available ? 'Rebuild Index' : 'Build RAG Vector Index'}
              </>
            )}
          </button>
          <label className="flex items-center gap-2 text-xs text-slate-400">
            top-k: <span className="font-mono text-cyan-300">{topK}</span>
            <input
              type="range"
              min={2}
              max={20}
              value={topK}
              onChange={(e) => setTopK(Number(e.target.value))}
              className="w-24 accent-indigo-500"
            />
          </label>
          {messages.length > 0 && (
            <button
              onClick={() => setHistories((h) => ({ ...h, [aid]: [] }))}
              className="rm-btn-secondary py-1.5 text-xs"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Clear
            </button>
          )}
        </div>
      </div>

      {indexMessage && (
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-200">
          {indexMessage}
        </div>
      )}
      {indexError && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-xs text-red-300">
          {indexError}
        </div>
      )}

      {!record.rag_index_available ? (
        <div className="rm-card space-y-4 border-amber-500/30 bg-amber-500/5 p-6">
          <div className="flex items-start gap-3">
            <Database className="mt-0.5 h-5 w-5 shrink-0 text-amber-400" />
            <div className="space-y-1.5">
              <p className="text-sm font-semibold text-amber-100">
                No vector index exists for {record.metadata.full_name}
              </p>
              <p className="text-xs leading-relaxed text-slate-300">
                Indexing runs <strong>100% locally on CPU</strong> using{' '}
                <code className="rounded bg-slate-900 px-1.5 py-0.5 text-cyan-300">
                  {activeEmbModel}
                </code>{' '}
                (384-dim, zero API cost, no OpenAI key required). Click below to index the saved
                repository files right now.
              </p>
            </div>
          </div>
          <button
            onClick={() => void handleBuildIndex()}
            disabled={indexing}
            className="rm-btn-primary"
          >
            {indexing ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Building local vector index…
              </>
            ) : (
              <>
                <Database className="h-4 w-4" />
                Build RAG Vector Index
              </>
            )}
          </button>
        </div>
      ) : (
        <>
          <div className="rm-card flex-1 space-y-4 overflow-y-auto p-5">
            {!messages.length && (
              <div className="mx-auto max-w-2xl py-6">
                <p className="mb-4 text-center text-sm font-medium text-slate-300">
                  Ask anything about the codebase — answers are grounded by Gemini using retrieved
                  files and line numbers.
                </p>
                <div className="grid gap-2 sm:grid-cols-2">
                  {SUGGESTED.map((q) => (
                    <button
                      key={q}
                      onClick={() => void ask(q)}
                      className="rounded-lg border border-slate-800 bg-slate-950/70 px-3.5 py-2.5 text-left text-xs text-slate-300 transition hover:border-indigo-500/50 hover:bg-indigo-500/10 hover:text-indigo-200"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((msg, i) => (
              <div
                key={i}
                className={`flex gap-3 ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                {msg.role === 'assistant' && (
                  <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-500 to-cyan-500 text-white">
                    <Bot className="h-4 w-4" />
                  </div>
                )}
                <div
                  className={`max-w-[82%] rounded-xl px-4 py-3 ${
                    msg.role === 'user'
                      ? 'bg-indigo-600 text-sm text-white'
                      : 'border border-slate-800 bg-slate-950/80 text-slate-200'
                  }`}
                >
                  {msg.role === 'user' ? (
                    <p className="whitespace-pre-wrap">{msg.content}</p>
                  ) : (
                    <MarkdownView content={msg.content} />
                  )}

                  {msg.insufficient_evidence && (
                    <div className="mt-2 flex items-center gap-1.5 rounded-md border border-amber-500/30 bg-amber-500/10 px-2.5 py-1.5 text-xs text-amber-200">
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                      Limited evidence in retrieved chunks — inspect additional files to verify.
                    </div>
                  )}

                  {msg.sources && msg.sources.length > 0 && (
                    <details className="mt-3 rounded-lg border border-slate-800 bg-slate-900/70">
                      <summary className="flex cursor-pointer items-center justify-between px-3 py-2 text-xs font-medium text-cyan-300">
                        <span>Source References ({msg.sources.length} chunks)</span>
                        <ChevronDown className="h-3.5 w-3.5" />
                      </summary>
                      <div className="space-y-2 border-t border-slate-800 p-3">
                        {msg.sources.map((src, sIdx) => (
                          <div
                            key={sIdx}
                            className="rounded-md border border-slate-800 border-l-2 border-l-indigo-500 bg-slate-950 p-2.5"
                          >
                            <div className="mb-1 flex flex-wrap items-center gap-2 font-mono text-[11px] text-slate-300">
                              <span className="font-semibold text-indigo-300">[{sIdx + 1}]</span>
                              <span>
                                {src.file_path}:{src.start_line}-{src.end_line}
                              </span>
                              <span className="text-slate-500">{src.language}</span>
                              {src.symbol_name && (
                                <span className="text-cyan-400">{src.symbol_name}</span>
                              )}
                              {src.score !== null && src.score !== undefined && (
                                <span className="ml-auto text-emerald-400">
                                  sim {src.score.toFixed(3)}
                                </span>
                              )}
                            </div>
                            <pre className="max-h-40 overflow-auto font-mono text-[11px] text-slate-400">
                              {src.snippet}
                            </pre>
                          </div>
                        ))}
                      </div>
                    </details>
                  )}
                </div>
                {msg.role === 'user' && (
                  <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-800 text-slate-300">
                    <User className="h-4 w-4" />
                  </div>
                )}
              </div>
            ))}

            {loading && (
              <div className="flex items-center gap-2 text-xs text-slate-400">
                <Loader2 className="h-4 w-4 animate-spin text-indigo-400" />
                Retrieving relevant code chunks and generating grounded Gemini answer…
              </div>
            )}
            <div ref={bottomRef} />
          </div>

          <form onSubmit={handleSubmit} className="flex gap-2">
            <input
              className="rm-input"
              placeholder="Ask a question about this repository…"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={loading}
            />
            <button type="submit" disabled={loading || !input.trim()} className="rm-btn-primary px-5">
              <Send className="h-4 w-4" />
              Send
            </button>
          </form>
        </>
      )}
    </div>
  );
}
