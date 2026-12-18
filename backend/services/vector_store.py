"""ChromaDB vector indexing and hybrid semantic + symbol retrieval."""

from pathlib import Path
import re
from typing import Dict, List, Optional

import chromadb
from sentence_transformers import SentenceTransformer

from backend.config import CHROMA_DIR, ensure_storage_dirs, settings
from backend.models.schemas import CodeChunk


COLLECTION_NAME = "repopilot_chunks"
BATCH_SIZE = 100

_chroma_client: Optional[chromadb.PersistentClient] = None
_embedder: Optional[SentenceTransformer] = None


def _get_client() -> chromadb.PersistentClient:
    """Return a singleton persistent ChromaDB client."""
    global _chroma_client
    ensure_storage_dirs()
    if _chroma_client is None:
        _chroma_client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    return _chroma_client


def _get_collection():
    """Return the shared ChromaDB collection configured for cosine similarity."""
    client = _get_client()
    return client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )


def _get_embedder() -> SentenceTransformer:
    """Lazy-load the SentenceTransformer embedding model once."""
    global _embedder
    if _embedder is None:
        _embedder = SentenceTransformer(settings.embedding_model)
    return _embedder


def _metadata_to_chunk(chunk_id: str, meta: Dict) -> CodeChunk:
    """Reconstruct a CodeChunk from stored ChromaDB metadata."""
    raw_imports = meta.get("imports", "")
    imports = [imp for imp in raw_imports.split(",") if imp] if raw_imports else []
    return CodeChunk(
        chunk_id=chunk_id,
        repo_id=meta["repo_id"],
        file_path=meta["file_path"],
        symbol_name=meta["symbol_name"],
        symbol_type=meta["symbol_type"],
        language=meta["language"],
        start_line=int(meta["start_line"]),
        end_line=int(meta["end_line"]),
        imports=imports,
        code=meta["code"],
    )


def delete_repo_chunks(repo_id: str) -> None:
    """Remove all indexed chunks belonging to a repository."""
    collection = _get_collection()
    existing = collection.get(where={"repo_id": repo_id}, include=[])
    if existing and existing.get("ids"):
        collection.delete(ids=existing["ids"])


def get_repo_chunk_count(repo_id: str) -> int:
    """Return the number of indexed chunks for a repository."""
    collection = _get_collection()
    existing = collection.get(where={"repo_id": repo_id}, include=[])
    return len(existing.get("ids", [])) if existing else 0


def index_chunks(repo_id: str, chunks: List[CodeChunk]) -> int:
    """Embed and store all CodeChunks for a repository in ChromaDB."""
    delete_repo_chunks(repo_id)
    if not chunks:
        return 0

    collection = _get_collection()
    embedder = _get_embedder()

    documents = [
        f"File: {c.file_path}\nSymbol: {c.symbol_name} ({c.symbol_type})\n\n{c.code}"
        for c in chunks
    ]
    embeddings = embedder.encode(documents, show_progress_bar=False, normalize_embeddings=True).tolist()

    for start in range(0, len(chunks), BATCH_SIZE):
        end = start + BATCH_SIZE
        batch_chunks = chunks[start:end]
        batch_docs = documents[start:end]
        batch_embs = embeddings[start:end]
        batch_ids = [c.chunk_id for c in batch_chunks]
        batch_metas = [
            {
                "repo_id": c.repo_id,
                "file_path": c.file_path,
                "symbol_name": c.symbol_name,
                "symbol_type": c.symbol_type,
                "language": c.language,
                "start_line": c.start_line,
                "end_line": c.end_line,
                "imports": ",".join(c.imports),
                "code": c.code,
            }
            for c in batch_chunks
        ]
        collection.upsert(
            ids=batch_ids,
            documents=batch_docs,
            embeddings=batch_embs,
            metadatas=batch_metas,
        )

    return len(chunks)


def get_chunks_by_file(repo_id: str, file_path: str) -> List[CodeChunk]:
    """Retrieve all indexed chunks for a specific file, sorted by start_line."""
    collection = _get_collection()
    res = collection.get(
        where={"$and": [{"repo_id": repo_id}, {"file_path": file_path}]},
        include=["metadatas"],
    )
    ids = res.get("ids", [])
    metas = res.get("metadatas", [])
    chunks = [_metadata_to_chunk(cid, meta) for cid, meta in zip(ids, metas)]
    chunks.sort(key=lambda c: c.start_line)
    return chunks


def _keyword_boost(query_lower: str, query_tokens: set, chunk: CodeChunk) -> float:
    """Compute exact symbol and filename match boost for hybrid ranking."""
    boost = 0.0
    sym_lower = chunk.symbol_name.lower()
    file_lower = chunk.file_path.lower()
    basename_lower = Path(chunk.file_path).name.lower()

    if sym_lower and sym_lower in query_tokens:
        boost += 0.40
    elif sym_lower and len(sym_lower) > 3 and sym_lower in query_lower:
        boost += 0.25

    if basename_lower in query_lower or file_lower in query_lower:
        boost += 0.25

    return boost


def hybrid_search(repo_id: str, query: str, top_k: Optional[int] = None) -> List[CodeChunk]:
    """Perform hybrid search combining Chroma cosine similarity with exact symbol/file matching."""
    k = top_k or settings.default_top_k
    total = get_repo_chunk_count(repo_id)
    if total == 0:
        return []

    collection = _get_collection()
    embedder = _get_embedder()
    query_emb = embedder.encode([query], show_progress_bar=False, normalize_embeddings=True).tolist()

    n_results = min(max(k * 3, 20), total)
    semantic_res = collection.query(
        query_embeddings=query_emb,
        n_results=n_results,
        where={"repo_id": repo_id},
        include=["metadatas", "distances"],
    )

    candidates: Dict[str, tuple] = {}
    ids_list = semantic_res.get("ids", [[]])[0]
    metas_list = semantic_res.get("metadatas", [[]])[0]
    dists_list = semantic_res.get("distances", [[]])[0]

    for cid, meta, dist in zip(ids_list, metas_list, dists_list):
        chunk = _metadata_to_chunk(cid, meta)
        semantic_score = max(0.0, 1.0 - float(dist))
        candidates[cid] = (chunk, semantic_score)

    # Also scan repo metadata for exact symbol/filename matches that vector search might miss
    all_repo = collection.get(where={"repo_id": repo_id}, include=["metadatas"])
    query_lower = query.lower()
    query_tokens = set(re.findall(r"[a-z0-9_]+", query_lower))

    for cid, meta in zip(all_repo.get("ids", []), all_repo.get("metadatas", [])):
        if cid in candidates:
            continue
        chunk = _metadata_to_chunk(cid, meta)
        if _keyword_boost(query_lower, query_tokens, chunk) > 0:
            candidates[cid] = (chunk, 0.35)

    scored = []
    for chunk, base_score in candidates.values():
        total_score = base_score + _keyword_boost(query_lower, query_tokens, chunk)
        scored.append((total_score, chunk))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [chunk for _, chunk in scored[:k]]
