# RepoPilot – AI-Powered Repository Understanding and Debugging Assistant

## 1. Project Abstract
RepoPilot is an AI-powered software development assistant designed to simplify the process of understanding, exploring, and debugging large code repositories. Developers often face difficulties when working with unfamiliar GitHub repositories, especially when dealing with complex code structures, multiple files, dependencies, and large codebases. Understanding the functionality of different components and identifying bugs can consume significant time and effort.

RepoPilot solves this problem by allowing users to connect or provide a GitHub repository URL. The system analyses the repository, extracts and processes source code using Abstract Syntax Tree (AST) parsing, understands relationships between files, and creates a searchable knowledge base using AI-based techniques. Users can interact with the repository through a conversational interface to ask questions about specific functions, classes, modules, or overall project architecture with exact `file:line` citations, visualize module dependencies, and paste stack traces or errors to get root-cause explanations and unified diff patches.

---

## 2. Finalized Tech Stack & 4-Day Scope
* **Backend:** Python 3.11+, FastAPI, Uvicorn (async endpoints + Server-Sent Events streaming)
* **Code Parsing & Dependency Graph:** Tree-sitter (`tree-sitter`, `tree-sitter-python`, `tree-sitter-javascript`) + NetworkX
* **Embeddings & Vector Store:** Sentence Transformers (`all-MiniLM-L6-v2`) + ChromaDB (persistent local storage)
* **LLM Inference:** Groq SDK (`llama-3.3-70b-versatile` for reasoning/debugging, `llama-3.1-8b-instant` for fast file/module summaries)
* **Repository Ingestion:** GitPython (`git clone --depth 1`)
* **Frontend:** React 18 (Vite) + Tailwind CSS + Lucide Icons + Mermaid.js + Syntax Highlighter
* **Supported Languages (MVP):** Python (`.py`) and JavaScript/TypeScript (`.js`, `.jsx`, `.ts`, `.tsx`), plus fallback line-chunking for config/docs (`README.md`, `package.json`, `requirements.txt`).
* **Strict Scope Boundaries (4-Day Timeline):**
  * **Included:** Public GitHub URL ingestion, AST-level code chunking, hybrid semantic + symbol search, streaming Q&A with clickable `file:line` citations, Stack-Trace Debugger with diff patches, auto-generated Mermaid architecture diagram.
  * **Excluded:** User authentication/JWT, PostgreSQL/Redis/Celery setup, Docker multi-container orchestration.

---

## 3. Target Monorepo Structure
```text
repopilot/
├── projectplane.md
├── backend/
│   ├── .env                  # GROQ_API_KEY=your_key_here
│   ├── requirements.txt
│   ├── main.py               # FastAPI app, CORS, API routes
│   ├── config.py             # Storage paths, ignore rules, model configs
│   ├── models/
│   │   └── schemas.py        # Pydantic request/response models
│   ├── services/
│   │   ├── git_loader.py     # Shallow clone (depth=1), file filter, file tree & reader
│   │   ├── ast_chunker.py    # Tree-sitter function/class/import extractor with line numbers
│   │   ├── graph_builder.py  # NetworkX import graph + Mermaid architecture generator
│   │   ├── vector_store.py   # ChromaDB + all-MiniLM-L6-v2 indexing & hybrid retrieval
│   │   └── llm_engine.py     # Groq streaming Q&A + Stack-Trace Root-Cause Debugger
│   └── storage/              # Cloned repos, ChromaDB persistence, graph JSONs
└── frontend/
    ├── package.json
    ├── vite.config.js
    └── src/
        ├── App.jsx
        ├── api/
        │   └── client.js
        └── components/
            ├── RepoInputBar.jsx
            ├── FileTree.jsx
            ├── ArchitectureView.jsx
            ├── CodeViewer.jsx
            └── ChatDebuggerPanel.jsx
```

---

## 4. Antigravity Execution Rules (Zero Shortcuts)
1. **Plan Before Coding:** Before creating or modifying any files, present a step-by-step plan for the current task and ask for confirmation.
2. **No Placeholders or Stubs:** Never leave `# TODO`, dummy data, or mock functions. Every file must contain complete, runnable code.
3. **Verify Every Step:** Provide the exact terminal command (`pytest`, `curl`, or `uvicorn`) to verify each module immediately after creation.
4. **Enforce Citations:** Every RAG and Debugger prompt must instruct the LLM to cite exact `[file_path:start_line-end_line]` blocks from retrieved AST metadata.

---

## 5. Strict 4-Day Execution Roadmap

### Day 1: Backend Foundation, Git Loader, AST Parser & Vector Store
- [ ] **Task 1.1 — Project Setup & Schemas:**
  - Create `backend/requirements.txt`, `backend/config.py`, and `backend/models/schemas.py`.
  - Verify virtual environment installation and imports.
- [ ] **Task 1.2 — Repository Cloner & File Tree (`services/git_loader.py`):**
  - Implement shallow cloning (`depth=1`) from GitHub URLs into `backend/storage/repos/{repo_id}`.
  - Filter out `.git`, `node_modules`, `__pycache__`, `.venv`, binary files, images, and lockfiles.
  - Build recursive file-tree JSON builder and safe file-content reader with line numbers.
- [ ] **Task 1.3 — Tree-sitter AST Chunker (`services/ast_chunker.py`):**
  - Parse Python and JS/TS files into semantic chunks (`function_definition`, `class_definition`, `function_declaration`, `arrow_function`, `class_declaration`, and import statements).
  - Record exact `repo_id`, `file_path`, `symbol_name`, `symbol_type`, `start_line`, `end_line`, `imports`, and `code`.
  - Add sliding-window line chunker fallback for important non-AST files (`README.md`, `requirements.txt`, `package.json`).
- [ ] **Task 1.4 — Vector Indexing & Retrieval (`services/vector_store.py`):**
  - Initialize persistent ChromaDB client in `backend/storage/chroma`.
  - Embed AST chunks using `sentence-transformers/all-MiniLM-L6-v2`.
  - Implement hybrid search combining Chroma cosine similarity with exact symbol/filename matching.
- [ ] **Task 1.5 — Day 1 FastAPI Endpoints (`main.py`):**
  - Implement `POST /api/ingest`, `GET /api/repos`, `GET /api/files/{repo_id}`, and `GET /api/file-content/{repo_id}`.
  - Test end-to-end ingestion on a real public GitHub repository.

### Day 2: Dependency Graph, Streaming RAG Q&A & Stack-Trace Debugger
- [ ] **Task 2.1 — Dependency Graph & Mermaid Generator (`services/graph_builder.py`):**
  - Use NetworkX to map file-to-file import relationships extracted during AST parsing.
  - Save graph JSON to `backend/storage/graphs/{repo_id}.json`.
  - Generate a clean Mermaid.js flowchart diagram (`graph TD`) representing module dependencies and entry points.
- [ ] **Task 2.2 — Streaming Code Q&A Engine (`services/llm_engine.py`):**
  - Retrieve top-$k$ AST chunks + 1-hop imported neighbor files from the dependency graph.
  - Stream responses from Groq (`llama-3.3-70b-versatile`) via FastAPI `StreamingResponse` (SSE) with mandatory `[file_path:start_line-end_line]` citations.
- [ ] **Task 2.3 — Stack-Trace & Bug Debugger (`services/llm_engine.py`):**
  - Parse pasted stack traces/error logs using regex to extract file names, line numbers, function names, and exception types.
  - Fetch exact matching AST blocks and upstream callers from the dependency graph.
  - Output structured diagnosis: **Root Cause**, **Affected Execution Path**, and **Suggested Fix (Unified Diff)**.
- [ ] **Task 2.4 — Day 2 FastAPI Endpoints (`main.py`):**
  - Implement `GET /api/architecture/{repo_id}`, `POST /api/chat` (SSE), and `POST /api/debug`.
  - Test Q&A citations and stack-trace debugging against indexed repo.

### Day 3: 3-Pane React + Vite Frontend Workspace
- [ ] **Task 3.1 — Frontend Scaffolding:**
  - Initialize Vite React app in `frontend/`, install `tailwindcss`, `lucide-react`, `mermaid`, and `react-syntax-highlighter`.
- [ ] **Task 3.2 — Top Navigation & Ingestion Bar (`RepoInputBar.jsx`):**
  - GitHub URL input form, loading spinner/status feedback during ingestion, and dropdown switcher for already-indexed repositories.
- [ ] **Task 3.3 — Left Workspace Pane (`FileTree.jsx` & `ArchitectureView.jsx`):**
  - Collapsible repository folder/file tree that opens files in the center viewer on click.
  - Tab toggle to view the auto-generated interactive **Mermaid.js Architecture Diagram**.
- [ ] **Task 3.4 — Center Code Viewer (`CodeViewer.jsx`):**
  - Syntax-highlighted code display with line numbers.
  - Auto-scroll and highlight target line ranges (`start_line` to `end_line`) whenever a user clicks a citation pill in the chat/debugger panel.
- [ ] **Task 3.5 — Right AI Assistant Panel (`ChatDebuggerPanel.jsx`):**
  - Mode toggle between **Ask Repo (Q&A)** and **Debug Traceback**.
  - Live streaming token rendering, formatted code/diff blocks, and clickable `[file_path:start_line-end_line]` citation badges.

### Day 4: Integration Testing, Demo Caching & Final Documentation
- [ ] **Task 4.1 — Multi-Repo Stress Testing & Pre-Caching:**
  - Ingest and verify 3 diverse public GitHub repositories (1 Python backend repo, 1 React/JS frontend repo, 1 AI/ML repo).
  - Keep them persisted in `backend/storage/` so live viva demonstration works offline/instantly without network delays.
- [ ] **Task 4.2 — Edge-Case Hardening:**
  - Handle invalid GitHub URLs, oversized repositories, Mermaid rendering syntax fallback, and Groq API rate limits gracefully.
- [ ] **Task 4.3 — Final Project Report & Viva Presentation:**
  - Compile complete project documentation (Abstract, SRS, System Architecture, DFD Level 0 & Level 1, ER Diagram, Implementation Screenshots, Testing Results) and 10-slide presentation deck.