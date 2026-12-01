"""Core Navigator Facade — Unified Pipeline Over Normalizer, SymPy, Text Ranker, JEV & Path Validator.

Coordinates the deterministic-first pipeline used by `tutor/`:
1. Normalize (`normalizer.normalize_input`): `{"text", "tokens", "math"}`
2. SymPy Truth & Unit Verification (`sympy/sympy_main.py` -> `sympy_generic.py`)
3. Unified Node Matching (`sympy_main` + `plugins/`, `text_ranker` + partial clauses, `jev_matcher`)
4. Path Reachability, Step-Jump & Method Checks (`path_validator.py` & `session.py`)

Returns one unified `NavigatorResult` contract to callers. Zero HTTP code.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from . import jev_matcher, path_validator, sympy
from .graph_loader import (
    SolutionGraph,
    extract_problem_math_context,
    get_math_context,
    is_optional_node,
    load_dag,
)
from .normalizer import normalize_input, to_token_set
from .session import NavigatorSession
from .sympy import sympy_main
from .text_ranker import (
    DEFAULT_THRESHOLD,
    forbidden_hit,
    has_math_or_negation,
    match_partial_clauses,
    resolve_exact_safe,
    resolve_nodes_safe,
    resolve_with_score,
)


@dataclass
class NavigatorResult:
    """Structured result emitted by `Navigator.process_input()` and `Navigator.try_advance_dict()`."""

    status: str
    """FIRST_MATCH | ADVANCED | WORKING | CONCLUSION_REACHED | STEP_JUMP | WRONG_CLAIM | UNIT_ISSUE | IRRELEVANT_TRUE | INVALID_PATH | OTHER_METHOD_MATCH | NO_MATCH | ALREADY_AT_CURRENT_NODE"""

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

    def to_dict(self) -> dict[str, Any]:
        """Serialize `NavigatorResult` to a JSON-safe dictionary."""
        return {
            "status": self.status,
            "message": self.message,
            "matched_node_id": self.matched_node["id"] if self.matched_node else None,
            "current_node_id": self.current_node["id"] if self.current_node else None,
            "next_node_id": self.next_node["id"] if self.next_node else None,
            "score": self.score,
            "match_type": self.match_type,
            "skipped_nodes": [
                {
                    "id": n["id"],
                    "label": n.get("label", ""),
                    "prompt": n.get("prompt", ""),
                    "optional": is_optional_node(n),
                }
                for n in self.skipped_nodes
            ],
            "trail": self.trail,
            "claim": self.claim,
        }


class Navigator:
    """Stateful, path-aware Socratic Navigator engine."""

    def __init__(
        self,
        dag_source: str | Path | dict[str, Any],
        threshold: float = DEFAULT_THRESHOLD,
        start_at_root: bool = False,
        emit_conclusion_status: bool = False,
        enable_math_checks: bool = True,
        jev_classifier: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None,
    ) -> None:
        self.dag: dict[str, Any] = load_dag(dag_source)
        self.threshold: float = threshold
        self.start_at_root: bool = start_at_root
        self.emit_conclusion_status: bool = emit_conclusion_status
        self.enable_math_checks: bool = enable_math_checks
        self.jev_classifier = jev_classifier
        self.session: NavigatorSession = NavigatorSession(self.dag, start_at_root=start_at_root)
        self.math_ctx = self._load_math_ctx()

    def _load_math_ctx(self) -> Any:
        meta = self.dag.get("graph_meta") or {}
        uuid = meta.get("problem_uuid") if isinstance(meta, dict) else ""
        if uuid:
            ctx = get_math_context(uuid)
            if ctx is not None:
                return ctx
        if SolutionGraph is not None and extract_problem_math_context is not None and meta:
            try:
                return extract_problem_math_context(SolutionGraph.model_validate(self.dag))
            except Exception:
                return None
        return None

    def reset(self) -> None:
        """Reset `self.session` to initial state."""
        self.session.reset()

    @property
    def current_node(self) -> dict[str, Any] | None:
        return self.session.current_node

    @property
    def next_node(self) -> dict[str, Any] | None:
        return self.session.get_next_node()

    @property
    def trail(self) -> list[str]:
        return self.session.get_trail_ids()

    def _ordered_candidates(self) -> list[dict[str, Any]]:
        """Prioritize `next_node` while keeping canonical DAG node order."""
        nodes = self.dag.get("nodes", [])
        if self.session.current_node is None:
            return nodes
        nxt = self.session.get_next_node()
        if not nxt:
            return nodes
        return [nxt] + [n for n in nodes if n.get("id") != nxt.get("id")]

    def _resolve_text_fuzzy(self, raw_input: str, candidates: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, float, str, dict | None]:
        """Run guarded lexical matching (partial-clause check on `next_node`, then guarded/global ranker)."""
        nxt = self.session.get_next_node()
        if nxt is not None:
            nxt_id = str(nxt.get("id") or "")
            partial = match_partial_clauses(raw_input, nxt, existing_have=self.session.have.get(nxt_id))
            if partial:
                if partial.get("done"):
                    return nxt, float(partial.get("score", 1.0)), "PARTIAL_CLAUSES_COMPLETED", None
                return nxt, float(partial.get("score", 1.0)), "TEXT_WORKING", {
                    "have": partial.get("have", []),
                    "message": partial.get("message", "Partial step recorded — continue."),
                }

        if self.enable_math_checks and (has_math_or_negation(raw_input) or re.search(r"\d", raw_input)):
            hit = resolve_nodes_safe(raw_input, candidates, threshold=max(self.threshold, 0.70))
            if hit:
                return hit[0], float(hit[1].get("score", 0.0)), str(hit[1].get("match_type") or "JACCARD_SIMILARITY"), None
            return None, 0.0, "NO_MATCH", None

        nodes = self.dag.get("nodes", [])
        matched_node, score, match_type, _ = resolve_with_score(raw_input, nodes, threshold=self.threshold)
        if matched_node is not None and forbidden_hit(raw_input, matched_node):
            return None, 0.0, "FORBIDDEN_HIT", None
        return matched_node, score, match_type, None

    def _match_node(self, norm: dict[str, Any], truth: dict[str, Any]) -> tuple[dict[str, Any] | None, float, str, dict | None]:
        """Dispatch `normalizer` output through Exact Match, SymPy, Text Ranker, and JEV fallback."""
        raw = norm["text"] or norm["math"]
        has_text = bool(norm["text"]) or bool(norm["tokens"])
        has_math = bool(norm["math"])
        candidates = self._ordered_candidates()
        nxt = self.session.get_next_node()
        nxt_id = str(nxt["id"]) if nxt else None

        # Pass 1: Strict exact text/token match prioritizing `next_node` (already guarded against wrong math in Stage 1)
        exact_node, exact_score, exact_type = resolve_exact_safe(raw, candidates)
        if exact_node is not None:
            return exact_node, exact_score, exact_type, None

        # Branch 1: Pure math (`not text and not tokens and math`) -> SymPy & chapter plugins
        if has_math and not has_text:
            if self.enable_math_checks:
                node, score, mtype, extra = sympy_main.match_candidates(
                    raw,
                    candidates,
                    self.dag,
                    self.math_ctx,
                    have_map=self.session.have,
                    letters=self.session.letters,
                    next_node_id=nxt_id,
                )
                if node is not None:
                    return node, score, mtype, extra

        # Branch 2: Pure text (`text and not math`) -> active plugin declaration check then lexical ranker
        elif has_text and not has_math:
            if self.enable_math_checks and nxt is not None:
                # Allow chapter plugins on next_node (e.g. 'let x be Nuri's present age...' in pair_form)
                node, score, mtype, extra = sympy_main.match_candidates(
                    raw,
                    [nxt],
                    self.dag,
                    self.math_ctx,
                    have_map=self.session.have,
                    letters=self.session.letters,
                    next_node_id=nxt_id,
                )
                if node is not None:
                    return node, score, mtype, extra

            txt_node, txt_score, txt_type, txt_extra = self._resolve_text_fuzzy(raw, candidates)
            if txt_node is not None:
                return txt_node, txt_score, txt_type, txt_extra

        # Branch 3: Mixed text + math (`text and math`) -> SymPy & plugins, then guarded lexical ranker
        else:
            if self.enable_math_checks:
                node, score, mtype, extra = sympy_main.match_candidates(
                    raw,
                    candidates,
                    self.dag,
                    self.math_ctx,
                    have_map=self.session.have,
                    letters=self.session.letters,
                    next_node_id=nxt_id,
                )
                if node is not None:
                    return node, score, mtype, extra

            txt_node, txt_score, txt_type, txt_extra = self._resolve_text_fuzzy(raw, candidates)
            if txt_node is not None:
                return txt_node, txt_score, txt_type, txt_extra

        # True arithmetic/equation off the DAG returns IRRELEVANT_TRUE without AI fallback
        if truth.get("status") == "valid":
            return None, 0.0, "NO_MATCH", None

        # Branch 4: Reachable-node JEV AI fallback when all deterministic matchers miss
        curr_id = self.session.current_node["id"] if self.session.current_node else None
        visited_ids = {str(n["id"]) for n in self.session.visited_nodes}
        reachable = path_validator.reachable_nodes_from(
            curr_id,
            self.dag,
            active_solution_paths=self.session.active_solution_paths,
            visited_ids=visited_ids,
        )
        meta = self.dag.get("graph_meta") or {}
        problem_text = meta.get("problem_text", "") if isinstance(meta, dict) else ""
        return jev_matcher.match_with_jev(
            student_input=raw,
            problem_text=problem_text,
            trail=self.session.get_trail_ids(),
            history=self.session.history,
            current_node=self.session.current_node,
            reachable_nodes=reachable,
            classifier_fn=self.jev_classifier,
        )

    def process_input(self, raw_input: str, check_other_method: bool = False) -> NavigatorResult:
        """Run Normalizer -> SymPy Truth -> Unified Node Match -> Path Validator."""
        norm = normalize_input(raw_input)
        clean_input = norm["text"] or norm["math"]
        if not clean_input:
            return NavigatorResult(
                status="NO_MATCH",
                message="Input is empty. Please enter a valid statement.",
                current_node=self.session.current_node,
                next_node=self.session.get_next_node(),
                trail=self.session.get_trail_ids(),
            )

        candidates = self._ordered_candidates()
        if self.enable_math_checks:
            declared = sympy_main.extract_letters(clean_input, candidates, self.dag)
            if declared:
                self.session.letters.update(declared)

        # Stage 1: SymPy truth / syntax / physical unit verification whenever math markers exist
        truth: Dict[str, Any] = {"status": "unchecked"}
        if self.enable_math_checks and norm["math"]:
            truth = sympy_main.check_truth(clean_input, self.dag, self.math_ctx, letters=self.session.letters)
            if truth["status"] in ("wrong_claim", "unit_issue"):
                return NavigatorResult(
                    status=truth["status"].upper(),
                    message=truth["claim"].get("message") or "Mathematical error detected.",
                    current_node=self.session.current_node,
                    next_node=self.session.get_next_node(),
                    claim=truth["claim"],
                    trail=self.session.get_trail_ids(),
                )

        # Stage 2: Unified matching across SymPy / Text Ranker / JEV Fallback
        matched_node, score, match_type, extra = self._match_node(norm, truth)
        if extra and extra.get("letters"):
            self.session.letters.update(extra["letters"])

        if matched_node is not None and match_type in ("SYMPY_WORKING", "TEXT_WORKING", "JEV_WORKING"):
            have_items = extra.get("have") if extra else None
            self.session.record_working(matched_node, raw_input=clean_input, have_items=have_items)
            return NavigatorResult(
                status="WORKING",
                message=str((extra or {}).get("message") or "Good partial step — finish the rest of this step."),
                matched_node=matched_node,
                current_node=self.session.current_node,
                next_node=self.session.get_next_node(),
                score=score,
                match_type=match_type,
                trail=self.session.get_trail_ids(),
            )

        if matched_node is None:
            if truth.get("status") == "valid":
                return NavigatorResult(
                    status="IRRELEVANT_TRUE",
                    message=f'"{clean_input}" is true, but it does not help advance a step in this problem.',
                    score=score,
                    match_type=match_type,
                    current_node=self.session.current_node,
                    next_node=self.session.get_next_node(),
                    claim={"kind": "arith", "isTrue": True, "text": clean_input},
                    trail=self.session.get_trail_ids(),
                )
            self.session.record_attempt(raw_input=clean_input, status="NO_MATCH", score=score)
            return NavigatorResult(
                status="NO_MATCH",
                message="No matching node found. Please try again.",
                score=score,
                match_type=match_type,
                current_node=self.session.current_node,
                next_node=self.session.get_next_node(),
                trail=self.session.get_trail_ids(),
            )

        # Stage 3: Single unified path validation & state update
        return self.try_advance_dict(
            matched_node,
            clean_input=clean_input,
            score=score,
            match_type=match_type,
            check_other_method=check_other_method,
        )

    def try_advance_dict(
        self,
        matched_node: dict[str, Any],
        clean_input: str = "",
        score: float = 1.0,
        match_type: str = "AI_VERIFIED",
        check_other_method: bool = False,
    ) -> NavigatorResult:
        """Advance session to `matched_node` while enforcing reachability and mandatory step-jumps."""
        matched_id = matched_node["id"]
        concl_id = self.dag.get("conclusion_node", "conclusion")

        if self.session.is_first_input():
            self.session.set_first_node(matched_node, raw_input=clean_input, score=score)
            first_status = "CONCLUSION_REACHED" if (self.emit_conclusion_status and matched_id == concl_id) else "FIRST_MATCH"
            return NavigatorResult(
                status=first_status,
                message=f"Session started. Matched node '{matched_id}' ({matched_node.get('label', '')}).",
                matched_node=matched_node,
                current_node=matched_node,
                next_node=self.session.get_next_node(),
                score=score,
                match_type=match_type,
                trail=self.session.get_trail_ids(),
            )

        current_id = self.session.current_node["id"]  # type: ignore[index]
        if matched_id == current_id:
            self.session.record_attempt(raw_input=clean_input, status="ALREADY_AT_CURRENT_NODE", matched_node=matched_node, score=score)
            return NavigatorResult(
                status="ALREADY_AT_CURRENT_NODE",
                message=f"You are already at node '{current_id}'. Provide a step to move forward.",
                matched_node=matched_node,
                current_node=self.session.current_node,
                next_node=self.session.get_next_node(),
                score=score,
                match_type=match_type,
                trail=self.session.get_trail_ids(),
            )

        path_exists, _, skipped_important = path_validator.evaluate_transition(
            from_node_id=current_id,
            to_node_id=matched_id,
            dag=self.dag,
            active_solution_paths=self.session.active_solution_paths,
            skip_routing_nodes=self.start_at_root,
        )

        if not path_exists:
            if check_other_method and path_validator.is_other_method_node(
                matched_id,
                self.session.all_solution_paths,
                self.session.active_solution_paths,
            ):
                self.session.record_attempt(raw_input=clean_input, status="OTHER_METHOD_MATCH", matched_node=matched_node, score=score)
                return NavigatorResult(
                    status="OTHER_METHOD_MATCH",
                    message=f"Node '{matched_id}' belongs to a different solving method.",
                    matched_node=matched_node,
                    current_node=self.session.current_node,
                    next_node=self.session.get_next_node(),
                    score=score,
                    match_type=match_type,
                    trail=self.session.get_trail_ids(),
                )
            self.session.record_attempt(raw_input=clean_input, status="INVALID_PATH", matched_node=matched_node, score=score)
            return NavigatorResult(
                status="INVALID_PATH",
                message="INVALID input, give a valid input.",
                matched_node=matched_node,
                current_node=self.session.current_node,
                next_node=self.session.get_next_node(),
                score=score,
                match_type=match_type,
                trail=self.session.get_trail_ids(),
            )

        if skipped_important:
            self.session.record_attempt(raw_input=clean_input, status="STEP_JUMP", matched_node=matched_node, score=score, skipped_nodes=skipped_important)
            skipped_summary = ", ".join(f"'{n['id']}' ({n.get('label', '')})" for n in skipped_important)
            return NavigatorResult(
                status="STEP_JUMP",
                message=f"STEP JUMP DETECTED. THE FOLLOWING MANDATORY NODE HAS BEEN SKIPPED -> {skipped_summary}\nMandatory intermediate node detected.",
                matched_node=matched_node,
                current_node=self.session.current_node,
                next_node=self.session.get_next_node(),
                score=score,
                match_type=match_type,
                skipped_nodes=skipped_important,
                trail=self.session.get_trail_ids(),
            )

        self.session.advance_to(matched_node, raw_input=clean_input, score=score)
        adv_status = "CONCLUSION_REACHED" if (self.emit_conclusion_status and matched_id == concl_id) else "ADVANCED"
        return NavigatorResult(
            status=adv_status,
            message=f"Advanced to node '{matched_id}' ({matched_node.get('label', '')}).",
            matched_node=matched_node,
            current_node=matched_node,
            next_node=self.session.get_next_node(),
            score=score,
            match_type=match_type,
            trail=self.session.get_trail_ids(),
        )
