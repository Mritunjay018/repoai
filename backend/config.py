"""Central configuration for RepoPilot backend."""

from pathlib import Path
from typing import Dict, FrozenSet, Tuple
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR: Path = Path(__file__).resolve().parent
STORAGE_DIR: Path = BACKEND_DIR / "storage"
REPOS_DIR: Path = STORAGE_DIR / "repos"
CHROMA_DIR: Path = STORAGE_DIR / "chroma"
GRAPHS_DIR: Path = STORAGE_DIR / "graphs"


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env."""

    groq_api_key: str = ""
    embedding_model: str = "all-MiniLM-L6-v2"
    reasoning_model: str = "openai/gpt-oss-120b"
    summary_model: str = "llama-3.1-8b-instant"

    # Ingestion & chunking limits
    max_file_size_bytes: int = 500_000  # 500 KB per file
    max_repo_files: int = 1500
    fallback_chunk_lines: int = 60
    fallback_chunk_overlap: int = 15

    # Retrieval defaults
    default_top_k: int = 8

    # CORS origins for local Vite frontend
    cors_origins: Tuple[str, ...] = (
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
    )

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()


# Directories skipped during repository walking and file-tree generation
IGNORED_DIRS: FrozenSet[str] = frozenset(
    {
        ".git",
        ".github",
        ".vscode",
        ".idea",
        "node_modules",
        "__pycache__",
        ".venv",
        "venv",
        "env",
        "dist",
        "build",
        "out",
        ".next",
        ".nuxt",
        "coverage",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        "target",
    }
)

# Exact filenames skipped during ingestion (lockfiles, OS junk)
IGNORED_FILES: FrozenSet[str] = frozenset(
    {
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "poetry.lock",
        "Pipfile.lock",
        "uv.lock",
        "Cargo.lock",
        ".DS_Store",
        "Thumbs.db",
    }
)

# Binary / media / compiled extensions skipped during ingestion
IGNORED_EXTENSIONS: FrozenSet[str] = frozenset(
    {
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".svg",
        ".ico",
        ".webp",
        ".bmp",
        ".pdf",
        ".zip",
        ".tar",
        ".gz",
        ".rar",
        ".7z",
        ".exe",
        ".dll",
        ".so",
        ".dylib",
        ".bin",
        ".pyc",
        ".pyo",
        ".class",
        ".woff",
        ".woff2",
        ".ttf",
        ".eot",
        ".mp3",
        ".mp4",
        ".wav",
        ".avi",
        ".mov",
        ".sqlite",
        ".db",
        ".min.js",
        ".min.css",
        ".map",
    }
)

# Extensions parsed with Tree-sitter AST chunker
AST_SUPPORTED_EXTENSIONS: Dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
}

# Important non-AST files indexed using sliding-window line chunking
FALLBACK_CHUNK_FILENAMES: FrozenSet[str] = frozenset(
    {
        "README.md",
        "readme.md",
        "requirements.txt",
        "package.json",
        "pyproject.toml",
        "Dockerfile",
        "docker-compose.yml",
        "docker-compose.yaml",
    }
)

FALLBACK_CHUNK_EXTENSIONS: FrozenSet[str] = frozenset({".md", ".txt", ".json", ".toml", ".yaml", ".yml"})


def ensure_storage_dirs() -> None:
    """Create persistent storage directories if they do not exist."""
    for directory in (STORAGE_DIR, REPOS_DIR, CHROMA_DIR, GRAPHS_DIR):
        directory.mkdir(parents=True, exist_ok=True)
