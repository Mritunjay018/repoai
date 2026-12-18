"""Verification tests for Steps 2.2 & 2.3: Traceback Parser, Context Builder, and Diff Extraction."""

from backend.services.llm_engine import (
    _extract_diff_block,
    _extract_section,
    _match_repo_file,
    parse_traceback,
)


PYTHON_TB = """Traceback (most recent call last):
  File "/app/backend/main.py", line 42, in handle_request
    return process_order(order_id)
  File "/app/backend/services/orders.py", line 18, in process_order
    total = amount / count
ZeroDivisionError: division by zero
"""

JS_TB = """TypeError: Cannot read properties of undefined (reading 'map')
    at FileTree (src/components/FileTree.tsx:24:18)
    at App (src/App.tsx:12:5)
"""


def test_parse_python_traceback():
    exc_type, msg, frames = parse_traceback(PYTHON_TB)
    assert exc_type == "ZeroDivisionError"
    assert msg == "division by zero"
    assert len(frames) == 2
    assert frames[0].line_number == 42
    assert frames[0].function_name == "handle_request"
    assert frames[1].line_number == 18
    assert frames[1].function_name == "process_order"


def test_parse_js_traceback():
    exc_type, msg, frames = parse_traceback(JS_TB)
    assert exc_type == "TypeError"
    assert "undefined" in (msg or "")
    assert len(frames) == 2
    assert frames[0].file_path == "src/components/FileTree.tsx"
    assert frames[0].line_number == 24


def test_match_repo_file():
    repo_files = ["backend/main.py", "backend/services/orders.py"]
    assert _match_repo_file("/app/backend/services/orders.py", repo_files) == "backend/services/orders.py"
    assert _match_repo_file("missing.py", repo_files) is None


def test_extract_sections_and_diff():
    sample_md = """## Root Cause
`count` can be 0 in [backend/services/orders.py:15-20].

## Affected Execution Path
`handle_request` -> `process_order`.

## Suggested Fix
```diff
--- a/backend/services/orders.py
+++ b/backend/services/orders.py
@@ -17,1 +17,3 @@
+    if count == 0:
+        return 0
     total = amount / count
```
"""
    assert "count" in _extract_section(sample_md, "Root Cause")
    assert "handle_request" in _extract_section(sample_md, "Affected Execution Path")
    diff = _extract_diff_block(sample_md)
    assert "--- a/backend/services/orders.py" in diff
    assert "+    if count == 0:" in diff
