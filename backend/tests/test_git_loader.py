"""Verification tests for Step 1.2: Git Loader, Filtering, File Tree, and Safe Reader."""

from pathlib import Path
import pytest

from backend.config import REPOS_DIR, ensure_storage_dirs
from backend.services.git_loader import (
    build_file_tree,
    clone_repository,
    detect_language,
    extract_repo_info,
    iter_repo_files,
    read_repo_file,
)


def test_extract_repo_info():
    assert extract_repo_info("https://github.com/octocat/Hello-World") == (
        "octocat__Hello-World",
        "octocat/Hello-World",
    )
    assert extract_repo_info("https://github.com/tiangolo/fastapi.git") == (
        "tiangolo__fastapi",
        "tiangolo/fastapi",
    )


def test_detect_language():
    assert detect_language("src/app.py") == "python"
    assert detect_language("frontend/src/App.tsx") == "tsx"
    assert detect_language("Dockerfile") == "dockerfile"
    assert detect_language("README.md") == "markdown"


def test_filter_tree_and_safe_reader(tmp_path: Path, monkeypatch):
    """Verify ignored directories/files are excluded and path traversal is blocked."""
    monkeypatch.setattr("backend.services.git_loader.REPOS_DIR", tmp_path)

    repo_id = "demo__sample"
    repo_dir = tmp_path / repo_id
    (repo_dir / ".git").mkdir(parents=True)
    (repo_dir / ".git" / "config").write_text("git-config", encoding="utf-8")
    (repo_dir / "node_modules" / "pkg").mkdir(parents=True)
    (repo_dir / "node_modules" / "pkg" / "index.js").write_text("ignored", encoding="utf-8")
    (repo_dir / "src").mkdir()
    (repo_dir / "src" / "main.py").write_text("def hello():\n    return 'hi'\n", encoding="utf-8")
    (repo_dir / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (repo_dir / "package-lock.json").write_text("{}", encoding="utf-8")
    (repo_dir / "README.md").write_text("# Sample", encoding="utf-8")

    files = [p.as_posix() for p in iter_repo_files(repo_dir)]
    assert files == ["README.md", "src/main.py"]

    tree_resp = build_file_tree(repo_id=repo_id, repo_name="demo/sample", repo_path=repo_dir)
    assert len(tree_resp.tree) == 2
    assert tree_resp.tree[0].name == "src"
    assert tree_resp.tree[0].type == "directory"
    assert tree_resp.tree[1].name == "README.md"

    content_resp = read_repo_file(repo_id, "src/main.py")
    assert content_resp.language == "python"
    assert content_resp.total_lines == 2
    assert "def hello()" in content_resp.content

    with pytest.raises(ValueError, match="path traversal"):
        read_repo_file(repo_id, "../../etc/passwd")


def test_shallow_clone_real_public_repo():
    """Clone a tiny real public GitHub repo (octocat/Hello-World) and inspect its files."""
    ensure_storage_dirs()
    repo_id, repo_name, repo_path = clone_repository(
        "https://github.com/octocat/Hello-World",
        force_reingest=True,
    )
    assert repo_id == "octocat__Hello-World"
    assert repo_name == "octocat/Hello-World"
    assert repo_path.is_dir()

    tree = build_file_tree(repo_id=repo_id, repo_name=repo_name, repo_path=repo_path)
    assert len(tree.tree) >= 1
    readme = read_repo_file(repo_id, "README")
    assert "Hello World" in readme.content
