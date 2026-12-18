"""Pydantic request, response, and domain models for RepoPilot."""

from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator
import re


GITHUB_URL_PATTERN = re.compile(
    r"^https?://(www\.)?github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(\.git)?/?$"
)


# ---------------------------------------------------------------------------
# Repository Ingestion & Listing
# ---------------------------------------------------------------------------


class IngestRequest(BaseModel):
    """Request body to clone, parse, and index a public GitHub repository."""

    repo_url: str = Field(..., description="Public GitHub repository URL")
    force_reingest: bool = Field(
        default=False,
        description="Re-clone and re-index even if the repository already exists locally",
    )

    @field_validator("repo_url")
    @classmethod
    def validate_github_url(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        if cleaned.endswith(".git"):
            check_val = cleaned
        else:
            check_val = cleaned
        if not GITHUB_URL_PATTERN.match(check_val):
            raise ValueError(
                "Invalid GitHub URL. Expected format: https://github.com/owner/repo"
            )
        return cleaned


class IngestResponse(BaseModel):
    """Response returned after repository ingestion completes."""

    repo_id: str
    repo_name: str
    repo_url: str
    total_files: int
    total_chunks: int
    status: str = "indexed"
    message: str


class RepoInfo(BaseModel):
    """Summary metadata for an indexed repository."""

    repo_id: str
    repo_name: str
    repo_url: str = ""
    total_files: int = 0
    total_chunks: int = 0


class RepoListResponse(BaseModel):
    """List of all locally indexed repositories."""

    repos: List[RepoInfo]


# ---------------------------------------------------------------------------
# File Tree & Code Viewer
# ---------------------------------------------------------------------------


class FileTreeNode(BaseModel):
    """Recursive node representing a file or directory in the repository."""

    name: str
    path: str
    type: Literal["file", "directory"]
    language: Optional[str] = None
    children: List["FileTreeNode"] = Field(default_factory=list)


FileTreeNode.model_rebuild()


class FileTreeResponse(BaseModel):
    """File tree structure for an indexed repository."""

    repo_id: str
    repo_name: str
    tree: List[FileTreeNode]


class FileContentResponse(BaseModel):
    """Source file content with line metadata for the Code Viewer."""

    repo_id: str
    file_path: str
    language: str
    total_lines: int
    content: str


# ---------------------------------------------------------------------------
# AST Code Chunks
# ---------------------------------------------------------------------------


class CodeChunk(BaseModel):
    """Semantic code chunk extracted via Tree-sitter or fallback line chunker."""

    chunk_id: str
    repo_id: str
    file_path: str
    symbol_name: str
    symbol_type: str
    language: str
    start_line: int = Field(..., ge=1)
    end_line: int = Field(..., ge=1)
    imports: List[str] = Field(default_factory=list)
    code: str


# ---------------------------------------------------------------------------
# Dependency Graph & Architecture
# ---------------------------------------------------------------------------


class GraphNode(BaseModel):
    """Node in the repository module dependency graph."""

    id: str
    label: str
    language: str = "unknown"
    in_degree: int = 0
    out_degree: int = 0
    is_entry_point: bool = False


class GraphEdge(BaseModel):
    """Directed import edge from source file to target file."""

    source: str
    target: str


class ArchitectureResponse(BaseModel):
    """Dependency graph payload and generated Mermaid.js diagram."""

    repo_id: str
    total_nodes: int
    total_edges: int
    entry_points: List[str] = Field(default_factory=list)
    nodes: List[GraphNode] = Field(default_factory=list)
    edges: List[GraphEdge] = Field(default_factory=list)
    mermaid_diagram: str


# ---------------------------------------------------------------------------
# Q&A Chat & Stack-Trace Debugger
# ---------------------------------------------------------------------------


class Citation(BaseModel):
    """Clickable source code citation pointing to a file and line range."""

    file_path: str
    start_line: int = Field(..., ge=1)
    end_line: int = Field(..., ge=1)
    symbol_name: Optional[str] = None


class ChatMessage(BaseModel):
    """Single message in conversation history."""

    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    """Request payload for streaming repository Q&A."""

    repo_id: str
    query: str = Field(..., min_length=1, max_length=4000)
    history: List[ChatMessage] = Field(default_factory=list)
    top_k: int = Field(default=8, ge=1, le=20)


class DebugRequest(BaseModel):
    """Request payload for stack-trace root-cause debugging."""

    repo_id: str
    traceback_text: str = Field(..., min_length=5, max_length=20000)
    additional_context: Optional[str] = None


class StackFrame(BaseModel):
    """Parsed frame extracted from a stack trace or error log."""

    file_path: str
    line_number: Optional[int] = None
    function_name: Optional[str] = None


class DebugResponse(BaseModel):
    """Structured root-cause diagnosis and unified diff patch."""

    repo_id: str
    exception_type: Optional[str] = None
    error_message: Optional[str] = None
    parsed_frames: List[StackFrame] = Field(default_factory=list)
    citations: List[Citation] = Field(default_factory=list)
    root_cause: str
    affected_execution_path: str
    suggested_fix_diff: str
    raw_diagnosis: str
