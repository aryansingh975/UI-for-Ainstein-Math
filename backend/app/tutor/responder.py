"""Socratic LLM Dialogue Responder (`tutor/responder.py`).

Generates student-facing Socratic feedback exclusively from `NavigatorResult`
without ever modifying DAG truth or navigation decisions. Automatically falls
back to deterministic templates during offline tests, missing keys, API errors,
or accidental answer leaks.
"""

from __future__ import annotations

import json
import logging
import os
import re
import urllib.error
from typing import Any, Dict, List, Optional

from app.navigator import NavigatorResult
from . import openrouter_client

logger = logging.getLogger(__name__)
DEFAULT_RESPONDER_MODEL = "qwen/qwen3.5-flash-02-23"


def pick_hint(result: NavigatorResult, fail_streak: int) -> Optional[str]:
    """Select the appropriate progressive hint for the current/next target node."""
    if result.status in ("FIRST_MATCH", "ADVANCED", "WORKING", "CONCLUSION_REACHED", "STEP_JUMP", "STEP_REVEALED"):
        return None
    target = (result.skipped_nodes[0] if result.skipped_nodes else None) or result.next_node or result.current_node
    hints = (target or {}).get("hints") or []
    if not hints:
        return None
    idx = max(0, fail_streak - 1) % len(hints)
    return hints[idx]


def format_claim_explanation(claim: Optional[Dict[str, Any]]) -> str:
    """Format a structured claim error or working note into a clear readable sentence."""
    if not claim or not isinstance(claim, dict):
        return ""
    if claim.get("message"):
        return str(claim["message"]).strip()
    kind = claim.get("kind")
    text = str(claim.get("text") or "").strip()
    is_true = claim.get("isTrue") if "isTrue" in claim else claim.get("is_true")
    if kind == "arith":
        lhs, rhs = claim.get("lhs"), claim.get("rhs")
        lv, rv = claim.get("lhsVal") or claim.get("lhs_val"), claim.get("rhsVal") or claim.get("rhs_val")
        if lhs is not None and rhs is not None and lv is not None and rv is not None:
            verdict_txt = "holds." if is_true else "does not hold."
            return f'{lhs} is {lv:g} and {rhs} is {rv:g}, so "{text}" {verdict_txt}'
    if text:
        return f'"{text}"'
    return ""


def _revealed_text_for(result: NavigatorResult) -> str:
    """Extract readable answer text from a `STEP_REVEALED` result's `matched_node`."""
    node = result.matched_node or {}
    accepts = node.get("accept") or []
    if accepts:
        return str(accepts[0]).strip()
    return str(node.get("description") or node.get("label") or "").strip()


def _resolve_prompt_state(result: NavigatorResult, concl_node: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Compute active node ID, label, next prompt, and conclusion status from `NavigatorResult`."""
    concl_id = (concl_node or {}).get("id", "conclusion")
    if result.status == "CONCLUSION_REACHED" or (result.status == "STEP_REVEALED" and not result.next_node):
        return {
            "active_node_id": concl_id,
            "active_label": (concl_node or {}).get("label") or "Final Answer",
            "next_prompt": (concl_node or {}).get("prompt") or "Problem solved!",
            "next_is_conclusion": True,
        }

    focus = result.next_node or result.current_node or concl_node
    active_id = focus.get("id") if focus else None
    active_label = focus.get("label") if focus else None
    next_prompt = focus.get("prompt") if focus else None

    if result.status == "STEP_JUMP" and result.skipped_nodes:
        skipped = result.skipped_nodes[0]
        next_prompt = skipped.get("prompt") or next_prompt
        active_label = skipped.get("label") or active_label
        active_id = skipped.get("id") or active_id

    return {
        "active_node_id": active_id,
        "active_label": active_label,
        "next_prompt": next_prompt,
        "next_is_conclusion": active_id == concl_id,
    }


def _deterministic_feedback(
    result: NavigatorResult,
    verdict: str,
    claim_explanation: str,
    concl_node: Optional[Dict[str, Any]],
) -> str:
    """Build deterministic Socratic feedback when LLM phrasing is off, offline, or guarded."""
    status = result.status
    if status in ("FIRST_MATCH", "ADVANCED"):
        return "That's correct."
    if status == "WORKING":
        return "Good start — keep going! What else is needed for this step?"
    if status == "CONCLUSION_REACHED":
        return (concl_node or {}).get("description") or "Your solution is complete."
    if status == "STEP_REVEALED":
        revealed = _revealed_text_for(result)
        lbl = (result.matched_node or {}).get("label") or "this step"
        prefix = f"🔴 {claim_explanation} " if claim_explanation else ""
        return f"{prefix}Since that was your third try, here is {lbl}: {revealed}."
    if status == "STEP_JUMP" and result.skipped_nodes:
        skipped = result.skipped_nodes[0]
        lbl = skipped.get("label") or skipped.get("id") or "an earlier step"
        prompt = skipped.get("prompt") or "what is the intermediate step?"
        return f"That jumps ahead of {lbl}. Please show your work step-by-step first: {prompt}"
    if status == "INVALID_PATH":
        return "That does not follow from your current step yet. Check the active path and try the next step."
    if status == "ALREADY_AT_CURRENT_NODE":
        return "You have already completed that step. What comes next?"
    if status == "WRONG_CLAIM":
        if claim_explanation:
            return f"🔴 {claim_explanation} Fix this step and try again."
        return "This step contains a mathematical mistake. Fix the calculation and try again."
    if status == "UNIT_ISSUE":
        return (result.claim or {}).get("message") or "Check the physical unit on this step."
    if status == "IRRELEVANT_TRUE":
        raw_txt = (result.claim or {}).get("text") or "That"
        return f'"{raw_txt}" is true, but it does not yet help answer this question.'
    return "I could not match that to a step yet. Try writing a calculation or statement for the current prompt."


def _leaks_unsolved_answer(reply_text: str, result: NavigatorResult, problem_text: str, student_input: str, hint: Optional[str]) -> bool:
    """Reject LLM wording if it exposes numeric answers from uncompleted upcoming/skipped steps."""
    if result.status == "CONCLUSION_REACHED":
        return False
    protected_nodes = [n for n in [result.next_node, *result.skipped_nodes] if n]
    if not protected_nodes:
        return False

    num_re = r"(?<![A-Za-z])\d+(?:\.\d+)?"
    revealed_ctx = _revealed_text_for(result) if result.status == "STEP_REVEALED" else ""
    allowed_nums = set(re.findall(num_re, f"{problem_text} {student_input} {hint or ''} {revealed_ctx}"))
    reply_nums = set(re.findall(num_re, reply_text))
    for node in protected_nodes:
        for accepted in node.get("accept") or []:
            target_nums = set(re.findall(num_re, str(accepted)))
            new_leaks = (reply_nums & target_nums) - allowed_nums
            if new_leaks:
                return True
    return False


def generate_reply(
    result: NavigatorResult,
    verdict: str,
    problem_text: str,
    student_input: str,
    fail_streak: int,
    history: List[Dict[str, Any]],
    concl_node: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Produce final Socratic feedback, hint, and active prompt fields from `NavigatorResult`."""
    hint = pick_hint(result, fail_streak)
    claim_explanation = format_claim_explanation(result.claim)
    prompt_info = _resolve_prompt_state(result, concl_node)
    fallback_msg = _deterministic_feedback(result, verdict, claim_explanation, concl_node)
    revealed_step = _revealed_text_for(result) if result.status == "STEP_REVEALED" else None

    feedback_msg = fallback_msg
    if openrouter_client.should_call_remote_llm():
        payload = {
            "problem_text": problem_text,
            "student_input": student_input,
            "navigator_status": result.status,
            "verdict": verdict,
            "matched_step": (result.matched_node or {}).get("label"),
            "revealed_step": revealed_step,
            "working_note": result.message if result.status == "WORKING" else None,
            "next_step_prompt": prompt_info["next_prompt"],
            "skipped_step": (result.skipped_nodes[0].get("prompt") if result.skipped_nodes else None),
            "claim_error": claim_explanation or None,
            "hint_idea": hint,
            "fail_streak": fail_streak,
            "recent_turns": [
                {"input": h.get("input"), "verdict": h.get("verdict"), "feedback": h.get("feedback")}
                for h in history[-3:]
            ],
        }
        req_body = {
            "model": os.getenv("AINSTEIN_QWEN_MODEL", DEFAULT_RESPONDER_MODEL),
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a warm, human-sounding Socratic school-maths tutor talking directly to a student. "
                        'Reply ONLY with JSON: {"feedback_message": "<1 crisp sentence, max 12-15 words>"}. Rules: '
                        "(1) React genuinely to what student_input actually says (if off-topic, playful, or frustrated like "
                        "'pizza' or 'I hate math', acknowledge it kindly and briefly before steering back; if a math slip, "
                        "address claim_error). Never use robotic templates or internal names (NO_MATCH, STEP_JUMP, WRONG_CLAIM). "
                        "(2) Stay strictly aligned with navigator_status: never praise an unaccepted input as right, and never "
                        "reveal the answer to next_step_prompt or skipped_step (unless navigator_status is CONCLUSION_REACHED). "
                        "(3) If navigator_status is STEP_REVEALED (max 20 words), honestly say you're stepping in to help after recent misses and explicitly state revealed_step. "
                        "recent frustration or off-track turns honestly, say you're stepping in to help, and MUST explicitly "
                        "include the exact calculation/answer from revealed_step in feedback_message so we can move forward. "
                        "(4) If navigator_status is STEP_JUMP, acknowledge their idea briefly and ask them to handle skipped_step first. "
                        "(5) If navigator_status is WORKING, praise their partial progress and nudge them to add the remaining part (NEVER tell, quote, or reveal what sentence/answer to write next). "
                        '(6) Be super brief (e.g. "29 doesnt divide 72 cleanly — use 24!" or "Nice! Now divide both by 24."). '
                        "Never repeat opening phrases from recent_turns, and never explain/repeat next_step_prompt since the UI shows it below."
                        "never tell the student the right value when correcting claim_error."
                    ),
                },
                {"role": "user", "content": json.dumps(payload)},
            ],
            "response_format": {"type": "json_object"},
            "reasoning": {"enabled": False},
            "temperature": 0.6,
            "max_tokens": 150,
        }
        try:
            llm_out = openrouter_client.post_openrouter(req_body)
            candidate = str(llm_out.get("feedback_message") or "").strip()
            if result.status == "STEP_REVEALED" and revealed_step:
                req_nums = set(re.findall(r"(?<![A-Za-z])\d+(?:\.\d+)?", revealed_step))
                cand_nums = set(re.findall(r"(?<![A-Za-z])\d+(?:\.\d+)?", candidate))
                if not req_nums.issubset(cand_nums):
                    candidate = f"{candidate} ({revealed_step})".strip()
            if candidate and not _leaks_unsolved_answer(candidate, result, problem_text, student_input, hint):
                feedback_msg = candidate
        except (urllib.error.URLError, urllib.error.HTTPError, KeyError, ValueError, Exception) as exc:
            logger.warning("OpenRouter responder fallback (%s): %s", type(exc).__name__, exc)
            feedback_msg = fallback_msg

    return {
        **prompt_info,
        "feedback_message": feedback_msg,
        "hint": hint,
        "explanation": claim_explanation,
    }
