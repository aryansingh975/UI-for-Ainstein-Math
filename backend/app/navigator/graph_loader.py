"""Sole Solution Graph (DAG) Database Owner, Schema Registry, and Path Enumerator.

Consolidates:
- Standalone `navigator/graph_loader.py` (dict DAG validation, path enumeration, O(1) lookup)
- Legacy `app/schemas/graph.py` (Pydantic `SolutionGraph`, `Node`, `Edge`, `GraphMeta` models)
- Legacy `app/graph_loader.py` (cached problem catalog loading under `database/**/graph.json`)
- Problem-level `ProblemMathContext` & `get_method_chains()` extraction

Architectural Rule: `navigator/` is the ONLY module allowed to read `database/**/graph.json`.
"""

from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple
from pydantic import BaseModel, ConfigDict, Field


# ============================================================================
# 1. Pydantic DAG Schema Models (Absorbed from legacy app/schemas/graph.py)
# ============================================================================

NodeType = Literal["start", "extraction", "concept", "choice", "method", "step", "conclusion"]


class GraphContext(BaseModel):
    """Descriptive pedagogical metadata attached to a problem graph."""

    model_config = ConfigDict(extra="allow")

    chapter: Optional[int] = None
    topic: Optional[str] = None
    difficulty: Optional[str] = None
    subject: Optional[str] = None
    grade: Optional[int] = None


class GraphMeta(BaseModel):
    """Top-level problem configuration and metadata block (`graph_meta` in graph.json)."""

    model_config = ConfigDict(extra="allow")

    graph_id: str
    problem_uuid: str
    problem_text: str
    navigation_label: Optional[str] = None
    problem_context: Optional[Dict[str, Any]] = None
    graph_type: Optional[str] = "directed_acyclic_graph"
    version: Optional[str] = "1.0.0"
    description: Optional[str] = None
    created: Optional[str] = None
    total_methods: Optional[int] = None
    total_nodes: Optional[int] = None
    total_edges: Optional[int] = None


class ExplainSpec(BaseModel):
    """Follow-up explanation prompt after the tutor reveals a planning concept."""

    question: str
    expected_keywords: List[str] = Field(default_factory=list)
    understanding: str = ""


class ConceptSpec(BaseModel):
    """One conceptual idea required inside a student's opening plan."""

    id: str
    idea: str = ""
    keywords: List[str] = Field(default_factory=list)
    needs_any: List[str] = Field(default_factory=list)
    hint: str = ""
    hints: List[str] = Field(default_factory=list)
    answer: str = ""
    explain: Optional[ExplainSpec] = None


class MisconceptionSpec(BaseModel):
    """Specific misconception pattern detected during opening planning."""

    signal: str = ""
    keywords: List[str] = Field(default_factory=list)
    response: str = ""


class ScaffoldSpec(BaseModel):
    """One step in a fallback scaffold question ladder."""

    question: str
    expected_keywords: List[str] = Field(default_factory=list)


class ConceptHintSpec(BaseModel):
    """K-level progressive question shown after a failed plan attempt."""

    id: str
    question: str
    understanding: str = ""


class FormulaSpec(BaseModel):
    """Symbolic formula rule (e.g. `volume = pi*r**2*h`) checked via SymPy during free solving."""

    name: str
    expression: str
    labels: List[str] = Field(default_factory=list)
    words: Dict[str, str] = Field(default_factory=dict)


class PlanFormulaSpec(BaseModel):
    """Algebraic formula representing the whole opening plan, checked via `navigator/sympy_core.py`."""

    expression: str
    symbols: Dict[str, str] = Field(default_factory=dict)
    values: Dict[str, float] = Field(default_factory=dict)


class Node(BaseModel):
    """Single node inside a solution DAG (extraction, concept, choice, method, step, or conclusion)."""

    model_config = ConfigDict(extra="allow")

    id: str
    type: NodeType
    label: str
    description: str = ""
    prompt: str = ""
    accept: List[str] = Field(default_factory=list)
    hints: List[str] = Field(default_factory=list)
    optional: Optional[bool] = None

    # Opening conceptual plan attributes (`choice` nodes with `concepts_required`)
    concepts_required: List[ConceptSpec] = Field(default_factory=list)
    path_signals: Dict[str, List[str]] = Field(default_factory=dict)
    default_path: Optional[str] = None
    misconceptions: List[MisconceptionSpec] = Field(default_factory=list)
    contradiction_response: Optional[str] = None
    dont_know_response: Optional[str] = None
    off_topic_response: Optional[str] = None
    retry_response: Optional[str] = None
    scaffold_questions: List[ScaffoldSpec] = Field(default_factory=list)
    concept_hints: List[ConceptHintSpec] = Field(default_factory=list)
    solve_freely: Optional[bool] = None
    solve_prompt: Optional[str] = None
    formulas: List[FormulaSpec] = Field(default_factory=list)
    factorise: List[int] = Field(default_factory=list)
    plan_formula: Optional[PlanFormulaSpec] = None
    partial_prefix: Optional[str] = None
    max_hints: Optional[int] = None
    reveal: Optional[str] = None


class Edge(BaseModel):
    """Directed edge connecting two node IDs inside a solution DAG."""

    model_config = ConfigDict(populate_by_name=True)

    from_node: str = Field(alias="from")
    to_node: str = Field(alias="to")


class SolutionGraph(BaseModel):
    """Validated Pydantic model of one problem's full solution DAG."""

    model_config = ConfigDict(populate_by_name=True)

    graph_meta: GraphMeta
    start_node: str = "start"
    conclusion_node: str = "conclusion"
    nodes: List[Node]
    edges: List[Edge]


# ============================================================================
# 2. Problem Math Context Extraction (Edge-Case Break 1 Fix)
# ============================================================================


@dataclass
class ProblemMathContext:
    """Problem-specific mathematical rules extracted once when loading a graph.

    Prevents `tutor/math/claims.py` and `navigator/sympy_core.py` from flagging
    problem constants (like `pi = 3.14`), cross-unit equalities (`g` vs `kg`),
    or non-`x` primary variables (like `r`) as false arithmetic.
    """

    pi_value: Optional[float] = None
    pi_text: Optional[str] = None
    allowed_unit_conversions: Dict[str, List[str]] = field(default_factory=dict)
    variables: List[str] = field(default_factory=lambda: ["x"])
    primary_variable: str = "x"
    equation: Optional[str] = None
    first_pair: Optional[Tuple[float, float]] = None
    second_pair: Optional[Tuple[float, float]] = None
    has_explicit_ratios: bool = False
    question_type: Optional[str] = None
    correct_option: Optional[str] = None


def extract_problem_math_context(graph: SolutionGraph) -> ProblemMathContext:
    """Inspect graph metadata and nodes to build its `ProblemMathContext`."""
    meta = graph.graph_meta
    problem_text = (meta.problem_text or "") if meta else ""
    ctx_dict = (meta.problem_context or {}) if meta else {}

    # Block A: Extract explicit pi override (e.g. "Use π = 3.14" or "pi = 22/7")
    pi_value: Optional[float] = None
    pi_text: Optional[str] = None
    m_pi = re.search(r"(?:π|pi)\s*=\s*(\d+(?:\.\d+)?(?:/\d+)?)", problem_text, flags=re.I)
    if m_pi:
        pi_text = m_pi.group(1)
        if "/" in pi_text:
            num, den = pi_text.split("/", 1)
            pi_value = float(num) / float(den)
        else:
            pi_value = float(pi_text)

    # Block B: Extract primary variable, declared variables, and equation
    primary_var = str(getattr(meta, "variable", None) or "x")
    equation = getattr(meta, "equation", None)
    vars_set: List[str] = [primary_var]
    for node in graph.nodes:
        pair_form = getattr(node, "pair_form", None)
        if isinstance(pair_form, dict):
            for v in pair_form.get("vars", []):
                if v not in vars_set:
                    vars_set.append(v)

    # Block C: Extract unit conversion equivalence classes (e.g., g <-> kg)
    allowed_units: Dict[str, List[str]] = {"g": ["kg"], "kg": ["g"], "cm": ["m", "mm"], "m": ["cm", "km"]}
    for node in graph.nodes:
        for ans in getattr(node, "answer_values", None) or []:
            if "|" in str(ans):
                allowed_units.setdefault("conclusion_alts", []).extend(str(ans).split("|"))

    # Block D: Extract ratio pairs only if problem text explicitly poses a proportion question
    first_pair: Optional[Tuple[float, float]] = None
    second_pair: Optional[Tuple[float, float]] = None
    has_explicit_ratios = False
    m_ratio = re.search(
        r"(\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)[^\d]+(\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)",
        problem_text,
    )
    if m_ratio:
        first_pair = (float(m_ratio.group(1)), float(m_ratio.group(2)))
        second_pair = (float(m_ratio.group(3)), float(m_ratio.group(4)))
        has_explicit_ratios = True

    return ProblemMathContext(
        pi_value=pi_value,
        pi_text=pi_text,
        allowed_unit_conversions=allowed_units,
        variables=vars_set,
        primary_variable=primary_var,
        equation=equation,
        first_pair=first_pair,
        second_pair=second_pair,
        has_explicit_ratios=has_explicit_ratios,
        question_type=ctx_dict.get("question_type"),
        correct_option=ctx_dict.get("correct_option"),
    )


# ============================================================================
# 3. Node Property & Method Chain Helpers (Consolidated into navigator/)
# ============================================================================


def is_optional_node(node: dict[str, Any]) -> bool:
    """Return True if node is explicitly optional (`optional == True`); otherwise False (mandatory)."""
    val = node.get("optional")
    if isinstance(val, bool):
        return val
    # Missing or non-boolean flags fail safe to mandatory
    return False


def get_node_by_id(dag: dict[str, Any], node_id: str) -> dict[str, Any] | None:
    """Retrieve a node dictionary in O(1) via precomputed `node_map`, falling back to linear scan."""
    node_map = dag.get("node_map")
    if isinstance(node_map, dict):
        return node_map.get(node_id)

    for node in dag.get("nodes", []):
        if node.get("id") == node_id:
            return node
    return None


def method_of_id(node_id: Optional[str]) -> Optional[str]:
    """Extract canonical method prefix (e.g. 'm1' from 'm1_step1' or 'method2' from 'method2_s1')."""
    if not node_id:
        return None
    m = re.match(r"^(m\d+)_", str(node_id))
    if m:
        return m.group(1)
    m2 = re.match(r"^(method\d+)", str(node_id))
    if m2:
        return m2.group(1)
    return None


def method_index_of(node_id: Optional[str]) -> Optional[str]:
    """Extract the numeric index from a method/step ID (e.g. '2' from 'method2' or 'm2_s1')."""
    if not node_id:
        return None
    m = re.search(r"(?:m|method)(\d+)", str(node_id))
    return m.group(1) if m else None


def same_method(method_a: Optional[str], method_b: Optional[str]) -> bool:
    """Return True when two method IDs/prefixes refer to the same branch (e.g. `'m1'` and `'method1'`)."""
    if not method_a or not method_b:
        return False
    if method_a == method_b:
        return True
    ia, ib = method_index_of(method_a), method_index_of(method_b)
    return bool(ia and ib and ia == ib)


def method_for_node(node_id: Optional[str], graph: Optional[SolutionGraph] = None) -> Optional[str]:
    """Resolve the owning method prefix/ID for a node via naming convention or DAG backward BFS."""
    if not node_id:
        return None
    m = method_of_id(node_id)
    if m:
        return m
    if graph:
        node_map = {n.id: n for n in graph.nodes}
        cur = node_map.get(node_id)
        if cur and cur.type == "method":
            return method_of_id(cur.id) or cur.id
        visited = set()
        queue = [node_id]
        while queue:
            curr_id = queue.pop(0)
            if curr_id in visited:
                continue
            visited.add(curr_id)
            for edge in graph.edges:
                if edge.to_node == curr_id:
                    parent_node = node_map.get(edge.from_node)
                    if parent_node and parent_node.type == "method":
                        return method_of_id(parent_node.id) or parent_node.id
                    if parent_node and parent_node.type == "step":
                        queue.append(parent_node.id)
    return None


def get_method_node(method_id: Optional[str], graph: Optional[SolutionGraph]) -> Optional[Node]:
    """Locate the `type == 'method'` Node matching a prefix or method ID."""
    if not method_id or not graph:
        return None
    node_map = {n.id: n for n in graph.nodes}
    direct = node_map.get(method_id)
    if direct and direct.type == "method":
        return direct
    idx = method_index_of(method_id)
    return next(
        (
            n for n in graph.nodes
            if n.type == "method"
            and (
                n.id == method_id
                or method_of_id(n.id) == method_id
                or n.id.startswith(f"{method_id}_")
                or (idx and method_index_of(n.id) == idx)
                or method_for_node(n.id, graph) == method_id
            )
        ),
        None,
    )


def get_method_chains(graph: SolutionGraph) -> List[Dict[str, Any]]:
    """Extract each method's ID, label, ordered step nodes, and flattened accept list.

    Absorbs `methods_of()` from legacy `engine/method_classifier.py` into `navigator/`,
    keeping graph topology inspection strictly inside `navigator/`.
    """
    by_id = {n.id: n for n in graph.nodes}

    def next_id(node_id: str) -> Optional[str]:
        return next((e.to_node for e in graph.edges if e.from_node == node_id), None)

    methods: List[Dict[str, Any]] = []
    for m in graph.nodes:
        if m.type != "method":
            continue
        accepts = list(m.accept or [])
        step_ids: List[str] = []
        cur, seen = next_id(m.id), set()
        while cur and cur not in seen and cur in by_id and by_id[cur].type == "step":
            seen.add(cur)
            step_ids.append(cur)
            accepts.extend(by_id[cur].accept or [])
            cur = next_id(cur)
        methods.append({
            "id": m.id,
            "label": m.label,
            "accepts": accepts,
            "step_ids": step_ids,
        })
    return methods


# ============================================================================
# 4. Graph Topology & Path Enumeration
# ============================================================================


def build_adjacency(dag: dict[str, Any]) -> dict[str, list[str]]:
    """Build directed adjacency list mapping `from_node_id -> [to_node_ids]`."""
    adj: dict[str, list[str]] = {node["id"]: [] for node in dag.get("nodes", []) if "id" in node}
    for edge in dag.get("edges", []):
        u = edge.get("from") or edge.get("from_node")
        v = edge.get("to") or edge.get("to_node")
        if u and v and u in adj:
            adj[u].append(v)
    return adj


def get_all_solution_paths(dag: dict[str, Any]) -> list[list[str]]:
    """Enumerate all simple directed paths from `start_node` to `conclusion_node` via DFS."""
    start = dag.get("start_node")
    end = dag.get("conclusion_node")
    if not start or not end:
        return []

    adj = build_adjacency(dag)
    paths: list[list[str]] = []

    def dfs(curr: str, current_path: list[str]) -> None:
        if curr == end:
            paths.append(list(current_path))
            return
        for neighbor in adj.get(curr, []):
            if neighbor not in current_path:
                current_path.append(neighbor)
                dfs(neighbor, current_path)
                current_path.pop()

    dfs(start, [start])
    return paths


# ============================================================================
# 5. Core Dict-DAG Ingestion & Validation Pipeline (Standalone Navigator API)
# ============================================================================


def load_dag(source: str | Path | dict[str, Any]) -> dict[str, Any]:
    """Load, validate, normalize, and pre-index a Solution DAG dictionary."""
    # Step 1: Ingest raw JSON or deep-copy in-memory dictionary
    if isinstance(source, (str, Path)):
        path = Path(source)
        if not path.exists():
            raise FileNotFoundError(f"Solution DAG file not found: {path}")
        with open(path, "r", encoding="utf-8") as f:
            dag = json.load(f)
    elif isinstance(source, dict):
        dag = copy.deepcopy(source)
    else:
        raise TypeError(f"Invalid source type for DAG: {type(source).__name__}. Expected str, Path, or dict.")

    # Step 2: Validate non-empty nodes and unique IDs
    nodes = dag.get("nodes")
    if not isinstance(nodes, list) or len(nodes) == 0:
        raise ValueError("Solution DAG must contain a non-empty 'nodes' list.")
    edges = dag.get("edges")
    if not isinstance(edges, list):
        edges = []

    node_ids: list[str] = []
    seen_ids: set[str] = set()
    for n in nodes:
        nid = n.get("id")
        if not nid:
            raise ValueError(f"Every node in DAG must have a non-empty 'id': {n}")
        if nid in seen_ids:
            raise ValueError(f"DAG contains duplicate node ID: '{nid}'. Node IDs must be unique.")
        seen_ids.add(nid)
        node_ids.append(nid)

    # Step 3: Resolve and validate start_node and conclusion_node
    start_node = dag.get("start_node")
    conclusion_node = dag.get("conclusion_node")
    if not start_node:
        start_node = next((n.get("id") for n in nodes if n.get("type") == "start" or n.get("id") == "start"), node_ids[0])
    if not conclusion_node:
        conclusion_node = next(
            (n.get("id") for n in nodes if n.get("type") == "conclusion" or n.get("id") == "conclusion"),
            node_ids[-1],
        )
    if start_node not in seen_ids:
        raise ValueError(f"Resolved start_node '{start_node}' does not exist in DAG nodes.")
    if conclusion_node not in seen_ids:
        raise ValueError(f"Resolved conclusion_node '{conclusion_node}' does not exist in DAG nodes.")
    dag["start_node"] = start_node
    dag["conclusion_node"] = conclusion_node

    # Step 4: Validate edges have valid endpoints
    for edge in edges:
        u = edge.get("from") or edge.get("from_node")
        v = edge.get("to") or edge.get("to_node")
        if not u or not v:
            raise ValueError(f"Edge missing 'from' or 'to' endpoint: {edge}")
        if u not in seen_ids:
            raise ValueError(f"Dangling edge: source node '{u}' does not exist in DAG nodes.")
        if v not in seen_ids:
            raise ValueError(f"Dangling edge: target node '{v}' does not exist in DAG nodes.")

    # Step 5: Normalize node fields (`accept` list and explicit `optional` boolean)
    for node in nodes:
        if "accept" not in node or node["accept"] is None:
            node["accept"] = []
        node["optional"] = is_optional_node(node)

    dag["nodes"] = nodes
    dag["edges"] = edges

    # Step 6: Build O(1) node_map and enumerate valid paths
    dag["node_map"] = {node["id"]: node for node in nodes}
    paths = get_all_solution_paths(dag)
    if not paths:
        raise ValueError(
            f"Invalid Solution DAG: No directed path found from start_node '{start_node}' "
            f"to conclusion_node '{conclusion_node}'."
        )
    dag["all_solution_paths"] = paths
    return dag


def solution_graph_to_dag(graph: SolutionGraph) -> dict[str, Any]:
    """Wrapper helper converting a Pydantic `SolutionGraph` into an indexed Navigator DAG dict."""
    raw_dict = {
        "graph_meta": graph.graph_meta.model_dump() if graph.graph_meta else {},
        "start_node": graph.start_node,
        "conclusion_node": graph.conclusion_node,
        "nodes": [n.model_dump() for n in graph.nodes],
        "edges": [{"from": e.from_node, "to": e.to_node} for e in graph.edges],
    }
    return load_dag(raw_dict)


def get_dag_corpus(dag: dict[str, Any]) -> list[str]:
    """Collect all textual fields across a DAG for corpus diagnostics."""
    corpus: list[str] = []
    meta = dag.get("graph_meta", {})
    if meta.get("problem_text"):
        corpus.append(str(meta["problem_text"]))
    if meta.get("description"):
        corpus.append(str(meta["description"]))
    for node in dag.get("nodes", []):
        for acc in node.get("accept", []):
            if acc:
                corpus.append(str(acc))
        for key in ("label", "description", "prompt"):
            if node.get(key):
                corpus.append(str(node[key]))
    return corpus


# ============================================================================
# 6. Global Solution Graph Cache & Catalogue (Sole Owner of database/)
# ============================================================================

# Caches keyed by `problem_uuid`
_GRAPH_CACHE: Dict[str, SolutionGraph] = {}
_DAG_CACHE: Dict[str, Dict[str, Any]] = {}
_CONTEXT_CACHE: Dict[str, ProblemMathContext] = {}

# Resolve workspace `database/` (4 levels up from backend/app/navigator/graph_loader.py)
_DEFAULT_ROOT = Path(__file__).resolve().parent.parent.parent.parent / "database"


def find_graph_files(root_dir: Optional[Path] = None) -> List[Path]:
    """Recursively locate every `graph.json` file under `database/` (excluding `database/dataset/`)."""
    root = root_dir or _DEFAULT_ROOT
    if not root.exists():
        return []
    dataset_dir = root / "dataset"
    return sorted(
        p
        for p in root.glob("**/graph.json")
        if not p.is_relative_to(dataset_dir)
    )


def load_all_graphs(
    root_dir: Optional[Path] = None,
    force_reload: bool = False,
) -> Dict[str, SolutionGraph]:
    """Load, validate, and cache all `database/**/graph.json` files and their `ProblemMathContext`."""
    global _GRAPH_CACHE, _DAG_CACHE, _CONTEXT_CACHE
    if _GRAPH_CACHE and not force_reload:
        return _GRAPH_CACHE

    loaded: Dict[str, SolutionGraph] = {}
    loaded_dags: Dict[str, Dict[str, Any]] = {}
    loaded_ctx: Dict[str, ProblemMathContext] = {}

    for file_path in find_graph_files(root_dir):
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        graph = SolutionGraph.model_validate(data)
        uuid = graph.graph_meta.problem_uuid
        loaded[uuid] = graph
        loaded_dags[uuid] = load_dag(data)
        loaded_ctx[uuid] = extract_problem_math_context(graph)

    _GRAPH_CACHE = loaded
    _DAG_CACHE = loaded_dags
    _CONTEXT_CACHE = loaded_ctx
    return _GRAPH_CACHE


def get_graph(problem_uuid: str) -> Optional[SolutionGraph]:
    """Retrieve a cached `SolutionGraph` by problem UUID, loading graphs on first access."""
    if not _GRAPH_CACHE:
        load_all_graphs()
    return _GRAPH_CACHE.get(problem_uuid)


def get_dag(problem_uuid: str) -> Optional[Dict[str, Any]]:
    """Retrieve the pre-indexed Navigator DAG dictionary for a problem UUID."""
    if not _DAG_CACHE:
        load_all_graphs()
    return _DAG_CACHE.get(problem_uuid)


def get_math_context(problem_uuid: str) -> Optional[ProblemMathContext]:
    """Retrieve the precomputed `ProblemMathContext` (`pi`, units, vars) for a problem UUID."""
    if not _CONTEXT_CACHE:
        load_all_graphs()
    return _CONTEXT_CACHE.get(problem_uuid)


def list_problems() -> List[Dict[str, str]]:
    """Return UI catalogue summaries for all loaded NCERT problems."""
    if not _GRAPH_CACHE:
        load_all_graphs()

    result = []
    for uuid, graph in _GRAPH_CACHE.items():
        meta = graph.graph_meta
        ctx = meta.problem_context or {}
        result.append({
            "problem_uuid": uuid,
            "navigation_label": meta.navigation_label or uuid,
            "problem_text": meta.problem_text,
            "chapter": str(ctx.get("chapter", "")),
            "topic": str(ctx.get("topic", "")),
            "grade": str(ctx.get("grade", "")),
        })
    return result


# ============================================================================
# 7. Developer CLI & Standalone Inspection Tool
# ============================================================================


def main(argv: list[str] | None = None) -> None:
    """CLI runner to inspect, validate, and test graph_loader independently."""
    import argparse

    parser = argparse.ArgumentParser(description="Load, validate, and inspect a Solution DAG.")
    parser.add_argument("graph_path", nargs="?", default=None, help="Path to graph.json file")
    args = parser.parse_args(argv)

    if not args.graph_path:
        print("Usage: python graph_loader.py <path/to/graph.json>")
        return

    graph_path = Path(args.graph_path)
    print(f"Loading and validating DAG from: {graph_path}")

    try:
        dag = load_dag(graph_path)
    except Exception as exc:
        print(f"\n[ERROR] DAG Validation Failed: {exc}")
        return

    print("\n" + "=" * 60)
    print("GRAPH VALIDATION: SUCCESSFUL")
    print("=" * 60)

    meta = dag.get("graph_meta", {})
    if meta.get("problem_text"):
        print(f"  Problem Text:     {meta.get('problem_text')[:100]}...")
    print(f"  Start Node:       {dag['start_node']}")
    print(f"  Conclusion Node:  {dag['conclusion_node']}")
    print(f"  Total Nodes:      {len(dag.get('nodes', []))}")
    print(f"  Total Edges:      {len(dag.get('edges', []))}")

    mandatory_nodes = [node for node in dag.get("nodes", []) if not is_optional_node(node)]
    print("~" * 60)
    print(f"MANDATORY NODES ({len(mandatory_nodes)} nodes with optional=false):")
    for idx, node in enumerate(mandatory_nodes, start=1):
        print(f"  {idx:2d}. [{node.get('type', 'step')}] id='{node['id']}' — {node.get('label', 'N/A')}")

    paths = dag.get("all_solution_paths", [])
    print("~" * 60)
    print(f"ALL POSSIBLE SOLUTION PATHS ({len(paths)} path(s) found):")
    for idx, p in enumerate(paths, start=1):
        print(f"Path {idx}:\n{' -> '.join(p)}")


if __name__ == "__main__":
    main()
