# RepoPilot – AI-Powered Repository Understanding and Debugging Assistant
## 7th-Semester Major Project Report

---

## 1. Abstract
Understanding and debugging unfamiliar software repositories is one of the most time-consuming bottlenecks in modern software engineering. Traditional keyword search fails to capture semantic intent, while naive LLM code assistants split files at arbitrary line counts and hallucinate non-existent functions or line numbers.

**RepoPilot** solves this by combining compiler-grade **Abstract Syntax Tree (AST) parsing (Tree-sitter)**, **hybrid semantic + symbol retrieval (ChromaDB + `all-MiniLM-L6-v2`)**, **module dependency graph analysis (NetworkX + Mermaid.js)**, and **fast LLM inference (Groq `llama-3.3-70b-versatile`)** inside a 3-pane React workspace. Users can ingest any public GitHub repository, explore its file tree and auto-generated architecture diagram, ask streaming Q&A questions with clickable `[file_path:start_line-end_line]` citations, and paste stack traces to receive root-cause explanations and unified diff patches.

---

## 2. Problem Statement & Objectives
- **Problem:** Developers onboarding onto multi-file repositories or diagnosing production stack traces spend significant time manually tracing imports, reading unrelated boilerplate, and locating root causes across files.
- **Objectives:**
  1. Shallow-clone and filter public GitHub repositories (`git clone --depth 1`) while excluding build artifacts, lockfiles, and binaries.
  2. Parse Python, JavaScript, TypeScript, and TSX files at the AST level to preserve complete functions, classes, and exact line ranges.
  3. Construct a directed file-level import graph and render an interactive Mermaid.js architecture diagram.
  4. Provide grounded, streaming Q&A with clickable `[file:line]` citations that jump directly to highlighted lines in the Code Viewer.
  5. Parse pasted Python/JS stack traces via regex, retrieve matching AST blocks and upstream callers, and generate structured root-cause diagnoses with unified diffs.

---

## 3. Software Requirements Specification (SRS)

### 3.1 Functional Requirements
- **FR1 (Repository Ingestion):** Accept a validated public GitHub URL, clone at depth 1, filter ignored paths, chunk code, index embeddings, and persist the dependency graph.
- **FR2 (File Explorer & Safe Viewer):** Serve a sorted recursive directory tree and syntax-highlighted file contents while blocking path-traversal attempts.
- **FR3 (Architecture Visualization):** Generate and return a NetworkX import graph, detected entry points, and a `graph TD` Mermaid diagram.
- **FR4 (Hybrid RAG Q&A):** Combine ChromaDB cosine similarity with exact symbol/filename matching and 1-hop dependency neighbors, streaming answers via Server-Sent Events (SSE).
- **FR5 (Stack-Trace Debugger):** Extract frames and exception metadata from pasted tracebacks, fetch relevant AST chunks and upstream callers, and output Root Cause, Affected Execution Path, and Unified Diff.

### 3.2 Non-Functional Requirements
- **Performance:** Depth-1 cloning and persistent local ChromaDB/JSON storage ensure instant switching between indexed repositories.
- **Reliability:** Graceful handling of invalid GitHub URLs, missing API keys, binary files, and Mermaid rendering fallbacks.
- **Security:** Path-traversal protection (`is_relative_to`) on all file-read endpoints and `.env` isolation for API secrets.

---

## 4. System Architecture

```mermaid
flowchart LR
  UI["React 18 + Vite 3-Pane UI"] -->|"REST & SSE (/api/*)"| API["FastAPI Backend (main.py)"]
  API --> GIT["git_loader.py (GitPython)"]
  GIT --> AST["ast_chunker.py (Tree-sitter)"]
  AST --> VEC["vector_store.py (ChromaDB + MiniLM)"]
  AST --> GRAPH["graph_builder.py (NetworkX + Mermaid)"]
  API --> LLM["llm_engine.py (Groq Llama 3.3 70B)"]
  VEC --> LLM
  GRAPH --> LLM
```

---

## 5. Data Flow Diagrams (DFD)

### 5.1 DFD Level 0 (Context Diagram)
```mermaid
flowchart LR
  Dev["Developer / User"] -->|"GitHub URL, Questions, Stack Trace"| RP["RepoPilot System"]
  RP -->|"File Tree, Mermaid Diagram, Streaming Cited Answers, Diff Patch"| Dev
  GH["GitHub Public Repos"] -->|"Shallow Clone (depth=1)"| RP
  RP <-->|"Prompts & Streamed Tokens"| GROQ["Groq LLM API"]
```

### 5.2 DFD Level 1 (Detailed Pipeline)
```mermaid
flowchart TD
  U["User"] -->|"1. POST /api/ingest"| P1["1.0 Clone & Filter (git_loader)"]
  P1 -->|"Source Files"| P2["2.0 AST & Fallback Chunker (ast_chunker)"]
  P2 -->|"CodeChunks"| DS1[("ChromaDB Vector Store")]
  P2 -->|"File Imports"| P3["3.0 Dependency Graph Builder (graph_builder)"]
  P3 -->|"Graph JSON + Mermaid"| DS2[("graphs/{repo_id}.json")]
  U -->|"2. POST /api/chat"| P4["4.0 Hybrid Search + 1-Hop Context"]
  DS1 --> P4
  DS2 --> P4
  P4 -->|"Grounded Prompt"| P5["5.0 Groq SSE Streamer"]
  P5 -->|"Tokens + [file:line] Citations"| U
  U -->|"3. POST /api/debug"| P6["6.0 Traceback Parser & Upstream Caller Lookup"]
  DS1 --> P6
  DS2 --> P6
  P6 -->|"Root Cause + Unified Diff"| U
```

---

## 6. Entity-Relationship / Data Schema Diagram

```mermaid
erDiagram
  REPOSITORY ||--o{ CODE_CHUNK : contains
  REPOSITORY ||--|| ARCHITECTURE_GRAPH : has
  ARCHITECTURE_GRAPH ||--o{ GRAPH_NODE : includes
  ARCHITECTURE_GRAPH ||--o{ GRAPH_EDGE : connects

  REPOSITORY {
    string repo_id PK
    string repo_name
    string repo_url
    int total_files
    int total_chunks
  }
  CODE_CHUNK {
    string chunk_id PK
    string repo_id FK
    string file_path
    string symbol_name
    string symbol_type
    string language
    int start_line
    int end_line
  }
  GRAPH_NODE {
    string id PK
    string label
    int in_degree
    int out_degree
    bool is_entry_point
  }
  GRAPH_EDGE {
    string source FK
    string target FK
  }
```

---

## 7. Implementation & Verification Results

### 7.1 Backend Test Suite (`pytest backend/tests -v`)
- **Total Tests Executed:** 23
- **Result:** **23/23 PASSED**
  - `test_step1_setup.py` (5 tests): Library imports, storage directory creation, settings, URL validation, Pydantic schemas.
  - `test_git_loader.py` (4 tests): URL parsing, language detection, directory/file filtering, path-traversal blocking, live clone of `octocat/Hello-World`.
  - `test_ast_chunker.py` (3 tests): Python AST extraction, TSX/arrow-function extraction, README sliding-window fallback.
  - `test_vector_store.py` (1 test): ChromaDB indexing, semantic search, exact symbol boost, file lookup, cleanup.
  - `test_graph_builder.py` (1 test): Import resolution, NetworkX DiGraph persistence, 1-hop neighbors/callers, Mermaid diagram output.
  - `test_llm_engine.py` (4 tests): Python & JS traceback regex parsing, repo file matching, section & diff extraction.
  - `test_day1_api.py` (2 tests): `/health` and end-to-end ingestion/browsing of `pallets/markupsafe`.
  - `test_day2_api.py` (1 test): `/api/architecture`, `/api/chat` SSE citations, and `/api/debug` error handling.
  - `test_day4_integration.py` (2 tests): Multi-repo pre-caching (`pallets/markupsafe`, `expressjs/cors`, `karpathy/micrograd`) and 4xx edge-case validation.

### 7.2 Frontend Production Build (`npm run build`)
- Vite 6 + React 18 + Tailwind CSS v4 compiled all components (`RepoInputBar`, `FileTree`, `ArchitectureView`, `CodeViewer`, `ChatDebuggerPanel`, `App`) with **0 errors**.

---

## 8. Conclusion & Future Scope
RepoPilot demonstrates how compiler AST analysis, graph-based dependency context, and vector retrieval eliminate the blind spots of naive code chatbots. Future enhancements include multi-language Tree-sitter grammars (Java, Go, C++), GitHub OAuth for private repositories, and one-click PR creation for generated diff patches.
