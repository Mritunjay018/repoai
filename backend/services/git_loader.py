"""Repository cloning, filtering, file tree generation, and safe file reading."""

import os
import re
import shutil
import stat
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse

from git import GitCommandError, Repo

from backend.config import (
    AST_SUPPORTED_EXTENSIONS,
    IGNORED_DIRS,
    IGNORED_EXTENSIONS,
    IGNORED_FILES,
    REPOS_DIR,
    ensure_storage_dirs,
    settings,
)
from backend.models.schemas import FileContentResponse, FileTreeNode, FileTreeResponse


LANGUAGE_BY_EXTENSION: Dict[str, str] = {
    **AST_SUPPORTED_EXTENSIONS,
    ".md": "markdown",
    ".json": "json",
    ".txt": "text",
    ".toml": "toml",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".css": "css",
    ".scss": "scss",
    ".html": "html",
    ".xml": "xml",
    ".sql": "sql",
    ".sh": "bash",
    ".bash": "bash",
    ".ps1": "powershell",
    ".env": "dotenv",
    ".gitignore": "text",
}


def _handle_remove_readonly(func, path, exc_info):
    """Clear read-only bit on Windows .git object files during rmtree."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


def extract_repo_info(repo_url: str) -> Tuple[str, str]:
    """Extract (repo_id, repo_name) from a GitHub repository URL.

    Example: 'https://github.com/tiangolo/fastapi' -> ('tiangolo__fastapi', 'tiangolo/fastapi')
    """
    parsed = urlparse(repo_url.strip().rstrip("/"))
    parts = [p for p in parsed.path.split("/") if p]
    if len(parts) < 2:
        raise ValueError(f"Cannot extract owner/repo from URL: {repo_url}")

    owner = parts[0]
    repo = parts[1][:-4] if parts[1].endswith(".git") else parts[1]
    safe_owner = re.sub(r"[^A-Za-z0-9_.-]", "_", owner)
    safe_repo = re.sub(r"[^A-Za-z0-9_.-]", "_", repo)
    return f"{safe_owner}__{safe_repo}", f"{owner}/{repo}"


def get_repo_path(repo_id: str) -> Path:
    """Return the local filesystem path for a cloned repository."""
    if not re.match(r"^[A-Za-z0-9_.-]+$", repo_id):
        raise ValueError(f"Invalid repo_id: {repo_id}")
    return REPOS_DIR / repo_id


def detect_language(file_path: str) -> str:
    """Detect syntax-highlighting language from a file path."""
    name = Path(file_path).name
    if name == "Dockerfile":
        return "dockerfile"
    suffix = Path(file_path).suffix.lower()
    return LANGUAGE_BY_EXTENSION.get(suffix, "text")


def should_ignore_file(file_path: Path) -> bool:
    """Return True if a file should be skipped based on name, extension, or size."""
    name = file_path.name
    if name in IGNORED_FILES:
        return True

    lower_name = name.lower()
    for ext in IGNORED_EXTENSIONS:
        if lower_name.endswith(ext):
            return True

    try:
        size = file_path.stat().st_size
    except OSError:
        return True

    if size == 0 or size > settings.max_file_size_bytes:
        return True

    return False


def clone_repository(repo_url: str, force_reingest: bool = False) -> Tuple[str, str, Path]:
    """Shallow-clone a public GitHub repository (depth=1) into local storage.

    Returns (repo_id, repo_name, local_repo_path).
    """
    ensure_storage_dirs()
    repo_id, repo_name = extract_repo_info(repo_url)
    target_dir = get_repo_path(repo_id)

    if target_dir.exists():
        if not force_reingest:
            return repo_id, repo_name, target_dir
        shutil.rmtree(target_dir, onerror=_handle_remove_readonly)

    try:
        Repo.clone_from(
            url=repo_url,
            to_path=str(target_dir),
            depth=1,
            single_branch=True,
        )
    except GitCommandError as exc:
        if target_dir.exists():
            shutil.rmtree(target_dir, onerror=_handle_remove_readonly)
        raise RuntimeError(f"Failed to clone repository '{repo_url}': {exc}") from exc

    return repo_id, repo_name, target_dir


def iter_repo_files(repo_path: Path) -> List[Path]:
    """Return sorted relative Paths of all valid source/config files in a repository."""
    if not repo_path.is_dir():
        raise FileNotFoundError(f"Repository directory not found: {repo_path}")

    collected: List[Path] = []
    for root, dirs, files in os.walk(repo_path):
        # Prune ignored directories in-place so os.walk never descends into them
        dirs[:] = sorted(d for d in dirs if d not in IGNORED_DIRS)

        root_path = Path(root)
        for filename in sorted(files):
            full_path = root_path / filename
            if should_ignore_file(full_path):
                continue
            collected.append(full_path.relative_to(repo_path))
            if len(collected) >= settings.max_repo_files:
                return collected

    return collected


def _insert_tree_path(root_dict: dict, rel_parts: Tuple[str, ...], full_rel_path: str) -> None:
    """Insert a relative file path into a nested dictionary representing the file tree."""
    current = root_dict
    for part in rel_parts[:-1]:
        if part not in current:
            current[part] = {"__type__": "directory", "__children__": {}}
        current = current[part]["__children__"]

    filename = rel_parts[-1]
    current[filename] = {
        "__type__": "file",
        "__path__": full_rel_path,
        "__language__": detect_language(full_rel_path),
    }


def _dict_to_tree_nodes(tree_dict: dict, prefix: str = "") -> List[FileTreeNode]:
    """Convert nested dictionary into sorted FileTreeNode list (directories first)."""
    dirs: List[FileTreeNode] = []
    files: List[FileTreeNode] = []

    for name in sorted(tree_dict.keys(), key=lambda s: s.lower()):
        entry = tree_dict[name]
        node_path = f"{prefix}/{name}" if prefix else name
        if entry["__type__"] == "directory":
            children = _dict_to_tree_nodes(entry["__children__"], node_path)
            if children:
                dirs.append(
                    FileTreeNode(
                        name=name,
                        path=node_path,
                        type="directory",
                        children=children,
                    )
                )
        else:
            files.append(
                FileTreeNode(
                    name=name,
                    path=entry["__path__"],
                    type="file",
                    language=entry["__language__"],
                )
            )

    return dirs + files


def build_file_tree(repo_id: str, repo_name: Optional[str] = None, repo_path: Optional[Path] = None) -> FileTreeResponse:
    """Build a recursive FileTreeResponse for an indexed repository."""
    target_path = repo_path or get_repo_path(repo_id)
    rel_files = iter_repo_files(target_path)

    nested: dict = {}
    for rel_path in rel_files:
        posix_path = rel_path.as_posix()
        _insert_tree_path(nested, rel_path.parts, posix_path)

    nodes = _dict_to_tree_nodes(nested)
    display_name = repo_name or repo_id.replace("__", "/", 1)
    return FileTreeResponse(repo_id=repo_id, repo_name=display_name, tree=nodes)


def read_repo_file(repo_id: str, file_path: str) -> FileContentResponse:
    """Safely read a repository file, preventing path traversal outside repo_dir."""
    repo_root = get_repo_path(repo_id).resolve()
    if not repo_root.is_dir():
        raise FileNotFoundError(f"Repository '{repo_id}' is not cloned locally.")

    cleaned = file_path.lstrip("/\\")
    target = (repo_root / cleaned).resolve()

    if not target.is_relative_to(repo_root):
        raise ValueError("Invalid file path: path traversal is not allowed.")
    if not target.is_file():
        raise FileNotFoundError(f"File '{file_path}' not found in repository '{repo_id}'.")

    raw_bytes = target.read_bytes()
    if b"\x00" in raw_bytes[:8192]:
        raise ValueError(f"File '{file_path}' appears to be binary and cannot be displayed.")

    content = raw_bytes.decode("utf-8", errors="replace")
    total_lines = len(content.splitlines()) if content else 0
    posix_rel = target.relative_to(repo_root).as_posix()

    return FileContentResponse(
        repo_id=repo_id,
        file_path=posix_rel,
        language=detect_language(posix_rel),
        total_lines=total_lines,
        content=content,
    )
