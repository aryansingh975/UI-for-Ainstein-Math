# Navigator Module Architecture

## Overview

Minimalistic, deterministic **Navigator Module** acting as the **math truth verifier & DAG roadmap guide ("GPS")** for `tutor/`:

1. **Normalize (`normalizer.py`):** Clean `raw_input` once into `{"text": str, "tokens": frozenset, "math": str}`.
2. **Verify & Match (Unified Match Contract `(matched_node, score, match_type, extra)`):**
   - **Pure math (`text` & `tokens` empty, `math` non-empty):** `sympy/sympy_main.py` runs generic truth/unit checks (`sympy_generic.py` → `WRONG_CLAIM` / `UNIT_ISSUE`), then SymPy / chapter plugin node matching (`sympy_generic.py` + `plugins/`), plus exact numeric extraction fallback.
   - **Pure text (`text` non-empty, `math` empty):** `text_ranker.py` + `text_scorer.py` run Exact, Token-Set, partial-clause, and Weighted-Jaccard text matching (after checking active `next_node` plugin variable bindings).
   - **Mixed (`text + math`):** `sympy/sympy_main.py` runs truth checks first (so false math never slips through), then SymPy / plugin node matching, falling back safely to `text_ranker.py` for word-wrapped extractions.
   - **Partial node (`WORKING`):** Track per-node `have[node_id]` clauses/parts in `session.py` for both math and text (plus `letters` custom variable bindings); emit `WORKING` until all parts are covered.
   - **Fallback (`jev_matcher.py`):** If all deterministic stages miss, pass `problem_text`, `trail`, `history`, `student_input`, `current_node`, and **reachable valid nodes** to JEV to pick the matching node.
3. **Check Path & Advance (`path_validator.py`, `session.py`):** Every matcher feeds the single `path_validator.py` check (reachability + mandatory step-jump detection) and returns one `NavigatorResult` to `tutor/`.

**Design boundary for `navigator/sympy/`:**
- **`sympy_main.py` (manager):** Extracts `letters`, runs `sympy_generic.check_input_truth()`, and dispatches chapter-specific plugins + generic SymPy matchers.
- **`sympy_generic.py` (minimal & generic):** Syntax errors, arithmetic/equality-chain truth, physical units, 1-variable auto-renaming (`3p + 4 = 10`), `letters`-mapped algebraic equations (`3p + q = 12`), and multi-equation partial `WORKING` matching.
- **`plugins/` (chapter-specific):** Self-contained domain scripts (e.g., `polynomials.py`, `linear_pair.py`) invoked via node schema keys (`pair_form`, `quadratic_with`, etc.).

---

## Workflow

```mermaid
flowchart TD
    IN["tutor/tutor.py\nnav.process_input(raw_input)"] --> NORM["normalizer.py\n{text, tokens, math}"]
    NORM --> BRANCH{"Contains math?"}

    BRANCH -->|"Yes (math or text+math)"| TRUTH["sympy/sympy_main.py → sympy_generic.py\nGeneric Syntax, Unit & Truth Check"]
    TRUTH -->|"False / Bad Unit"| ERR["WRONG_CLAIM / UNIT_ISSUE"]
    TRUTH -->|"Valid / Unchecked"| SMATCH["sympy/sympy_main.py\nplugins/ + sympy_generic.py"]

    BRANCH -->|"No (text only)"| RANK["text_ranker.py / text_scorer.py\nExact, Partial Clauses & Weighted Jaccard"]

    SMATCH -->|"No Match (or text fallback)"| JEV["jev_matcher.py\n(Reachable Nodes Only)"]
    RANK -->|"No Match"| JEV
    JEV -->|"No Match"| NOMATCH["NO_MATCH / IRRELEVANT_TRUE"]

    SMATCH -->|"Partial Clauses/Parts"| WORK["session.py: update have[node_id]\nstatus = WORKING"]
    RANK -->|"Partial Clauses"| WORK
    JEV -->|"Partial Clauses"| WORK

    SMATCH -->|"Unified Match"| PATH["path_validator.py\nReachability & Step-Jump Check"]
    RANK -->|"Unified Match"| PATH
    JEV -->|"Unified Match"| PATH

    PATH -->|"Step Skipped"| JUMP["STEP_JUMP"]
    PATH -->|"Unreachable"| INV["INVALID_PATH / OTHER_METHOD_MATCH"]
    PATH -->|"Valid Move"| ADV["session.py\nFIRST_MATCH / ADVANCED / CONCLUSION_REACHED"]
```

## Module Layout
```text
backend/app/navigator/
├── ARCHITECTURE.md            ← this design document
├── cli.py                     ← standalone terminal DAG navigator
├── graph_loader.py            ← loads and caches validated SolutionGraph DAGs
├── jev_matcher.py             ← reachable-node AI fallback matcher
├── navigator.py               ← Navigator facade & single NavigatorResult returner
├── normalizer.py              ← produces {"text", "tokens", "math"} & splits clauses
├── path_validator.py          ← directed reachability, step-jump checks & reachable node listing
├── session.py                 ← active_solution_paths, trail, have[node_id] & letters state
├── sympy/
│   ├── __init__.py
│   ├── sympy_main.py          ← SymPy manager (generic truth + chapter plugin dispatch)
│   ├── sympy_generic.py       ← minimal generic SymPy truth & equivalence engine
│   └── plugins/               ← chapter-specific scripts (polynomials.py, linear_pair.py, ...)
├── text_ranker.py             ← exact, token-set, partial-clause, and Weighted-Jaccard ranker
└── text_scorer.py             ← pure text/token similarity & typo Dice scoring
```

## Classes: `Navigator`, `NavigatorSession`, `NavigatorResult`
```python
class Navigator:
    dag: dict[str, Any]                  # Loaded solution graph
    session: NavigatorSession            # Live pointer, trail, have & letters state
    math_ctx: Any                        # Extracted ProblemMathContext

class NavigatorSession:
    dag: dict[str, Any]
    all_solution_paths: list[list[str]]
    active_solution_paths: list[list[str]]
    current_node: dict[str, Any] | None
    visited_nodes: list[dict[str, Any]]
    history: list[dict[str, Any]]
    locked_method_id: Optional[str] = None
    have: dict[str, list[str]]           # Partial clauses/parts completed per node_id (WORKING)
    letters: dict[str, str]              # Custom student variable bindings (e.g. {"p": "x"})

@dataclass
class NavigatorResult:
    status: str                          # FIRST_MATCH | ADVANCED | WORKING | CONCLUSION_REACHED | STEP_JUMP | WRONG_CLAIM | UNIT_ISSUE | IRRELEVANT_TRUE | INVALID_PATH | OTHER_METHOD_MATCH | NO_MATCH | ALREADY_AT_CURRENT_NODE
    message: str
    matched_node: dict[str, Any] | None = None
    current_node: dict[str, Any] | None = None
    next_node: dict[str, Any] | None = None
    score: float = 0.0
    match_type: str = ""
    skipped_nodes: list[dict[str, Any]] = field(default_factory=list)
    trail: list[str] = field(default_factory=list)
    claim: Optional[Dict[str, Any]] = None
    method_id: Optional[str] = None
```

## Input & Output of `navigator.py`

### `Navigator.process_input(raw_input)`
- **Inputs:** `raw_input: str` (and optional `check_other_method: bool = False`).
- **Output (`NavigatorResult`):**
```json
{
  "status": "FIRST_MATCH | ADVANCED | WORKING | CONCLUSION_REACHED | STEP_JUMP | WRONG_CLAIM | UNIT_ISSUE | IRRELEVANT_TRUE | INVALID_PATH | OTHER_METHOD_MATCH | NO_MATCH | ALREADY_AT_CURRENT_NODE",
  "message": "str",
  "matched_node_id": "Optional[str]",
  "current_node_id": "Optional[str]",
  "next_node_id": "Optional[str]",
  "score": "float",
  "match_type": "str",
  "skipped_nodes": [],
  "trail": ["str"],
  "claim": "Optional[Dict[str, Any]]"
}
```
