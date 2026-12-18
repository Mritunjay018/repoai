import React, { useEffect, useRef } from 'react';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { vscDarkPlus } from 'react-syntax-highlighter/dist/esm/styles/prism';
import { Code2, FileText } from 'lucide-react';

const LANG_ALIAS = {
  tsx: 'tsx',
  typescript: 'typescript',
  javascript: 'javascript',
  python: 'python',
  markdown: 'markdown',
  json: 'json',
  yaml: 'yaml',
  toml: 'toml',
  bash: 'bash',
  css: 'css',
  html: 'markup',
  sql: 'sql',
  dockerfile: 'docker',
};

export default function CodeViewer({ fileData, highlightRange, loading, error }) {
  const containerRef = useRef(null);

  useEffect(() => {
    if (!highlightRange?.startLine || !fileData?.content) return;
    const timer = setTimeout(() => {
      const targetEl = containerRef.current?.querySelector(
        `[data-line-number="${highlightRange.startLine}"]`
      );
      if (targetEl) {
        targetEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
    }, 80);
    return () => clearTimeout(timer);
  }, [fileData?.file_path, highlightRange]);

  if (loading) {
    return (
      <div className="flex h-full items-center justify-center text-xs text-slate-400">
        Loading file content...
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex h-full items-center justify-center p-6">
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-xs text-rose-300">
          {error}
        </div>
      </div>
    );
  }

  if (!fileData) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-2 p-6 text-center text-slate-500">
        <Code2 className="h-10 w-10 text-slate-700" />
        <p className="text-sm font-medium text-slate-400">No file selected</p>
        <p className="max-w-xs text-xs text-slate-500">
          Choose a file from the left Explorer or click any <code className="text-sky-400">[file:line]</code> citation in the AI panel.
        </p>
      </div>
    );
  }

  const prismLang = LANG_ALIAS[fileData.language] || 'text';
  const start = highlightRange?.startLine;
  const end = highlightRange?.endLine || start;

  return (
    <div className="flex h-full flex-col bg-slate-950">
      {/* File Header */}
      <div className="flex items-center justify-between border-b border-slate-800 bg-slate-900/70 px-4 py-2">
        <div className="flex items-center gap-2 min-w-0">
          <FileText className="h-3.5 w-3.5 shrink-0 text-sky-400" />
          <span className="truncate font-mono text-xs text-slate-200">{fileData.file_path}</span>
        </div>
        <div className="flex items-center gap-2 shrink-0 text-[11px]">
          {start && (
            <span className="rounded bg-sky-500/20 px-2 py-0.5 font-mono text-sky-300">
              Lines {start}{end && end !== start ? `–${end}` : ''}
            </span>
          )}
          <span className="rounded bg-slate-800 px-2 py-0.5 text-slate-400">
            {fileData.language}
          </span>
          <span className="text-slate-500">{fileData.total_lines} lines</span>
        </div>
      </div>

      {/* Syntax-highlighted Code */}
      <div ref={containerRef} className="flex-1 overflow-auto text-xs">
        <SyntaxHighlighter
          language={prismLang}
          style={vscDarkPlus}
          showLineNumbers
          wrapLines
          customStyle={{
            margin: 0,
            padding: '1rem 0',
            background: '#020617',
            fontSize: '12px',
            lineHeight: '1.55',
            minHeight: '100%',
          }}
          lineNumberStyle={{
            minWidth: '3.2em',
            paddingRight: '1em',
            color: '#475569',
            userSelect: 'none',
          }}
          lineProps={(lineNumber) => {
            const isHighlighted =
              Boolean(start) && lineNumber >= start && lineNumber <= (end || start);
            return {
              'data-line-number': lineNumber,
              style: isHighlighted
                ? {
                    display: 'block',
                    backgroundColor: 'rgba(56, 189, 248, 0.16)',
                    borderLeft: '3px solid #38bdf8',
                  }
                : { display: 'block' },
            };
          }}
        >
          {fileData.content}
        </SyntaxHighlighter>
      </div>
    </div>
  );
}
