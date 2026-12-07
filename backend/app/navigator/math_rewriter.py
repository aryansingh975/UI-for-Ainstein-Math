"""Second reading of a wordy line that SymPy marked wrong (`navigator/math_rewriter.py`).

SymPy (and the chapter checkers) can misread working mixed with words, e.g.
    "Sonu age= y+10.Now 2*(y+10)=x+10, solving x=50 and y=20"
When such a line comes back WRONG_CLAIM, online Qwen (OpenRouter) is asked to rewrite it as plain maths,
using the problem's own letters, and the SAME checkers run again on the rewrite:
    rewrite right  -> accepted (the first ❌ was a misreading)
    rewrite wrong  -> the original ❌ stays
Qwen only translates; it never decides. A rewrite is used only if every number and letter in it is
already in the student's line, the question or the graph, so Qwen cannot add or fix anything.

Generic for every problem; no new graph fields. Off when AINSTEIN_PLAN_LLM=off, offline, or under pytest.
"""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any, Callable, Dict, Optional, Set

logger = logging.getLogger(__name__)

MathReader = Callable[[Dict[str, Any]], Dict[str, Any]]

_SYSTEM = (
    "You rewrite a school student's maths working as plain maths, for a computer checker. "
    "Input JSON: problem (the question), letters (names or quantities -> the letter to use), student (their working). "
    "Return JSON {\"maths\": \"...\"}: every equation or result the student states, in the order written, "
    "separated by ' ; '. Use ONLY digits, the given letters, pi, + - * / ** ( ) and =. No words at all. "
    "Rules: copy the student's own numbers exactly, even if they are wrong; "
    "do not simplify, solve, correct, or add any statement the student did not write "
    "(never add given values such as r1 = 12); "
    "'X = <expression> which is <value>' becomes '<expression> = <value>'; "
    "replace names with their letters, and the student's own letters too "
    "(e.g. 'let H be the number of horses' with horses -> x: write x wherever the student wrote H); "
    "leave out text that only names an expression and is not a claim (\"Sonu's age then = y + 10\"); "
    "leave out units and explanations. "
    "Examples: "
    "'volume = pi times 12 squared times 220 which is 99000 cm cube' -> 'pi * 12**2 * 220 = 99000'; "
    "'so x-5 = 3(y-5), Sonu's age then = y+10, solving Nuri is 50 and Sonu is 20' -> 'x - 5 = 3*(y - 5) ; x = 50 ; y = 20'. "
    "If there is no maths, return {\"maths\": \"\"}."
)

# Words that are maths, not prose
_MATH_WORDS = {"sqrt", "sin", "cos", "tan", "cot", "sec", "cosec", "log", "pi", "hcf", "lcm", "gcd"}


def has_words(raw: str) -> bool:
    """True when the line mixes words with its maths ('solving the equation x=50')."""
    words = [w for w in re.findall(r"[A-Za-z]{3,}", raw) if w.lower() not in _MATH_WORDS]
    return bool(words) and bool(re.search(r"\d|=", raw))


def openrouter_math_reader(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Ask online Qwen for the plain-maths rewrite. Empty dict when off or on error."""
    from app.tutor import openrouter_client  # lazy: tutor imports navigator

    if os.getenv("AINSTEIN_PLAN_LLM", "on").lower() == "off" or not openrouter_client.should_call_remote_llm():
        return {}
    from .plan_matcher import DEFAULT_PLAN_MODEL

    body = {
        "model": os.getenv("AINSTEIN_PLAN_MODEL", os.getenv("AINSTEIN_QWEN_MODEL", DEFAULT_PLAN_MODEL)),
        "messages": [
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ],
        "response_format": {"type": "json_object"},
        "reasoning": {"enabled": False},
        "temperature": 0,
        "max_tokens": 300,
    }
    try:
        return openrouter_client.post_openrouter(body)
    except Exception as exc:
        logger.warning("Math rewriter fallback (%s): %s", type(exc).__name__, exc)
        return {}


def letters_for(dag: Dict[str, Any], session_letters: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """Names/quantities -> letters, from the graph (chapter checker blocks, plan formula) and the student."""
    out: Dict[str, str] = {}
    meta = dag.get("graph_meta") or {}
    if isinstance(meta, dict) and meta.get("variable"):
        out["the unknown"] = str(meta["variable"])
    for node in dag.get("nodes", []):
        for key, spec in node.items():
            if not isinstance(spec, dict):
                continue
            for name, letter in (spec.get("names") or {}).items():
                if len(name) > 1 and isinstance(letter, str):
                    out[name] = letter
            if key == "plan_formula":
                for sym, meaning in (spec.get("symbols") or {}).items():
                    out[str(meaning)] = str(sym)
    for student_letter, graph_letter in (session_letters or {}).items():
        out[f"student's {student_letter}"] = graph_letter
    return out


def _numbers(text: str) -> Set[str]:
    text = text.replace("²", "**2").replace("³", "**3")   # '12²' and '12**2' hold the same numbers
    text = re.sub(r"\b(?:squared?)\b", " **2 ", text, flags=re.I)    # '12 squared' -> 12**2
    text = re.sub(r"\b(?:cubed?)\b", " **3 ", text, flags=re.I)
    return {n.lstrip("0") or "0" for n in re.findall(r"\d+(?:\.\d+)?", text)}


_OPS = r"[-+*/×÷=^]"


def _equation_numbers(text: str) -> Set[str]:
    """Numbers written right next to an operator or '=' (the student's maths, not '4 legs' in a sentence)."""
    text = text.replace("²", "").replace("³", "")
    found = re.findall(rf"(\d+(?:\.\d+)?)(?=\s*\)*\s*{_OPS})", text) + re.findall(rf"(?<={_OPS})\s*\(*\s*(\d+(?:\.\d+)?)", text)
    return {n.lstrip("0") or "0" for n in found}


def safe(rewrite: str, raw: str, letters: Dict[str, str], student: str = "") -> bool:
    """Qwen may only re-arrange what the student wrote: no new numbers, no new letters."""
    if not rewrite.strip() or "=" not in rewrite:
        return False
    if not _numbers(rewrite) <= _numbers(raw):
        return False
    # ...and no number the student used in an equation may disappear ('(204)+(352)' must not become '(20*4)+(35*2)')
    if not _equation_numbers(student) <= _numbers(rewrite):
        return False
    allowed = set(letters.values()) | set(re.findall(r"(?<![A-Za-z])[a-z](?![A-Za-z])", raw.lower())) | {"pi", "π"}
    used = set(re.findall(r"[A-Za-zπ]+", rewrite))
    return all(u.lower() in allowed or u in allowed for u in used)


def rewrite(
    raw: str,
    dag: Dict[str, Any],
    session_letters: Optional[Dict[str, str]],
    reader: Optional[MathReader],
) -> Optional[str]:
    """Plain-maths version of `raw`, or None (no reader, nothing usable, or not safe)."""
    if reader is None or not has_words(raw):
        return None
    letters = letters_for(dag, session_letters)
    meta = dag.get("graph_meta") or {}
    payload = {
        "problem": meta.get("problem_text", "") if isinstance(meta, dict) else "",
        "letters": letters,
        "student": raw,
    }
    try:
        out = reader(payload) or {}
    except Exception as exc:  # reader must never break the pipeline
        logger.warning("Math rewriter error (%s): %s", type(exc).__name__, exc)
        return None
    text = str(out.get("maths") or "").strip()
    text = text.replace("×", "*").replace("−", "-").replace("^", "**").replace("\n", " ; ")
    # keep only pure-maths statements (a piece with words left in is dropped, not guessed)
    parts = [p.strip() for p in text.split(";")]
    text = " ; ".join(p for p in parts if p and not re.search(r"[A-Za-z]{2,}", re.sub(r"\bpi\b", "", p)))
    problem = meta.get("problem_text", "") if isinstance(meta, dict) else ""
    return text if safe(text, f"{raw} {problem}", letters, student=raw) else None
