# Universal Plan Feature Implementation Guide

This document explains:
1. Why the **Plan** ("Describe your plan") feature currently works on only 6 problems.
2. How to keep and use the Plan feature even if `backend/app/engine/guided.py` is deleted.
3. How to make the Plan feature work across **all 44 existing Grade 8 & Grade 10 problems** and **any new problem added in the future** without manually writing `choice` / `concepts_required` blocks in every `graph.json`.

---

## 1. Current State Across the 44 Solution Graphs

| Category | Count | `choice` node | `concepts_required` | Current Plan Behavior |
|---|---:|---|---|---|
| Class 10 (`g10-jemh101-ex-1-1-q1`, `q2`, `g10-jemh102-ex-2-2-q1`, `q2`, `g10-jemh103-ex-3-3-q2-ii`, `g10-jemh112-ex-12-2-q6`) | 6 | Yes | Yes (`plan_formula` on `12-2-q6`, `plan_questions` on `3-3-q2-ii`) | Full plan evaluation via `concept_choice.evaluate_plan()` |
| Class 10 Probability (`g10-jemh114-ex-14-1-q7`, `q10`) | 2 | Yes | No | Guided mode without `concepts_required` |
| Grade 8 (all 32 problems) + 4 Class 10 (`10-2-q6`, `10-2-q7`, `14-1-q4`, `quad-ex001`) | 36 | No | No | Goes straight from `start` / extraction to `m1_*`, `m2_*`, …; never asks for a plan |

**Why it only works on 6 problems today:**
`backend/app/engine/concept_choice.py` relies on a hand-authored `"type": "choice"` node containing `concepts_required`, `keywords`, `needs_any`, `hints`, `misconceptions`, `concept_hints`, and `path_signals`. None of the 32 Grade 8 graphs (and 6 of the Class 10 graphs) have those fields.

---

## 2. Keeping the Plan Feature Without `guided.py`

The Plan evaluator is already decoupled from `guided.py`:

- **Plan engine (keep):**
  - `backend/app/engine/concept_choice.py` (`evaluate_plan`, `ChoiceOutcome`, `PlanProgress`) — imports only `pydantic`, `rapidfuzz`, and `app.schemas.graph.Node` (zero dependency on `guided.py`).
  - `backend/app/engine/plan_llm.py` (`check_plan`, `says`, `enabled`, `hints_enabled`) — optional Ollama/Qwen semantic checker and quote verifier.
  - `backend/app/engine/state_machine.py` (`plan_progress`, `scaffold_index`, `free_solving` fields on `Session`).
  - `backend/app/api/v1/sessions.py` (lines `141-147`, `179-180`, `272`) and `backend/app/schemas/session.py` (`choice` field) — already format `verdict="PLAN_FEEDBACK"`, `concept_hint`, `next_question`, `feedback_message = plan["message"]`, and `choice=plan`.

- **What to move out before deleting `guided.py`:**
  1. Move `_plan_step()` (`guided.py` lines `1193-1227`) into `concept_choice.py` or a small dedicated module (e.g. `backend/app/engine/plan_runner.py`).
  2. *(Optional)* If you still want the `"I don't know"` question ladder on Chapter 3 pair problems (`g10-jemh103-ex-3-3-q2-ii`), also move `_plan_questions()` (`guided.py` lines `1230-1306`).
  3. Remove `guided.py` imports from:
     - `backend/app/api/v1/sessions.py` (`is_guided`, `guided_step`, `first_question`).
     - `backend/app/engine/tutor_engine.py` line `510` (`from app.engine.guided import _check` inside `check_dag_step_jump`).

---

## 3. Making the Plan Feature Work on All Existing & Future Problems

### Core Insight
Every `graph.json` — including Grade 8 graphs like `solution_graph/class8_NCERT/chapter-7/ratio-proportion/g08-hegp107-ex001/graph.json` — **already contains the plan** inside its `method` and `step` nodes:
- `m1_simplify`: `"Method 1: Simplification (HCF)"` — `description` + `accept` keywords (`["simplif", "hcf", ...]`)
  - `m1_s1`: `"Find HCF of 72 and 96"` (`prompt`, `hints`)
  - `m1_s2`: `"Divide both terms by HCF"`
  - `m1_s3`: `"Simplified ratio is 3 : 4"`
- `m5_cross_multiply`: `"Method 5: Cross Multiplication"`
  - `m5_s1`–`m5_s4`: `"Set up cross multiplication"`, `"Compute 3 × 96"`, `"Compute 4 × 72"`, `"Compare cross products"`

Instead of hand-writing `concepts_required` in 38+ JSON files, add a **2-mode Plan Dispatcher**:

1. **Mode 1 — Explicit Override (`choice` node with `concepts_required` exists):**
   Run `concept_choice.evaluate_plan()` as today (preserves Iron Pole's `plan_formula`, misconceptions, and Class 10 custom K-hints).
2. **Mode 2 — Graph-Derived Generic Plan (no `concepts_required`, all Grade 8 & remaining Class 10 & all future graphs):**
   Auto-build the plan specification in memory from `graph.nodes` and `graph.edges`.

---

## 4. Architecture of the Universal Plan Pipeline

### Step 1: Auto-Build `PlanSpec` from Any DAG (`build_plan_spec(graph)`)
At session start (or when entering the plan stage), walk each `method` node's chain (`m1_*`, `m2_*`, …) up to `conclusion`:
- Extract `{method_id, label, description, accept_keywords}` for each method.
- Extract ordered step summaries `[{id, label, description, prompt, hint: hints[0]}]` for each `step` node along that method.
- Determine when the Plan stage triggers:
  - Right after `given_extraction` and `goal_extraction` are satisfied (or immediately after `start` if extraction nodes are optional/absent), while `session.method_id is None` and `not session.plan_completed`.

### Step 2: Generalize Normalization & Vocabulary
Currently `_DOMAIN_WORDS` and `_SYNONYMS` in `backend/app/engine/concept_choice.py` (lines `70-80`) are focused on Class 10 cylinders (`volume`, `cylinder`, `πr²h`).
- Build fuzzy typo vocabulary dynamically from the active graph's `problem_text`, `method.label`, `method.description`, and `step.label`/`description` tokens so `rapidfuzz` works on every chapter (Ratio & Proportion, Squares & Cubes, Power Play, Inverse Proportion, Percentages, Algebra, Circles, Quadratics, Probability).
- Expand `_SYNONYMS` with common Grade 8/10 terms (`ratio` / `:`, `percent` / `%`, `hcf` / `gcd`, `lcm`, `power` / `exponent`, `square root` / `cube root`, `equation`).

### Step 3: Evaluate a Turn During the Plan Stage (3 Checks in Order)
When `session.method_id is None` and the student is in the Plan stage, evaluate their input in this order:

1. **Direct Math Bypass (`solve_freely` behavior):**
   - Run the normal math/step matcher (`process_step` / `navigator`).
   - If the student skipped prose and directly wrote a valid calculation/equation (e.g. `"HCF of 72 and 96 is 24"` or `"3 * 96 = 288"`), **accept the step**, mark plan as skipped/satisfied, lock `session.method_id`, and continue solving.
2. **Deterministic Method + Step Overlap (fast, offline):**
   - Check `"I don't know"` / help phrases (`_DONT_KNOW`).
   - Score each method branch using:
     - Method `accept` phrases + `label`/`description` tokens
     - Overlap with each step's `label`/`description` tokens (and optionally JEV `method_classifier` probabilities)
   - Track matched step IDs inside `session.plan_progress["found"]` (reusing `PlanProgress`).
3. **Generic LLM Plan Judge (optional semantic layer, strict JSON + guardrails):**
   - Send `{problem_text, student_plan, methods: [{id, label, steps: [{id, label}]}]}` to Qwen/OpenRouter.
   - Require strict Pydantic JSON output:
     - `category`: `"complete" | "partial" | "misconception" | "dont_know" | "off_topic"`
     - `method_id`: must be one of the real graph `method` IDs (or `null`)
     - `steps_mentioned`: list of real step IDs the student actually stated (verified via `says()`-style quote check so the LLM cannot invent unstated steps)
     - `missing_step_id`: next unmentioned step ID
     - `feedback`: 1 short Socratic sentence (guarded against leaking numeric answers)
   - If the LLM is disabled, offline, or fails validation, fall back cleanly to Tier 2's deterministic overlap.

### Step 4: Progressive Response & Transition into Solving
- **Complete plan (`missing` is empty or core steps covered):**
  - Return `verdict="ACCEPT"`, `choice=ChoiceOutcome(..., accepted=True, path=method_id)`.
  - Lock `session.method_id = method_of(method_id)`, append the plan to `session.trail`, clear `session.plan_progress`, and set the next prompt to the chosen method's first step (`m*_s1`).
- **Partial plan (some step ideas mentioned):**
  - Save found step IDs in `session.plan_progress["found"]` so the student never has to retype them.
  - Return `verdict="PLAN_FEEDBACK"`, praise the found step(s), and ask for the next missing step using that step node's `hints[0]` or `prompt`.
- **`"I don't know"` or `fail_streak >= 3`:**
  - Reveal a concise summary of the default/first method (`method.description` + ordered step labels) and move the student into Step 1 (`m1_s1`) so they never get stuck.

---

## 5. Concrete Walkthrough (Grade 8: `g08-hegp107-ex001`)

1. Student finishes `given_extraction` and `goal_extraction`.
2. Backend has no `choice` node in `graph.json`, so `build_plan_spec(graph)` builds candidate plans from `m1_simplify`, `m2_fraction`, …, `m8_equivalent`.
3. Tutor asks: *"Describe your plan: how will you solve this problem?"*
4. **Path A (Partial → Complete Plan):**
   - Student types: `"cross multiply 3 with 96 and 4 with 72"`
   - Engine matches `m5_cross_multiply` steps `m5_s1`–`m5_s3`, stores them in `plan_progress.found`, returns `PLAN_FEEDBACK`: *"Good start (cross multiplying the terms). After finding both products, what will you check?"*
   - Student types: `"compare if both products are equal"` → Plan accepted, `session.method_id = "m5"`, next prompt becomes `m5_s1` / `m5_s2`.
5. **Path B (Fast Student Skips Plan):**
   - Student directly types: `"3 * 96 = 288"`
   - Normal math matcher accepts `m5_s2`, locks `m5`, and advances without blocking on the plan.

---

## 6. Checklist for Implementation & Future Problems

1. Create `backend/app/engine/plan_runner.py` (containing `_plan_step` from `guided.py` + `build_plan_spec(graph)` + generic plan evaluator calling `concept_choice.evaluate_plan()` when `concepts_required` is present).
2. Generalize `_SYNONYMS` and make `_vocabulary()` in `concept_choice.py` read from any graph's `problem_text`, `method`, and `step` nodes.
3. Add generic LLM plan prompt + Pydantic schema in `plan_llm.py` (with numeric-leak guard & offline fallback).
4. Wire `plan_runner` into `sessions.py` / `tutor_engine.py` (after extraction while `session.method_id is None`) and remove `guided.py` imports.
5. **For every new problem in the future:** author a standard `graph.json` (`given_extraction`, `goal_extraction`, `method` nodes, `step` nodes, `conclusion`) — the Plan stage works automatically on Day 1, and `concepts_required` is only needed if you want custom chapter-specific misconception rules.
