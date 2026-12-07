"""Ainstein Socratic Navigator — Sole DAG Owner, Matcher & SymPy Engine.

Re-exports the public `navigator/` API used by `tutor/`, `web/`, tests, and CLI tools.
"""

from . import jev_matcher, path_validator, plan_matcher, sympy
from .graph_loader import (
    Edge,
    FormulaSpec,
    GraphContext,
    GraphMeta,
    MisconceptionSpec,
    Node,
    NodeType,
    ProblemMathContext,
    SolutionGraph,
    find_graph_files,
    get_dag,
    get_graph,
    get_math_context,
    list_problems,
    load_all_graphs,
    load_dag,
)
from .navigator import Navigator, NavigatorResult
from .normalizer import normalize, normalize_input, split_clauses, to_token_set
from .path_validator import (
    evaluate_transition,
    find_directed_paths,
    get_skipped_mandatory_nodes,
    get_skipped_optional_nodes,
    is_other_method_node,
    reachable_nodes_from,
    select_best_path,
)
from .session import NavigatorSession
from .sympy import sympy_generic, sympy_main
from .text_ranker import (
    DEFAULT_THRESHOLD,
    forbidden_hit,
    has_math_operators,
    has_math_or_negation,
    has_negation,
    match_node_safe,
    match_partial_clauses,
    numbers_compatible,
    rank_all_nodes,
    resolve,
    resolve_exact_safe,
    resolve_nodes_safe,
    resolve_with_details,
    resolve_with_score,
)

__all__ = [
    "Navigator",
    "NavigatorResult",
    "NavigatorSession",
    "sympy",
    "sympy_main",
    "sympy_generic",
    "jev_matcher",
    "path_validator",
    "normalize",
    "normalize_input",
    "split_clauses",
    "to_token_set",
    "load_dag",
    "find_graph_files",
    "load_all_graphs",
    "get_graph",
    "get_dag",
    "list_problems",
    "get_math_context",
    "FormulaSpec",
    "Node",
    "SolutionGraph",
    "ProblemMathContext",
    "DEFAULT_THRESHOLD",
    "rank_all_nodes",
    "resolve",
    "resolve_with_score",
    "resolve_with_details",
    "resolve_exact_safe",
    "match_partial_clauses",
    "evaluate_transition",
    "find_directed_paths",
    "select_best_path",
    "is_other_method_node",
    "reachable_nodes_from",
    "get_skipped_mandatory_nodes",
    "get_skipped_optional_nodes",
]
