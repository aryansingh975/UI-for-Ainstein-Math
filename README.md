# Ainstein Math

Ainstein Math is an interactive, step-by-step Socratic math tutor built around deterministic **Solution DAGs**, **SymPy symbolic math verification**, and **LLM-phrased conversational feedback**.

Students solve Class 8 and Class 10 NCERT math problems one step at a time: each input is checked deterministically by the `navigator` engine (`normalizer` + `sympy/` + `text_ranker` + `path_validator`, with `jev_matcher` fallback), then turned into encouraging Socratic feedback by the `tutor` dialogue layer without ever letting an LLM fabricate mathematical truth or leak uncompleted answers.

---

## Project Structure

```text
.
├── backend/                  FastAPI application, Navigator DAG engine & Tutor orchestrator
│   ├── app/
│   │   ├── navigator/        DAG loader, normalizer, SymPy + plugins, text ranker, JEV & path validator
│   │   ├── tutor/            Single-step reactive tutor, OpenRouter client & responder
│   │   └── web/              FastAPI app & /api/v1 endpoints (problems, sessions)
│   ├── tests/                Integration, API & graph invariant tests
│   └── pyproject.toml        Python dependencies managed via uv
├── frontend/                 React + Vite web UI with KaTeX math rendering
├── database/                 Problem catalog & source curriculum materials
│   ├── class8_NCERT/         Class 8 solution DAGs (graph.json, graph.svg, notes)
│   ├── class10_NCERT/        Class 10 solution DAGs (graph.json, graph.svg, notes)
│   └── books/                Source NCERT PDFs & reference materials
├── .env                      Local environment configuration (gitignored; OPENROUTER_API_KEY)
├── .gitignore
├── LICENSE
└── README.md
```

---

## Architecture Overview

Every tutoring turn runs a clean 3-stage loop:

1. **Web (`backend/app/web`):** Receives one student step via `POST /api/v1/sessions/{session_id}/step`.
2. **Navigator (`backend/app/navigator`):** Runs syntax & SymPy arithmetic/unit checks (`WRONG_CLAIM`, `UNIT_ISSUE`), node matching (Exact → SymPy/plugins → guarded Text Ranker → reachable-node `jev_matcher`), partial-step tracking (`WORKING`), and DAG reachability/step-jump checks (`ADVANCED`, `STEP_JUMP`, `INVALID_PATH`, `IRRELEVANT_TRUE`, `CONCLUSION_REACHED`, `NO_MATCH`).
3. **Tutor (`backend/app/tutor`):** Updates session `fail_streak` (auto-revealing the next step at `fail_streak == 3`), `trail`, and `completed`, then calls `tutor/responder.py` (OpenRouter LLM with deterministic template fallback and an uncompleted-answer leak guard) to craft the student-facing response.

---

## Requirements

- **Python** `>= 3.12` and [**`uv`**](https://docs.astral.sh/uv/)
- **Node.js** `>= 18` and **`npm`**
- Optional: `OPENROUTER_API_KEY` in `.env` for live LLM feedback phrasing (falls back cleanly to deterministic Socratic templates when omitted)

---

## Running Locally

### 1. Configure Environment (`.env`)

Create `.env` in the repository root if needed:

```dotenv
OPENROUTER_API_KEY=your-openrouter-api-key
```

### 2. Start the Backend (FastAPI)

```bash
cd backend
uv sync
uv run uvicorn app.web.main:app --reload --port 8000
```

API docs (Swagger UI) will be available at <http://127.0.0.1:8000/docs>.

### 3. Start the Frontend (Vite + React)

In a separate terminal:

```bash
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173> in your browser.

---

## Running Tests & Navigator CLI

Run the full backend + navigator test suite:

```bash
cd backend
uv run pytest -v
```

Try the standalone interactive terminal Navigator on a single graph:

```bash
cd backend
uv run python -m app.navigator.cli ../database/class8_NCERT/chapter-7/ratio-proportion/g08-hegp107-ex001/graph.json
```

---

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.
