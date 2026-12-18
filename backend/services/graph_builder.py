"""NetworkX dependency graph builder and Mermaid.js architecture generator."""

import json
from pathlib import Path, PurePosixPath
import re
from typing import Dict, List, Optional, Set

import networkx as nx

from backend.config import GRAPHS_DIR, ensure_storage_dirs
from backend.models.schemas import ArchitectureResponse, GraphEdge, GraphNode
from backend.services.git_loader import detect_language


ENTRY_FILENAMES = {
    "main.py",
    "app.py",
    "server.py",
    "cli.py",
    "__main__.py",
    "index.js",
    "index.jsx",
    "index.ts",
    "index.tsx",
    "App.jsx",
    "App.tsx",
}

MAX_MERMAID_EDGES = 60
MAX_MERMAID_ISOLATED = 15


def _graph_file(repo_id: str) -> Path:
    """Return the persisted JSON path for a repository's dependency graph."""
    if not re.match(r"^[A-Za-z0-9_.-]+$", repo_id):
        raise ValueError(f"Invalid repo_id: {repo_id}")
    return GRAPHS_DIR / f"{repo_id}.json"


def _resolve_python_import(source_file: str, imp: str, all_files: Set[str]) -> Optional[str]:
    """Resolve a Python import string to a file path within the repository."""
    if imp.startswith("."):
        dots = len(imp) - len(imp.lstrip("."))
        rel_mod = imp.lstrip(".")
        base_dir = PurePosixPath(source_file).parent
        for _ in range(dots - 1):
            base_dir = base_dir.parent
        mod_parts = rel_mod.split(".") if rel_mod else []
        candidate_base = base_dir.joinpath(*mod_parts) if mod_parts else base_dir
        candidates = [
            f"{candidate_base.as_posix()}.py".lstrip("./"),
            f"{candidate_base.as_posix()}/__init__.py".lstrip("./"),
        ]
        for cand in candidates:
            if cand in all_files:
                return cand
        return None

    mod_path = imp.replace(".", "/")
    direct_candidates = [
        f"{mod_path}.py",
        f"{mod_path}/__init__.py",
        f"src/{mod_path}.py",
        f"src/{mod_path}/__init__.py",
    ]
    for cand in direct_candidates:
        if cand in all_files:
            return cand

    # Suffix match for packages nested under a subdirectory (e.g. backend.config -> backend/config.py)
    for fpath in all_files:
        if fpath.endswith(f"/{mod_path}.py") or fpath.endswith(f"/{mod_path}/__init__.py"):
            return fpath
    return None


def _resolve_js_import(source_file: str, imp: str, all_files: Set[str]) -> Optional[str]:
    """Resolve a relative JS/TS import specifier to a file path within the repository."""
    if not imp.startswith("."):
        return None

    base_dir = PurePosixPath(source_file).parent
    joined = PurePosixPath(
        Path(base_dir.as_posix(), imp).as_posix()
    )
    # Normalize '..' segments manually in POSIX style
    parts: List[str] = []
    for part in joined.parts:
        if part in ("", "."):
            continue
        if part == "..":
            if parts:
                parts.pop()
        else:
            parts.append(part)
    norm = "/".join(parts)

    exts = ("", ".js", ".jsx", ".ts", ".tsx", "/index.js", "/index.jsx", "/index.ts", "/index.tsx")
    for ext in exts:
        cand = f"{norm}{ext}"
        if cand in all_files:
            return cand
    return None


def _resolve_import(source_file: str, imp: str, all_files: Set[str]) -> Optional[str]:
    """Resolve an import string to a local repo file path if possible."""
    if source_file.endswith(".py"):
        return _resolve_python_import(source_file, imp, all_files)
    return _resolve_js_import(source_file, imp, all_files)


def _mermaid_node_id(file_path: str) -> str:
    """Create a Mermaid-safe node identifier that avoids reserved keywords."""
    sanitized = re.sub(r"[^A-Za-z0-9_]", "_", file_path)
    return f"mod_{sanitized}"


def _mermaid_label(file_path: str) -> str:
    """Escape characters that could break Mermaid node labels."""
    return file_path.replace('"', "'")


def _node_priority(file_path: str, entry_points: Set[str], graph: nx.DiGraph) -> tuple:
    """Rank nodes so entry points, connected modules, and non-cache/non-test files appear first."""
    lower = file_path.lower()
    is_cache = "compiled_cache" in lower or "__pycache__" in lower
    is_test = lower.startswith("test") or "/test" in lower or "/tests/" in lower
    is_entry = file_path in entry_points
    degree = graph.in_degree(file_path) + graph.out_degree(file_path)
    return (is_cache, is_test, not is_entry, -degree, file_path)


def generate_mermaid_diagram(graph: nx.DiGraph, entry_points: Set[str]) -> str:
    """Generate a clean Mermaid.js flowchart (graph TD) grouped by top-level module folders."""
    if graph.number_of_nodes() == 0:
        return 'graph TD\n  empty["No code modules detected"]'

    lines: List[str] = ["graph TD"]
    edges = sorted(graph.edges())[:MAX_MERMAID_EDGES]

    included_nodes: Set[str] = set()
    for src, dst in edges:
        included_nodes.add(src)
        included_nodes.add(dst)

    # Always include entry points and key standalone modules (up to MAX_MERMAID_ISOLATED)
    # so repos with few internal imports still display their full folder architecture.
    ranked_nodes = sorted(
        graph.nodes(),
        key=lambda n: _node_priority(n, entry_points, graph),
    )
    for node in ranked_nodes:
        if node in entry_points:
            included_nodes.add(node)
    for node in ranked_nodes:
        if len(included_nodes) >= MAX_MERMAID_ISOLATED:
            break
        included_nodes.add(node)

    # Group nodes into subgraphs by top-level folder when multiple folders exist
    groups: Dict[str, List[str]] = {}
    for node in sorted(included_nodes):
        parts = PurePosixPath(node).parts
        group_name = parts[0] if len(parts) > 1 else "root"
        groups.setdefault(group_name, []).append(node)

    use_subgraphs = len(groups) > 1
    for group_name, group_nodes in sorted(groups.items()):
        if use_subgraphs:
            sg_id = re.sub(r"[^A-Za-z0-9_]", "_", f"sg_{group_name}")
            sg_label = _mermaid_label(group_name)
            lines.append(f'  subgraph {sg_id}["{sg_label}"]')
            indent = "    "
        else:
            indent = "  "

        for node in group_nodes:
            nid = _mermaid_node_id(node)
            label = _mermaid_label(node)
            if node in entry_points:
                lines.append(f'{indent}{nid}(["{label}"])')
            else:
                lines.append(f'{indent}{nid}["{label}"]')

        if use_subgraphs:
            lines.append("  end")

    for src, dst in edges:
        lines.append(f"  {_mermaid_node_id(src)} --> {_mermaid_node_id(dst)}")

    return "\n".join(lines)


def build_and_save_graph(repo_id: str, file_imports: Dict[str, List[str]]) -> ArchitectureResponse:
    """Build a NetworkX dependency graph from extracted imports, generate Mermaid, and save JSON."""
    ensure_storage_dirs()
    all_files = set(file_imports.keys())
    graph = nx.DiGraph()

    for fpath in sorted(all_files):
        graph.add_node(fpath, language=detect_language(fpath))

    for src, imports in file_imports.items():
        for imp in imports:
            target = _resolve_import(src, imp, all_files)
            if target and target != src:
                graph.add_edge(src, target)

    entry_points: List[str] = []
    for node in sorted(graph.nodes()):
        in_deg = graph.in_degree(node)
        out_deg = graph.out_degree(node)
        fname = PurePosixPath(node).name
        if (in_deg == 0 and out_deg > 0) or fname in ENTRY_FILENAMES:
            entry_points.append(node)

    entry_set = set(entry_points)
    nodes = [
        GraphNode(
            id=node,
            label=PurePosixPath(node).name,
            language=graph.nodes[node].get("language", "unknown"),
            in_degree=graph.in_degree(node),
            out_degree=graph.out_degree(node),
            is_entry_point=node in entry_set,
        )
        for node in sorted(graph.nodes())
    ]
    edges = [GraphEdge(source=src, target=dst) for src, dst in sorted(graph.edges())]
    mermaid = generate_mermaid_diagram(graph, entry_set)

    arch = ArchitectureResponse(
        repo_id=repo_id,
        total_nodes=len(nodes),
        total_edges=len(edges),
        entry_points=entry_points,
        nodes=nodes,
        edges=edges,
        mermaid_diagram=mermaid,
    )

    _graph_file(repo_id).write_text(arch.model_dump_json(indent=2), encoding="utf-8")
    return arch


def load_architecture(repo_id: str) -> ArchitectureResponse:
    """Load persisted ArchitectureResponse JSON for a repository."""
    gfile = _graph_file(repo_id)
    if not gfile.is_file():
        raise FileNotFoundError(f"Architecture graph not found for repository '{repo_id}'.")
    raw = json.loads(gfile.read_text(encoding="utf-8"))
    return ArchitectureResponse(**raw)


def get_imported_neighbors(repo_id: str, file_path: str, limit: int = 5) -> List[str]:
    """Return up to `limit` 1-hop files imported by `file_path`."""
    try:
        arch = load_architecture(repo_id)
    except FileNotFoundError:
        return []
    targets = [edge.target for edge in arch.edges if edge.source == file_path]
    return list(dict.fromkeys(targets))[:limit]


def get_upstream_callers(repo_id: str, file_path: str, limit: int = 5) -> List[str]:
    """Return up to `limit` 1-hop files that import `file_path`."""
    try:
        arch = load_architecture(repo_id)
    except FileNotFoundError:
        return []
    sources = [edge.source for edge in arch.edges if edge.target == file_path]
    return list(dict.fromkeys(sources))[:limit]
