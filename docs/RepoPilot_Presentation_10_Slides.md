# RepoPilot — 10-Slide Viva Presentation Outline

---

## Slide 1: Title Slide
- **Title:** RepoPilot – AI-Powered Repository Understanding and Debugging Assistant
- **Subtitle:** 7th-Semester Major Project
- **Stack Badges:** FastAPI • Tree-sitter • ChromaDB • NetworkX • Groq Llama 3.3 • React 18
- **Speaker Note:** Introduce RepoPilot as a structure-aware AI developer assistant that reads, maps, explains, and debugs any public GitHub repository.

---

## Slide 2: Problem Statement
- Developers waste hours navigating unfamiliar multi-file codebases.
- Keyword search (`Ctrl+F`) misses semantic intent ("where is auth handled?").
- Naive AI wrappers chop files into arbitrary line chunks, breaking functions in half and hallucinating line numbers.
- **Speaker Note:** Emphasize *why* naive RAG fails on source code and why RepoPilot uses ASTs and dependency graphs instead.

---

## Slide 3: Objectives & Scope
- Instant ingestion of any public GitHub URL (`git clone --depth 1`).
- Semantic AST chunking (Python, JS, TS, TSX) with exact `start_line`–`end_line` tracking.
- Auto-generated Mermaid.js dependency architecture diagram.
- Streaming Q&A with clickable `[file:line]` citations + Stack-Trace Debugger with unified diff patches.

---

## Slide 4: Tech Stack Overview
- **Backend:** Python 3.13, FastAPI, Uvicorn (SSE streaming), GitPython.
- **Code Intelligence:** Tree-sitter (AST), NetworkX (Import Graph), Sentence Transformers (`all-MiniLM-L6-v2`), ChromaDB.
- **LLM Inference:** Groq SDK (`llama-3.3-70b-versatile`).
- **Frontend:** React 18, Vite, Tailwind CSS, Mermaid.js, React Syntax Highlighter.

---

## Slide 5: System Architecture
- Show the 6-block pipeline:
  1. `git_loader.py` → Clones & filters junk.
  2. `ast_chunker.py` → Extracts functions, classes, imports, line numbers.
  3. `vector_store.py` → Stores embeddings + hybrid search.
  4. `graph_builder.py` → Builds NetworkX DiGraph + Mermaid `graph TD`.
  5. `llm_engine.py` → Grounded Groq streaming Q&A + Stack-Trace Debugger.
  6. React 3-Pane UI → Explorer/Diagram | Code Viewer | Chat & Debugger.

---

## Slide 6: AST Parsing & Hybrid Search (Core Innovation 1)
- Why Tree-sitter? Extracts complete syntax nodes (`function_definition`, `class_definition`, `arrow_function`) with exact line boundaries.
- Why Hybrid Search? Combines **ChromaDB cosine similarity** (meaning) with **exact symbol & filename boosting** (precision).
- Fallback: Overlapping 60-line windows for `README.md`, `package.json`, `requirements.txt`.

---

## Slide 7: Dependency Graph & Stack-Trace Debugger (Core Innovation 2)
- **Q&A Context Expansion:** Top-$k$ chunks + **1-hop imported neighbors** from NetworkX.
- **Stack-Trace Debugger:** Regex parser extracts file, line, function, and exception → fetches exact AST block + **upstream callers** → outputs **Root Cause**, **Affected Execution Path**, and **Unified Diff**.

---

## Slide 8: 3-Pane Frontend Workspace (Live Demo Walkthrough)
- **Top Bar:** GitHub URL ingestion + cached repo switcher.
- **Left Pane:** Collapsible `FileTree` + interactive `ArchitectureView` (Mermaid).
- **Center Pane:** `CodeViewer` with auto-scroll and line-range highlighting.
- **Right Pane:** `ChatDebuggerPanel` with clickable `[file:line]` citation pills.

---

## Slide 9: Testing & Verification Results
- **Backend:** **23/23 automated `pytest` tests passed** covering setup, git cloning, AST parsing, ChromaDB hybrid search, NetworkX graphs, traceback regex, and all FastAPI endpoints.
- **Frontend:** Vite production build (`npm run build`) succeeded with 0 errors.
- **Pre-Cached Demo Repos:** `pallets/markupsafe`, `expressjs/cors`, `karpathy/micrograd`.

---

## Slide 10: Conclusion, Impact & Viva Q&A Prep
- **Impact:** Cuts developer onboarding and debugging time while guaranteeing verifiable `[file:line]` citations.
- **Likely Viva Questions & Answers:**
  1. *Why Tree-sitter instead of splitting every N characters?* → Preserves whole functions/classes and exact line numbers so citations never break.
  2. *Why NetworkX + ChromaDB together?* → ChromaDB finds semantically similar code; NetworkX adds structural context (imports for Q&A, callers for debugging).
  3. *How do you prevent path-traversal security issues?* → `read_repo_file` resolves paths and enforces `target.is_relative_to(repo_root)`.
