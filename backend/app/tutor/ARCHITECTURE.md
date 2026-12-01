# Tutor Module Architecture 

## Overview

Simple **Tutor Module** built around a **single step per turn** and a **strict 3-stage loop**:

1. **Receive Input:** `Tutor` receives one student step (`student_input`) from `web/`.
2. **Navigate & Verify:** `Tutor` sends `student_input` straight to `Navigator` (`result = session.nav.process_input(student_input)`) and waits.
3. **LLM Respond:** Using `result` (`NavigatorResult`), `Tutor` updates session bookkeeping (`fail_streak`, `completed`) and calls an LLM responder to interact conversationally with the student.

**Things explicitly excluded from this version (to keep things simple):**
- No multi-step clause splitting (assume 1 step per turn).
- No guided planning (`concept_choice`), multi-part flows, `solve_freely`, or method detection (`rank_methods`, `OTHER_METHOD_MATCH`, `begin_method`).
- No LLM node-matching on `NO_MATCH` (LLM only generates dialogue).

---

## Workflow

```mermaid
flowchart TD
    WEB["web/api/v1/sessions.py\nPOST /sessions/{id}/step"] --> TUTOR["tutor/tutor.py\nhandle_turn(student_input, session)"]
    TUTOR --> NAV["result = session.nav.process_input(student_input)"]

    subgraph NAVIGATOR ["navigator/ (Syntax + SymPy + Matcher + DAG)"]
        M["1. Syntax & SymPy Truth / Units:\nWRONG_CLAIM, UNIT_ISSUE"] --> R["2. Matcher: Exact Text / SymPy Target / Guarded Ranker"]
        R --> P["3. DAG State: FIRST_MATCH, ADVANCED, STEP_JUMP,\nINVALID_PATH, ALREADY_AT_CURRENT_NODE, CONCLUSION_REACHED,\nIRRELEVANT_TRUE, NO_MATCH"]
    end

    NAV --> STATE["Tutor updates fail_streak (auto-reveal at 3),\ncompleted, trail & maps verdict"]
    STATE --> LLM["tutor/responder.py\nGenerate {feedback_message, hint, next_prompt}\n(OpenRouter LLM + anti-leak guard + template fallback)"]
    LLM --> WEB
```

## Class: `TutorSession`
```python
class TutorSession:
    nav: Navigator                 # Owns DAG, current_node, next_node, trail, active_solution_paths
    fail_streak: int = 0           # Drives progressive hint selection & fail_streak == 3 reveal
    completed: bool = False        # Set True on CONCLUSION_REACHED (or reveal at conclusion)
    trail: list[dict[str, Any]]    # Accepted & revealed step trail
    history: list[dict[str, Any]]  # Conversation turn log
```

## Input & Output of `tutor.py` and `responder.py`

### `tutor/tutor.py`
In `sessions.py`, the functions `start_session()` and `reset_session()` calls `new_session()` in `tutor.py` which returns a `TutorSession` object. 

- **Input:** `str`(Problem id) | `path` (to graph.json file) | `dict` (already loaded DAG)

- **Output**: `TutorSession`
```json 
session = {
  "nav": "Navigator",
  "problem_id": "str",
  "problem_text": "str",
  "problem_title": "str",
  "problem_description": "str",
  "problem_context": "Dict[str, Any]",
  "concl_node": "Optional[Dict[str, Any]]",
  "fail_streak": 0,
  "completed": false,
  "trail": [],
  "history": []
} 
```
Then in `sessions.py` the function `check_step()` calls the `handle_turn(student_input, session)` function in `tutor.py` which returns the following dictionary:

```json
{
   "result": NavigatorResult, 
   "verdict": str, 
   "active_id": Optional[str], 
   "active_label": Optional[str], 
   "next_prompt": Optional[str], 
   "feedback_msg": str, 
   "hint": Optional[str], 
   "explanation": str, 
   "claim_data": Optional[dict], 
   "next_is_conclusion": bool, 
   "concl_node": Optional[dict]
}
```

### `tutor/responder.py`
`handle_turn()` in `tutor.py` calls the `responder.generate_reply()`. It takes in seven seperate arguments and returns back a dictionary as follows. 

- **Inputs:** `result` (`NavigatorResult`), `verdict` (`str`), `problem_text` (`str`), `student_input` (`str`), `fail_streak` (`int`), recent `history` (`list[dict]`), and `concl_node` (`dict | None`). 

- Internally it packs them into a python dict for OpenRouter.

- **Output:** 
```json
   {
      "active_node_id": Optional[str], 
      "active_label": Optional[str], 
      "next_prompt": Optional[str], 
      "next_is_conclusion": bool, 
      "feedback_message": str, 
      "hint": Optional[str], 
      "explanation": str
   } 
```

- Never contradict `result.status`, never reveal answers to uncompleted steps (`_leaks_unsolved_answer`) and automatically fall back to deterministic templates (`_deterministic_feedback`) if `should_call_remote_llm()` is `False` (tests) or the API call fails.
