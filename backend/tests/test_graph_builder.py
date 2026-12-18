"""Verification tests for Step 2.1: Dependency Graph & Mermaid Generator."""

from pathlib import Path

from backend.services.graph_builder import (
    build_and_save_graph,
    get_imported_neighbors,
    get_upstream_callers,
    load_architecture,
)


def test_build_save_and_query_graph(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("backend.services.graph_builder.GRAPHS_DIR", tmp_path)

    file_imports = {
        "backend/main.py": ["fastapi", "backend.services.auth", "backend.config"],
        "backend/services/auth.py": ["backend.config", "jwt"],
        "backend/config.py": ["pydantic"],
        "frontend/src/App.tsx": ["react", "./components/FileTree"],
        "frontend/src/components/FileTree.tsx": ["react"],
    }

    arch = build_and_save_graph("demo__graph", file_imports)
    assert arch.total_nodes == 5
    assert arch.total_edges == 4
    assert "backend/main.py" in arch.entry_points
    assert "frontend/src/App.tsx" in arch.entry_points
    assert "graph TD" in arch.mermaid_diagram
    assert "mod_backend_main_py --> mod_backend_services_auth_py" in arch.mermaid_diagram

    # Persistence check
    loaded = load_architecture("demo__graph")
    assert loaded.total_edges == 4

    # 1-hop neighbors & upstream callers
    neighbors = get_imported_neighbors("demo__graph", "backend/main.py")
    assert set(neighbors) == {"backend/services/auth.py", "backend/config.py"}

    callers = get_upstream_callers("demo__graph", "backend/config.py")
    assert set(callers) == {"backend/main.py", "backend/services/auth.py"}
