"""Session Lifecycle & Step Evaluation Endpoints (`web/api/v1/sessions.py`).

Pure HTTP layer: validates request DTOs, initializes reactive `TutorSession` instances
via `tutor/tutor.py`, logs turns via `web/session_logger.py`, and serializes responses.
"""

from __future__ import annotations

import uuid
from typing import Dict

from fastapi import APIRouter, HTTPException

from app.navigator import get_dag
from app.tutor import TutorSession, handle_turn, new_session
from app.web import session_logger
from app.web.schemas import (
    SessionStartRequest,
    SessionStartResponse,
    StepRequest,
    StepResponse,
)

router = APIRouter(prefix="/sessions")

# Active in-memory session store: session_id -> TutorSession
_SESSIONS: Dict[str, TutorSession] = {}


def _parse_grade(ctx: dict) -> int | None:
    """Normalize grade metadata to integer when possible."""
    grade_val = ctx.get("grade")
    if grade_val is None:
        return None
    try:
        return int(str(grade_val).replace("Grade", "").strip())
    except Exception:
        return 8


def _build_start_response(
    session_id: str,
    session: TutorSession,
    is_beginning: bool = True,
) -> SessionStartResponse:
    """Build `SessionStartResponse` DTO and open the per-session JSON replay log."""
    active_node = session.nav.next_node or session.nav.current_node
    ctx = session.problem_context or {}
    grade_val = _parse_grade(ctx)

    session_logger.init_session_log(
        session_id=session_id,
        problem_meta={
            "problem_id": session.problem_id,
            "problem_title": session.problem_title,
            "chapter": str(ctx.get("chapter", "")),
            "topic": str(ctx.get("topic", "")),
            "grade": grade_val,
        },
    )

    return SessionStartResponse(
        session_id=session_id,
        problem_id=session.problem_id,
        problem_title=session.problem_title,
        problem_text=session.problem_text,
        active_node_id=active_node.get("id") if active_node else None,
        active_label=(active_node.get("label") if active_node else None) or "Problem Statement",
        prompt=(active_node.get("prompt") if active_node else None) or session.problem_text,
        hints=list(active_node.get("hints") or []) if active_node else [],
        completed=session.completed,
        chapter=str(ctx.get("chapter", "")),
        topic=str(ctx.get("topic", "")),
        grade=grade_val,
        is_beginning=is_beginning,
        use_jev=False,
        guided=False,
        trail=[],
        history=[],
    )


@router.post("/start", response_model=SessionStartResponse)
def start_session(req: SessionStartRequest):
    """Initialize a new reactive tutoring session for `req.problem_id`."""
    if get_dag(req.problem_id) is None:
        raise HTTPException(status_code=404, detail=f"Problem '{req.problem_id}' not found.")

    session = new_session(req.problem_id)
    session_id = f"sess_{uuid.uuid4().hex[:10]}"
    _SESSIONS[session_id] = session
    return _build_start_response(session_id, session, is_beginning=True)


@router.post("/{session_id}/step", response_model=StepResponse)
def check_step(session_id: str, req: StepRequest):
    """Evaluate one student step via `tutor.handle_turn()` and persist turn telemetry."""
    if session_id not in _SESSIONS:
        raise HTTPException(status_code=404, detail="Session not found or expired.")
    session = _SESSIONS[session_id]
    if session.completed:
        raise HTTPException(status_code=400, detail="Problem is already completed. Reset to start again.")

    turn = handle_turn(req.student_input, session)
    result = turn["result"]
    verdict = turn["verdict"]
    turn_data_trail = [
        {
            "nodeId": t.get("nodeId", ""),
            "input": t.get("input", ""),
            **({"revealed": True} if t.get("revealed") else {}),
        }
        for t in session.trail
    ]
    trail_data = turn_data_trail

    turn_record = {
        "turn": len(session.history) + 1,
        "input": req.student_input,
        "verdict": verdict,
        "feedback": turn["feedback_msg"],
        "next_prompt": turn["next_prompt"],
        "hint": turn["hint"],
        "explanation": turn["explanation"],
        "is_correct": verdict in ("ACCEPT", "CONCLUSION_RIGHT"),
        "node_id": result.matched_node["id"] if result.matched_node else turn["active_id"],
        "label": turn["active_label"],
    }
    session.history.append(turn_record)
    session_logger.log_turn(
        session_id=session_id,
        turn_record=turn_record,
        completed=session.completed,
        problem_id=session.problem_id,
    )

    concl_node = turn["concl_node"]
    return StepResponse(
        verdict=verdict,
        parsed_input=req.student_input.strip(),
        active_node_id=turn["active_id"],
        active_label=turn["active_label"],
        next_prompt=turn["next_prompt"],
        feedback_message=turn["feedback_msg"],
        hint=turn["hint"],
        explanation=turn["explanation"],
        approach_only=False,
        completed=session.completed,
        fail_streak=session.fail_streak,
        claim=turn["claim_data"],
        trail=trail_data,
        history=list(session.history),
        conclusion_prompt=concl_node.get("prompt") if concl_node else None,
        conclusion_description=concl_node.get("description") if concl_node else None,
        next_is_conclusion=turn["next_is_conclusion"],
        method_id=None,
        method_label=None,
        jev=None,
        choice=None,
    )


@router.post("/{session_id}/reset", response_model=SessionStartResponse)
def reset_session(session_id: str):
    """Reset the active session cleanly back to the start of the DAG."""
    if session_id not in _SESSIONS:
        raise HTTPException(status_code=404, detail="Session not found.")
    old_session = _SESSIONS[session_id]
    new_sess = new_session(old_session.problem_id or old_session.nav.dag)
    _SESSIONS[session_id] = new_sess
    return _build_start_response(session_id, new_sess, is_beginning=True)
