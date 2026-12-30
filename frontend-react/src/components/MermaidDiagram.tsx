import { useEffect, useId, useState } from 'react';
import mermaid from 'mermaid';

mermaid.initialize({
  startOnLoad: false,
  theme: 'dark',
  securityLevel: 'strict',
  fontFamily: 'Inter, system-ui, sans-serif',
});

export function MermaidDiagram({ code }: { code: string }) {
  const reactId = useId().replace(/[^a-zA-Z0-9_-]/g, '');
  const [svg, setSvg] = useState<string>('');
  const [error, setError] = useState<string>('');

  useEffect(() => {
    let active = true;
    setError('');
    setSvg('');

    if (!code.trim()) return;

    mermaid
      .render(`mermaid_${reactId}_${Date.now()}`, code)
      .then((res) => {
        if (active) setSvg(res.svg);
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : 'Unable to render Mermaid diagram.');
      });

    return () => {
      active = false;
    };
  }, [code, reactId]);

  if (error) {
    return (
      <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-4 text-xs text-amber-200">
        <p className="font-semibold">Diagram render error: {error}</p>
        <pre className="mt-2 overflow-x-auto rounded bg-slate-950 p-3 font-mono text-slate-300">
          {code}
        </pre>
      </div>
    );
  }

  if (!svg) {
    return (
      <div className="flex h-48 items-center justify-center rounded-lg border border-slate-800 bg-slate-950/70 text-xs text-slate-500">
        Rendering architecture diagram…
      </div>
    );
  }

  return (
    <div
      className="overflow-x-auto rounded-lg border border-slate-800 bg-slate-950/80 p-4 [&_svg]:mx-auto [&_svg]:max-w-full"
      dangerouslySetInnerHTML={{ __html: svg }}
    />
  );
}
