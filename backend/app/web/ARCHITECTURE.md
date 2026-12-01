# Web Module Architecture

## Overview

Simple **Web Module** acting as a **pure HTTP transport & logging layer** around `tutor/` and `navigator/`:

1. **Receive HTTP Request:** FastAPI routes in `web/api/v1/` validate JSON payloads using Pydantic schemas (`schemas.py`).
2. **Delegate Logic:** Problem queries read cached DAG metadata from `navigator/`; session turns delegate straight to `tutor/` (`new_session()`, `handle_turn()`).
3. **Log & Respond:** Persist turn telemetry via `session_logger.py` and serialize the typed response DTO back to the frontend.

**Things explicitly excluded from this version (to keep things simple):**
- No math, SymPy, LLM, or DAG logic inside `web/`.
- No legacy `/api/v1/jev/classify`, `/method` lock, or `/plan` endpoints (`use_jev = False`, `guided = False`).
- No database server — active sessions stay in memory (`_SESSIONS`) and replay logs write to `backend/logs/`.

---

## Workflow

```mermaid
flowchart TD
    FE["Frontend (React / Vite)"] -->|"GET /api/v1/problems*"| PROB["web/api/v1/problems.py\nget_all_problems / get_problem_details"]
    FE -->|"POST /api/v1/sessions/*"| SESS["web/api/v1/sessions.py\nstart_session / check_step / reset_session"]

    PROB -->|"list_problems() / get_graph()"| NAV["navigator/ (DAG Cache)"]
    SESS -->|"new_session() / handle_turn()"| TUTOR["tutor/tutor.py"]
    SESS -->|"init_session_log() / log_turn()"| LOG["web/session_logger.py\nbackend/logs/"]

    NAV --> PROB
    TUTOR --> SESS
    SESS -->|"SessionStartResponse / StepResponse"| FE
```

## Classes: Pydantic DTOs (`schemas.py`)
```python
class ProblemSummary(BaseModel):
    problem_uuid: str
    navigation_label: str
    problem_text: str
    chapter: str
    topic: str
    grade: str

class SessionStartRequest(BaseModel):
    problem_id: str

class StepRequest(BaseModel):
    student_input: str
```

## Input & Output of `main.py`, `problems.py`, `sessions.py`, and `session_logger.py`

### `web/main.py`
Creates the FastAPI ASGI app, preloads all DAGs (`load_all_graphs()`) on startup, enables CORS, mounts `api_v1_router` under `/api/v1`, and serves the built React SPA (`frontend/dist/index.html`) at `/`.

- **Health Endpoint:** `GET /test/api` → `{"message": "Testing FastAPI by my own"}`.

### `web/api/v1/problems.py`
Reads problem metadata from `navigator` without exposing step answers or raw graph files.

- **Input (`GET /api/v1/problems`):** None (`get_all_problems()`).
- **Output (`List[ProblemSummary]`):**
```json
[
  {
    "problem_uuid": "str",
    "navigation_label": "str",
    "problem_text": "str",
    "chapter": "str",
    "topic": "str",
    "grade": "str"
  }
]
```

- **Input (`GET /api/v1/problems/{problem_id}`):** `problem_id: str` (`get_problem_details()`).
- **Output:**
```json
{
  "problem_id": "str",
  "title": "str",
  "problem_text": "str",
  "description": "str",
  "context": "Dict[str, Any]",
  "initial_prompt": "str",
  "extraction_optional": "bool"
}
```
- Raises `404` if `problem_id` is not found in `navigator`.

### `web/api/v1/sessions.py`
In `sessions.py`, `start_session()` (`POST /api/v1/sessions/start`) and `reset_session()` (`POST /api/v1/sessions/{session_id}/reset`) call `tutor.new_session()`, store the `TutorSession` in `_SESSIONS[session_id]`, and open a session log via `session_logger.init_session_log()`.

- **Input (`start_session` / `reset_session`):** `SessionStartRequest` (`{"problem_id": "str"}`) or `session_id: str`.
- **Output (`SessionStartResponse`):**
```json
{
  "session_id": "str",
  "problem_id": "str",
  "problem_title": "str",
  "problem_text": "str",
  "active_node_id": "Optional[str]",
  "active_label": "Optional[str]",
  "prompt": "Optional[str]",
  "hints": ["str"],
  "completed": false,
  "chapter": "Optional[str]",
  "topic": "Optional[str]",
  "grade": "Optional[int]",
  "is_beginning": true,
  "use_jev": false,
  "guided": false,
  "trail": [],
  "history": []
}
```

Then `check_step()` (`POST /api/v1/sessions/{session_id}/step`) calls `tutor.handle_turn(req.student_input, session)`, logs the turn via `session_logger.log_turn()`, and returns `StepResponse`:

- **Input (`check_step`):** `session_id: str` + `StepRequest` (`{"student_input": "str"}`).
- **Output (`StepResponse`):**
```json
{
  "verdict": "str",
  "parsed_input": "str",
  "active_node_id": "Optional[str]",
  "active_label": "Optional[str]",
  "next_prompt": "Optional[str]",
  "feedback_message": "Optional[str]",
  "hint": "Optional[str]",
  "explanation": "Optional[str]",
  "approach_only": false,
  "completed": false,
  "fail_streak": 0,
  "claim": "Optional[Dict[str, Any]]",
  "trail": [{"nodeId": "str", "input": "str"}],
  "history": ["Dict[str, Any]"],
  "conclusion_prompt": "Optional[str]",
  "conclusion_description": "Optional[str]",
  "next_is_conclusion": false,
  "method_id": null,
  "method_label": null,
  "jev": null,
  "choice": null
}
```
- Returns `404` if `session_id` is missing/expired, and `400` if `session.completed` is already `True`.

### `web/session_logger.py`
Thread-safe replay logger (`_file_lock`) called by `sessions.py`.

- **Inputs:** `session_id`, `problem_meta` (`init_session_log()`), and `turn_record`, `completed`, `problem_id` (`log_turn()`).
- **Outputs (on disk under `backend/logs/`):** Writes `sessions/{session_id}.json`, appends every turn to `all_turns.jsonl`, and appends non-correct turns to `errors.jsonl`.
