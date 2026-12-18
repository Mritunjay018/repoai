"""Day 4 multi-repo stress test & viva demo pre-caching."""

from fastapi.testclient import TestClient

from backend.main import app


client = TestClient(app)

DEMO_REPOS = [
    "https://github.com/pallets/markupsafe",
    "https://github.com/expressjs/cors",
    "https://github.com/karpathy/micrograd",
]


def test_precache_three_diverse_demo_repos():
    """Ingest and verify 3 diverse public repos (Python, JS, AI/ML) in persistent storage."""
    for url in DEMO_REPOS:
        resp = client.post("/api/ingest", json={"repo_url": url, "force_reingest": False})
        assert resp.status_code == 200, f"Failed to ingest {url}: {resp.text}"
        data = resp.json()
        assert data["total_files"] > 0
        assert data["total_chunks"] > 0

        arch_resp = client.get(f"/api/architecture/{data['repo_id']}")
        assert arch_resp.status_code == 200
        assert "graph TD" in arch_resp.json()["mermaid_diagram"]

    repos_resp = client.get("/api/repos")
    assert repos_resp.status_code == 200
    repo_ids = {r["repo_id"] for r in repos_resp.json()["repos"]}
    assert "pallets__markupsafe" in repo_ids
    assert "expressjs__cors" in repo_ids
    assert "karpathy__micrograd" in repo_ids


def test_edge_case_invalid_url_and_missing_repo():
    """Invalid GitHub URLs and unknown repo IDs return clean 4xx errors."""
    bad_ingest = client.post("/api/ingest", json={"repo_url": "https://notgithub.com/a/b"})
    assert bad_ingest.status_code == 422

    missing_files = client.get("/api/files/nonexistent__repo")
    assert missing_files.status_code == 404

    missing_arch = client.get("/api/architecture/nonexistent__repo")
    assert missing_arch.status_code == 404
