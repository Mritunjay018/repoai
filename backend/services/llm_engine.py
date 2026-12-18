"""Groq streaming Q&A engine and Stack-Trace Root-Cause Debugger."""

import json
import os
from pathlib import Path
import re
from typing import Dict, Generator, List, Optional, Tuple

from groq import Groq

from backend.config import settings
from backend.models.schemas import (
    ChatMessage,
    Citation,
    CodeChunk,
    DebugResponse,
    StackFrame,
)
from backend.services.git_loader import get_repo_path, iter_repo_files, read_repo_file
from backend.services.graph_builder import get_imported_neighbors, get_upstream_callers
from backend.services.vector_store import get_chunks_by_file, hybrid_search


PYTHON_FRAME_RE = re.compile(r'File "([^"]+)", line (\d+)(?:, in ([A-Za-z0-9_<>.]+))?')
JS_FRAME_RE = re.compile(r"at\s+(?:([A-Za-z0-9_.$<>]+)\s+\()?([^\s():]+):(\d+)(?::\d+)?\)?")
EXCEPTION_LINE_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception|Warning)?)\s*:\s*(.+)$")


def _get_groq_client() -> Groq:
    """Create a Groq client using settings or environment variable."""
    api_key = settings.groq_api_key or os.getenv("GROQ_API_KEY", "")
    if not api_key or api_key == "your_groq_api_key_here":
        raise RuntimeError(
            "GROQ_API_KEY is not configured. Add your key to backend/.env to enable AI Q&A and debugging."
        )
    return Groq(api_key=api_key)


def _format_chunks_for_prompt(chunks: List[CodeChunk]) -> str:
    """Format retrieved CodeChunks with exact [file_path:start_line-end_line] headers."""
    blocks: List[str] = []
    for chunk in chunks:
        header = f"[{chunk.file_path}:{chunk.start_line}-{chunk.end_line}] ({chunk.symbol_type}: {chunk.symbol_name})"
        blocks.append(f"### {header}\n```{chunk.language}\n{chunk.code}\n```")
    return "\n\n".join(blocks)


def _chunks_to_citations(chunks: List[CodeChunk]) -> List[Citation]:
    """Convert CodeChunks into deduplicated Citation objects."""
    seen = set()
    citations: List[Citation] = []
    for c in chunks:
        key = (c.file_path, c.start_line, c.end_line)
        if key in seen:
            continue
        seen.add(key)
        citations.append(
            Citation(
                file_path=c.file_path,
                start_line=c.start_line,
                end_line=c.end_line,
                symbol_name=c.symbol_name,
            )
        )
    return citations


# ---------------------------------------------------------------------------
# Streaming Code Q&A (Task 2.2)
# ---------------------------------------------------------------------------


def build_qa_context(repo_id: str, query: str, top_k: int = 8) -> Tuple[List[CodeChunk], List[Citation]]:
    """Retrieve top-k hybrid chunks plus 1-hop imported neighbor file chunks."""
    primary_chunks = hybrid_search(repo_id=repo_id, query=query, top_k=top_k)
    seen_ids = {c.chunk_id for c in primary_chunks}
    context_chunks = list(primary_chunks)

    # Expand with 1-hop imported neighbors for the top 3 matched files
    top_files = list(dict.fromkeys(c.file_path for c in primary_chunks))[:3]
    for fpath in top_files:
        for neighbor_file in get_imported_neighbors(repo_id, fpath, limit=2):
            neighbor_chunks = get_chunks_by_file(repo_id, neighbor_file)[:2]
            for nc in neighbor_chunks:
                if nc.chunk_id not in seen_ids:
                    seen_ids.add(nc.chunk_id)
                    context_chunks.append(nc)

    return context_chunks, _chunks_to_citations(context_chunks)


def _sse_event(payload: Dict) -> str:
    """Format a dictionary as a Server-Sent Event data line."""
    return f"data: {json.dumps(payload)}\n\n"


def stream_chat_answer(
    repo_id: str,
    query: str,
    history: List[ChatMessage],
    top_k: int = 8,
) -> Generator[str, None, None]:
    """Stream Groq Q&A tokens via SSE with mandatory [file_path:start_line-end_line] citations."""
    chunks, citations = build_qa_context(repo_id=repo_id, query=query, top_k=top_k)
    yield _sse_event({"type": "citations", "citations": [c.model_dump() for c in citations]})

    if not chunks:
        yield _sse_event(
            {
                "type": "token",
                "content": "No indexed code chunks were found for this repository. Please ingest the repository first.",
            }
        )
        yield _sse_event({"type": "done"})
        return

    try:
        client = _get_groq_client()
    except RuntimeError as exc:
        yield _sse_event({"type": "error", "message": str(exc)})
        return

    context_block = _format_chunks_for_prompt(chunks)
    system_prompt = (
        "You are RepoPilot, an expert software engineering assistant.\n"
        "Answer the user's question strictly using the provided repository code snippets.\n"
        "RULES:\n"
        "1. You MUST cite exact code locations using the exact format [file_path:start_line-end_line] "
        "(for example: [src/auth.py:10-25]).\n"
        "2. Do NOT invent file paths, symbol names, or line numbers that are not in the provided snippets.\n"
        "3. If the provided snippets do not contain enough information, state clearly what is missing.\n"
        "4. Be concise, technical, and clear."
    )

    messages: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]
    for msg in history[-6:]:
        messages.append({"role": msg.role, "content": msg.content})

    messages.append(
        {
            "role": "user",
            "content": f"Repository Code Context:\n\n{context_block}\n\nQuestion: {query}",
        }
    )

    try:
        stream = client.chat.completions.create(
            model=settings.reasoning_model,
            messages=messages,
            stream=True,
            temperature=0.2,
            max_tokens=2048,
        )
        for part in stream:
            delta = part.choices[0].delta.content if part.choices else None
            if delta:
                yield _sse_event({"type": "token", "content": delta})
        yield _sse_event({"type": "done"})
    except Exception as exc:
        yield _sse_event({"type": "error", "message": f"Groq API error: {exc}"})


# ---------------------------------------------------------------------------
# Stack-Trace & Bug Debugger (Task 2.3)
# ---------------------------------------------------------------------------


def parse_traceback(traceback_text: str) -> Tuple[Optional[str], Optional[str], List[StackFrame]]:
    """Extract exception type, message, and stack frames from Python or JS/TS tracebacks."""
    frames: List[StackFrame] = []
    seen = set()

    for line in traceback_text.splitlines():
        stripped = line.strip()
        py_match = PYTHON_FRAME_RE.search(stripped)
        if py_match:
            fpath, lineno, func = py_match.group(1), int(py_match.group(2)), py_match.group(3)
            key = (fpath, lineno, func)
            if key not in seen:
                seen.add(key)
                frames.append(StackFrame(file_path=fpath, line_number=lineno, function_name=func))
            continue

        js_match = JS_FRAME_RE.search(stripped)
        if js_match:
            func, fpath, lineno = js_match.group(1), js_match.group(2), int(js_match.group(3))
            if not fpath.startswith("node:"):
                key = (fpath, lineno, func)
                if key not in seen:
                    seen.add(key)
                    frames.append(StackFrame(file_path=fpath, line_number=lineno, function_name=func))

    exception_type: Optional[str] = None
    error_message: Optional[str] = None
    for line in reversed(traceback_text.splitlines()):
        stripped = line.strip()
        if not stripped:
            continue
        exc_match = EXCEPTION_LINE_RE.match(stripped)
        if exc_match:
            exception_type = exc_match.group(1)
            error_message = exc_match.group(2).strip()
            break

    return exception_type, error_message, frames


def _match_repo_file(frame_path: str, repo_files: List[str]) -> Optional[str]:
    """Match an absolute or relative stack-frame file path to a file inside the repo."""
    norm = frame_path.replace("\\", "/").lstrip("./")
    if norm in repo_files:
        return norm

    # Suffix match (e.g. /app/src/utils.py -> src/utils.py)
    for rf in repo_files:
        if norm.endswith(f"/{rf}") or norm == rf:
            return rf

    # Basename fallback
    base = Path(norm).name
    for rf in repo_files:
        if Path(rf).name == base:
            return rf
    return None


def _extract_section(markdown: str, heading: str) -> str:
    """Extract content under a markdown `## Heading`."""
    pattern = re.compile(
        rf"##\s*{re.escape(heading)}\s*\n(.*?)(?=\n##\s|\Z)",
        re.IGNORECASE | re.DOTALL,
    )
    match = pattern.search(markdown)
    return match.group(1).strip() if match else ""


def _extract_diff_block(markdown: str) -> str:
    """Extract the first fenced ```diff ... ``` block from markdown."""
    match = re.search(r"```diff\s*\n(.*?)```", markdown, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    section = _extract_section(markdown, "Suggested Fix")
    return section


def debug_traceback(
    repo_id: str,
    traceback_text: str,
    additional_context: Optional[str] = None,
) -> DebugResponse:
    """Diagnose a pasted stack trace using AST chunks and upstream dependency callers."""
    exception_type, error_message, frames = parse_traceback(traceback_text)

    repo_path = get_repo_path(repo_id)
    repo_files = [p.as_posix() for p in iter_repo_files(repo_path)] if repo_path.is_dir() else []

    context_chunks: List[CodeChunk] = []
    seen_ids = set()
    matched_repo_files: List[str] = []

    for frame in frames:
        matched = _match_repo_file(frame.file_path, repo_files)
        if not matched:
            continue
        matched_repo_files.append(matched)
        file_chunks = get_chunks_by_file(repo_id, matched)

        picked = False
        if frame.line_number is not None:
            for c in file_chunks:
                if c.start_line <= frame.line_number <= c.end_line:
                    if c.chunk_id not in seen_ids:
                        seen_ids.add(c.chunk_id)
                        context_chunks.append(c)
                    picked = True

        if not picked and frame.line_number is not None:
            # Read +/- 15 lines directly around the crashing line
            try:
                fcontent = read_repo_file(repo_id, matched)
                lines = fcontent.content.splitlines()
                start_l = max(1, frame.line_number - 15)
                end_l = min(len(lines), frame.line_number + 15)
                snippet = "\n".join(lines[start_l - 1 : end_l])
                cid = f"{repo_id}:{matched}:{start_l}-{end_l}:frame"
                if cid not in seen_ids:
                    seen_ids.add(cid)
                    context_chunks.append(
                        CodeChunk(
                            chunk_id=cid,
                            repo_id=repo_id,
                            file_path=matched,
                            symbol_name=frame.function_name or f"line_{frame.line_number}",
                            symbol_type="traceback_window",
                            language=fcontent.language,
                            start_line=start_l,
                            end_line=end_l,
                            code=snippet,
                        )
                    )
            except (FileNotFoundError, ValueError):
                pass

        # Pull upstream callers from the dependency graph
        for caller in get_upstream_callers(repo_id, matched, limit=2):
            for cc in get_chunks_by_file(repo_id, caller)[:2]:
                if cc.chunk_id not in seen_ids:
                    seen_ids.add(cc.chunk_id)
                    context_chunks.append(cc)

    if not context_chunks:
        context_chunks = hybrid_search(repo_id, traceback_text, top_k=6)

    citations = _chunks_to_citations(context_chunks)
    client = _get_groq_client()

    context_block = _format_chunks_for_prompt(context_chunks)
    extra_note = f"\nAdditional user context: {additional_context}" if additional_context else ""

    system_prompt = (
        "You are RepoPilot's Stack-Trace Root-Cause Debugger.\n"
        "Analyze the traceback and the retrieved repository code.\n"
        "You MUST respond using these exact three Markdown headings:\n"
        "## Root Cause\n"
        "## Affected Execution Path\n"
        "## Suggested Fix\n\n"
        "RULES:\n"
        "1. Always cite exact source locations as [file_path:start_line-end_line].\n"
        "2. Under '## Suggested Fix', provide a valid unified diff inside a ```diff ... ``` code block.\n"
        "3. Base your diagnosis strictly on the provided code and traceback."
    )

    user_prompt = (
        f"Stack Trace / Error Log:\n```\n{traceback_text}\n```{extra_note}\n\n"
        f"Retrieved Repository Code:\n\n{context_block}"
    )

    response = client.chat.completions.create(
        model=settings.reasoning_model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.1,
        max_tokens=2048,
    )
    raw = response.choices[0].message.content or ""

    root_cause = _extract_section(raw, "Root Cause") or raw
    affected_path = _extract_section(raw, "Affected Execution Path") or "See diagnosis details."
    diff_patch = _extract_diff_block(raw)

    return DebugResponse(
        repo_id=repo_id,
        exception_type=exception_type,
        error_message=error_message,
        parsed_frames=frames,
        citations=citations,
        root_cause=root_cause,
        affected_execution_path=affected_path,
        suggested_fix_diff=diff_patch,
        raw_diagnosis=raw,
    )
