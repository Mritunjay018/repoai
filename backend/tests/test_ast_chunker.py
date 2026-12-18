"""Verification tests for Step 1.3: Tree-sitter AST Chunker and Fallback Line Chunker."""

from backend.services.ast_chunker import chunk_file


PYTHON_SAMPLE = """import os
from backend.config import settings

class AuthService:
    def verify(self, token: str) -> bool:
        return bool(token)

@staticmethod
def helper_func(x: int) -> int:
    return x + 1
"""

TSX_SAMPLE = """import React from 'react';
import { fetchFiles } from '../api/client';

export const FileTree = ({ items }) => {
  return <div>{items.length}</div>;
};

export function formatName(name: string): string {
  return name.trim();
}
"""


def test_python_ast_chunking_and_imports():
    chunks, imports = chunk_file("demo__repo", "src/auth.py", PYTHON_SAMPLE)
    assert "os" in imports
    assert "backend.config" in imports

    names = {c.symbol_name: c for c in chunks}
    assert "AuthService" in names
    assert "verify" in names
    assert "helper_func" in names

    assert names["AuthService"].start_line == 4
    assert names["AuthService"].end_line == 6
    assert names["helper_func"].start_line == 8
    assert names["helper_func"].end_line == 10


def test_tsx_ast_chunking_and_imports():
    chunks, imports = chunk_file("demo__repo", "src/FileTree.tsx", TSX_SAMPLE)
    assert "react" in imports
    assert "../api/client" in imports

    names = {c.symbol_name: c for c in chunks}
    assert "FileTree" in names
    assert names["FileTree"].symbol_type == "arrow_function"
    assert names["FileTree"].start_line == 4
    assert names["FileTree"].end_line == 6

    assert "formatName" in names
    assert names["formatName"].symbol_type == "function_declaration"


def test_readme_fallback_chunking():
    readme_text = "\n".join(f"Line {i}" for i in range(1, 85))
    chunks, imports = chunk_file("demo__repo", "README.md", readme_text)
    assert imports == []
    assert len(chunks) == 2
    assert chunks[0].start_line == 1
    assert chunks[0].end_line == 60
    assert chunks[1].start_line == 46
    assert chunks[1].end_line == 84
