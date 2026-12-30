import { useState } from 'react';
import { Download, FileJson, FileText, Loader2, Sparkles } from 'lucide-react';
import { api, APIClientError, downloadTextFile } from '../api/client';
import { MarkdownView } from '../components/MarkdownView';
import type { AnalysisRecord, DocumentationBundle } from '../types';

const DOC_TABS: Array<{ key: keyof Omit<DocumentationBundle, 'generated_at'>; label: string }> = [
  { key: 'readme_draft', label: 'README Draft' },
  { key: 'architecture_doc', label: 'Architecture Doc' },
  { key: 'module_explanations', label: 'Module Explanations' },
  { key: 'api_documentation', label: 'API Docs' },
  { key: 'onboarding_guide', label: 'Onboarding Guide' },
];

export function DocumentationPage({
  record,
  onDocsUpdated,
}: {
  record: AnalysisRecord | null;
  onDocsUpdated: (bundle: DocumentationBundle) => void;
}) {
  const [docChoice, setDocChoice] = useState('all');
  const [activeTab, setActiveTab] = useState<keyof Omit<DocumentationBundle, 'generated_at'>>(
    'readme_draft'
  );
  const [generating, setGenerating] = useState(false);
  const [exporting, setExporting] = useState<string | null>(null);
  const [error, setError] = useState('');

  if (!record) {
    return (
      <div className="rm-card p-8 text-center text-sm text-slate-400">
        Analyze or select a repository first to generate documentation.
      </div>
    );
  }

  const aid = record.analysis_id;
  const repoName = record.metadata.name;
  const docs = record.documentation;

  async function handleGenerate() {
    setGenerating(true);
    setError('');
    try {
      const bundle = await api.generateDocumentation(aid, docChoice);
      onDocsUpdated(bundle);
      if (docChoice !== 'all') {
        setActiveTab(docChoice as keyof Omit<DocumentationBundle, 'generated_at'>);
      }
    } catch (err) {
      setError(err instanceof APIClientError ? err.message : 'Documentation generation failed.');
    } finally {
      setGenerating(false);
    }
  }

  async function handleExport(fmt: 'markdown' | 'json') {
    setExporting(fmt);
    setError('');
    try {
      const content = await api.getReport(aid, fmt);
      const text = typeof content === 'string' ? content : JSON.stringify(content, null, 2);
      downloadTextFile(
        `${repoName}_repomind_report.${fmt === 'json' ? 'json' : 'md'}`,
        text,
        fmt === 'json' ? 'application/json' : 'text/markdown'
      );
    } catch (err) {
      setError(err instanceof APIClientError ? err.message : 'Export failed.');
    } finally {
      setExporting(null);
    }
  }

  const activeContent = docs?.[activeTab] ?? '';

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-2xl font-bold tracking-tight text-slate-50">
          Documentation Generator &amp; Export
        </h2>
        <p className="text-xs text-slate-400">Repository: {record.metadata.full_name}</p>
      </div>

      {error && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-xs text-red-300">
          {error}
        </div>
      )}

      {/* Report Export */}
      <div className="rm-card p-5">
        <h3 className="mb-3 text-sm font-semibold text-slate-100">Export Full Analysis Report</h3>
        <div className="flex flex-wrap gap-3">
          <button
            onClick={() => void handleExport('markdown')}
            disabled={exporting !== null}
            className="rm-btn-secondary"
          >
            {exporting === 'markdown' ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <FileText className="h-4 w-4 text-cyan-400" />
            )}
            Download Markdown Report (.md)
          </button>
          <button
            onClick={() => void handleExport('json')}
            disabled={exporting !== null}
            className="rm-btn-secondary"
          >
            {exporting === 'json' ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <FileJson className="h-4 w-4 text-indigo-400" />
            )}
            Download JSON Report (.json)
          </button>
        </div>
      </div>

      {/* Generator */}
      <div className="rm-card p-5">
        <h3 className="mb-3 text-sm font-semibold text-slate-100">
          AI-Generated Technical Documentation
        </h3>
        <div className="flex flex-wrap items-center gap-3">
          <select
            value={docChoice}
            onChange={(e) => setDocChoice(e.target.value)}
            className="rm-input max-w-sm"
            disabled={generating}
          >
            <option value="all" className="bg-slate-900">
              Generate Complete Suite (All 5 Docs)
            </option>
            {DOC_TABS.map((t) => (
              <option key={t.key} value={t.key} className="bg-slate-900">
                {t.label}
              </option>
            ))}
          </select>
          <button onClick={() => void handleGenerate()} disabled={generating} className="rm-btn-primary">
            {generating ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Generating…
              </>
            ) : (
              <>
                <Sparkles className="h-4 w-4" />
                Generate Documentation
              </>
            )}
          </button>
        </div>
      </div>

      {/* Tabs */}
      {docs && DOC_TABS.some((t) => docs[t.key]) ? (
        <div className="rm-card p-5">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
            <div className="flex flex-wrap gap-1.5">
              {DOC_TABS.map((t) => (
                <button
                  key={t.key}
                  onClick={() => setActiveTab(t.key)}
                  className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                    activeTab === t.key
                      ? 'bg-indigo-500/20 text-indigo-200 border border-indigo-500/35'
                      : 'text-slate-400 hover:bg-slate-800/60 hover:text-slate-200 border border-transparent'
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>
            {activeContent && (
              <button
                onClick={() =>
                  downloadTextFile(`${repoName}_${activeTab}.md`, activeContent, 'text/markdown')
                }
                className="rm-btn-secondary py-1.5 text-xs"
              >
                <Download className="h-3.5 w-3.5" />
                Download .md
              </button>
            )}
          </div>
          {activeContent ? (
            <MarkdownView content={activeContent} />
          ) : (
            <p className="py-8 text-center text-xs text-slate-500">
              This section has not been generated yet.
            </p>
          )}
        </div>
      ) : (
        <div className="rm-card p-8 text-center text-sm text-slate-500">
          No generated documentation yet. Click <strong>Generate Documentation</strong> above.
        </div>
      )}
    </div>
  );
}
