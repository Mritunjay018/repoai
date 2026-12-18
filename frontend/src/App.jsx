import React, { useCallback, useEffect, useRef, useState } from 'react';
import { FolderTree, Network } from 'lucide-react';
import {
  getArchitecture,
  getFileContent,
  getFileTree,
  ingestRepo,
  listRepos,
} from './api/client';
import ArchitectureView from './components/ArchitectureView';
import ChatDebuggerPanel from './components/ChatDebuggerPanel';
import CodeViewer from './components/CodeViewer';
import FileTree from './components/FileTree';
import RepoInputBar from './components/RepoInputBar';

export default function App() {
  const [repos, setRepos] = useState([]);
  const [activeRepoId, setActiveRepoId] = useState('');

  // Ingestion
  const [isIngesting, setIsIngesting] = useState(false);
  const [ingestError, setIngestError] = useState('');

  // Left pane: Files vs Architecture
  const [leftTab, setLeftTab] = useState('files'); // 'files' | 'architecture'
  const [fileTree, setFileTree] = useState([]);
  const [architecture, setArchitecture] = useState(null);
  const [loadingRepoData, setLoadingRepoData] = useState(false);

  // Center pane: Code Viewer
  const [selectedFilePath, setSelectedFilePath] = useState('');
  const [fileData, setFileData] = useState(null);
  const [loadingFile, setLoadingFile] = useState(false);
  const [fileError, setFileError] = useState('');
  const [highlightRange, setHighlightRange] = useState(null);

  // Resizable 3-pane percentages [left/top, center/middle, right/bottom]
  const containerRef = useRef(null);
  const [paneSizes, setPaneSizes] = useState([24, 41, 35]);
  const [isNarrow, setIsNarrow] = useState(() =>
    typeof window !== 'undefined' ? window.innerWidth < 768 : false
  );

  useEffect(() => {
    const onResize = () => setIsNarrow(window.innerWidth < 768);
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  }, []);

  const startDrag = useCallback(
    (dividerIndex) => (e) => {
      e.preventDefault();
      const container = containerRef.current;
      if (!container) return;

      const rect = container.getBoundingClientRect();
      const totalPx = isNarrow ? rect.height : rect.width;
      const startPos = isNarrow ? e.clientY : e.clientX;
      const initialSizes = [...paneSizes];
      const minPct = 14;

      const onPointerMove = (moveEvent) => {
        const currentPos = isNarrow ? moveEvent.clientY : moveEvent.clientX;
        const deltaPct = ((currentPos - startPos) / totalPx) * 100;

        if (dividerIndex === 0) {
          const combined = initialSizes[0] + initialSizes[1];
          const nextFirst = Math.min(Math.max(initialSizes[0] + deltaPct, minPct), combined - minPct);
          setPaneSizes([nextFirst, combined - nextFirst, initialSizes[2]]);
        } else {
          const combined = initialSizes[1] + initialSizes[2];
          const nextSecond = Math.min(Math.max(initialSizes[1] + deltaPct, minPct), combined - minPct);
          setPaneSizes([initialSizes[0], nextSecond, combined - nextSecond]);
        }
      };

      const onPointerUp = () => {
        window.removeEventListener('pointermove', onPointerMove);
        window.removeEventListener('pointerup', onPointerUp);
        document.body.style.cursor = '';
        document.body.style.userSelect = '';
      };

      document.body.style.cursor = isNarrow ? 'row-resize' : 'col-resize';
      document.body.style.userSelect = 'none';
      window.addEventListener('pointermove', onPointerMove);
      window.addEventListener('pointerup', onPointerUp);
    },
    [isNarrow, paneSizes]
  );

  const resetPaneSizes = useCallback(() => {
    setPaneSizes([24, 41, 35]);
  }, []);

  const refreshRepos = useCallback(async (preferredRepoId = null) => {
    try {
      const data = await listRepos();
      const repoList = data.repos || [];
      setRepos(repoList);
      if (preferredRepoId) {
        setActiveRepoId(preferredRepoId);
      } else if (repoList.length > 0) {
        setActiveRepoId((prev) => prev || repoList[0].repo_id);
      }
    } catch {
      // Backend might still be starting
    }
  }, []);

  useEffect(() => {
    refreshRepos();
  }, [refreshRepos]);

  useEffect(() => {
    if (!activeRepoId) {
      setFileTree([]);
      setArchitecture(null);
      return;
    }

    let cancelled = false;
    async function loadRepoWorkspace() {
      setLoadingRepoData(true);
      setFileData(null);
      setSelectedFilePath('');
      setHighlightRange(null);
      setFileError('');

      try {
        const [treeRes, archRes] = await Promise.all([
          getFileTree(activeRepoId),
          getArchitecture(activeRepoId).catch(() => null),
        ]);
        if (!cancelled) {
          setFileTree(treeRes.tree || []);
          setArchitecture(archRes);
        }
      } catch (err) {
        if (!cancelled) {
          setIngestError(err.message || 'Failed to load repository data.');
        }
      } finally {
        if (!cancelled) {
          setLoadingRepoData(false);
        }
      }
    }
    loadRepoWorkspace();
    return () => {
      cancelled = true;
    };
  }, [activeRepoId]);

  const handleIngest = async (repoUrl, forceReingest) => {
    setIsIngesting(true);
    setIngestError('');
    try {
      const res = await ingestRepo(repoUrl, forceReingest);
      await refreshRepos(res.repo_id);
      setActiveRepoId(res.repo_id);
    } catch (err) {
      setIngestError(err.message || 'Repository ingestion failed.');
    } finally {
      setIsIngesting(false);
    }
  };

  const openFile = useCallback(
    async (filePath, highlight = null) => {
      if (!activeRepoId || !filePath) return;
      setSelectedFilePath(filePath);
      setHighlightRange(highlight);

      if (fileData?.file_path === filePath && fileData?.repo_id === activeRepoId) {
        return;
      }

      setLoadingFile(true);
      setFileError('');
      try {
        const data = await getFileContent(activeRepoId, filePath);
        setFileData(data);
      } catch (err) {
        setFileData(null);
        setFileError(err.message || 'Failed to read file.');
      } finally {
        setLoadingFile(false);
      }
    },
    [activeRepoId, fileData]
  );

  const handleCitationClick = useCallback(
    (filePath, startLine, endLine) => {
      openFile(filePath, { startLine, endLine, ts: Date.now() });
    },
    [openFile]
  );

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-slate-950 text-slate-100">
      <RepoInputBar
        repos={repos}
        activeRepoId={activeRepoId}
        onSelectRepo={setActiveRepoId}
        onIngest={handleIngest}
        isIngesting={isIngesting}
        ingestError={ingestError}
      />

      {/* Resizable 3-Pane Main Workspace */}
      <main
        ref={containerRef}
        className={`flex flex-1 min-h-0 ${isNarrow ? 'flex-col' : 'flex-row'}`}
      >
        {/* Pane 1: File Tree & Architecture */}
        <section
          style={isNarrow ? { height: `${paneSizes[0]}%` } : { width: `${paneSizes[0]}%` }}
          className="flex min-h-0 min-w-0 flex-col bg-slate-900/40"
        >
          <div className="flex border-b border-slate-800 bg-slate-900">
            <button
              type="button"
              onClick={() => setLeftTab('files')}
              className={`flex flex-1 items-center justify-center gap-1.5 py-2.5 text-xs font-medium transition ${
                leftTab === 'files'
                  ? 'border-b-2 border-sky-400 text-sky-300 bg-slate-950/40'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <FolderTree className="h-3.5 w-3.5" />
              <span>Files</span>
            </button>
            <button
              type="button"
              onClick={() => setLeftTab('architecture')}
              className={`flex flex-1 items-center justify-center gap-1.5 py-2.5 text-xs font-medium transition ${
                leftTab === 'architecture'
                  ? 'border-b-2 border-sky-400 text-sky-300 bg-slate-950/40'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <Network className="h-3.5 w-3.5" />
              <span>Architecture</span>
            </button>
          </div>

          <div className="flex-1 overflow-y-auto">
            {leftTab === 'files' ? (
              <FileTree
                tree={fileTree}
                selectedPath={selectedFilePath}
                onSelectFile={(path) => openFile(path, null)}
                loading={loadingRepoData}
              />
            ) : (
              <ArchitectureView architecture={architecture} loading={loadingRepoData} />
            )}
          </div>
        </section>

        {/* Splitter 1 */}
        <div
          role="separator"
          aria-orientation={isNarrow ? 'horizontal' : 'vertical'}
          title="Drag to resize • Double-click to reset"
          onPointerDown={startDrag(0)}
          onDoubleClick={resetPaneSizes}
          className={`shrink-0 bg-slate-800 transition-colors hover:bg-sky-500 active:bg-sky-400 ${
            isNarrow ? 'h-1.5 w-full cursor-row-resize' : 'w-1.5 h-full cursor-col-resize'
          }`}
        />

        {/* Pane 2: Code Viewer */}
        <section
          style={isNarrow ? { height: `${paneSizes[1]}%` } : { width: `${paneSizes[1]}%` }}
          className="flex min-h-0 min-w-0 flex-col"
        >
          <CodeViewer
            fileData={fileData}
            highlightRange={highlightRange}
            loading={loadingFile}
            error={fileError}
          />
        </section>

        {/* Splitter 2 */}
        <div
          role="separator"
          aria-orientation={isNarrow ? 'horizontal' : 'vertical'}
          title="Drag to resize • Double-click to reset"
          onPointerDown={startDrag(1)}
          onDoubleClick={resetPaneSizes}
          className={`shrink-0 bg-slate-800 transition-colors hover:bg-sky-500 active:bg-sky-400 ${
            isNarrow ? 'h-1.5 w-full cursor-row-resize' : 'w-1.5 h-full cursor-col-resize'
          }`}
        />

        {/* Pane 3: AI Chat & Stack-Trace Debugger */}
        <section
          style={isNarrow ? { height: `${paneSizes[2]}%` } : { width: `${paneSizes[2]}%` }}
          className="flex min-h-0 min-w-0 flex-col"
        >
          <ChatDebuggerPanel repoId={activeRepoId} onCitationClick={handleCitationClick} />
        </section>
      </main>
    </div>
  );
}
