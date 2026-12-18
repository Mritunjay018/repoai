"""End-to-end verification tests for Step 2.4: Day 2 FastAPI Endpoints."""

import json
from fastapi.testclient import TestClient

from backend.config import settings
from backend.main import app


client = TestClient(app)


def test_day2_architecture_and_chat_stream():
    """Verify architecture graph generation and SSE chat/debug endpoints on pallets/markupsafe."""
    ingest_resp = client.post(
        "/api/ingest",
        json={"repo_url": "https://github.com/pallets/markupsafe", "force_reingest": False},
    )
    assert ingest_resp.status_code == 200

    # Architecture endpoint
    arch_resp = client.get("/api/architecture/pallets__markupsafe")
    assert arch_resp.status_code == 200
    arch = arch_resp.json()
    assert arch["repo_id"] == "pallets__markupsafe"
    assert arch["total_nodes"] > 0
    assert "graph TD" in arch["mermaid_diagram"]

    # Chat SSE endpoint
    with client.stream(
        "POST",
        "/api/chat",
        json={"repo_id": "pallets__markupsafe", "query": "What does MarkupSafe do?"},
    ) as resp:
        assert resp.status_code == 200
        events = []
        for line in resp.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
        assert len(events) >= 2
        assert events[0]["type"] == "citations"
        assert len(events[0]["citations"]) > 0

        has_key = bool(settings.groq_api_key and settings.groq_api_key != "your_groq_api_key_here")
        if has_key:
            assert any(e["type"] == "token" for e in events)
            assert events[-1]["type"] == "done"
        else:
            assert any(e["type"] == "error" and "GROQ_API_KEY" in e["message"] for e in events)

    # Debug endpoint
    dbg_resp = client.post(
        "/api/debug",
        json={
            "repo_id": "pallets__markupsafe",
            "traceback_text": 'File "src/markupsafe/__init__.py", line 10, in escape\nTypeError: expected str',
        },
    )
    has_key = bool(settings.groq_api_key and settings.groq_api_key != "your_groq_api_key_here")
    if has_key:
        assert dbg_resp.status_code == 200
        dbg = dbg_resp.json()
        assert dbg["root_cause"]
        assert dbg["suggested_fix_diff"]
    else:
        assert dbg_resp.status_code == 400
        assert "GROQ_API_KEY" in dbg_resp.json()["detail"]
