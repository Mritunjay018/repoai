# RepoPilot — AI-Powered Repository Understanding & Debugging Assistant

RepoPilot ingests any public GitHub repository, parses source code into semantic Abstract Syntax Tree (AST) chunks with Tree-sitter, builds a module dependency graph with NetworkX + Mermaid.js, indexes embeddings in ChromaDB (`all-MiniLM-L6-v2`), and provides streaming Q&A with clickable `[file:line]` citations plus a Stack-Trace Root-Cause Debugger powered by Groq (`llama-3.3-70b-versatile`).

## Quick Start

### 1. Add Your Groq API Key
Open `backend/.env` and set your free API key from [console.groq.com](https://console.groq.com):
```env
GROQ_API_KEY=gsk_your_key_here
```

### 2. Start the Backend (Terminal 1)
```powershell
& ".\backend\.venv\Scripts\uvicorn.exe" backend.main:app --reload --port 8000
```
API docs will be available at `http://localhost:8000/docs`.

### 3. Start the Frontend (Terminal 2)
```powershell
Set-Location frontend
npm run dev
```
Open `http://localhost:5173` in your browser.

## Pre-Cached Demo Repositories
Three repositories are already indexed in `backend/storage/` for instant offline/viva demonstration:
- `pallets/markupsafe` (Python backend library)
- `expressjs/cors` (JavaScript/Node middleware)
- `karpathy/micrograd` (Python AI/ML autograd engine)

## Running Tests
```powershell
& ".\backend\.venv\Scripts\pytest.exe" backend\tests -v
```
