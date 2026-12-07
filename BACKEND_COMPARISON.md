# Backend Comparison: `aryans-work` vs. `origin/backend_v1`

A detailed side-by-side comparison of **Aryan's Backend (`aryans-work`)** and **Saikat's Refactored Backend (`origin/backend_v1`, commit `74521c5`)**.

---

## 1. Core Architecture & Separation of Concerns

| Layer | `aryans-work` (Current Backend) | `origin/backend_v1` (`74521c5`) |
| :--- | :--- | :--- |
| **Package Layout** | `api/v1/`, `engine/` (14 modules), `navigator/`, `schemas/`, `services/` | Strict 3 packages: **`web/`** (HTTP + logging), **`tutor/`** (session + LLM dialogue), **`navigator/`** (all math, text, AI matching & DAG) |
| **Control Flow** | Dual engines: `sessions.py` branches into either `guided.py` (1,459 lines) or `tutor_engine.py` (1,207 lines), bridged to `navigator/` | Single unified funnel: `web/` $\rightarrow$ `tutor.handle_turn()` $\rightarrow$ `Navigator.process_input()` |
| **Entrypoint & Graphs** | `app.main:app` reading `solution_graph/` (`class8_NCERT/`, `class10_NCERT/`) | `app.web.main:app` reading `database/` |
| **Why It Matters** | Supports specialized flows (`guided`, `concept_choice` plans, multi-step), though with overlapping matchers across two engines | Cleanly isolates HTTP, dialogue phrasing, and deterministic verification into independent layers |

---

## 2. Math, SymPy & Text Matching Pipeline

| Component | `aryans-work` (Current Backend) | `origin/backend_v1` (`74521c5`) |
| :--- | :--- | :--- |
| **Input Normalization** | Normalizes text in `engine/normalizer.py` and separately inside `navigator/normalizer.py` | Single `navigator/normalizer.py` splits `raw_input` once into `{"text", "tokens", "math"}` and separates pure math, pure text, and mixed inputs upfront |
| **SymPy Integration** | `claims.py` + `sympy_validator.py` sit in `engine/`, while domain solvers (`linear_pair.py`, `polynomials.py`) run inside `guided.py` | Moves SymPy **inside Navigator** (`navigator/sympy/sympy_main.py`, `sympy_generic.py`, plus `plugins/linear_pair.py` & `plugins/polynomials.py`) |
| **Variable & Unit Handling** | Standard symbols (`x`, `y`) unless mapped in guided plugins; unit checks in `guided.py` | Adds **`letters` custom variable binding** (accepts `3p + q = 12` for `3x + y = 12`) and unified **`UNIT_ISSUE`** checks across problems |
| **Text Similarity & Typos** | `navigator_bridge.py` wraps `ranker.score_node` (Exact $\rightarrow$ Token Set $\rightarrow$ Weighted Jaccard $\ge 0.70$) with `allow_subset` number guards on `extraction` nodes | `text_ranker.py` + `text_scorer.py` adds **Dice typo scoring** (forgiving minor typos) and **per-node partial-clause tracking** (`have[node_id]` $\rightarrow$ `WORKING`) |

---

## 3. Role of AI / LLMs (Qwen 3.5 & JEV)

| AI Role | `aryans-work` (Current Backend) | `origin/backend_v1` (`74521c5`) |
| :--- | :--- | :--- |
| **Node Matching Fallback** | `llm_verifier.py` calls **`qwen/qwen3.5-flash-02-23`** (OpenRouter) on `given`, `goal`, and `step` nodes when deterministic checks miss | `navigator/jev_matcher.py` also calls **`qwen/qwen3.5-flash-02-23`** (OpenRouter), scoped strictly to **forward-reachable valid nodes** from `current_node` so AI cannot match unreachable steps |
| **Method Detection (JEV)** | **3-Tier Method Waterfall (`method_resolver.py`)**: Navigator step/method nodes $\rightarrow$ **Local JEV** (`method_classifier.py`) $\rightarrow$ **Global JEV** (`typesafe/jev-router`) | **Removed**: No `/api/v1/jev/classify`, no `method_classifier.py`, no `typesafe/jev-router`, and `use_jev = False` |
| **Tutor Chat Replies** | Deterministic feedback templates in `sessions.py` + `graph.json` (`plan_llm.py` used in guided mode only) | **`tutor/responder.py` calls OpenRouter (`qwen/qwen3.5-flash-02-23`) on every turn** to craft conversational `feedback_message`, `hint`, and `next_prompt` (with an anti-leak guard and template fallback) |

---

## 4. Pedagogical Features & Student Experience

| Behavior | `aryans-work` (Current Backend) | `origin/backend_v1` (`74521c5`) |
| :--- | :--- | :--- |
| **Guided Mode & Plans** | Full `guided.py` + `concept_choice.py` + `plan_questions` ("explain your plan first" before calculating) | Explicitly excluded (`guided = False`); walks straight through DAG nodes via Navigator |
| **Method Lock (`METHOD_LOCKED`)** | Actively catches mid-solution method switching (`find_step_in_other_methods`) and keeps the student on their chosen method | Removed `rank_methods`, `begin_method`, and `METHOD_LOCKED` enforcement |
| **Multi-Step Input** | `check_compound_steps` splits `"mother = 5x, then x + 6 and 5x + 6"` into **`MULTI_STEP_ACCEPT`** | Assumes 1 step per turn only (no compound clause splitting) |
| **Domain Misconceptions** | Explicit detectors (`detect_misconception`) for reversed ratios (`4:3` vs `3:4`), depreciation addition, missing `/100`, reversed `CP - SP` | Relies on generic SymPy falsity (`WRONG_CLAIM`), `UNIT_ISSUE`, and LLM feedback phrasing |
| **Stuck Student Handling** | Cycles through `node.hints` via `fail_streak` without revealing the answer | **Auto-reveals** the current node's answer at **`fail_streak == 3` (`STEP_REVEALED`)** and advances the session forward |
| **Partial Extractions** | `navigator_bridge.py` (`allow_subset`) + `PARTIAL_EXTRACTION` handles incremental givens (`"21000"` then `"5% for 1 year"`) | `have[node_id]` (`WORKING`) in `navigator/session.py` + `partial_inputs` in `tutor.py` combines partial turns until complete |

---

## 5. Test Coverage & Repository Footprint

| Metric | `aryans-work` (Current Backend) | `origin/backend_v1` (`74521c5`) |
| :--- | :--- | :--- |
| **Test Suites** | **20 test files (~582 passing tests)** across all Class 8 & Class 10 NCERT chapters, misconceptions, extraction, JEV, and Navigator | **4 test files** (`test_api.py`, `test_graph_loader.py`, `test_navigator.py`, `test_simple_tutor_v1.py`) — chapter regression and guided/JEV suites were deleted |
| **Repo Folders** | Preserves `archive/`, `mockups/`, `resource/`, `scratch/`, `ARCHITECTURE.md` | Removed `archive/`, `mockups/`, `resource/`, `scratch/` during refactor (`227 files changed`) |

---

## 6. Bottom Line: Which Is Better Where?

* **Where `origin/backend_v1` Excels (Architecture & UX Polish)**:
  * Clean 3-layer separation (`web` / `tutor` / `navigator`).
  * Unified SymPy inside Navigator (`letters` custom variables, `UNIT_ISSUE`, Dice typo tolerance, partial `WORKING` clauses).
  * Forward-reachable node scoping in `jev_matcher.py`.
  * Natural conversational LLM Socratic replies (`responder.py`) + `fail_streak == 3` auto-reveal (`STEP_REVEALED`).

* **Where `aryans-work` Excels (Pedagogical Completeness & Verification Depth)**:
  * Full Class 8 & Class 10 NCERT coverage verified by **582 passing tests**.
  * Local + Global JEV method identification waterfall (`method_resolver.py`) + mid-way `METHOD_LOCKED` enforcement.
  * Guided mode + conceptual plan explanations (`concept_choice.py` / `plan_questions`).
  * Multi-step compound input (`MULTI_STEP_ACCEPT`) and explicit mathematical misconception detectors.
