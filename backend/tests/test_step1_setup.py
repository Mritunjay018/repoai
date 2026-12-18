"""Verification tests for Step 1.1: Project Setup, Config, and Schemas."""

import pytest
from pydantic import ValidationError

from backend.config import (
    AST_SUPPORTED_EXTENSIONS,
    CHROMA_DIR,
    GRAPHS_DIR,
    REPOS_DIR,
    STORAGE_DIR,
    ensure_storage_dirs,
    settings,
)
from backend.models.schemas import (
    ArchitectureResponse,
    ChatRequest,
    Citation,
    CodeChunk,
    DebugRequest,
    FileTreeNode,
    IngestRequest,
)


def test_core_library_imports():
    """Ensure all required Day 1-2 third-party packages import cleanly."""
    import chromadb
    import fastapi
    import git
    import groq
    import networkx
    import sentence_transformers
    import tree_sitter
    import tree_sitter_javascript
    import tree_sitter_python
    import tree_sitter_typescript

    assert fastapi is not None
    assert tree_sitter is not None
    assert tree_sitter_python is not None
    assert tree_sitter_javascript is not None
    assert tree_sitter_typescript is not None
    assert networkx is not None
    assert chromadb is not None
    assert sentence_transformers is not None
    assert groq is not None
    assert git is not None


def test_storage_dirs_created():
    """ensure_storage_dirs creates all persistent storage folders."""
    ensure_storage_dirs()
    assert STORAGE_DIR.is_dir()
    assert REPOS_DIR.is_dir()
    assert CHROMA_DIR.is_dir()
    assert GRAPHS_DIR.is_dir()


def test_settings_defaults():
    """Verify default model names and AST extensions."""
    assert settings.embedding_model == "all-MiniLM-L6-v2"
    assert settings.reasoning_model == "openai/gpt-oss-120b"
    assert ".py" in AST_SUPPORTED_EXTENSIONS
    assert ".tsx" in AST_SUPPORTED_EXTENSIONS


def test_ingest_request_url_validation():
    """Valid GitHub URLs pass; non-GitHub URLs raise ValidationError."""
    req = IngestRequest(repo_url="https://github.com/tiangolo/fastapi/")
    assert req.repo_url == "https://github.com/tiangolo/fastapi"

    with pytest.raises(ValidationError):
        IngestRequest(repo_url="https://example.com/not-github/repo")


def test_schemas_instantiation():
    """Verify CodeChunk, FileTreeNode, ChatRequest, DebugRequest, and ArchitectureResponse."""
    chunk = CodeChunk(
        chunk_id="demo:main.py:1-10",
        repo_id="demo",
        file_path="main.py",
        symbol_name="app",
        symbol_type="function_definition",
        language="python",
        start_line=1,
        end_line=10,
        imports=["fastapi"],
        code="def app(): pass",
    )
    assert chunk.start_line == 1

    node = FileTreeNode(
        name="src",
        path="src",
        type="directory",
        children=[FileTreeNode(name="app.py", path="src/app.py", type="file", language="python")],
    )
    assert len(node.children) == 1

    chat = ChatRequest(repo_id="demo", query="How does routing work?")
    assert chat.top_k == 8

    dbg = DebugRequest(repo_id="demo", traceback_text="ZeroDivisionError: division by zero")
    assert "ZeroDivisionError" in dbg.traceback_text

    arch = ArchitectureResponse(
        repo_id="demo",
        total_nodes=1,
        total_edges=0,
        mermaid_diagram="graph TD\n  main_py[main.py]",
    )
    assert arch.total_nodes == 1

    cit = Citation(file_path="main.py", start_line=1, end_line=5)
    assert cit.file_path == "main.py"
