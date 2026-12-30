import { useEffect, useMemo, useState } from 'react';
import { FileCode2, FolderTree, Search } from 'lucide-react';
import { api, APIClientError } from '../api/client';
import type { AnalysisRecord, SourceFile } from '../types';

export function FileExplorer({ record }: { record: AnalysisRecord }) {
  const { analysis, analysis_id } = record;
  const [filter, setFilter] = useState('');
  const [selectedPath, setSelectedPath] = useState<string>(analysis.file_paths[0] ?? '');
  const [fileData, setFileData] = useState<SourceFile | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const filtered = useMemo(() => {
    const q = filter.trim().toLowerCase();
    return q ? analysis.file_paths.filter((p) => p.toLowerCase().includes(q)) : analysis.file_paths;
  }, [analysis.file_paths, filter]);

  useEffect(() => {
    if (analysis.file_paths.length && !analysis.file_paths.includes(selectedPath)) {
      setSelectedPath(analysis.file_paths[0]);
    }
  }, [analysis.file_paths, selectedPath]);

  useEffect(() => {
    if (!selectedPath) return;
    let active = true;
    setLoading(true);
    setError('');
    api
      .getFileContent(analysis_id, selectedPath)
      .then((res) => {
        if (active) setFileData(res);
      })
      .catch((err) => {
        if (active) setError(err instanceof APIClientError ? err.message : 'Failed to load file.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [analysis_id, selectedPath]);

  return (
    <div className="grid gap-4 lg:grid-cols-12">
      <div className="rm-card flex flex-col p-4 lg:col-span-4">
        <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-200">
          <FolderTree className="h-4 w-4 text-indigo-400" />
          Directory Tree
        </div>
        <div className="relative mb-3">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
          <input
            className="rm-input pl-9 py-2 text-xs"
            placeholder="Filter files (e.g. main.py, api/)"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          />
        </div>
        <div className="mb-3 max-h-60 space-y-0.5 overflow-y-auto pr-1">
          {filtered.map((p) => (
            <button
              key={p}
              onClick={() => setSelectedPath(p)}
              className={`flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left font-mono text-xs transition ${
                selectedPath === p
                  ? 'bg-indigo-500/20 text-indigo-200 border border-indigo-500/40'
                  : 'text-slate-400 hover:bg-slate-800/70 hover:text-slate-200'
              }`}
            >
              <FileCode2 className="h-3.5 w-3.5 shrink-0 opacity-70" />
              <span className="truncate">{p}</span>
            </button>
          ))}
          {!filtered.length && (
            <p className="py-4 text-center text-xs text-slate-500">No matching files.</p>
          )}
        </div>
        <details className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
          <summary className="cursor-pointer text-xs font-medium text-slate-400 hover:text-slate-200">
            Show full ASCII tree
          </summary>
          <pre className="mt-2 max-h-56 overflow-auto font-mono text-[11px] leading-relaxed text-slate-400">
            {analysis.directory_tree || '(empty)'}
          </pre>
        </details>
      </div>

      <div className="rm-card flex flex-col p-4 lg:col-span-8">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-2.5">
          <span className="font-mono text-xs font-semibold text-cyan-300">
            {selectedPath || 'Select a file'}
          </span>
          {fileData && (
            <span className="text-[11px] text-slate-500">
              {fileData.language} · {fileData.line_count} lines ·{' '}
              {(fileData.size_bytes / 1024).toFixed(1)} KB · secrets redacted
            </span>
          )}
        </div>

        {loading && <p className="py-10 text-center text-sm text-slate-500">Loading source…</p>}
        {error && (
          <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-xs text-red-300">
            {error}
          </div>
        )}
        {!loading && !error && fileData && (
          <div className="max-h-[520px] overflow-auto rounded-lg border border-slate-800 bg-slate-950 p-3">
            <table className="w-full border-collapse font-mono text-xs leading-5">
              <tbody>
                {fileData.content.slice(0, 30000).split('\n').map((line, idx) => (
                  <tr key={idx} className="hover:bg-slate-900/70">
                    <td className="select-none pr-4 text-right align-top text-slate-600">
                      {idx + 1}
                    </td>
                    <td className="whitespace-pre text-slate-200">{line || ' '}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
