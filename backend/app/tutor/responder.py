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
    if result.status.startswith("PLAN_"):
        return result.hint  # chosen by navigator/plan_matcher.py from graph.json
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


# One reply for every mandatory step jump (a whole step, or the working of a step, skipped).
# The next question is shown under it by the UI, so it is not repeated here.
STEP_JUMP_REPLY = "Your answer is correct, but you can't skip the steps."


def _deterministic_feedback(
    result: NavigatorResult,
    verdict: str,
    claim_explanation: str,
    concl_node: Optional[Dict[str, Any]],
) -> str:
    """Build deterministic Socratic feedback when LLM phrasing is off, offline, or guarded."""
    status = result.status
    if status.startswith("PLAN_"):
        return result.message  # graph.json text: partial prefix, misconception response, reveal
    if status in ("FIRST_MATCH", "ADVANCED", "EARLY_STEP"):
        return "That's correct."
    if status == "WORKING" and result.match_type == "FORMULA_WORKING":
        return result.message  # "Right formula. Now use it to find the value."
    if status == "WORKING":
        return "Good start — keep going! What else is needed for this step?"
    if status == "CONCLUSION_REACHED":
        return (concl_node or {}).get("description") or "Your solution is complete."
    if status == "STEP_REVEALED":
        revealed = _revealed_text_for(result)
        lbl = (result.matched_node or {}).get("label") or "this step"
        prefix = f"🔴 {claim_explanation} " if claim_explanation else ""
        return f"{prefix}Since that was your third try, here is {lbl}: {revealed}."
    if status in ("STEP_JUMP", "SKIPPED_WORKING"):
        return STEP_JUMP_REPLY
    if status == "STEPS_REVEALED":
        return result.message  # "You skipped the steps 3 times, so here they are: 1. ... 2. ..."
    if status == "WRONG_STEP":
        return f"🔴 {result.message}"  # "That doesn't match the question. Check the numbers you used."
    if status == "INVALID_PATH":
        return "That does not follow from your current step yet. Check the active path and try the next step."
    if status == "ALREADY_AT_CURRENT_NODE":
        return "You have already done that step. What comes next?"
    if status == "OTHER_METHOD_MATCH":
        return "That's right, but it belongs to the other method. Keep going with the method you started."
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


def _leaks_unsolved_answer(
    reply_text: str,
    result: NavigatorResult,
    problem_text: str,
    student_input: str,
    hint: Optional[str],
    extra_protected: Optional[List[Dict[str, Any]]] = None,
) -> bool:
    """Reject LLM wording if it exposes numeric answers from uncompleted upcoming/skipped steps."""
    if result.status == "CONCLUSION_REACHED":
        return False
    protected_nodes = [n for n in [result.next_node, *result.skipped_nodes, *(extra_protected or [])] if n]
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


# ---------------------------------------------------------------------------
# Mistakes after the plan: Qwen writes the error and the hint for the step the student is on
# ---------------------------------------------------------------------------
_MISTAKES = ("WRONG_CLAIM", "WRONG_STEP", "UNIT_ISSUE", "IRRELEVANT_TRUE")

_MISTAKE_SYSTEM = (
    "You are a school maths tutor. A checker found a mistake in the student's line. "
    "Input JSON: problem, step (the step the student is working on: label and question), student (their line), "
    "checker (what is wrong, already verified; 'true but not helpful' means the line is correct maths that does not answer this step), wrong_part (the exact wrong statement, if any), try (1 = first mistake on this step). "
    'Reply ONLY with JSON {"error": "...", "hint": "..."}. '
    "error: one short sentence saying what is wrong, using the student's own numbers exactly as written in wrong_part "
    "(never re-write their numbers differently, never give the correct value). "
    "hint: one short question or nudge that helps the student fix THIS step themselves; try 1: a general idea "
    "(what to check), try 2: more specific (which part, which formula or which quantity). "
    "Never state the answer of the step or of the problem, never do the calculation for them. Max 20 words each."
)


def _nums(text: str) -> set:
    return {n.lstrip("0") or "0" for n in re.findall(r"\d+(?:\.\d+)?", str(text or "").replace("²", " 2").replace("³", " 3"))}


def _qwen_mistake_reply(
    result: NavigatorResult,
    problem_text: str,
    student_input: str,
    fail_streak: int,
    protected_nodes: Optional[List[Dict[str, Any]]],
) -> Optional[tuple]:
    """(error, hint) from Qwen for the step the navigator found, or None (offline / unsafe -> fixed text is used)."""
    step = (result.skipped_nodes[0] if result.skipped_nodes else None) or result.matched_node or result.next_node or result.current_node or {}
    claim = result.claim or {}
    checker = claim.get("message") or format_claim_explanation(claim) or result.message or ""
    wrong_part = claim.get("text") if claim.get("text") and claim.get("text") != student_input else ""
    payload = {
        "problem": problem_text,
        "step": {"label": step.get("label"), "question": step.get("prompt")},
        "student": student_input,
        "checker": checker,
        "wrong_part": wrong_part or None,
        "try": max(1, fail_streak),
    }
    body = {
        "model": os.getenv("AINSTEIN_QWEN_MODEL", DEFAULT_RESPONDER_MODEL),
        "messages": [{"role": "system", "content": _MISTAKE_SYSTEM}, {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
        "response_format": {"type": "json_object"},
        "reasoning": {"enabled": False},
        "temperature": 0.3,
        "max_tokens": 160,
    }
    try:
        out = openrouter_client.post_openrouter(body)
    except Exception as exc:  # offline or bad reply: fixed text
        logger.warning("Qwen mistake reply fallback (%s): %s", type(exc).__name__, exc)
        return None
    error, hint = str(out.get("error") or "").strip(), str(out.get("hint") or "").strip()
    if not error or not hint:
        return None
    text = f"{error} {hint}"
    # Guard 1: no number that is not in the student's line, the question or the checker's verdict
    allowed = _nums(student_input) | _nums(problem_text) | _nums(checker)
    allowed |= {str(int(float(n)) ** k) for n in _nums(student_input) if float(n).is_integer() for k in (2, 3)}   # 8² -> 64
    if not _nums(text) <= allowed:
        return None
    # Guard 2: the student's wrong numbers are quoted as written ('(204)+(352)' must not become '20×4 + 35×2')
    if wrong_part and not _nums(wrong_part.split("=")[0]) <= _nums(error):
        return None
    # Guard 3: no answer of this step or of a step still ahead
    if _leaks_unsolved_answer(text, result, problem_text, f"{student_input} {checker}", None, protected_nodes):
        return None
    return f"🔴 {error}", hint


_PLAN_SYSTEM = (
    "You are a school maths tutor. A student is describing their PLAN for solving a problem (no calculation yet). "
    "Input JSON: problem, plan_question, student (their plan), ideas_found (plan ideas they already have), "
    "ideas_missing (ideas still needed, in order), note (the checker's note, e.g. a known misconception), try. "
    'Reply ONLY with JSON {"feedback": "...", "hint": "..."}. '
    "feedback: one short sentence: if note describes a mistake, say what is wrong kindly; otherwise say which "
    "idea is already right (from ideas_found), or that the plan is not there yet. "
    "hint: one short question that leads the student towards the FIRST idea in ideas_missing, WITHOUT stating it "
    "(do not say the operation or formula itself); try 1: general, try 2 or more: more specific. "
    "Never give the full plan, never give numbers or answers. Max 20 words each."
)


def _qwen_plan_reply(
    result: NavigatorResult,
    problem_text: str,
    student_input: str,
    fail_streak: int,
    protected_nodes: Optional[List[Dict[str, Any]]],
) -> Optional[tuple]:
    """(feedback, hint) from Qwen for a partly right or wrong plan, or None (fixed graph text is used)."""
    node = result.next_node or {}
    ideas = {str(c.get("id")): str(c.get("idea")) for c in node.get("concepts_required") or []}
    plan = result.plan or {}
    payload = {
        "problem": problem_text,
        "plan_question": node.get("prompt"),
        "student": student_input,
        "ideas_found": [ideas.get(i, i) for i in plan.get("found") or []],
        "ideas_missing": [ideas.get(i, i) for i in plan.get("missing") or []],
        "note": result.message,
        "try": max(1, fail_streak),
    }
    body = {
        "model": os.getenv("AINSTEIN_QWEN_MODEL", DEFAULT_RESPONDER_MODEL),
        "messages": [{"role": "system", "content": _PLAN_SYSTEM}, {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
        "response_format": {"type": "json_object"},
        "reasoning": {"enabled": False},
        "temperature": 0.3,
        "max_tokens": 160,
    }
    try:
        out = openrouter_client.post_openrouter(body)
    except Exception as exc:
        logger.warning("Qwen plan reply fallback (%s): %s", type(exc).__name__, exc)
        return None
    feedback, hint = str(out.get("feedback") or "").strip(), str(out.get("hint") or "").strip()
    if not feedback or not hint:
        return None
    text = f"{feedback} {hint}"
    # Same guards as for mistakes: no new numbers, no answer of a step still ahead
    if not _nums(text) <= (_nums(student_input) | _nums(problem_text) | _nums(result.message)):
        return None
    if _leaks_unsolved_answer(text, result, problem_text, f"{student_input} {result.message}", None, protected_nodes):
        return None
    return feedback, hint


def generate_reply(
    result: NavigatorResult,
    verdict: str,
    problem_text: str,
    student_input: str,
    fail_streak: int,
    history: List[Dict[str, Any]],
    concl_node: Optional[Dict[str, Any]] = None,
    protected_nodes: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Produce final Socratic feedback, hint, and active prompt fields from `NavigatorResult`."""
    hint = pick_hint(result, fail_streak)
    claim_explanation = format_claim_explanation(result.claim)
    prompt_info = _resolve_prompt_state(result, concl_node)
    fallback_msg = _deterministic_feedback(result, verdict, claim_explanation, concl_node)
    revealed_step = _revealed_text_for(result) if result.status == "STEP_REVEALED" else None

    feedback_msg = fallback_msg
    # A mistake after the plan: Qwen writes the error and the hint for the step the navigator found;
    # the fixed checker text and the graph hint are only the fallback (offline, or Qwen's reply failed a guard)
    if result.status in _MISTAKES and openrouter_client.should_call_remote_llm():
        qwen = _qwen_mistake_reply(result, problem_text, student_input, fail_streak, protected_nodes)
        if qwen is not None:
            feedback_msg, hint = qwen
    # A partly right or wrong plan: Qwen writes the feedback and the hint towards the first missing idea
    # (the graph's reply and K-hints are the fallback); an accepted or revealed plan keeps its fixed text
    if (
        result.status in ("PLAN_PARTIAL", "PLAN_WRONG")
        and result.match_type != "PLAN_VARIABLES"   # letters not named: fixed message, no Qwen
        and openrouter_client.should_call_remote_llm()
    ):
        qwen = _qwen_plan_reply(result, problem_text, student_input, fail_streak, protected_nodes)
        if qwen is not None:
            feedback_msg, hint = qwen
    # Plan phase otherwise keeps the graph's own wording (no LLM rephrasing)
    # Correct steps get a plain "That's correct." (no LLM): the next prompt is shown below it, and the LLM
    # tended to spoon-feed the next step ("Now multiply that total volume by 8").
    if (
        not result.status.startswith("PLAN_")
        # IRRELEVANT_TRUE: the LLM turned "true but not helpful" into "Your ages are correct" for a wrong answer
        and result.status not in ("FIRST_MATCH", "ADVANCED", "EARLY_STEP", "WRONG_CLAIM", "WRONG_STEP", "ALREADY_AT_CURRENT_NODE", "OTHER_METHOD_MATCH", "IRRELEVANT_TRUE", "SKIPPED_WORKING", "STEP_JUMP", "STEPS_REVEALED", "WORKING")
        and result.match_type != "FORMULA_WORKING"
        and openrouter_client.should_call_remote_llm()
    ):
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
                        '(6) Be super brief (e.g. "29 doesnt divide 72 cleanly — check again."). '
                        "(7) NEVER spoon-feed: do not say which operation to do next (add, multiply, divide...), which "
                        "values to use (like r=8, h=60), or which formula to apply. Ask a short question that makes the "
                        "student think instead. "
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
            if candidate and not _leaks_unsolved_answer(candidate, result, problem_text, student_input, hint, protected_nodes):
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
