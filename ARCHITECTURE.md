# AInstein Socratic Math Tutor — Student Input Pipeline Architecture

This document traces the complete end-to-end pipeline of a student's input from opening a problem in the UI to verification, Socratic feedback, and problem completion.

---

## Whole End-to-End Pipeline

```mermaid
flowchart TD
    S0["0. Load Problem: CurriculumHubView / ProblemRoadmapPanel"] --> S1["tutorApi.js: POST /sessions/start -> sessions.py & graph_loader.py"]
    S1 --> S2["LiveSolutionNotebook.jsx renders Question, Given/To Find & Active Prompt"]

    S2 --> I1["1. Student Submits Input -> App.jsx (handleCheckStep) -> POST /sessions/{id}/step"]
    I1 --> API["2. sessions.py (check_step) loads Session + SolutionGraph & logs turn"]

    API -->|graph_meta.guided == true| GM["3A. Guided Mode: guided.py (guided_step)"]
    GM --> GM1["SymPy / Exact / Concept Plan LLM + check_dag_step_jump"]
    GM1 --> SM

    API -->|Standard Free-Form Mode| P1["3B. tutor_engine.py (process_step)"]
    P1 --> PS["Parse & Sanity: normalizer.py + claims.py + evaluator.py"]
    PS -->|False arithmetic / Trap / Off-topic| ERR1["Verdict: WRONG_CLAIM / MISCONCEPTION / GARBAGE"]

    PS -->|Valid structure| CHK{"Active Phase?"}

    CHK -->|Given / To Find pending| EXT["Extraction Pipeline (_match_extraction_node)"]
    EXT --> E1["match_node (Exact / Math) -> mid-extraction partial? -> navigator_bridge.py (Jaccard >= 0.70)"]
    E1 -->|Matched| ACC["ACCEPT -> Next Node"]
    E1 -->|Calculation jumped early| ERQ["EXTRACTION_REQUIRED"]
    E1 -->|No deterministic match| E2["Qwen 3.5 Fallback (llm_verifier.py via OpenRouter)"]
    E2 -->|Verified| ACC
    E2 -->|Bare partial number/ratio| PART["PARTIAL_EXTRACTION"]

    CHK -->|Calculation / Conclusion| STP["Step & Conclusion Pipeline"]
    STP --> T1["match_node / SymPy -> find_global_step_match -> navigator_bridge.py (Jaccard >= 0.70)"]
    T1 -->|Wrong method mid-way| MLK["METHOD_LOCKED"]
    T1 -->|No match| T2["Qwen 3.5 Fallback (llm_verifier.py via OpenRouter)"]
    T1 -->|Matched Step/Conclusion| DAG
    T2 -->|Verified Step| DAG["DAG Enforcer: check_dag_step_jump (navigator/graph_loader.py paths)"]

    DAG -->|Prerequisites missing| JMP["Verdict: STEP_JUMP (no method locked)"]
    DAG -->|Valid order| LOCK["Auto-lock method_id from Node -> ACCEPT / CONCLUSION_RIGHT"]

    T2 -->|No step match & method_id is None| MW["Method Identification Waterfall (method_resolver.py — Method Only)"]
    MW --> MW1["Tier 1: Navigator Method Nodes (Exact / Jaccard >= 0.70)"]
    MW1 -->|No match| MW2["Tier 2: Local JEV (method_classifier.py)"]
    MW2 -->|Uncertain| MW3["Tier 3: Global JEV API (OpenRouter: typesafe/jev-router)"]
    MW1 -->|Matched| AP["ACCEPT (approach_only=True) -> Prompts Step 1"]
    MW2 -->|Selected| AP
    MW3 -->|Selected| AP
    MW3 -->|All uncertain| UNP["UNPARSED -> Socratic prompt asking method/step"]

    ACC --> SM["4. state_machine.py (apply_result): Updates trail, method_id, current_node_id, completed"]
    LOCK --> SM
    AP --> SM
    PART --> SM
    ERR1 --> SM
    ERQ --> SM
    MLK --> SM
    JMP --> SM
    UNP --> SM

    SM --> UI["5. sessions.py (StepResponse) -> App.jsx (mergeStep)"]
    UI -->|Accepted / Partial| NB["Written to Notebook + Advances ProblemRoadmapPanel + Next Prompt"]
    UI -->|Error / STEP_JUMP| DR["Red Crossed-Out Draft + Socratic Clue in Chat"]
    UI -->|completed == true| VIC["6. VictoryCelebrationView.jsx (Problem Solved)"]
```

---

## Step-by-Step Pipeline & Responsible Files

### 1. Frontend Input Capture & Dispatch
* **`frontend/src/components/LiveSolutionNotebook.jsx`**  
  Captures the student's text/math input from the notebook input dock and calls `onCheckStep` on Enter or **Write** click.
* **`frontend/src/App.jsx` (`handleCheckStep`)**  
  Routes every input straight to the backend tutor engine (never blocks upfront on method selection). Multi-line inputs are sent sequentially and stop immediately on `STEP_JUMP` or errors.
* **`frontend/src/api/tutorApi.js` (`submitTutorStep`)**  
  Sends `POST /api/v1/sessions/{session_id}/step` with `{ student_input }` to FastAPI.

---

### 2. Backend API Entry & Mode Routing
* **`backend/app/api/v1/sessions.py` (`check_step`)**  
  Looks up the active `(Session, SolutionGraph)`, logs turns via `app/services/session_logger.py`, and routes to either **Guided Mode** (`guided_step`) or **Standard Mode** (`process_step` + `apply_result`). Returns `StepResponse` with verdict, next prompt, hint, trail, and history.
* **`backend/app/graph_loader.py`**  
  Recursively loads all `graph.json` DAGs from `solution_graph/` (`class8_NCERT/` and `class10_NCERT/`).

---

### 3. Guided Mode Path *(when `graph_meta.guided` is `true`)*
* **`backend/app/engine/guided.py` (`guided_step`)**  
  Walks the student one question node at a time using SymPy (`sympy_validator.py`), exact matching (`matcher.py`), and `check_dag_step_jump` to flag skipped steps.
* **`backend/app/engine/concept_choice.py` & `backend/app/engine/plan_llm.py`**  
  Evaluates conceptual plan explanations at `choice` nodes before unlocking step-by-step or free solving.

---

### 4. Standard / Free-Form Evaluation Pipeline (`backend/app/engine/tutor_engine.py`)
`process_step()` evaluates every input in the following order:

1. **Parsing, Arithmetic & Trap Detection**
   * **`normalizer.py`, `claims.py`, `evaluator.py`**: Normalizes Unicode math (`×`, `÷`, `²`, `−`), extracts numbers/ratios/fractions, and immediately catches false equations/arithmetic (`WRONG_CLAIM`).
   * **`detect_misconception` / `check_compound_steps`**: Detects multi-step fast learners (`MULTI_STEP_ACCEPT`) and known traps like reversed ratios or depreciation addition (`MISCONCEPTION`).

2. **Extraction Phase (`given_extraction`, `goal_extraction`) — `_match_extraction_node`**
   * **Tier 1 (Exact & Math)**: `match_node()` checks normalized `accept` lists, numeric targets, and SymPy.
   * **Incremental Tracking**: If already mid-extraction, `check_incremental_extraction()` records partial entities (`PARTIAL_EXTRACTION`).
   * **Tier 2 (Navigator Jaccard)**: `backend/app/engine/navigator_bridge.py` (`navigator_match_node`) calls `app/navigator/ranker.py` (`score_node`) at threshold `≥ 0.70`, allowing subset numbers on extraction nodes while blocking wrong values.
   * **Jump Guard**: Blocks calculation steps entered before required extractions (`EXTRACTION_REQUIRED`).
   * **Tier 3 (Qwen 3.5 Fallback)**: If complete phrasing (`≥ 3` words) still didn't match, `backend/app/engine/llm_verifier.py` (`verify_node_with_qwen`) calls `qwen/qwen3.5-flash-02-23` via OpenRouter to verify semantic equivalence.

3. **Step & Conclusion Evaluation (SymPy + Navigator + Qwen 3.5)**
   * **Active Step & Cross-Method Guard**: Checks current node via `match_node()` (including `sympy_validator.py`) and `navigator_match_node()`. If the student switches methods mid-solution, `find_step_in_other_methods()` returns `METHOD_LOCKED`.
   * **Global Step Search (`find_global_step_match`)**: Searches all valid step nodes via:  
     `Exact Accept` $\rightarrow$ `Numeric/Expected` $\rightarrow$ `Navigator Jaccard (>= 0.70)` $\rightarrow$ `Qwen 3.5 Candidates (verify_candidates_with_qwen)`.
   * **Conclusion Detection (`detect_conclusion`)**: Evaluates final answers (`CONCLUSION_RIGHT` / `CONCLUSION_WRONG`).

4. **DAG Step-Jump Gating & Method Auto-Lock**
   * **`check_dag_step_jump` + `backend/app/navigator/graph_loader.py` (`get_all_solution_paths`)**:  
     Whenever a downstream step or conclusion matches, verifies that all mandatory prior steps in the DAG path are in `session.trail`. If any are missing (e.g., typing `6 years` right after Goal extraction), returns **`STEP_JUMP`** before locking any method.
   * If prerequisites are met and `session.method_id` was unset, the matched step node's method is automatically locked (`method_for_node`).

5. **Method Identification Waterfall *(Strictly for Method Detection — Never Grades Steps)***
   * **`backend/app/engine/method_resolver.py` (`resolve_method_waterfall`)** runs only when `session.method_id` is still `None` and no step node matched:
     1. **Tier 1 — Navigator Method Nodes**: Exact or Jaccard (`≥ 0.70`) match against `method` node `accept` phrases (`detect_method_keyword` / `navigator_resolve_nodes`).
     2. **Tier 2 — Local JEV**: `backend/app/engine/method_classifier.py` (`classify_graph`) scores approach tokens locally offline.
     3. **Tier 3 — Global JEV (API)**: Calls `typesafe/jev-router` via OpenRouter (`OPENROUTER_API_KEY`) to classify conversational intent.
     4. **Tier 4 — Socratic Prompt**: If all tiers remain uncertain, returns `UNPARSED` with a gentle Socratic question asking the student to start a step or name their method.

---

### 5. State Progression & UI Update
* **`backend/app/engine/state_machine.py` (`apply_result`)**  
  Commits accepted steps to `session.trail`, locks `session.method_id`, advances `current_node_id` via `successor_of()`, updates `fail_streak`, and sets `session.completed = True` on `CONCLUSION_RIGHT`.
* **`frontend/src/App.jsx` (`mergeStep`) & `frontend/src/components/`**  
  * `LiveSolutionNotebook.jsx`: Writes verified steps to the ruled notebook, shows red crossed-out drafts on errors/`STEP_JUMP`, and updates the Socratic chat stream.
  * `ProblemRoadmapPanel.jsx`: Updates progress along Understand $\rightarrow$ Givens $\rightarrow$ To Find $\rightarrow$ Math Steps $\rightarrow$ Conclusion.
  * `VictoryCelebrationView.jsx`: Displays the completion screen once `completed` is `true`.

---

## Environment & Safety Guards
* **`.env` (`OPENROUTER_API_KEY`)**: Shared by both **Qwen 3.5** (`llm_verifier.py`) and **Global JEV** (`method_resolver.py`).
* **Offline / Test Safety**: When `OPENROUTER_API_KEY` is absent or running under `pytest` (without override), remote LLM/Global JEV calls are skipped gracefully and evaluation falls back cleanly to deterministic SymPy, Navigator, and Local JEV.
