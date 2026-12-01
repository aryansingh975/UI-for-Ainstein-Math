"""Reachable-Node JEV AI Fallback Matcher (`navigator/jev_matcher.py`).

Used ONLY when all deterministic stages (SymPy truth/matching and lexical text_ranker)
fail to place `student_input` onto a DAG node. Receives strictly forward-reachable
valid nodes from `current_node` so the LLM can never hallucinate unreachable moves
or bypass DAG ordering / step-jump guards.
"""

from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from .text_ranker import forbidden_hit
except ImportError:
    from text_ranker import forbidden_hit  # type: ignore[no-redef]


OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_JEV_MODEL = "qwen/qwen3.5-flash-02-23"
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent


def _get_api_key() -> str:
    key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if key:
        return key
    for base in (PROJECT_ROOT, PROJECT_ROOT / "backend"):
        env_file = base / ".env"
        if env_file.exists():
            for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                stripped = line.strip()
                if stripped.startswith("OPENROUTER_API_KEY="):
                    return stripped.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def should_call_jev_llm() -> bool:
    """Block network JEV calls during offline pytest runs unless explicitly opted in."""
    if os.getenv("PYTEST_CURRENT_TEST") and os.getenv("AINSTEIN_ENABLE_JEV_LLM") != "1":
        return False
    return bool(_get_api_key())


def _strip_json_fences(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return cleaned


def call_jev_llm(req_body: Dict[str, Any], timeout: float = 10.0) -> Dict[str, Any]:
    """Post a JEV classification request to OpenRouter and return the parsed JSON dict."""
    api_key = _get_api_key()
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is not configured")
    req = urllib.request.Request(
        OPENROUTER_CHAT_URL,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://ainstein.local",
            "X-Title": "Ainstein Navigator JEV Matcher",
        },
        data=json.dumps(req_body).encode("utf-8"),
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
    data = json.loads(raw)
    content = str(data["choices"][0]["message"].get("content") or "")
    parsed = json.loads(_strip_json_fences(content))
    if not isinstance(parsed, dict):
        raise ValueError(f"Expected JSON object from OpenRouter, got {type(parsed).__name__}")
    return parsed


def _summarize_candidates(reachable_nodes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Build compact JSON metadata for strictly reachable candidate DAG nodes."""
    out: List[Dict[str, Any]] = []
    for n in reachable_nodes:
        item: Dict[str, Any] = {
            "id": n["id"],
            "type": n.get("type", "step"),
            "label": n.get("label", ""),
            "prompt": n.get("prompt", ""),
            "accept": list(n.get("accept") or [])[:4],
        }
        if n.get("jev_description"):
            item["jev_description"] = n["jev_description"]
        out.append(item)
    return out


def match_with_jev(
    student_input: str,
    problem_text: str,
    trail: List[str],
    history: List[Dict[str, Any]],
    current_node: Optional[Dict[str, Any]],
    reachable_nodes: List[Dict[str, Any]],
    min_confidence: float = 0.65,
    classifier_fn: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None,
) -> Tuple[Optional[Dict[str, Any]], float, str, Optional[Dict[str, Any]]]:
    """Classify `student_input` onto one node inside `reachable_nodes`.

    Returns unified `(matched_node, score, match_type, extra)`:
    - `(node, confidence, "JEV_AI_MATCH", extra)` or `(node, confidence, "JEV_WORKING", extra)`
    - `(None, 0.0, "NO_MATCH", None)` if offline, unconfident, forbidden, or off-topic.
    """
    if not student_input.strip() or not reachable_nodes:
        return None, 0.0, "NO_MATCH", None
    if classifier_fn is None and not should_call_jev_llm():
        return None, 0.0, "NO_MATCH", None

    by_id = {str(n["id"]): n for n in reachable_nodes}
    payload = {
        "problem_text": problem_text,
        "trail": trail,
        "history": [
            {"input": h.get("raw_input") or h.get("input"), "status": h.get("status")}
            for h in history[-4:]
        ],
        "current_node": {
            "id": current_node.get("id"),
            "label": current_node.get("label"),
        } if current_node else None,
        "student_input": student_input,
        "reachable_nodes": _summarize_candidates(reachable_nodes),
    }
    req_body = {
        "model": os.getenv("AINSTEIN_JEV_MODEL", os.getenv("AINSTEIN_QWEN_MODEL", DEFAULT_JEV_MODEL)),
        "messages": [
            {
                "role": "system",
                "content": (
                    "You map a student's math input to strictly ONE node in reachable_nodes, or null if it is "
                    "chatter/wrong/off-topic/unmatched. Reply ONLY with JSON: "
                    '{"matched_node_id": "<id or null>", "confidence": 0.0, "partial": false, '
                    '"letters": {}, "message": ""}. Rules: '
                    "(1) matched_node_id MUST be an exact id from reachable_nodes or null. "
                    "(2) Never match greetings, 'I don't know', negations opposing positive conclusions, or bogus math. "
                    "(3) Set partial=true only if student clearly addressed part of a multi-part reachable step/node. "
                    "(4) Populate letters like {\"p\":\"x\",\"q\":\"y\"} only when student explicitly declares custom letters."
                ),
            },
            {"role": "user", "content": json.dumps(payload)},
        ],
        "response_format": {"type": "json_object"},
        "reasoning": {"enabled": False},
        "temperature": 0.0,
        "max_tokens": 120,
    }

    try:
        out = classifier_fn(req_body) if classifier_fn is not None else call_jev_llm(req_body)
    except Exception:
        return None, 0.0, "NO_MATCH", None

    raw_id = out.get("matched_node_id")
    if not raw_id or str(raw_id) not in by_id:
        return None, 0.0, "NO_MATCH", None

    try:
        conf = float(out.get("confidence", 0.0))
    except (TypeError, ValueError):
        conf = 0.0
    if conf < min_confidence:
        return None, 0.0, "NO_MATCH", None

    node = by_id[str(raw_id)]
    if forbidden_hit(student_input, node):
        return None, 0.0, "NO_MATCH", None

    letters = out.get("letters") if isinstance(out.get("letters"), dict) else {}
    clean_letters = {str(k).lower(): str(v).lower() for k, v in letters.items() if len(str(k)) == 1 and len(str(v)) == 1}
    extra: Dict[str, Any] = {}
    if clean_letters:
        extra["letters"] = clean_letters
    if out.get("message"):
        extra["message"] = str(out["message"]).strip()

    m_type = "JEV_WORKING" if bool(out.get("partial")) else "JEV_AI_MATCH"
    return node, min(1.0, max(0.0, conf)), m_type, (extra or None)
