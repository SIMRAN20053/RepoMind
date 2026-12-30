import type {
  AnalysisRecord,
  AnalysisStatusResponse,
  AnalysisSummaryItem,
  ChatResponse,
  ConfigStatusResponse,
  DocumentationBundle,
  IndexRepositoryResponse,
  RepositoryStats,
  SourceFile,
} from '../types';

const API_BASE = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') ?? '';

export class APIClientError extends Error {
  status?: number;
  constructor(message: string, status?: number) {
    super(message);
    this.name = 'APIClientError';
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${API_BASE}${path}`;
  let res: Response;
  try {
    res = await fetch(url, {
      ...init,
      headers: {
        'Content-Type': 'application/json',
        ...(init?.headers ?? {}),
      },
    });
  } catch {
    throw new APIClientError(
      'Cannot reach RepoMind backend. Start it with: .\\.venv\\Scripts\\python.exe -m uvicorn backend.main:app --reload'
    );
  }

  if (!res.ok) {
    let detail = res.statusText || 'Request failed';
    try {
      const data = await res.json();
      if (data?.detail) detail = String(data.detail);
    } catch {
      try {
        const text = await res.text();
        if (text) detail = text;
      } catch {
        /* ignore */
      }
    }
    throw new APIClientError(detail, res.status);
  }

  const contentType = res.headers.get('content-type') ?? '';
  if (contentType.includes('application/json')) {
    return (await res.json()) as T;
  }
  return (await res.text()) as unknown as T;
}

export const api = {
  health: () => request<{ status: string; service: string }>('/health'),

  getConfigStatus: () => request<ConfigStatusResponse>('/api/v1/config/status'),

  listAnalyses: () => request<AnalysisSummaryItem[]>('/api/v1/repositories'),

  startAnalysis: (payload: {
    repo_url: string;
    github_token?: string;
    run_ai_analysis: boolean;
    build_rag_index: boolean;
  }) =>
    request<{ analysis_id: string; status: string; message: string }>(
      '/api/v1/repositories/analyze',
      {
        method: 'POST',
        body: JSON.stringify({ ...payload, run_sync: false }),
      }
    ),

  getStatus: (id: string) =>
    request<AnalysisStatusResponse>(`/api/v1/repositories/${encodeURIComponent(id)}/status`),

  getAnalysis: (id: string) =>
    request<AnalysisRecord>(`/api/v1/repositories/${encodeURIComponent(id)}`),

  getStats: (id: string) =>
    request<RepositoryStats>(`/api/v1/repositories/${encodeURIComponent(id)}/stats`),

  getFileContent: (id: string, path: string) =>
    request<SourceFile>(
      `/api/v1/repositories/${encodeURIComponent(id)}/file?path=${encodeURIComponent(path)}`
    ),

  generateDocumentation: (id: string, docType: string = 'all') =>
    request<DocumentationBundle>(`/api/v1/repositories/${encodeURIComponent(id)}/documentation`, {
      method: 'POST',
      body: JSON.stringify({ doc_type: docType }),
    }),

  buildIndex: (id: string) =>
    request<IndexRepositoryResponse>(`/api/v1/repositories/${encodeURIComponent(id)}/index`, {
      method: 'POST',
    }),

  chat: (
    id: string,
    question: string,
    topK: number,
    chatHistory: Array<{ role: string; content: string }>
  ) =>
    request<ChatResponse>(`/api/v1/repositories/${encodeURIComponent(id)}/chat`, {
      method: 'POST',
      body: JSON.stringify({ question, top_k: topK, chat_history: chatHistory }),
    }),

  getReport: (id: string, format: 'markdown' | 'json') =>
    request<string>(
      `/api/v1/repositories/${encodeURIComponent(id)}/report?format=${format}`,
      { headers: { Accept: format === 'json' ? 'application/json' : 'text/markdown' } }
    ),

  deleteAnalysis: (id: string) =>
    request<{ deleted: boolean; analysis_id: string }>(
      `/api/v1/repositories/${encodeURIComponent(id)}`,
      { method: 'DELETE' }
    ),
};

export function downloadTextFile(filename: string, content: string, mime = 'text/markdown') {
  const blob = new Blob([content], { type: `${mime};charset=utf-8` });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}
