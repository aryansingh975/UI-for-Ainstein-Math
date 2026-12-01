"""Lean Reactive Socratic Tutor Coordinator (`tutor/tutor.py`).

Implements the simplified 3-stage single-step loop:
1. Receive one `student_input` from `web/`
2. Forward straight to `Navigator.process_input(student_input)` (which runs
   syntax checks, SymPy math, ranker matching, path reachability, and
   step-jump detection)
3. Update `TutorSession` bookkeeping, invoke `tutor/responder.py` to
   generate Socratic feedback from `NavigatorResult`, and return the formatted
   turn dictionary to `web/`
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from app.navigator import Navigator, NavigatorResult, get_dag
from .responder import generate_reply

MAX_FAIL_STREAK = 3

# Mapping from NavigatorResult.status -> frontend-compatible StepResponse.verdict
_STATUS_TO_VERDICT: Dict[str, str] = {
    "FIRST_MATCH": "ACCEPT",
    "ADVANCED": "ACCEPT",
    "WORKING": "ACCEPT",
    "CONCLUSION_REACHED": "CONCLUSION_RIGHT",
    "STEP_JUMP": "STEP_JUMP",
    "STEP_REVEALED": "STEP_REVEALED",
    "INVALID_PATH": "WRONG_ANSWER",
    "WRONG_CLAIM": "WRONG_CLAIM",
    "UNIT_ISSUE": "UNIT_ISSUE",
    "IRRELEVANT_TRUE": "IRRELEVANT_TRUE",
    "ALREADY_AT_CURRENT_NODE": "UNPARSED",
    "NO_MATCH": "UNPARSED",
}

_RESET_FAIL_STREAK_STATUSES = frozenset({
    "FIRST_MATCH",
    "ADVANCED",
    "WORKING",
    "CONCLUSION_REACHED",
    "STEP_JUMP",
})

_INCREMENT_FAIL_STREAK_STATUSES = frozenset({
    "WRONG_CLAIM",
    "UNIT_ISSUE",
    "INVALID_PATH",
    "NO_MATCH",
})


class TutorSession:
    """Minimal reactive session state wrapping a single `Navigator` instance."""

    def __init__(self, nav: Navigator, problem_id: str = "") -> None:
        self.nav: Navigator = nav
        meta = nav.dag.get("graph_meta") or {}
        self.problem_id: str = problem_id or (meta.get("problem_uuid") if isinstance(meta, dict) else "") or ""
        self.problem_text: str = (meta.get("problem_text") if isinstance(meta, dict) else "") or ""
        self.problem_title: str = (meta.get("navigation_label") if isinstance(meta, dict) else "") or self.problem_id
        self.problem_description: str = (meta.get("description") if isinstance(meta, dict) else "") or ""
        self.problem_context: Dict[str, Any] = (meta.get("problem_context") if isinstance(meta, dict) else {}) or {}

        concl_id = nav.dag.get("conclusion_node", "conclusion")
        node_map = nav.dag.get("node_map") or {n["id"]: n for n in nav.dag.get("nodes", [])}
        self.concl_node: Optional[Dict[str, Any]] = node_map.get(concl_id)

        self.fail_streak: int = 0
        self.completed: bool = False
        self.trail: List[Dict[str, Any]] = []
        self.history: List[Dict[str, Any]] = []
        self.partial_inputs: Dict[str, List[str]] = {}


Session = TutorSession


def new_session(dag_or_problem_id: Union[str, Path, Dict[str, Any]]) -> TutorSession:
    """Create a `TutorSession` backed by `Navigator(..., start_at_root=True, emit_conclusion_status=True)`."""
    problem_id = ""
    source: Union[str, Path, Dict[str, Any]] = dag_or_problem_id
    if isinstance(dag_or_problem_id, str) and not dag_or_problem_id.endswith(".json"):
        cached = get_dag(dag_or_problem_id)
        if cached is not None:
            problem_id = dag_or_problem_id
            source = cached

    nav = Navigator(
        source,
        start_at_root=True,
        emit_conclusion_status=True,
        enable_math_checks=True,
    )
    return TutorSession(nav=nav, problem_id=problem_id)


def _revealed_step_text(node: Dict[str, Any]) -> str:
    """Return the canonical answer string to display and record when auto-revealing `node`."""
    accepts = node.get("accept") or []
    if accepts:
        return str(accepts[0]).strip()
    return str(node.get("description") or node.get("label") or "").strip()


def _reveal_next_node(session: TutorSession, result: NavigatorResult) -> Optional[NavigatorResult]:
    """Advance `Navigator` onto the immediate next valid node after `MAX_FAIL_STREAK` failures."""
    target_node = session.nav.next_node
    if not target_node:
        return None
    revealed_text = _revealed_step_text(target_node)
    advanced = session.nav.try_advance_dict(
        target_node,
        clean_input=revealed_text,
        score=1.0,
        match_type="FAIL_STREAK_REVEAL",
    )
    if advanced.status not in ("FIRST_MATCH", "ADVANCED", "CONCLUSION_REACHED"):
        return None

    session.fail_streak = 0
    session.partial_inputs.pop(target_node["id"], None)
    if advanced.status == "CONCLUSION_REACHED":
        session.completed = True
    session.trail.append({
        "input": revealed_text,
        "nodeId": target_node["id"],
        "methodId": None,
        "revealed": True,
    })
    return NavigatorResult(
        status="STEP_REVEALED",
        message=advanced.message,
        matched_node=target_node,
        current_node=advanced.current_node,
        next_node=advanced.next_node,
        score=1.0,
        match_type="FAIL_STREAK_REVEAL",
        skipped_nodes=[],
        trail=advanced.trail,
        claim=result.claim,
        method_id=advanced.method_id,
    )


def handle_turn(student_input: str, session: TutorSession) -> Dict[str, Any]:
    """Process one student step: forward to `Navigator`, update state, generate LLM reply."""
    # Step 1 & 2: Forward raw single-step input straight to Navigator (SymPy + DAG)
    result: NavigatorResult = session.nav.process_input(student_input)
    verdict = _STATUS_TO_VERDICT.get(result.status, "UNPARSED")

    # Step 3A: Update reactive TutorSession bookkeeping (or auto-reveal next node at fail_streak == 3)
    if result.status in _RESET_FAIL_STREAK_STATUSES:
        session.fail_streak = 0
    elif result.status in _INCREMENT_FAIL_STREAK_STATUSES:
        session.fail_streak += 1

    revealed_result = (
        _reveal_next_node(session, result)
        if session.fail_streak >= MAX_FAIL_STREAK
        else None
    )
    if revealed_result is not None:
        result = revealed_result
        verdict = "STEP_REVEALED"
    else:
        if result.status == "CONCLUSION_REACHED":
            session.completed = True
        if result.status == "WORKING" and result.matched_node:
            nid = result.matched_node["id"]
            cleaned_part = student_input.strip()
            parts = session.partial_inputs.setdefault(nid, [])
            if cleaned_part and cleaned_part not in parts:
                parts.append(cleaned_part)
        if result.status in ("FIRST_MATCH", "ADVANCED", "CONCLUSION_REACHED") and result.matched_node:
            nid = result.matched_node["id"]
            prior_parts = session.partial_inputs.pop(nid, [])
            cleaned_last = student_input.strip()
            all_parts = prior_parts + ([cleaned_last] if cleaned_last and cleaned_last not in prior_parts else [])
            combined_input = "; ".join(all_parts) if all_parts else student_input
            session.trail.append({
                "input": combined_input,
                "nodeId": nid,
                "methodId": None,
            })

    # Step 3B: Generate Socratic feedback/hint/prompt from NavigatorResult via LLM responder
    reply = generate_reply(
        result=result,
        verdict=verdict,
        problem_text=session.problem_text,
        student_input=student_input,
        fail_streak=session.fail_streak,
        history=session.history,
        concl_node=session.concl_node,
    )

    return {
        "result": result,
        "verdict": verdict,
        "active_id": reply["active_node_id"],
        "active_label": reply["active_label"],
        "next_prompt": reply["next_prompt"],
        "feedback_msg": reply["feedback_message"],
        "hint": reply["hint"],
        "explanation": reply["explanation"],
        "claim_data": result.claim,
        "next_is_conclusion": reply["next_is_conclusion"],
        "concl_node": session.concl_node,
    }
