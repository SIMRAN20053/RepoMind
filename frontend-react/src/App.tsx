import { useCallback, useEffect, useState } from 'react';
import { api } from './api/client';
import { Sidebar } from './components/Sidebar';
import { ArchitecturePage } from './pages/ArchitecturePage';
import { ChatPage } from './pages/ChatPage';
import { CodeReviewPage } from './pages/CodeReviewPage';
import { DashboardPage } from './pages/DashboardPage';
import { DocumentationPage } from './pages/DocumentationPage';
import { HistoryPage } from './pages/HistoryPage';
import { SettingsPage } from './pages/SettingsPage';
import type {
  AnalysisRecord,
  AnalysisSummaryItem,
  ConfigStatusResponse,
  DocumentationBundle,
  NavPage,
} from './types';

export default function App() {
  const [page, setPage] = useState<NavPage>('dashboard');
  const [config, setConfig] = useState<ConfigStatusResponse | null>(null);
  const [backendOnline, setBackendOnline] = useState(false);
  const [summaries, setSummaries] = useState<AnalysisSummaryItem[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [activeRecord, setActiveRecord] = useState<AnalysisRecord | null>(null);

  const refreshMeta = useCallback(async (preferId?: string) => {
    try {
      const [cfg, list] = await Promise.all([api.getConfigStatus(), api.listAnalyses()]);
      setConfig(cfg);
      setBackendOnline(true);
      setSummaries(list);
      setActiveId((prev) => {
        if (preferId) return preferId;
        if (prev && list.some((s) => s.analysis_id === prev)) return prev;
        return list[0]?.analysis_id ?? null;
      });
    } catch {
      setBackendOnline(false);
    }
  }, []);

  useEffect(() => {
    void refreshMeta();
  }, [refreshMeta]);

  useEffect(() => {
    if (!activeId) {
      setActiveRecord(null);
      return;
    }
    let active = true;
    api
      .getAnalysis(activeId)
      .then((rec) => {
        if (active) setActiveRecord(rec);
      })
      .catch(() => {
        if (active) setActiveRecord(null);
      });
    return () => {
      active = false;
    };
  }, [activeId, summaries]);

  async function handleDelete(id: string) {
    try {
      await api.deleteAnalysis(id);
      const nextList = summaries.filter((s) => s.analysis_id !== id);
      setSummaries(nextList);
      if (activeId === id) {
        setActiveId(nextList[0]?.analysis_id ?? null);
      }
    } catch {
      /* ignore */
    }
  }

  function handleDocsUpdated(bundle: DocumentationBundle) {
    setActiveRecord((prev) => (prev ? { ...prev, documentation: bundle } : prev));
  }

  return (
    <div className="flex min-h-screen text-slate-100">
      <Sidebar
        page={page}
        onNavigate={setPage}
        summaries={summaries}
        activeId={activeId}
        onSelectRepo={(id) => setActiveId(id)}
        backendOnline={backendOnline}
        geminiReady={Boolean(config?.gemini_configured)}
      />

      <main className="flex-1 overflow-y-auto px-6 py-6 lg:px-8">
        <div className="mx-auto max-w-6xl">
          {page === 'dashboard' && (
            <DashboardPage
              record={activeRecord}
              onAnalysisComplete={(id) => void refreshMeta(id)}
            />
          )}
          {page === 'architecture' && <ArchitecturePage record={activeRecord} />}
          {page === 'chat' && (
            <ChatPage
              record={activeRecord}
              embeddingModel={config?.embedding_model}
              onIndexBuilt={(id) => void refreshMeta(id)}
            />
          )}
          {page === 'review' && <CodeReviewPage record={activeRecord} />}
          {page === 'documentation' && (
            <DocumentationPage record={activeRecord} onDocsUpdated={handleDocsUpdated} />
          )}
          {page === 'history' && (
            <HistoryPage
              summaries={summaries}
              onOpen={(id) => {
                setActiveId(id);
                setPage('dashboard');
              }}
              onDelete={(id) => void handleDelete(id)}
            />
          )}
          {page === 'settings' && (
            <SettingsPage config={config} backendOnline={backendOnline} />
          )}
        </div>
      </main>
    </div>
  );
}
