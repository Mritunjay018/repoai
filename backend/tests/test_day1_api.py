"""End-to-end verification tests for Step 1.5: Day 1 FastAPI Endpoints."""

from fastapi.testclient import TestClient

from backend.main import app


client = TestClient(app)


def test_health_endpoint():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_day1_ingest_and_browse_real_github_repo():
    """Ingest a small real public Python repo (pallets/markupsafe) and verify all Day 1 routes."""
    ingest_resp = client.post(
        "/api/ingest",
        json={"repo_url": "https://github.com/pallets/markupsafe", "force_reingest": False},
    )
    assert ingest_resp.status_code == 200
    data = ingest_resp.json()
    assert data["repo_id"] == "pallets__markupsafe"
    assert data["total_files"] > 0
    assert data["total_chunks"] > 0
    assert data["status"] == "indexed"

    # List repos
    repos_resp = client.get("/api/repos")
    assert repos_resp.status_code == 200
    repo_ids = [r["repo_id"] for r in repos_resp.json()["repos"]]
    assert "pallets__markupsafe" in repo_ids

    # Get file tree
    tree_resp = client.get("/api/files/pallets__markupsafe")
    assert tree_resp.status_code == 200
    tree_data = tree_resp.json()
    assert tree_data["repo_id"] == "pallets__markupsafe"
    assert len(tree_data["tree"]) > 0

    # Read a real file
    content_resp = client.get(
        "/api/file-content/pallets__markupsafe",
        params={"path": "README.md"},
    )
    assert content_resp.status_code == 200
    content_data = content_resp.json()
    assert content_data["language"] == "markdown"
    assert content_data["total_lines"] > 0
    assert "MarkupSafe" in content_data["content"]

    # Path traversal blocked
    bad_resp = client.get(
        "/api/file-content/pallets__markupsafe",
        params={"path": "../../etc/passwd"},
    )
    assert bad_resp.status_code == 400
