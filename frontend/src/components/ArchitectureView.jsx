import React, { useEffect, useId, useState } from 'react';
import mermaid from 'mermaid';
import { Code2, Network } from 'lucide-react';

mermaid.initialize({
  startOnLoad: false,
  theme: 'dark',
  securityLevel: 'loose',
  flowchart: { useMaxWidth: true, htmlLabels: true },
});

export default function ArchitectureView({ architecture, loading }) {
  const renderId = useId().replace(/:/g, '_');
  const [svg, setSvg] = useState('');
  const [renderError, setRenderError] = useState('');
  const [showRaw, setShowRaw] = useState(false);

  useEffect(() => {
    let cancelled = false;
    async function renderDiagram() {
      if (!architecture?.mermaid_diagram) {
        setSvg('');
        setRenderError('');
        return;
      }
      try {
        setRenderError('');
        const { svg: renderedSvg } = await mermaid.render(
          `arch_${renderId}_${Date.now()}`,
          architecture.mermaid_diagram
        );
        if (!cancelled) {
          setSvg(renderedSvg);
        }
      } catch (err) {
        if (!cancelled) {
          setSvg('');
          setRenderError(err?.message || 'Unable to render Mermaid diagram.');
        }
      }
    }
    renderDiagram();
    return () => {
      cancelled = true;
    };
  }, [architecture, renderId]);

  if (loading) {
    return <div className="p-4 text-xs text-slate-400">Loading architecture graph...</div>;
  }

  if (!architecture) {
    return (
      <div className="p-4 text-xs text-slate-500">
        Select or ingest a repository to view its dependency architecture.
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col gap-3 p-3">
      {/* Stats + Toggle */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-[11px]">
          <span className="rounded bg-slate-800 px-2 py-0.5 text-slate-300">
            {architecture.total_nodes} Modules
          </span>
          <span className="rounded bg-slate-800 px-2 py-0.5 text-slate-300">
            {architecture.total_edges} Imports
          </span>
        </div>
        <button
          type="button"
          onClick={() => setShowRaw((prev) => !prev)}
          className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800/60 px-2 py-1 text-[11px] text-slate-300 hover:bg-slate-800"
        >
          {showRaw ? <Network className="h-3 w-3" /> : <Code2 className="h-3 w-3" />}
          <span>{showRaw ? 'Diagram' : 'Mermaid Code'}</span>
        </button>
      </div>

      {/* Entry Points */}
      {architecture.entry_points?.length > 0 && (
        <div className="rounded-md border border-slate-800 bg-slate-950/60 p-2">
          <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
            Entry Points
          </div>
          <div className="flex flex-wrap gap-1">
            {architecture.entry_points.map((ep) => (
              <span
                key={ep}
                className="rounded bg-emerald-500/15 px-1.5 py-0.5 font-mono text-[10px] text-emerald-300"
              >
                {ep}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Diagram or Raw Mermaid */}
      <div className="flex-1 overflow-auto rounded-lg border border-slate-800 bg-slate-950 p-2">
        {showRaw || renderError ? (
          <div className="space-y-2">
            {renderError && (
              <div className="rounded border border-amber-500/30 bg-amber-500/10 p-2 text-[11px] text-amber-300">
                Mermaid render fallback: {renderError}
              </div>
            )}
            <pre className="whitespace-pre-wrap font-mono text-[11px] text-slate-300">
              {architecture.mermaid_diagram}
            </pre>
          </div>
        ) : svg ? (
          <div
            className="flex min-h-[200px] items-start justify-center [&>svg]:max-w-full [&>svg]:h-auto"
            dangerouslySetInnerHTML={{ __html: svg }}
          />
        ) : (
          <div className="p-2 text-xs text-slate-500">Generating diagram...</div>
        )}
      </div>
    </div>
  );
}
