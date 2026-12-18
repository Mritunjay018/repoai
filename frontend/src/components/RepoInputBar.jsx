import React, { useState } from 'react';
import { FolderGit2, GitBranch, Loader2, RefreshCw, Sparkles } from 'lucide-react';

export default function RepoInputBar({
  repos,
  activeRepoId,
  onSelectRepo,
  onIngest,
  isIngesting,
  ingestError,
}) {
  const [url, setUrl] = useState('');
  const [forceReingest, setForceReingest] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    const trimmed = url.trim();
    if (!trimmed || isIngesting) return;
    await onIngest(trimmed, forceReingest);
  };

  return (
    <header className="border-b border-slate-800 bg-slate-900/95 px-4 py-2.5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        {/* Brand */}
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-sky-500/15 text-sky-400 ring-1 ring-sky-500/30">
            <GitBranch className="h-4 w-4" />
          </div>
          <div>
            <div className="flex items-center gap-1.5">
              <span className="text-sm font-bold tracking-tight text-slate-100">RepoPilot</span>
              <span className="rounded bg-sky-500/15 px-1.5 py-0.5 text-[10px] font-medium text-sky-300">
                AST + RAG
              </span>
            </div>
            <p className="text-[11px] text-slate-400">Repository Understanding &amp; Debugger</p>
          </div>
        </div>

        {/* GitHub URL Input */}
        <form
          onSubmit={handleSubmit}
          className="order-3 flex w-full basis-full items-center gap-2 lg:order-2 lg:w-auto lg:flex-1 lg:basis-auto lg:max-w-2xl"
        >
          <div className="relative min-w-[180px] flex-1">
            <input
              type="url"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="Paste public GitHub URL (e.g. https://github.com/pallets/itsdangerous)"
              disabled={isIngesting}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-100 placeholder-slate-500 focus:border-sky-500 focus:outline-none disabled:opacity-60"
            />
          </div>

          <label
            className="hidden sm:flex shrink-0 whitespace-nowrap items-center gap-1 text-[11px] text-slate-400 cursor-pointer select-none"
            title="Re-clone and re-index even if already cached"
          >
            <input
              type="checkbox"
              checked={forceReingest}
              onChange={(e) => setForceReingest(e.target.checked)}
              className="rounded border-slate-700 bg-slate-900 text-sky-500 focus:ring-0"
            />
            <RefreshCw className="h-3 w-3" />
            <span>Re-index</span>
          </label>

          <button
            type="submit"
            disabled={isIngesting || !url.trim()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-3.5 py-1.5 text-xs font-medium text-white transition hover:bg-sky-500 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isIngesting ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                <span>Indexing...</span>
              </>
            ) : (
              <>
                <Sparkles className="h-3.5 w-3.5" />
                <span>Analyze</span>
              </>
            )}
          </button>
        </form>

        {/* Indexed Repo Switcher */}
        <div className="order-2 flex items-center gap-2 lg:order-3">
          <FolderGit2 className="h-4 w-4 text-slate-400" />
          <select
            value={activeRepoId || ''}
            onChange={(e) => onSelectRepo(e.target.value)}
            disabled={repos.length === 0 || isIngesting}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 focus:border-sky-500 focus:outline-none disabled:opacity-50"
          >
            {repos.length === 0 ? (
              <option value="">No indexed repos yet</option>
            ) : (
              repos.map((repo) => (
                <option key={repo.repo_id} value={repo.repo_id}>
                  {repo.repo_name} ({repo.total_files} files)
                </option>
              ))
            )}
          </select>
        </div>
      </div>

      {ingestError && (
        <div className="mt-2 rounded-md border border-rose-500/30 bg-rose-500/10 px-3 py-1.5 text-xs text-rose-300">
          {ingestError}
        </div>
      )}
    </header>
  );
}
