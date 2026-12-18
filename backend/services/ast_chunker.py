"""Tree-sitter AST code chunker and sliding-window fallback chunker."""

from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple

from tree_sitter import Language, Node, Parser
import tree_sitter_javascript as ts_js
import tree_sitter_python as ts_py
import tree_sitter_typescript as ts_ts

from backend.config import (
    AST_SUPPORTED_EXTENSIONS,
    FALLBACK_CHUNK_EXTENSIONS,
    FALLBACK_CHUNK_FILENAMES,
    settings,
)
from backend.models.schemas import CodeChunk
from backend.services.git_loader import iter_repo_files


_LANGUAGES: Dict[str, Language] = {
    "python": Language(ts_py.language()),
    "javascript": Language(ts_js.language()),
    "typescript": Language(ts_ts.language_typescript()),
    "tsx": Language(ts_ts.language_tsx()),
}


def _get_parser(language: str) -> Parser:
    """Create a Tree-sitter parser for the given language."""
    lang_obj = _LANGUAGES.get(language)
    if lang_obj is None:
        raise ValueError(f"Unsupported AST language: {language}")
    return Parser(lang_obj)


def _node_text(node: Node, source_bytes: bytes) -> str:
    """Decode the exact source text covered by a Tree-sitter node."""
    return source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _make_chunk_id(repo_id: str, file_path: str, start_line: int, end_line: int, symbol_name: str) -> str:
    """Build a deterministic unique chunk identifier."""
    safe_sym = re.sub(r"[^A-Za-z0-9_.-]", "_", symbol_name)[:48]
    return f"{repo_id}:{file_path}:{start_line}-{end_line}:{safe_sym}"


# ---------------------------------------------------------------------------
# Import Extraction
# ---------------------------------------------------------------------------


def _extract_python_imports(root: Node, source_bytes: bytes) -> List[str]:
    """Extract imported module names from a Python AST."""
    imports: List[str] = []

    def visit(node: Node) -> None:
        if node.type == "import_statement":
            for child in node.children:
                if child.type == "dotted_name":
                    imports.append(_node_text(child, source_bytes))
                elif child.type == "aliased_import":
                    name_node = child.child_by_field_name("name")
                    if name_node is not None:
                        imports.append(_node_text(name_node, source_bytes))
        elif node.type == "import_from_statement":
            module_node = node.child_by_field_name("module_name")
            if module_node is not None:
                imports.append(_node_text(module_node, source_bytes))
            else:
                # Relative import like `from . import utils`
                raw = _node_text(node, source_bytes)
                match = re.match(r"from\s+(\.+[\w.]*)", raw)
                if match:
                    imports.append(match.group(1))
        for child in node.children:
            visit(child)

    visit(root)
    return list(dict.fromkeys(imports))


def _extract_js_imports(root: Node, source_bytes: bytes) -> List[str]:
    """Extract imported module specifiers from a JS/TS/TSX AST."""
    imports: List[str] = []

    def visit(node: Node) -> None:
        if node.type == "import_statement":
            src = node.child_by_field_name("source")
            if src is not None:
                imports.append(_node_text(src, source_bytes).strip("\"'`"))
        elif node.type == "call_expression":
            fn_node = node.child_by_field_name("function")
            args_node = node.child_by_field_name("arguments")
            if fn_node is not None and _node_text(fn_node, source_bytes) == "require" and args_node is not None:
                for arg in args_node.named_children:
                    if arg.type == "string":
                        imports.append(_node_text(arg, source_bytes).strip("\"'`"))
        for child in node.children:
            visit(child)

    visit(root)
    return list(dict.fromkeys(imports))


# ---------------------------------------------------------------------------
# AST Symbol Extraction
# ---------------------------------------------------------------------------


def _extract_python_symbols(
    root: Node,
    source_bytes: bytes,
    repo_id: str,
    file_path: str,
    imports: List[str],
) -> List[CodeChunk]:
    """Extract Python functions and classes (including decorated ones)."""
    chunks: List[CodeChunk] = []

    def process_def(node: Node, outer_node: Node) -> None:
        name_node = node.child_by_field_name("name")
        symbol_name = _node_text(name_node, source_bytes) if name_node else "anonymous"
        start_line = outer_node.start_point[0] + 1
        end_line = outer_node.end_point[0] + 1
        chunks.append(
            CodeChunk(
                chunk_id=_make_chunk_id(repo_id, file_path, start_line, end_line, symbol_name),
                repo_id=repo_id,
                file_path=file_path,
                symbol_name=symbol_name,
                symbol_type=node.type,
                language="python",
                start_line=start_line,
                end_line=end_line,
                imports=imports,
                code=_node_text(outer_node, source_bytes),
            )
        )

    def visit(node: Node) -> None:
        if node.type == "decorated_definition":
            for child in node.named_children:
                if child.type in ("function_definition", "class_definition"):
                    process_def(child, node)
                    if child.type == "class_definition":
                        body = child.child_by_field_name("body")
                        if body is not None:
                            for member in body.named_children:
                                visit(member)
                    return
        if node.type in ("function_definition", "class_definition"):
            process_def(node, node)
            if node.type == "class_definition":
                body = node.child_by_field_name("body")
                if body is not None:
                    for member in body.named_children:
                        visit(member)
            return

        for child in node.named_children:
            visit(child)

    visit(root)
    return chunks


def _extract_js_symbols(
    root: Node,
    source_bytes: bytes,
    repo_id: str,
    file_path: str,
    language: str,
    imports: List[str],
) -> List[CodeChunk]:
    """Extract JS/TS/TSX functions, classes, methods, and named arrow functions."""
    chunks: List[CodeChunk] = []

    def add_chunk(symbol_name: str, symbol_type: str, span_node: Node) -> None:
        start_line = span_node.start_point[0] + 1
        end_line = span_node.end_point[0] + 1
        chunks.append(
            CodeChunk(
                chunk_id=_make_chunk_id(repo_id, file_path, start_line, end_line, symbol_name),
                repo_id=repo_id,
                file_path=file_path,
                symbol_name=symbol_name,
                symbol_type=symbol_type,
                language=language,
                start_line=start_line,
                end_line=end_line,
                imports=imports,
                code=_node_text(span_node, source_bytes),
            )
        )

    def visit(node: Node, span_override: Optional[Node] = None) -> None:
        span_node = span_override or node

        if node.type == "export_statement":
            for child in node.named_children:
                if child.type in (
                    "function_declaration",
                    "class_declaration",
                    "lexical_declaration",
                    "variable_declaration",
                ):
                    visit(child, span_override=node)
                    return
            for child in node.named_children:
                visit(child)
            return

        if node.type in ("function_declaration", "class_declaration", "method_definition"):
            name_node = node.child_by_field_name("name")
            symbol_name = _node_text(name_node, source_bytes) if name_node else "anonymous"
            add_chunk(symbol_name, node.type, span_node)
            if node.type == "class_declaration":
                body = node.child_by_field_name("body")
                if body is not None:
                    for member in body.named_children:
                        visit(member)
            return

        if node.type in ("lexical_declaration", "variable_declaration"):
            for child in node.named_children:
                if child.type == "variable_declarator":
                    name_node = child.child_by_field_name("name")
                    value_node = child.child_by_field_name("value")
                    if (
                        name_node is not None
                        and value_node is not None
                        and value_node.type in ("arrow_function", "function_expression", "function")
                    ):
                        add_chunk(_node_text(name_node, source_bytes), "arrow_function", span_node)
                        return

        for child in node.named_children:
            visit(child)

    visit(root)
    return chunks


# ---------------------------------------------------------------------------
# Public Chunking API
# ---------------------------------------------------------------------------


def fallback_line_chunks(
    repo_id: str,
    file_path: str,
    content: str,
    language: str,
    imports: Optional[List[str]] = None,
    symbol_type: str = "file_section",
) -> List[CodeChunk]:
    """Split a file into overlapping line-window chunks with exact line numbers."""
    lines = content.splitlines()
    if not lines:
        return []

    window = settings.fallback_chunk_lines
    overlap = min(settings.fallback_chunk_overlap, max(0, window - 1))
    step = max(1, window - overlap)

    chunks: List[CodeChunk] = []
    idx = 0
    part = 1
    while idx < len(lines):
        end_idx = min(len(lines), idx + window)
        start_line = idx + 1
        end_line = end_idx
        snippet = "\n".join(lines[idx:end_idx])
        symbol_name = f"{Path(file_path).name}#part{part}"
        chunks.append(
            CodeChunk(
                chunk_id=_make_chunk_id(repo_id, file_path, start_line, end_line, symbol_name),
                repo_id=repo_id,
                file_path=file_path,
                symbol_name=symbol_name,
                symbol_type=symbol_type,
                language=language,
                start_line=start_line,
                end_line=end_line,
                imports=imports or [],
                code=snippet,
            )
        )
        if end_idx >= len(lines):
            break
        idx += step
        part += 1

    return chunks


def chunk_file(repo_id: str, file_path: str, content: str) -> Tuple[List[CodeChunk], List[str]]:
    """Parse a single file into semantic AST chunks (or fallback line chunks).

    Returns (chunks, imports).
    """
    path_obj = Path(file_path)
    suffix = path_obj.suffix.lower()
    language = AST_SUPPORTED_EXTENSIONS.get(suffix)

    if language is not None:
        source_bytes = content.encode("utf-8", errors="replace")
        parser = _get_parser(language)
        tree = parser.parse(source_bytes)
        root = tree.root_node

        if language == "python":
            imports = _extract_python_imports(root, source_bytes)
            chunks = _extract_python_symbols(root, source_bytes, repo_id, file_path, imports)
        else:
            imports = _extract_js_imports(root, source_bytes)
            chunks = _extract_js_symbols(root, source_bytes, repo_id, file_path, language, imports)

        if not chunks and content.strip():
            chunks = fallback_line_chunks(
                repo_id=repo_id,
                file_path=file_path,
                content=content,
                language=language,
                imports=imports,
                symbol_type="module",
            )
        return chunks, imports

    # Non-AST important docs & config files
    if path_obj.name in FALLBACK_CHUNK_FILENAMES or suffix in FALLBACK_CHUNK_EXTENSIONS:
        doc_lang = "markdown" if suffix == ".md" else suffix.lstrip(".") or "text"
        chunks = fallback_line_chunks(
            repo_id=repo_id,
            file_path=file_path,
            content=content,
            language=doc_lang,
        )
        return chunks, []

    return [], []


def chunk_repository(repo_id: str, repo_path: Path) -> Tuple[List[CodeChunk], Dict[str, List[str]]]:
    """Chunk all supported files in a cloned repository.

    Returns (all_chunks, file_imports_map).
    """
    all_chunks: List[CodeChunk] = []
    file_imports: Dict[str, List[str]] = {}

    for rel_path in iter_repo_files(repo_path):
        full_path = repo_path / rel_path
        raw_bytes = full_path.read_bytes()
        if b"\x00" in raw_bytes[:8192]:
            continue
        content = raw_bytes.decode("utf-8", errors="replace")
        posix_path = rel_path.as_posix()

        chunks, imports = chunk_file(repo_id=repo_id, file_path=posix_path, content=content)
        all_chunks.extend(chunks)
        if posix_path.endswith(tuple(AST_SUPPORTED_EXTENSIONS.keys())):
            file_imports[posix_path] = imports

    return all_chunks, file_imports
