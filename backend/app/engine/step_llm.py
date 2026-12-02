"""Qwen for every step: when the accepted lists miss an answer, does it say the same as one of them?

  "probability cannot be negative so option (B) cannot be probability"  →  Qwen  →  "option (B)"  →  accepted

Qwen can only ACCEPT. It never marks an answer wrong, never writes hints, and never overrides SymPy: a maths
mistake (WRONG_CLAIM) is never sent to it. Its choice must also pass checks Qwen cannot fool:
  - every number the student wrote is in the accepted answer, and the student wrote at least one of its numbers;
  - option letters agree: "(A)" is never "(B)".
sessions.py then replays the step with the accepted answer, so the tutor's normal rules move the student on.

pick_method(): when the local Jev finds no method (off_graph / uncertain), Qwen picks one of the graph's methods.
Off with PLAN_LLM=off (as plan_llm.py); Ollama not running or a timeout → None, and nothing changes.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from app.engine import plan_llm
from app.engine.state_machine import Session
from app.schemas.graph import Node, SolutionGraph

REJECTED = {"GARBAGE", "UNPARSED", "WRONG_ANSWER", "IRRELEVANT_TRUE", "CONCLUSION_WRONG"}
ACCEPTED = {"ACCEPT", "MULTI_STEP_ACCEPT", "CONCLUSION_RIGHT", "WORKING"}
MAX_ANSWERS = 40

_MEANS_PROMPT = """You check one student's answer in a maths lesson.
Problem: {problem}
Question: {question}
Correct answers:
{answers}
Does the student's answer say the same thing as one of the correct answers, maybe in other words?
Return its number, or 0 if none. Return 0 if the student's answer is wrong, unclear or says something else.
Also copy the exact words from the student's answer that say it. Do not guess."""

_METHOD_PROMPT = """A student is solving this maths problem: {problem}
Which of these methods does the student's work use?
{methods}
Return the method's number, or 0 if none of them or you are not sure.
Also copy the exact words from the student's work that show the method. Do not guess."""


def _ask(system: str, user: str) -> Dict[str, Any]:
    """Ollama /api/chat with a JSON schema: {"number": int, "quote": str}."""
    body = {
        "model": plan_llm._model(),
        "stream": False,
        "think": False,
        "keep_alive": plan_llm.KEEP_ALIVE,
        "format": {"type": "object",
                   "properties": {"number": {"type": "integer"}, "quote": {"type": "string"}},
                   "required": ["number", "quote"]},
        "options": {"temperature": 0},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }
    return json.loads(plan_llm._post("/api/chat", body)["message"]["content"])


def _clean(text: str) -> str:
    return str(text).lower().replace("−", "-").replace("–", "-").replace("—", "-")


_NUMBER_WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}
_NUMBER_WORDS |= {"twice": "2", "double": "2", "thrice": "3", "triple": "3", "hundred": "100"}


def _numbers(text: str) -> set:
    """The numbers in a text, number words too ("three", "twice", "double")."""
    text = re.sub(r"[a-z]+", lambda m: f" {_NUMBER_WORDS[m.group()]} " if m.group() in _NUMBER_WORDS
                  else m.group(), _clean(text))
    return {float(n) for n in re.findall(r"\d+(?:\.\d+)?", text)}


def _options(text: str) -> set:
    """Option letters: "(B)", "option b"."""
    return {a or b for a, b in re.findall(r"\(([a-e])\)|\boption\s+([a-e])\b", _clean(text))}


def _words(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9.()%/=<>+*^-]+", _clean(text)))


def _quoted(quote: str, answer: str) -> bool:
    q, a = _words(quote), _words(answer)
    return bool(q) and f" {q} " in f" {a} "


def safe(answer: str, accepted: str) -> bool:
    """The checks Qwen cannot fool: the numbers and option letters agree."""
    mine, theirs = _numbers(answer), _numbers(accepted)
    if not mine <= theirs or (theirs and not mine & theirs):
        return False
    a, b = _options(answer), _options(accepted)
    return a == b if (a or b) else True


def candidates(session: Session, graph: SolutionGraph, guided: bool) -> List[Node]:
    """The questions this answer may be answering: the current one; in a free-form graph also the conclusion,
    and every method's start while no method is chosen."""
    nodes = {n.id: n for n in graph.nodes}
    cur = nodes.get(session.current_node_id) if session.current_node_id else None
    out = [cur] if cur and cur.type in ("step", "extraction", "conclusion", "method") else []
    if guided or (cur and cur.type == "extraction"):
        return out
    done = {t.get("nodeId") for t in session.trail}
    out += [n for n in graph.nodes if n.type == "extraction" and n.id not in done and n not in out]
    if not session.method_id:
        for m in (n for n in graph.nodes if n.type == "method"):
            first = next((nodes[e.to_node] for e in graph.edges if e.from_node == m.id and e.to_node in nodes), None)
            out += [m] + ([first] if first and first.type == "step" else [])
    concl = nodes.get(graph.conclusion_node)
    if concl and concl not in out:
        out.append(concl)
    return out


def same_as(answer: str, session: Session, graph: SolutionGraph, guided: bool) -> Optional[Tuple[str, Node]]:
    """(the accepted answer the student's answer means, its question), or None. Qwen picks the idea; the answer used is one of
    that question's accepted answers that passes safe() ("option (B)" when the student wrote no −1.5)."""
    if not plan_llm.enabled() or not answer.strip():
        return None
    answers: List[str] = []
    owner: Dict[str, Node] = {}
    for node in candidates(session, graph, guided):
        for a in node.accept or []:
            if a and a not in owner:
                answers.append(a)
                owner[a] = node
    answers = answers[:MAX_ANSWERS]
    if not answers:
        return None
    cur = next((n for n in graph.nodes if n.id == session.current_node_id), None)
    question = session.prompt_override or (cur.prompt if cur else "") or "What is your next step?"
    system = _MEANS_PROMPT.format(problem=graph.graph_meta.problem_text, question=question,
                                  answers="\n".join(f"{i}. {a}" for i, a in enumerate(answers, 1)))
    try:
        reply = _ask(system, f"Student's answer: {answer}")
    except Exception:                                          # Ollama not running, timeout, bad JSON
        return None
    k = reply.get("number")
    if not isinstance(k, int) or not 1 <= k <= len(answers):
        return None
    chosen = answers[k - 1]
    same_question = [chosen] + [a for a in answers if owner[a] is owner[chosen] and a != chosen]
    found = next((a for a in same_question if safe(answer, a)), None)
    return (found, owner[found]) if found else None


def pick_method(work: str, graph: SolutionGraph) -> Optional[str]:
    """One of the graph's method ids, picked by Qwen from the student's own words, or None."""
    if not plan_llm.enabled() or not work.strip():
        return None
    methods = [n for n in graph.nodes if n.type == "method"]
    if not methods:
        return None
    lines = []
    for i, m in enumerate(methods, 1):
        about = getattr(m, "jev_description", None) or m.description or ""
        lines.append(f"{i}. {m.label}" + (f": {about}" if about else ""))
    system = _METHOD_PROMPT.format(problem=graph.graph_meta.problem_text, methods="\n".join(lines))
    try:
        reply = _ask(system, f"Student's work: {work}")
    except Exception:
        return None
    k = reply.get("number")
    if not isinstance(k, int) or not 1 <= k <= len(methods) or not _quoted(reply.get("quote", ""), work):
        return None
    return methods[k - 1].id


def qwen_method(result: Optional[Dict[str, Any]], work: str, graph: SolutionGraph) -> Optional[Dict[str, Any]]:
    """Jev's answer, or — when Jev found no method — Qwen's pick in Jev's shape."""
    if result and result.get("status") == "selected":
        return result
    picked = pick_method(work, graph)
    if not picked:
        return result
    return {**(result or {}), "status": "selected", "methodKey": picked, "methodId": picked,
            "confidence": (result or {}).get("confidence", 0), "off_graph": False, "by": "qwen"}
