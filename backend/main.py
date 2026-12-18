"""FastAPI application and Day 1 API endpoints for RepoPilot."""

from contextlib import asynccontextmanager
import json
from typing import Dict, List

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from backend.config import STORAGE_DIR, ensure_storage_dirs, settings
from backend.models.schemas import (
    ArchitectureResponse,
    ChatRequest,
    DebugRequest,
    DebugResponse,
    FileContentResponse,
    FileTreeResponse,
    IngestRequest,
    IngestResponse,
    RepoInfo,
    RepoListResponse,
)
from backend.services.ast_chunker import chunk_repository
from backend.services.git_loader import (
    build_file_tree,
    clone_repository,
    get_repo_path,
    iter_repo_files,
    read_repo_file,
)
from backend.services.graph_builder import build_and_save_graph, load_architecture
from backend.services.llm_engine import debug_traceback, stream_chat_answer
from backend.services.vector_store import index_chunks


REPOS_META_FILE = STORAGE_DIR / "repos_meta.json"


def _load_repos_meta() -> Dict[str, RepoInfo]:
    """Load persisted repository metadata from disk."""
    ensure_storage_dirs()
    if not REPOS_META_FILE.is_file():
        return {}
    try:
        raw = json.loads(REPOS_META_FILE.read_text(encoding="utf-8"))
        return {rid: RepoInfo(**info) for rid, info in raw.items()}
    except (json.JSONDecodeError, OSError, ValueError):
        return {}


def _save_repo_meta(info: RepoInfo) -> None:
    """Persist or update a single repository's metadata."""
    all_meta = _load_repos_meta()
    all_meta[info.repo_id] = info
    serialized = {rid: item.model_dump() for rid, item in all_meta.items()}
    REPOS_META_FILE.write_text(json.dumps(serialized, indent=2), encoding="utf-8")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize persistent storage directories on server startup."""
    ensure_storage_dirs()
    yield


app = FastAPI(
    title="RepoPilot API",
    description="AI-Powered Repository Understanding and Debugging Assistant",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check() -> Dict[str, str]:
    """Simple health check endpoint."""
    return {"status": "ok"}


@app.post("/api/ingest", response_model=IngestResponse)
def ingest_repository(request: IngestRequest) -> IngestResponse:
    """Clone a public GitHub repository, extract AST chunks, and index them in ChromaDB."""
    try:
        repo_id, repo_name, repo_path = clone_repository(
            repo_url=request.repo_url,
            force_reingest=request.force_reingest,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    repo_files = iter_repo_files(repo_path)
    chunks, file_imports = chunk_repository(repo_id=repo_id, repo_path=repo_path)
    total_chunks = index_chunks(repo_id=repo_id, chunks=chunks)
    build_and_save_graph(repo_id=repo_id, file_imports=file_imports)

    repo_info = RepoInfo(
        repo_id=repo_id,
        repo_name=repo_name,
        repo_url=request.repo_url,
        total_files=len(repo_files),
        total_chunks=total_chunks,
    )
    _save_repo_meta(repo_info)

    return IngestResponse(
        repo_id=repo_id,
        repo_name=repo_name,
        repo_url=request.repo_url,
        total_files=len(repo_files),
        total_chunks=total_chunks,
        status="indexed",
        message=f"Successfully indexed {total_chunks} chunks across {len(repo_files)} files.",
    )


@app.get("/api/repos", response_model=RepoListResponse)
def list_repositories() -> RepoListResponse:
    """List all locally ingested repositories."""
    meta = _load_repos_meta()
    repos: List[RepoInfo] = [
        info for info in meta.values() if get_repo_path(info.repo_id).is_dir()
    ]
    repos.sort(key=lambda r: r.repo_name.lower())
    return RepoListResponse(repos=repos)


@app.get("/api/files/{repo_id}", response_model=FileTreeResponse)
def get_repository_files(repo_id: str) -> FileTreeResponse:
    """Return the recursive file tree for an indexed repository."""
    try:
        repo_path = get_repo_path(repo_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not repo_path.is_dir():
        raise HTTPException(status_code=404, detail=f"Repository '{repo_id}' not found.")

    meta = _load_repos_meta()
    repo_name = meta[repo_id].repo_name if repo_id in meta else None
    return build_file_tree(repo_id=repo_id, repo_name=repo_name, repo_path=repo_path)


@app.get("/api/file-content/{repo_id}", response_model=FileContentResponse)
def get_file_content(
    repo_id: str,
    path: str = Query(..., description="Relative POSIX path inside the repository"),
) -> FileContentResponse:
    """Return the source content and line count of a repository file."""
    try:
        return read_repo_file(repo_id=repo_id, file_path=path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/architecture/{repo_id}", response_model=ArchitectureResponse)
def get_repository_architecture(repo_id: str) -> ArchitectureResponse:
    """Return the NetworkX dependency graph and Mermaid.js diagram for a repository."""
    try:
        return load_architecture(repo_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/chat")
def chat_with_repository(request: ChatRequest) -> StreamingResponse:
    """Stream repository Q&A answers via Server-Sent Events (SSE)."""
    repo_path = get_repo_path(request.repo_id)
    if not repo_path.is_dir():
        raise HTTPException(status_code=404, detail=f"Repository '{request.repo_id}' not found.")

    return StreamingResponse(
        stream_chat_answer(
            repo_id=request.repo_id,
            query=request.query,
            history=request.history,
            top_k=request.top_k,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/debug", response_model=DebugResponse)
def debug_repository_traceback(request: DebugRequest) -> DebugResponse:
    """Analyze a stack trace against the repository AST chunks and dependency graph."""
    repo_path = get_repo_path(request.repo_id)
    if not repo_path.is_dir():
        raise HTTPException(status_code=404, detail=f"Repository '{request.repo_id}' not found.")

    try:
        return debug_traceback(
            repo_id=request.repo_id,
            traceback_text=request.traceback_text,
            additional_context=request.additional_context,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Debugging failed: {exc}") from exc
