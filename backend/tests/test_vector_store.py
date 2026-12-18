"""Verification tests for Step 1.4: ChromaDB Vector Indexing & Hybrid Retrieval."""

from backend.models.schemas import CodeChunk
from backend.services.vector_store import (
    delete_repo_chunks,
    get_chunks_by_file,
    get_repo_chunk_count,
    hybrid_search,
    index_chunks,
)


def _sample_chunks() -> list[CodeChunk]:
    return [
        CodeChunk(
            chunk_id="test__vs:auth.py:1-12:verify_jwt_token",
            repo_id="test__vs",
            file_path="auth.py",
            symbol_name="verify_jwt_token",
            symbol_type="function_definition",
            language="python",
            start_line=1,
            end_line=12,
            imports=["jwt"],
            code="def verify_jwt_token(token: str) -> dict:\n    return jwt.decode(token, SECRET, algorithms=['HS256'])",
        ),
        CodeChunk(
            chunk_id="test__vs:server.py:15-28:start_uvicorn_server",
            repo_id="test__vs",
            file_path="server.py",
            symbol_name="start_uvicorn_server",
            symbol_type="function_definition",
            language="python",
            start_line=15,
            end_line=28,
            imports=["uvicorn"],
            code="def start_uvicorn_server(port: int = 8000):\n    uvicorn.run('app:app', host='0.0.0.0', port=port)",
        ),
        CodeChunk(
            chunk_id="test__vs:db.py:5-14:connect_database",
            repo_id="test__vs",
            file_path="db.py",
            symbol_name="connect_database",
            symbol_type="function_definition",
            language="python",
            start_line=5,
            end_line=14,
            imports=["sqlite3"],
            code="def connect_database(db_path: str):\n    return sqlite3.connect(db_path)",
        ),
    ]


def test_index_hybrid_search_and_cleanup():
    repo_id = "test__vs"
    try:
        count = index_chunks(repo_id, _sample_chunks())
        assert count == 3
        assert get_repo_chunk_count(repo_id) == 3

        # Semantic search
        sem_results = hybrid_search(repo_id, "how is the web server started?", top_k=2)
        assert len(sem_results) == 2
        assert sem_results[0].symbol_name == "start_uvicorn_server"
        assert sem_results[0].start_line == 15

        # Exact symbol boost
        sym_results = hybrid_search(repo_id, "verify_jwt_token", top_k=1)
        assert sym_results[0].file_path == "auth.py"

        # File lookup
        file_chunks = get_chunks_by_file(repo_id, "db.py")
        assert len(file_chunks) == 1
        assert file_chunks[0].symbol_name == "connect_database"
    finally:
        delete_repo_chunks(repo_id)
        assert get_repo_chunk_count(repo_id) == 0
