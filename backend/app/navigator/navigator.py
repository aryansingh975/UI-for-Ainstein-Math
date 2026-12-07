"""Core Navigator Facade — Unified Pipeline Over Normalizer, SymPy, Text Ranker, JEV & Path Validator.

Coordinates the deterministic-first pipeline used by `tutor/`:
1. Normalize (`normalizer.normalize_input`): `{"text", "tokens", "math"}`
2. SymPy Truth & Unit Verification (`sympy/sympy_main.py` -> `sympy_generic.py`)
3. Unified Node Matching (`sympy_main` + `plugins/`, `text_ranker` + partial clauses, `jev_matcher`)
4. Path Reachability, Step-Jump & Method Checks (`path_validator.py` & `session.py`)

Returns one unified `NavigatorResult` contract to callers. Zero HTTP code.
"""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field, replace as dc_replace
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from . import jev_matcher, path_validator, plan_matcher, step_formula, sympy
from .graph_loader import (
    SolutionGraph,
    extract_problem_math_context,
    get_math_context,
    is_optional_node,
    load_dag,
)
from .normalizer import normalize_input, to_token_set
from . import math_rewriter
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


# A worked calculation: number-operator-number ('12² × 220', '3.14*64') or '= <number>'
_CALCULATION = re.compile(r"\d[\d.]*[²³]?\s*(?:[×*·⋅/+\-^]|\*\*)\s*[\d(π]|=\s*-?\d")
# An equation in letters ('3(y-5)=(x-5)', 'x+10 = 2(y+10)'): working, even with words around it
_ALGEBRA = re.compile(r"=.*(?:(?<![a-z])[a-z]\s*[-+*/]\s*\d|\d\s*\(?\s*[a-z](?![a-z]))|(?:(?<![a-z])[a-z]\s*[-+*/]\s*\d|\d\s*\(?\s*[a-z](?![a-z])).*=", re.I)


def _numbers_fit(raw: str, node: dict[str, Any]) -> bool:
    """Every number in the student's line appears in the step's own answers, hints or description."""
    found = lambda t: {n.lstrip("0") or "0" for n in re.findall(r"\d+(?:\.\d+)?", str(t).replace("²", " 2").replace("³", " 3"))}
    student = found(raw)
    if not student:
        return True
    step_text = " ".join(map(str, (node.get("accept") or []) + (node.get("hints") or []))) + " " + str(node.get("description", ""))
    return student <= found(step_text)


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
    hint: Optional[str] = None
    """Hint chosen by the navigator itself (plan phase); taken from graph.json."""
    plan: Optional[Dict[str, Any]] = None
    """Plan phase details: found / missing concept ids, checked_by."""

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
            "plan": self.plan,
        }


def _is_tautology(expr: str) -> bool:
    """True when every equation in `expr` is an identity ('x - 5 = x - 5 ; y - 5 = y - 5').

    Qwen sometimes 'rewrites' a definition ("Nuri's age = x - 5") into such identities. They are always
    true, so SymPy would accept them as ANY step (even a later one: a false 'you can't skip the steps').
    """
    import sympy as sp
    from sympy.parsing.sympy_parser import parse_expr, standard_transformations, implicit_multiplication_application
    tf = standard_transformations + (implicit_multiplication_application,)
    parts = [p for p in re.split(r"[;\n,]|\band\b", expr or "") if "=" in p]
    if not parts:
        return False
    try:
        for part in parts:
            sides = part.split("=")
            if len(sides) != 2:
                return False
            lhs, rhs = (parse_expr(x.strip(), transformations=tf) for x in sides)
            if sp.simplify(lhs - rhs) != 0:
                return False
        return True
    except Exception:
        return False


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
        plan_reader: Optional[plan_matcher.PlanReader] = plan_matcher.openrouter_plan_reader,
        formula_reader: Optional[plan_matcher.FormulaReader] = plan_matcher.openrouter_formula_reader,
        math_reader: Optional[math_rewriter.MathReader] = math_rewriter.openrouter_math_reader,
    ) -> None:
        self.dag: dict[str, Any] = load_dag(dag_source)
        self.threshold: float = threshold
        self.start_at_root: bool = start_at_root
        self.emit_conclusion_status: bool = emit_conclusion_status
        self.enable_math_checks: bool = enable_math_checks
        self.jev_classifier = jev_classifier
        self.plan_reader = plan_reader
        self.formula_reader = formula_reader
        self.math_reader = math_reader
        self._rewrite_used: Optional[str] = None
        self.session: NavigatorSession = NavigatorSession(self.dag, start_at_root=start_at_root)
        self.math_ctx = self._load_math_ctx()

    # ------------------------------------------------------------------
    # Per-method equation: x can mean different things in different methods
    # (mother-daughter: x = daughter in Method 1, x = mother in Method 2)
    # ------------------------------------------------------------------
    def _method_equations(self) -> dict[str, str]:
        return {
            str(n["id"]): str(n["sympy_equation"])
            for n in self.dag.get("nodes", [])
            if n.get("type") == "method" and n.get("sympy_equation")
        }

    def _active_method(self) -> Optional[str]:
        if self.session.locked_method_id:
            return self.session.locked_method_id
        methods = self._method_equations()
        on = {m for m in methods if all(m in p for p in self.session.active_solution_paths)}
        return next(iter(on)) if len(on) == 1 else None

    def _ctx(self) -> Any:
        """Math context with the equation of the method the student is following (when known)."""
        eq = self._method_equations().get(self._active_method() or "")
        if eq and self.math_ctx is not None and hasattr(self.math_ctx, "equation"):
            return dc_replace(self.math_ctx, equation=eq)
        return self.math_ctx

    def _check_truth(self, text: str) -> Dict[str, Any]:
        """SymPy truth check; while the method is not known, wrong only if wrong for every method's equation."""
        methods = self._method_equations()
        if not methods or self._active_method() or self.math_ctx is None or not hasattr(self.math_ctx, "equation"):
            return sympy_main.check_truth(text, self.dag, self._ctx(), letters=self.session.letters)
        first: Optional[Dict[str, Any]] = None
        for eq in dict.fromkeys(methods.values()):
            t = sympy_main.check_truth(text, self.dag, dc_replace(self.math_ctx, equation=eq), letters=self.session.letters)
            if t["status"] not in ("wrong_claim", "unit_issue"):
                return t
            first = first or t
        return first or {"status": "unchecked"}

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

    def _after_plan_ids(self) -> set[str]:
        """While the plan is pending: the first real steps after it (method nodes skipped).

        Their "this line is wrong" verdicts still reach the student, so wrong working written
        before the plan is not hidden behind "describe your plan".
        """
        if not self.plan_pending:
            return set()
        plan = self.session.get_next_node()
        nodes = {str(n.get("id")): n for n in self.dag.get("nodes", [])}
        kids = lambda nid: [str(e["to"]) for e in self.dag.get("edges", []) if str(e.get("from")) == nid]
        out: set[str] = set()
        for k in kids(str(plan.get("id"))) if plan else []:
            out.update(kids(k) if (nodes.get(k) or {}).get("type") == "method" else [k])
        return out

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
                    self._ctx(),
                    have_map=self.session.have,
                    letters=self.session.letters,
                    next_node_id=nxt_id,
                    wrong_ids=self._after_plan_ids(),
                )
                if node is not None or mtype in ("SYMPY_WRONG_CLAIM", "SKIPPED_WORKING"):
                    return node, score, mtype, extra

        # Branch 2: Pure text (`text and not math`) -> active plugin declaration check then lexical ranker
        elif has_text and not has_math:
            if self.enable_math_checks and nxt is not None:
                # Allow chapter plugins on next_node (e.g. 'let x be Nuri's present age...' in pair_form)
                node, score, mtype, extra = sympy_main.match_candidates(
                    raw,
                    [nxt],
                    self.dag,
                    self._ctx(),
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
                    self._ctx(),
                    have_map=self.session.have,
                    letters=self.session.letters,
                    next_node_id=nxt_id,
                    wrong_ids=self._after_plan_ids(),
                )
                if node is not None or mtype in ("SYMPY_WRONG_CLAIM", "SKIPPED_WORKING"):
                    return node, score, mtype, extra

            txt_node, txt_score, txt_type, txt_extra = self._resolve_text_fuzzy(raw, candidates)
            if txt_node is not None:
                return txt_node, txt_score, txt_type, txt_extra

        # True arithmetic/equation off the DAG returns IRRELEVANT_TRUE without AI fallback
        if truth.get("status") == "valid":
            return None, 0.0, "NO_MATCH", None

        # A step's general formula first ('volume of big cylinder = pir^2h'): WORKING, values come next.
        # After exact/SymPy/text matching (accepted answers still advance), before Jev (which may over-accept).
        if step_formula.matches_step_formula(raw, nxt, self.dag):
            return nxt, 1.0, "FORMULA_WORKING", {"message": "Right formula. Now use it to find the value."}

        # Branch 3b: words + maths SymPy could not place: Qwen rewrites it as plain maths, SymPy decides.
        # Before Jev, so an LLM never accepts a wrong value ('... which is 99000' was taken by Jev).
        if self.enable_math_checks and math_rewriter.has_words(raw):
            fixed = math_rewriter.rewrite(raw, self.dag, self.session.letters, self.math_reader)
            if fixed and _is_tautology(fixed):
                fixed = None   # a definition rewritten into identities: it proves nothing, so it matches no step
            self._rewrite_used = fixed
            if fixed:
                t2 = self._check_truth(fixed)
                if t2["status"] in ("wrong_claim", "unit_issue"):
                    return None, 0.0, "SYMPY_WRONG_CLAIM", {"claim": {**t2["claim"], "text": raw}}
                node, score, mtype, extra = sympy_main.match_candidates(
                    fixed, candidates, self.dag, self._ctx(),
                    have_map=self.session.have, letters=self.session.letters,
                    next_node_id=nxt_id, wrong_ids=self._after_plan_ids(),
                )
                if node is not None or mtype in ("SYMPY_WRONG_CLAIM", "SKIPPED_WORKING"):
                    return node, score, mtype, extra
                if t2["status"] == "valid":
                    return None, 0.0, "NO_MATCH", None   # true maths that is not a step: no Jev guess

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
        node, score, kind, extra = jev_matcher.match_with_jev(
            student_input=raw,
            problem_text=problem_text,
            trail=self.session.get_trail_ids(),
            history=self.session.history,
            current_node=self.session.current_node,
            reachable_nodes=reachable,
            classifier_fn=self.jev_classifier,
        )
        # Jev judges by meaning, not maths: 'mother = 3x' looks like the step 'mother = 5x'.
        # Every number the student wrote must be one the step itself uses; otherwise it is a wrong try at that step.
        if node is not None and node.get("type") == "step" and not _numbers_fit(raw, node):
            return None, 0.0, "JEV_WRONG_NUMBERS", {"node": node}
        return node, score, kind, extra

    @property
    def plan_pending(self) -> bool:
        """True when the next node is an unanswered "Describe your plan" node."""
        return plan_matcher.is_plan_node(self.session.get_next_node())

    def _jev_method(self, raw: str, methods: list[dict[str, Any]]) -> Optional[str]:
        """Jev picks one of the plan node's methods; None when offline or unsure."""
        meta = self.dag.get("graph_meta") or {}
        node, _score, _kind, _extra = jev_matcher.match_with_jev(
            student_input=raw,
            problem_text=meta.get("problem_text", "") if isinstance(meta, dict) else "",
            trail=self.session.get_trail_ids(),
            history=self.session.history,
            current_node=self.session.current_node,
            reachable_nodes=methods,
            classifier_fn=self.jev_classifier,
        )
        return str(node["id"]) if node else None

    def process_plan(self, raw_input: str, use_llm: bool = True) -> NavigatorResult:
        """Check a plan on the pending plan node (`plan_matcher`); on accept, lock the method and move on."""
        node = self.session.get_next_node()
        assert node is not None
        out = plan_matcher.check_plan(
            raw_input, node, self.dag, self.session.plan,
            reader=self.plan_reader if use_llm else None,
            jev=self._jev_method,
            formula_reader=self.formula_reader if use_llm else None,
        )
        return self._plan_result(node, out, raw_input)

    def reveal_plan(self, raw_input: str = "") -> Optional[NavigatorResult]:
        """Reveal the pending plan (tutor's third-failure rule while the plan is pending)."""
        node = self.session.get_next_node()
        if not plan_matcher.is_plan_node(node):
            return None
        return self._plan_result(node, plan_matcher.reveal_plan(node, self.dag, self.session.plan), raw_input)

    def _plan_result(self, node: dict[str, Any], out: "plan_matcher.PlanOutcome", raw_input: str) -> NavigatorResult:
        plan_info = {"found": out.found, "missing": out.missing, "checked_by": out.checked_by}
        if out.status in ("PLAN_ACCEPTED", "PLAN_REVEALED"):
            self.session.advance_to(node, raw_input=raw_input, score=1.0)
            if out.method_id:
                self.session.lock_method(out.method_id)
            return NavigatorResult(
                status=out.status,
                message=out.message,
                matched_node=node,
                current_node=self.session.current_node,
                next_node=self.session.get_next_node(),
                score=1.0,
                match_type="PLAN_" + out.checked_by.upper(),
                trail=self.session.get_trail_ids(),
                method_id=out.method_id,
                plan=plan_info,
            )
        self.session.record_attempt(raw_input=raw_input, status=out.status, matched_node=node)
        message = out.message
        if (out.status == "PLAN_WRONG" and not out.found and out.message == node.get("retry_response")
                and re.search(r"\d", raw_input) and "=" not in raw_input):
            # An answer, not a plan ('Nuri is 60 years old and Sonu is 25'): no "use that idea" (there is none)
            prompt = node.get("prompt") or "Describe your plan."
            message = f"Before giving an answer, {prompt[0].lower()}{prompt[1:]}"
        return NavigatorResult(
            status=out.status,
            message=message,
            matched_node=None,
            current_node=self.session.current_node,
            next_node=node,
            match_type="PLAN_" + out.checked_by.upper(),
            trail=self.session.get_trail_ids(),
            hint=out.hint,
            plan=plan_info,
        )

    def process_input(self, raw_input: str, check_other_method: bool = False) -> NavigatorResult:
        """Plan phase for words while a plan is pending; otherwise the step pipeline.

        Pure maths while the plan is pending still runs the step pipeline (wrong claims, step jumps).
        If that maths moves onto a method's step, the plan counts as done (shown through working).
        """
        pending = self.plan_pending
        self._rewrite_used = None
        result = self._process_step(raw_input, check_other_method, plan_pending=pending)
        working = self._rewrite_used or raw_input   # the plain-maths version, when Qwen rewrote the line
        # a long wordy solution that only got partly placed ('Let H be ... H+C=55 ... 4H+2C=150 ... H=20 ... C=35')
        partly = (result.status == "WORKING" and raw_input.count("=") >= 2 and math_rewriter.has_words(raw_input))
        if (result.status in ("WRONG_CLAIM", "STEP_JUMP", "IRRELEVANT_TRUE") or partly) and self.enable_math_checks:
            # Words mixed with maths can be misread: Qwen rewrites it as plain maths, the same checkers decide
            fixed = math_rewriter.rewrite(raw_input, self.dag, self.session.letters, self.math_reader)
            if fixed and _is_tautology(fixed):
                fixed = None
            if fixed and fixed.strip() != raw_input.strip():
                retry = self._process_step(fixed, check_other_method, plan_pending=pending)
                if retry.status in ("FIRST_MATCH", "ADVANCED", "WORKING", "CONCLUSION_REACHED") and not (partly and retry.status == "WORKING"):
                    result, working = retry, fixed
        if result.status in ("FIRST_MATCH", "ADVANCED") and self.enable_math_checks:
            result = self._advance_chain(working, result)
            if working != raw_input and result.status in ("FIRST_MATCH", "ADVANCED"):
                # the rewrite has only the maths; the student's own words may hold the final answer
                result = self._advance_chain(raw_input, result)
        jumped = self._answer_before_steps(raw_input, result) if self.enable_math_checks else None
        if jumped is not None:
            return jumped
        if pending and result.status == "NO_MATCH" and self.plan_pending and raw_input.strip():
            # Maths that is neither the plan formula nor a step: a plan try, with the graph's hint
            # words in it ('M = 8V where V = V1 + V2'): Qwen may still read the plan
            return self.process_plan(raw_input.strip(), use_llm=math_rewriter.has_words(raw_input))
        if pending and not self.session.plan.done and not plan_matcher.is_plan_node(self.session.get_next_node()):
            self.session.plan.done = True
            self.session.plan.method_id = self.session.locked_method_id
        return result

    def _answer_before_steps(self, raw_input: str, result: NavigatorResult) -> Optional[NavigatorResult]:
        """A line that is only part of a step but also states a LATER step's answer ('x - 5 = 3(y - 5), x = 50, y = 20'):
        the answer is correct but the mandatory working before it is missing -> STEP_JUMP."""
        done = result.matched_node
        if result.status != "WORKING" or done is None:
            return None
        ahead: list[dict[str, Any]] = []
        for path in self.session.active_solution_paths:
            if str(done.get("id")) not in path:
                continue
            nodes = {str(n.get("id")): n for n in self.dag.get("nodes", [])}
            for nid in path[path.index(str(done.get("id"))) + 1:]:
                n = nodes.get(str(nid))
                if n and n.get("type") in ("step", "conclusion") and not n.get("optional") and n not in ahead:
                    ahead.append(n)
        if not ahead:
            return None
        clauses = [c.strip() for c in re.split(r"[,;\n]|\.\s", raw_input) if "=" in c]
        for i in range(len(clauses)):
            tail = ", ".join(clauses[i:])
            for node in ahead:
                if sympy_main.match_node(tail, node, self.dag, self._ctx(), letters=self.session.letters).get("accepted"):
                    self.session.record_attempt(raw_input=raw_input.strip(), status="STEP_JUMP", matched_node=node, score=1.0, skipped_nodes=[done])
                    return NavigatorResult(
                        status="STEP_JUMP",
                        message="Your answer is correct, but you can't skip the steps.",
                        matched_node=node,
                        current_node=self.session.current_node,
                        next_node=done,
                        skipped_nodes=[done],
                        trail=self.session.get_trail_ids(),
                    )
        return None

    def _nodes_ahead(self) -> list[dict[str, Any]]:
        """Step/conclusion nodes after the current node on the active paths, in path order."""
        cur = self.session.current_node["id"] if self.session.current_node else None
        nodes = {str(n.get("id")): n for n in self.dag.get("nodes", [])}
        out: list[dict[str, Any]] = []
        for path in self.session.active_solution_paths:
            if cur not in path:
                continue
            for nid in path[path.index(cur) + 1:]:
                n = nodes.get(str(nid))
                if n and n.get("type") in ("step", "conclusion") and n not in out:
                    out.append(n)
        return out

    def _advance_chain(self, raw_input: str, result: NavigatorResult) -> NavigatorResult:
        """One line with several steps ('3(y-5)=x-5, 2(y+10)=x+10, so x=50 and y=20. Nuri is 50 ...').

        After a step is accepted, the same line is checked (SymPy + chapter plugins) against the steps
        ahead; each one it fully answers is accepted too, so the student is not asked for it again.
        """
        last = result
        # Only a line with several statements of working; a single answer ('892262.4 g') stays one step
        parts = re.split(r"[;\n]|,|\.(?!\d)|\b(?:and|so|then|hence|therefore)\b", raw_input)
        if sum(1 for p in parts if "=" in p) < 2 and raw_input.count("=") < 3:
            # one statement; but a long chain 'a = b = c = d' (3+ '=') is several steps
            return last
        for _ in range(len(self.dag.get("nodes", []))):
            hit = None
            # The final answer is the line's last sentence ('... y=20. Nuri is 50 years old and Sonu is 20 years old')
            last_sentence = next((p.strip() for p in reversed(re.split(r"[;\n]|\.(?!\d)", raw_input)) if p.strip()), raw_input)
            for node in self._nodes_ahead():
                values = " and ".join(
                    p.strip() for p in re.split(r"[;,\n]", raw_input)
                    if re.fullmatch(r"\s*[a-z]\s*=\s*-?\d+(?:\.\d+)?\s*", p)
                )
                # the answer sentences at the end, together ('Nuri is 50 years old. Sonu is 20 years old')
                pieces = [p.strip() for p in re.split(r"[;,\n]|\.(?!\d)", raw_input) if p.strip()]
                tail: list[str] = []
                for p in reversed(pieces):
                    if "=" in p:
                        break
                    tail.insert(0, p)
                if node.get("type") == "conclusion":
                    texts = [raw_input, last_sentence, values, " and ".join(tail)]
                else:
                    # each statement on its own too ('x = 6' inside '5x + 6 = 3(x + 6), 2x = 12, x = 6. The daughter ...'),
                    # last first; the whole line already passed the truth check
                    texts = [raw_input] + [p for p in reversed(pieces) if "=" in p]
                if any(
                    sympy_main.match_node(
                        t, node, self.dag, self._ctx(),
                        existing_have=self.session.have.get(str(node["id"])), letters=self.session.letters,
                    ).get("accepted")
                    # a final answer in words ('The daughter is 6 years old') is matched by text
                    or (node.get("type") == "conclusion" and t and resolve_exact_safe(t, [node])[0] is not None)
                    for t in texts
                ):
                    hit = node
                    break
            if hit is None:
                break
            nxt = self.try_advance_dict(hit, clean_input=raw_input.strip(), score=1.0, match_type="SYMPY_CHAIN")
            if nxt.status not in ("ADVANCED", "CONCLUSION_REACHED"):
                break
            last = nxt
            if nxt.status == "CONCLUSION_REACHED":
                break
        return last

    def _words_match_step(self, raw_input: str) -> bool:
        """Read-only probe: does this wordy line match a real step (not a plan)?"""
        norm = normalize_input(raw_input)
        truth: Dict[str, Any] = {"status": "unchecked"}
        if self.enable_math_checks and norm["math"]:
            truth = self._check_truth(norm["text"] or norm["math"])
            if truth["status"] in ("wrong_claim", "unit_issue"):
                return False
        node, _score, match_type, _extra = self._match_node(norm, truth)
        return node is not None and node.get("type") == "step" and match_type not in ("JEV_WRONG_NUMBERS", "SKIPPED_WORKING", "SYMPY_WRONG_CLAIM")

    def _process_step(self, raw_input: str, check_other_method: bool = False, plan_pending: bool = False) -> NavigatorResult:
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

        # Mandatory: letters must be named before equations use them (the plan's 'naming' idea, or 'let x be ...')
        if plan_pending:
            pnode = self.session.get_next_node()
            named = plan_matcher.naming_concept(pnode) if pnode else None
            if named and named["id"] not in self.session.plan.found and plan_matcher._concept_hit(plan_matcher._norm(raw_input), named):
                self.session.plan.found.append(named["id"])   # 'Let Nuri age x and Sonu y.' inside a working line counts as naming
            if pnode and plan_matcher.variables_undeclared(raw_input, pnode, self.dag, self.session.plan, self.session.letters):
                return self._plan_result(pnode, plan_matcher.need_variables(pnode, self.dag, self.session.plan), raw_input.strip())

        # Plan phase: a plan in words goes to `plan_matcher` (letters declared above are kept).
        # Words + a calculation ('volume of big cylinder = 3.14 × 12² × 220 = 99475.2') is working, not a plan:
        # a whole-plan formula is still accepted as the plan, otherwise the step pipeline below checks it
        # (NO_MATCH falls back to the plan check in `process_input`).
        # A working step's formula at the plan step ('cylinder volume = pi*r^2*h'): the calculation has started,
        # so the plan is skipped (as with any correct working) and the formula counts toward that step
        if plan_pending and step_formula.is_formula_line(raw_input):
            nodes = {str(n.get("id")): n for n in self.dag.get("nodes", [])}
            first = sorted(self._after_plan_ids())
            # the first working steps, then every later step in path order ('V = V1 + V2', 'M = 8V')
            ordered = first + [str(nid) for path in self.session.active_solution_paths for nid in path if str(nid) not in first]
            for nid in dict.fromkeys(ordered):
                node = nodes.get(nid)
                if node and node.get("type") == "step" and step_formula.matches_step_formula(raw_input, node, self.dag):
                    method = next((m for path in self.session.active_solution_paths if nid in path
                                   for m in path if (nodes.get(str(m)) or {}).get("type") == "method"), None)
                    self.session.plan.done = True
                    if method:
                        self.session.plan.method_id = str(method)
                        self.session.lock_method(str(method))
                    self.session.record_working(node, raw_input=clean_input)
                    soon = node is self.session.get_next_node()
                    return NavigatorResult(
                        status="WORKING",
                        message="Right formula. Now use it to find the value." if soon else "Right formula.",
                        matched_node=node,
                        current_node=self.session.current_node,
                        next_node=self.session.get_next_node(),
                        score=1.0,
                        match_type="FORMULA_WORKING",
                        trail=self.session.get_trail_ids(),
                    )

        if plan_pending and norm["text"]:
            if not _CALCULATION.search(raw_input) and not _ALGEBRA.search(raw_input):
                # The right final answer in words ('Nuri is 50 years old. Sonu is 20 years old') is not a plan:
                # "Your answer is correct, but you can't skip Describe the Plan"
                concl = next((n for n in self.dag.get("nodes", []) if n.get("type") == "conclusion"), None)
                plan_node = self.session.get_next_node() or {}
                has_plan_idea = any(plan_matcher._concept_hit(plan_matcher._norm(raw_input), c) for c in plan_node.get("concepts_required") or [])
                # a plan that names both ratios ('simplify 72 : 96 and compare it with 3 : 4') is a plan, not a final answer
                if concl and self.enable_math_checks and not has_plan_idea and (
                    sympy_main.match_node(raw_input, concl, self.dag, self._ctx(), letters=self.session.letters).get("accepted")
                    or resolve_exact_safe(raw_input, [concl])[0] is not None
                ):
                    plan_node = self.session.get_next_node()
                    self.session.record_attempt(raw_input=clean_input, status="STEP_JUMP", matched_node=concl, score=1.0, skipped_nodes=[plan_node])
                    return NavigatorResult(
                        status="STEP_JUMP",
                        message="Correct answer, but the steps before it are missing.",
                        matched_node=concl,
                        current_node=self.session.current_node,
                        next_node=plan_node,
                        skipped_nodes=[plan_node],
                        trail=self.session.get_trail_ids(),
                    )
                # 1. the plan checker goes first, on a copy of the plan state (nothing is committed yet)
                trial = copy.deepcopy(self.session.plan)
                out = plan_matcher.check_plan(
                    raw_input.strip(), plan_node, self.dag, trial,
                    reader=self.plan_reader, jev=self._jev_method, formula_reader=self.formula_reader,
                )
                no_plan_found = out.status in ("PLAN_WRONG", "PLAN_REVEALED") and not trial.found
                # 2. no plan idea found: the line may be a calculation step ('10 years after, Nuri age x+10 ...').
                #    It falls through to the step pipeline, which still enforces the mandatory steps
                #    (skipped working / direct conclusion -> STEP_JUMP). The failed plan try is not counted.
                if not (no_plan_found and self._words_match_step(raw_input)):
                    self.session.plan.__dict__.update(trial.__dict__)
                    return self._plan_result(plan_node, out, raw_input.strip())
            plan_node = self.session.get_next_node()
            out = plan_matcher.check_formula_plan(raw_input.strip(), plan_node, self.dag, self.session.plan)
            if out is not None:
                return self._plan_result(plan_node, out, raw_input.strip())

        # Stage 1: SymPy truth / syntax / physical unit verification whenever math markers exist
        truth: Dict[str, Any] = {"status": "unchecked"}
        if self.enable_math_checks and norm["math"]:
            truth = self._check_truth(clean_input)
            if truth["status"] in ("wrong_claim", "unit_issue"):
                return NavigatorResult(
                    status=truth["status"].upper(),
                    message=truth["claim"].get("message") or "Mathematical error detected.",
                    current_node=self.session.current_node,
                    next_node=self.session.get_next_node(),
                    claim=truth["claim"],
                    trail=self.session.get_trail_ids(),
                )

        # Plan phase, pure maths: a whole plan written as a formula ('M = 8(V1 + V2)') is checked by SymPy
        if plan_pending and not norm["text"]:
            plan_node = self.session.get_next_node()
            out = plan_matcher.check_formula_plan(
                raw_input.strip(), plan_node, self.dag, self.session.plan,
                reader=self.formula_reader, jev=self._jev_method,
            )
            if out is not None:
                return self._plan_result(plan_node, out, raw_input.strip())

        # Stage 2: Unified matching across SymPy / Text Ranker / JEV Fallback
        matched_node, score, match_type, extra = self._match_node(norm, truth)
        if extra and extra.get("letters"):
            self.session.letters.update(extra["letters"])

        if matched_node is not None and match_type in ("SYMPY_WORKING", "TEXT_WORKING", "JEV_WORKING", "FORMULA_WORKING"):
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
            if match_type == "JEV_WRONG_NUMBERS" and extra and extra.get("node"):
                node = extra["node"]
                self.session.record_attempt(raw_input=clean_input, status="WRONG_STEP", matched_node=node, score=0.0)
                return NavigatorResult(
                    status="WRONG_STEP",
                    message="That doesn't match the question. Check the numbers you used.",
                    matched_node=node,
                    current_node=self.session.current_node,
                    next_node=self.session.get_next_node(),
                    trail=self.session.get_trail_ids(),
                )
            if match_type == "SKIPPED_WORKING" and extra and extra.get("node"):
                node = extra["node"]
                hint = (node.get("hints") or [node.get("prompt") or "Show your working."])[0]
                self.session.record_attempt(raw_input=clean_input, status="SKIPPED_WORKING", matched_node=node, score=0.0)
                return NavigatorResult(
                    status="SKIPPED_WORKING",
                    message=extra.get("message") or f"Your answer is correct, but you can't skip the working for {node.get('label', 'this step')}. {hint}",
                    matched_node=node,
                    current_node=self.session.current_node,
                    next_node=self.session.get_next_node(),
                    trail=self.session.get_trail_ids(),
                )
            if match_type == "SYMPY_WRONG_CLAIM" and extra and extra.get("claim"):
                # A chapter plugin on the current step found the mistake (e.g. a solve step that doesn't follow)
                return NavigatorResult(
                    status="WRONG_CLAIM",
                    message=extra["claim"].get("message") or "Mathematical error detected.",
                    current_node=self.session.current_node,
                    next_node=self.session.get_next_node(),
                    claim=extra["claim"],
                    trail=self.session.get_trail_ids(),
                )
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

    def _accept_early(self, node: dict[str, Any], skipped: list[dict[str, Any]], clean_input: str,
                      score: float, match_type: str) -> Optional["NavigatorResult"]:
        """A correct step done before its turn is accepted when it does not need the skipped steps.

        Opt-in per step with `depends_on` in graph.json (e.g. the small cylinder's volume does not need the
        big one's; the total volume needs both). Without `depends_on` the order stays strict (STEP_JUMP).
        """
        deps = node.get("depends_on")
        if deps is None or node.get("type") != "step" or str(node["id"]) in self.session.done_early:
            return None
        blocking = [n for n in skipped if n.get("type") not in ("choice", "method")
                    and (n.get("type") != "step" or n.get("id") in deps)]
        if blocking:
            return None
        nid = str(node["id"])
        self.session.done_early.add(nid)
        if self.plan_pending:                       # correct working: the plan counts as done
            self.session.plan.done = True
        nodes = {str(n.get("id")): n for n in self.dag.get("nodes", [])}
        method = next((m for path in self.session.active_solution_paths if nid in path for m in path
                       if (nodes.get(str(m)) or {}).get("type") == "method"), None)
        if method and not self.session.locked_method_id:
            self.session.lock_method(str(method))
            self.session.plan.method_id = self.session.plan.method_id or str(method)
        self.session.record_attempt(raw_input=clean_input, status="EARLY_STEP", matched_node=node, score=score)
        return NavigatorResult(
            status="EARLY_STEP",
            message=f"'{nid}' done early (it does not need the skipped steps).",
            matched_node=node,
            current_node=self.session.current_node,
            next_node=self.session.get_next_node(),
            score=score,
            match_type=match_type,
            trail=self.session.get_trail_ids(),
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
        # A step done earlier (written again) is not a mistake: same answer as repeating the current step
        if matched_id == current_id or matched_id in self.session.get_trail_ids():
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
            early = self._accept_early(matched_node, skipped_important, clean_input, score, match_type)
            if early is not None:
                return early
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
        # steps already done early are ticked off when their turn comes
        nxt = self.session.get_next_node()
        while nxt is not None and str(nxt.get("id")) in self.session.done_early:
            self.session.advance_to(nxt, raw_input="(done earlier)", score=1.0)
            nxt = self.session.get_next_node()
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
