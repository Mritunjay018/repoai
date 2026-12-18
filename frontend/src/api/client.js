const API_BASE = import.meta.env.VITE_API_BASE || '';

async function handleJsonResponse(res) {
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      if (err?.detail) {
        message = typeof err.detail === 'string' ? err.detail : JSON.stringify(err.detail);
      }
    } catch {
      // keep fallback message
    }
    throw new Error(message);
  }
  return res.json();
}

export async function listRepos() {
  const res = await fetch(`${API_BASE}/api/repos`);
  return handleJsonResponse(res);
}

export async function ingestRepo(repoUrl, forceReingest = false) {
  const res = await fetch(`${API_BASE}/api/ingest`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ repo_url: repoUrl, force_reingest: forceReingest }),
  });
  return handleJsonResponse(res);
}

export async function getFileTree(repoId) {
  const res = await fetch(`${API_BASE}/api/files/${encodeURIComponent(repoId)}`);
  return handleJsonResponse(res);
}

export async function getFileContent(repoId, filePath) {
  const params = new URLSearchParams({ path: filePath });
  const res = await fetch(
    `${API_BASE}/api/file-content/${encodeURIComponent(repoId)}?${params.toString()}`
  );
  return handleJsonResponse(res);
}

export async function getArchitecture(repoId) {
  const res = await fetch(`${API_BASE}/api/architecture/${encodeURIComponent(repoId)}`);
  return handleJsonResponse(res);
}

export async function debugTraceback(repoId, tracebackText, additionalContext = '') {
  const res = await fetch(`${API_BASE}/api/debug`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      repo_id: repoId,
      traceback_text: tracebackText,
      additional_context: additionalContext || null,
    }),
  });
  return handleJsonResponse(res);
}

/**
 * Stream repository Q&A over Server-Sent Events (SSE).
 * Calls onCitations(citations), onToken(text), onError(message), and onDone().
 */
export async function streamChat(
  { repoId, query, history = [], topK = 8 },
  { onCitations, onToken, onError, onDone } = {}
) {
  const res = await fetch(`${API_BASE}/api/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      repo_id: repoId,
      query,
      history,
      top_k: topK,
    }),
  });

  if (!res.ok || !res.body) {
    let msg = `Chat stream failed (${res.status})`;
    try {
      const err = await res.json();
      if (err?.detail) msg = err.detail;
    } catch {
      // ignore
    }
    onError?.(msg);
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split('\n');
    buffer = lines.pop() ?? '';

    for (const rawLine of lines) {
      const line = rawLine.trim();
      if (!line.startsWith('data: ')) continue;
      try {
        const event = JSON.parse(line.slice(6));
        if (event.type === 'citations') {
          onCitations?.(event.citations || []);
        } else if (event.type === 'token') {
          onToken?.(event.content || '');
        } else if (event.type === 'error') {
          onError?.(event.message || 'Unknown streaming error');
        } else if (event.type === 'done') {
          onDone?.();
        }
      } catch {
        // Ignore malformed SSE line
      }
    }
  }
}
