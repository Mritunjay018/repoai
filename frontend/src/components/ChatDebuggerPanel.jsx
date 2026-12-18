import React, { useEffect, useRef, useState } from 'react';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { vscDarkPlus } from 'react-syntax-highlighter/dist/esm/styles/prism';
import { Bug, FileCode2, Loader2, MessageSquare, Send, Terminal } from 'lucide-react';
import { debugTraceback, streamChat } from '../api/client';

const CITATION_REGEX = /(\[[^\]\n]+?:\d+(?:-\d+)?\])/g;
const CITATION_PARTS_REGEX = /^\[([^\]\n]+?):(\d+)(?:-(\d+))?\]$/;

function renderTextWithCitations(text, onCitationClick) {
  const parts = text.split(CITATION_REGEX);
  return parts.map((part, idx) => {
    const match = part.match(CITATION_PARTS_REGEX);
    if (match) {
      const [, filePath, sLine, eLine] = match;
      const start = parseInt(sLine, 10);
      const end = eLine ? parseInt(eLine, 10) : start;
      return (
        <button
          key={`${filePath}-${start}-${idx}`}
          type="button"
          onClick={() => onCitationClick(filePath.trim(), start, end)}
          className="mx-0.5 inline-flex items-center gap-1 rounded bg-sky-500/20 px-1.5 py-0.5 font-mono text-[11px] text-sky-300 ring-1 ring-sky-500/40 transition hover:bg-sky-500/35"
          title={`Jump to ${filePath}:${start}-${end}`}
        >
          <FileCode2 className="h-3 w-3" />
          <span>{filePath}:{start}{end !== start ? `-${end}` : ''}</span>
        </button>
      );
    }
    return <span key={idx}>{part}</span>;
  });
}

function FormattedMessage({ content, onCitationClick }) {
  if (!content) return null;
  const segments = content.split(/(```[\s\S]*?```)/g);

  return (
    <div className="space-y-2 text-xs leading-relaxed text-slate-200">
      {segments.map((seg, idx) => {
        if (seg.startsWith('```') && seg.endsWith('```')) {
          const inner = seg.slice(3, -3);
          const firstNewline = inner.indexOf('\n');
          const lang = firstNewline > -1 ? inner.slice(0, firstNewline).trim() : 'text';
          const code = firstNewline > -1 ? inner.slice(firstNewline + 1) : inner;
          return (
            <div key={idx} className="overflow-hidden rounded-md border border-slate-700/80">
              <div className="bg-slate-800/80 px-2.5 py-1 font-mono text-[10px] text-slate-400">
                {lang || 'code'}
              </div>
              <SyntaxHighlighter
                language={lang || 'text'}
                style={vscDarkPlus}
                customStyle={{ margin: 0, padding: '0.65rem', fontSize: '11px', background: '#020617' }}
              >
                {code.trimEnd()}
              </SyntaxHighlighter>
            </div>
          );
        }
        return (
          <div key={idx} className="whitespace-pre-wrap break-words">
            {renderTextWithCitations(seg, onCitationClick)}
          </div>
        );
      })}
    </div>
  );
}

export default function ChatDebuggerPanel({ repoId, onCitationClick }) {
  const [mode, setMode] = useState('chat'); // 'chat' | 'debug'

  // Chat state
  const [messages, setMessages] = useState([]);
  const [query, setQuery] = useState('');
  const [isStreaming, setIsStreaming] = useState(false);
  const chatEndRef = useRef(null);

  // Debugger state
  const [tracebackText, setTracebackText] = useState('');
  const [extraContext, setExtraContext] = useState('');
  const [debugResult, setDebugResult] = useState(null);
  const [debugError, setDebugError] = useState('');
  const [isDebugging, setIsDebugging] = useState(false);

  useEffect(() => {
    setMessages([]);
    setDebugResult(null);
    setDebugError('');
  }, [repoId]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isStreaming]);

  const handleSendChat = async (e) => {
    e.preventDefault();
    const trimmed = query.trim();
    if (!trimmed || !repoId || isStreaming) return;

    const historyPayload = messages
      .filter((m) => m.content)
      .slice(-6)
      .map((m) => ({ role: m.role, content: m.content }));

    const userMsg = { role: 'user', content: trimmed };
    const assistantMsg = { role: 'assistant', content: '', citations: [] };

    setMessages((prev) => [...prev, userMsg, assistantMsg]);
    setQuery('');
    setIsStreaming(true);

    await streamChat(
      { repoId, query: trimmed, history: historyPayload },
      {
        onCitations: (citations) => {
          setMessages((prev) => {
            const copy = [...prev];
            copy[copy.length - 1] = { ...copy[copy.length - 1], citations };
            return copy;
          });
        },
        onToken: (token) => {
          setMessages((prev) => {
            const copy = [...prev];
            const last = copy[copy.length - 1];
            copy[copy.length - 1] = { ...last, content: last.content + token };
            return copy;
          });
        },
        onError: (errMsg) => {
          setMessages((prev) => {
            const copy = [...prev];
            copy[copy.length - 1] = {
              ...copy[copy.length - 1],
              content: `Error: ${errMsg}`,
              isError: true,
            };
            return copy;
          });
          setIsStreaming(false);
        },
        onDone: () => {
          setIsStreaming(false);
        },
      }
    );
    setIsStreaming(false);
  };

  const handleRunDebug = async (e) => {
    e.preventDefault();
    if (!tracebackText.trim() || !repoId || isDebugging) return;
    setIsDebugging(true);
    setDebugError('');
    setDebugResult(null);
    try {
      const res = await debugTraceback(repoId, tracebackText.trim(), extraContext.trim());
      setDebugResult(res);
    } catch (err) {
      setDebugError(err.message || 'Debugging failed.');
    } finally {
      setIsDebugging(false);
    }
  };

  return (
    <div className="flex h-full flex-col bg-slate-900/50">
      {/* Mode Switcher */}
      <div className="flex border-b border-slate-800 bg-slate-900">
        <button
          type="button"
          onClick={() => setMode('chat')}
          className={`flex flex-1 items-center justify-center gap-1.5 py-2.5 text-xs font-medium transition ${
            mode === 'chat'
              ? 'border-b-2 border-sky-400 text-sky-300 bg-slate-950/40'
              : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          <MessageSquare className="h-3.5 w-3.5" />
          <span>Ask Repo (Q&amp;A)</span>
        </button>
        <button
          type="button"
          onClick={() => setMode('debug')}
          className={`flex flex-1 items-center justify-center gap-1.5 py-2.5 text-xs font-medium transition ${
            mode === 'debug'
              ? 'border-b-2 border-rose-400 text-rose-300 bg-slate-950/40'
              : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          <Bug className="h-3.5 w-3.5" />
          <span>Debug Traceback</span>
        </button>
      </div>

      {/* Mode 1: Ask Repo Q&A */}
      {mode === 'chat' ? (
        <>
          <div className="flex-1 space-y-3 overflow-y-auto p-3">
            {!repoId ? (
              <div className="p-4 text-center text-xs text-slate-500">
                Ingest or select a repository to start asking questions.
              </div>
            ) : messages.length === 0 ? (
              <div className="space-y-2 rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs text-slate-400">
                <p className="font-medium text-slate-300">Ask anything about this codebase:</p>
                <ul className="list-disc pl-4 space-y-1 text-[11px] text-slate-400">
                  <li>&ldquo;Explain the overall architecture and entry points.&rdquo;</li>
                  <li>&ldquo;How are errors or edge cases handled?&rdquo;</li>
                  <li>&ldquo;Where is the main core logic implemented?&rdquo;</li>
                </ul>
              </div>
            ) : (
              messages.map((msg, idx) => (
                <div
                  key={idx}
                  className={`rounded-lg p-3 ${
                    msg.role === 'user'
                      ? 'ml-6 bg-sky-600/20 border border-sky-500/30 text-slate-100'
                      : msg.isError
                        ? 'mr-2 bg-rose-500/10 border border-rose-500/30 text-rose-200'
                        : 'mr-2 bg-slate-950/80 border border-slate-800'
                  }`}
                >
                  <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                    {msg.role === 'user' ? 'You' : 'RepoPilot'}
                  </div>

                  {msg.role === 'user' ? (
                    <p className="text-xs whitespace-pre-wrap">{msg.content}</p>
                  ) : (
                    <>
                      <FormattedMessage content={msg.content} onCitationClick={onCitationClick} />
                      {isStreaming && idx === messages.length - 1 && !msg.content && (
                        <div className="flex items-center gap-1.5 text-xs text-slate-400">
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          <span>Analyzing AST chunks...</span>
                        </div>
                      )}
                      {msg.citations?.length > 0 && (
                        <div className="mt-2.5 border-t border-slate-800/80 pt-2">
                          <div className="mb-1 text-[10px] text-slate-500">Retrieved Sources:</div>
                          <div className="flex flex-wrap gap-1">
                            {msg.citations.slice(0, 6).map((c, cIdx) => (
                              <button
                                key={`${c.file_path}-${c.start_line}-${cIdx}`}
                                type="button"
                                onClick={() => onCitationClick(c.file_path, c.start_line, c.end_line)}
                                className="inline-flex items-center gap-1 rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-sky-300 hover:bg-slate-700"
                              >
                                <FileCode2 className="h-2.5 w-2.5" />
                                <span>{c.file_path}:{c.start_line}-{c.end_line}</span>
                              </button>
                            ))}
                          </div>
                        </div>
                      )}
                    </>
                  )}
                </div>
              ))
            )}
            <div ref={chatEndRef} />
          </div>

          <form onSubmit={handleSendChat} className="border-t border-slate-800 bg-slate-900 p-3">
            <div className="flex items-center gap-2">
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={repoId ? 'Ask about functions, flow, or architecture...' : 'Select a repo first'}
                disabled={!repoId || isStreaming}
                className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-sky-500 focus:outline-none disabled:opacity-50"
              />
              <button
                type="submit"
                disabled={!repoId || !query.trim() || isStreaming}
                className="inline-flex items-center justify-center rounded-lg bg-sky-600 p-2 text-white transition hover:bg-sky-500 disabled:opacity-50"
              >
                {isStreaming ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Send className="h-4 w-4" />
                )}
              </button>
            </div>
          </form>
        </>
      ) : (
        /* Mode 2: Stack-Trace Debugger */
        <div className="flex-1 overflow-y-auto p-3 space-y-3">
          <form onSubmit={handleRunDebug} className="space-y-2">
            <label className="block text-[11px] font-medium text-slate-300">
              Paste Stack Trace or Error Log
            </label>
            <textarea
              rows={6}
              value={tracebackText}
              onChange={(e) => setTracebackText(e.target.value)}
              placeholder={'Traceback (most recent call last):\n  File "src/app.py", line 42, in handler\n    ...\nZeroDivisionError: division by zero'}
              disabled={!repoId || isDebugging}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 p-2.5 font-mono text-[11px] text-slate-100 placeholder-slate-600 focus:border-rose-500 focus:outline-none disabled:opacity-50"
            />
            <input
              type="text"
              value={extraContext}
              onChange={(e) => setExtraContext(e.target.value)}
              placeholder="Optional context (e.g. happens on empty input)"
              disabled={!repoId || isDebugging}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-100 placeholder-slate-500 focus:border-rose-500 focus:outline-none disabled:opacity-50"
            />
            <button
              type="submit"
              disabled={!repoId || !tracebackText.trim() || isDebugging}
              className="flex w-full items-center justify-center gap-1.5 rounded-lg bg-rose-600 px-3 py-2 text-xs font-medium text-white transition hover:bg-rose-500 disabled:opacity-50"
            >
              {isDebugging ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  <span>Diagnosing Root Cause...</span>
                </>
              ) : (
                <>
                  <Terminal className="h-3.5 w-3.5" />
                  <span>Diagnose Bug &amp; Generate Patch</span>
                </>
              )}
            </button>
          </form>

          {debugError && (
            <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300">
              {debugError}
            </div>
          )}

          {debugResult && (
            <div className="space-y-3">
              {debugResult.exception_type && (
                <div className="rounded-md border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs">
                  <span className="font-mono font-semibold text-rose-300">
                    {debugResult.exception_type}
                  </span>
                  {debugResult.error_message && (
                    <span className="text-rose-200">: {debugResult.error_message}</span>
                  )}
                </div>
              )}

              <div className="rounded-lg border border-slate-800 bg-slate-950/80 p-3 space-y-1.5">
                <h4 className="text-[11px] font-semibold uppercase tracking-wider text-amber-400">
                  Root Cause
                </h4>
                <FormattedMessage
                  content={debugResult.root_cause}
                  onCitationClick={onCitationClick}
                />
              </div>

              <div className="rounded-lg border border-slate-800 bg-slate-950/80 p-3 space-y-1.5">
                <h4 className="text-[11px] font-semibold uppercase tracking-wider text-sky-400">
                  Affected Execution Path
                </h4>
                <FormattedMessage
                  content={debugResult.affected_execution_path}
                  onCitationClick={onCitationClick}
                />
              </div>

              <div className="rounded-lg border border-slate-800 bg-slate-950/80 p-3 space-y-1.5">
                <h4 className="text-[11px] font-semibold uppercase tracking-wider text-emerald-400">
                  Suggested Fix (Unified Diff)
                </h4>
                <SyntaxHighlighter
                  language="diff"
                  style={vscDarkPlus}
                  customStyle={{ margin: 0, padding: '0.65rem', fontSize: '11px', background: '#020617' }}
                >
                  {debugResult.suggested_fix_diff || 'No diff generated.'}
                </SyntaxHighlighter>
              </div>

              {debugResult.citations?.length > 0 && (
                <div className="rounded-lg border border-slate-800 bg-slate-950/80 p-3">
                  <div className="mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                    Inspect Referenced Code
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {debugResult.citations.map((c, idx) => (
                      <button
                        key={`${c.file_path}-${c.start_line}-${idx}`}
                        type="button"
                        onClick={() => onCitationClick(c.file_path, c.start_line, c.end_line)}
                        className="inline-flex items-center gap-1 rounded bg-slate-800 px-2 py-1 font-mono text-[10px] text-sky-300 hover:bg-slate-700"
                      >
                        <FileCode2 className="h-3 w-3" />
                        <span>{c.file_path}:{c.start_line}-{c.end_line}</span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
