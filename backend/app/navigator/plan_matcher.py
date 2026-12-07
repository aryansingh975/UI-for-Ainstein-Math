"""Plan phase checker (`navigator/plan_matcher.py`): "Describe your plan" on a `choice` node.

Generic for every problem; all problem data comes from the plan node in graph.json:
`concepts_required`, `path_signals`, `default_path`, `misconceptions`, `concept_hints`, `reveal`, ...

Order of checks (one student turn):
1. "I don't know"            -> `dont_know_response` + next K-question
2. misconception keywords    -> its `response` (plan is wrong)
3. concept keywords          -> ideas found (kept across tries); `needs_any` must also appear
4. Qwen (online, OpenRouter) -> only for ideas the keywords missed. Accept-only: Qwen must quote the
                                student's own words and the quote must really be in the plan.
5. formula (`plan_formula`)  -> a plan written as maths: SymPy checks it directly with the problem's
                                numbers; with names like V1/M, Qwen rewrites it in the graph's symbols and
                                SymPy decides. Qwen never decides.
6. method                    -> `path_signals` -> Jev -> Qwen (quote-checked) -> `default_path`

Hints come only from graph.json, never from the LLM.
"""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

logger = logging.getLogger(__name__)

DEFAULT_PLAN_MODEL = "qwen/qwen3.5-flash-02-23"
DEFAULT_MAX_TRIES = 4

PlanReader = Callable[[Dict[str, Any]], Dict[str, Any]]
FormulaReader = Callable[[Dict[str, Any]], Dict[str, Any]]

_DONT_KNOW = ("don't know", "dont know", "do not know", "no idea", "not sure", "idk", "help me", "no clue")


# ----------------------------------------------------------------------------
# Graph helpers
# ----------------------------------------------------------------------------


def is_plan_node(node: Optional[Dict[str, Any]]) -> bool:
    """A `choice` node that carries plan data."""
    return bool(node) and node.get("type") == "choice" and bool(node.get("concepts_required"))


def method_ids(plan_node: Dict[str, Any], dag: Dict[str, Any]) -> List[str]:
    """Method nodes that the plan node leads to, in graph order."""
    node_map = dag.get("node_map") or {n["id"]: n for n in dag.get("nodes", [])}
    out: List[str] = []
    for e in dag.get("edges", []):
        src = e.get("from") or e.get("from_")
        if src == plan_node["id"] and (node_map.get(e.get("to")) or {}).get("type") == "method":
            out.append(e["to"])
    return out


# ----------------------------------------------------------------------------
# Text helpers
# ----------------------------------------------------------------------------


def _norm(text: str) -> str:
    t = text.lower().replace("’", "'").replace("−", "-").replace("–", "-")
    t = t.replace("^2", "²").replace("**2", "²").replace("^3", "³").replace("**3", "³")
    t = re.sub(r"(?<![a-z])pi(?=r|\(|\s|[×*]|$)", "π", t)  # 'pir²h', 'pi r²h', 'pi(r' -> π ('pipe' stays)
    t = re.sub(r"π\s*[×*]?\s*", "π", t)
    t = re.sub(r"([²³])\s*[×*]?\s*([a-z])", r"\1\2", t)   # 'r² h', 'r²*h' -> 'r²h'
    return re.sub(r"\s+", " ", t).strip()


def _has(text: str, word: str) -> bool:
    """`word` in `text`; short alphabetic words must be whole words ('add' not inside 'ladder')."""
    w = _norm(word)
    if not w:
        return False
    if re.fullmatch(r"[a-z]+", w):
        return re.search(rf"\b{re.escape(w)}", text) is not None
    return w in text


def _any(text: str, words: List[str]) -> bool:
    return any(_has(text, w) for w in words or [])


def _words(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9×²³π]+", text.lower()))


def quote_ok(quote: str, plan: str, idea: str = "") -> bool:
    """The LLM's quote must be the student's own words: inside the plan, not the whole plan, not the idea itself."""
    q, p = _words(quote or ""), _words(plan)
    if not q:
        return False
    if len(p.split()) > 6 and len(q.split()) >= 0.8 * len(p.split()):
        return False
    if idea and q == _words(idea):
        return False
    return f" {q} " in f" {p} "


# ----------------------------------------------------------------------------
# Qwen via OpenRouter (accept-only reader)
# ----------------------------------------------------------------------------

_SYSTEM = (
    "You read a school student's plan for a maths problem. Do not judge or correct it.\n"
    "For each idea, decide whether the student's plan says it, maybe in different words "
    "(e.g. 'times 8', 'multiply by 8' and '× 8' are the same idea; 'join' or 'put together' can mean add).\n"
    "If yes, the quote MUST be copied word for word from the \"plan\" field, never from the idea text. "
    "If the plan does not say it, the quote is \"\". Never guess what the student meant.\n"
    'Example: plan "find each volume, put them together, times 8", idea "× 8 for the mass" '
    '-> quote "times 8".\n'
    "Also say which method the plan follows (one id from methods), with words copied from the plan, or \"\".\n"
    'Reply ONLY with JSON: {"quotes": {"<idea id>": "<words copied from plan>"}, "method": "<method id or empty>", '
    '"method_quote": "<words copied from plan>"}'
)


def openrouter_plan_reader(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Ask online Qwen (OpenRouter) to quote the plan. Empty dict when offline, in tests, or on any error."""
    from app.tutor import openrouter_client  # lazy: tutor imports navigator

    if os.getenv("AINSTEIN_PLAN_LLM", "on").lower() == "off" or not openrouter_client.should_call_remote_llm():
        return {}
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
    except Exception as exc:  # network, key, bad JSON: keywords decide alone
        logger.warning("Plan reader fallback (%s): %s", type(exc).__name__, exc)
        return {}


_FORMULA_SYSTEM = (
    "You turn a school student's plan for a maths problem into ONE SymPy expression for the quantity "
    "the problem asks for.\n"
    "Use only the symbols listed in \"symbols\" and pi. If the student uses their own names (like V1, V2, V, M), "
    "rewrite them with the listed symbols using their meanings.\n"
    "Write exactly what the student says, even when it is wrong (if they subtract, subtract). "
    "Do not fix it and do not add steps the student did not write. If it is not a plan, return \"\".\n"
    'Reply ONLY with JSON: {"expression": "<sympy expression or empty>"}'
)


def openrouter_formula_reader(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Ask online Qwen to rewrite a formula plan in the graph's symbols. Empty dict when off or on error."""
    from app.tutor import openrouter_client  # lazy: tutor imports navigator

    if os.getenv("AINSTEIN_PLAN_LLM", "on").lower() == "off" or not openrouter_client.should_call_remote_llm():
        return {}
    body = {
        "model": os.getenv("AINSTEIN_PLAN_MODEL", os.getenv("AINSTEIN_QWEN_MODEL", DEFAULT_PLAN_MODEL)),
        "messages": [
            {"role": "system", "content": _FORMULA_SYSTEM},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ],
        "response_format": {"type": "json_object"},
        "reasoning": {"enabled": False},
        "temperature": 0,
        "max_tokens": 200,
    }
    try:
        return openrouter_client.post_openrouter(body)
    except Exception as exc:
        logger.warning("Formula reader fallback (%s): %s", type(exc).__name__, exc)
        return {}


# ----------------------------------------------------------------------------
# Formula plans (SymPy decides)
# ----------------------------------------------------------------------------

_TRANSFORMS = standard_transformations + (implicit_multiplication_application, convert_xor)
_PI_VALUES = (sp.pi, sp.Rational(314, 100), sp.Rational(22, 7))   # exact, "use π = 3.14", 22/7


def looks_like_formula(raw: str) -> bool:
    """Maths symbols in the plan ('M = 8(V1 + V2)'), not just words."""
    return re.search(r"[=+×*·⋅^²³()]", raw) is not None


def _sympy_text(s: str) -> str:
    for a, b in (("×", "*"), ("·", "*"), ("⋅", "*"), ("÷", "/"), ("−", "-"), ("–", "-"),
                 ("²", "**2"), ("³", "**3"), ("π", " pi "), ("^", "**")):
        s = s.replace(a, b)
    return s


def _parse(s: str, names: Dict[str, Any]) -> Optional[sp.Expr]:
    try:
        expr = parse_expr(_sympy_text(s), local_dict={**names, "pi": sp.pi}, transformations=_TRANSFORMS)
    except Exception:
        return None
    return expr if isinstance(expr, sp.Expr) else None


def _close(a: sp.Expr, b: sp.Expr) -> bool:
    try:
        x, y = complex(sp.N(a)), complex(sp.N(b))
    except Exception:
        return False
    return abs(x - y) <= 1e-9 * max(1.0, abs(y))


def _targets(spec: Dict[str, Any]) -> List[sp.Expr]:
    """The plan formula's value with the problem's numbers, for each accepted π."""
    names = {k: sp.Symbol(k) for k in spec.get("symbols") or {}}
    want = _parse(spec["expression"], names)
    values = {names[k]: sp.nsimplify(v) for k, v in (spec.get("values") or {}).items() if k in names}
    if want is None or not values:
        return []
    return [want.subs(values).subs(sp.pi, p) for p in _PI_VALUES]


def _uses_values(side: str, spec: Dict[str, Any]) -> bool:
    """A worked-out formula, not just an answer: every given number of the plan appears."""
    nums = set(re.findall(r"\d+(?:\.\d+)?", side))
    return all(f"{float(v):g}" in nums for v in (spec.get("values") or {}).values())


def _direct_match(raw: str, spec: Dict[str, Any]) -> bool:
    """'8 × (π·12²·220 + π·8²·60)': SymPy alone, with the problem's numbers."""
    targets = _targets(spec)
    for side in raw.split("="):
        if not _uses_values(side, spec):
            continue
        got = _parse(side, {})
        if got is None or got.free_symbols:
            continue
        if any(_close(got, t) for t in targets):
            return True
    return False


def same_formula(expression: str, spec: Dict[str, Any]) -> bool:
    """Qwen's rewrite equals the plan formula (any order), or gives the same value with the problem's numbers."""
    names = {k: sp.Symbol(k) for k in spec.get("symbols") or {}}
    got, want = _parse(expression or "", names), _parse(spec["expression"], names)
    if got is None or want is None or got.free_symbols - set(names.values()):
        return False
    try:
        if sp.simplify(got - want) == 0:
            return True
    except Exception:
        pass
    values = {names[k]: sp.nsimplify(v) for k, v in (spec.get("values") or {}).items() if k in names}
    return bool(values) and _close(got.subs(values), want.subs(values))


def formula_match(raw: str, node: Dict[str, Any], dag: Dict[str, Any],
                  reader: Optional[FormulaReader] = None) -> Optional[str]:
    """'sympy' / 'qwen+sympy' when the plan, written as maths, equals `plan_formula`; else None."""
    spec = node.get("plan_formula")
    if not spec or not spec.get("expression") or not looks_like_formula(raw):
        return None
    if _direct_match(raw, spec):
        return "sympy"
    if reader is None:
        return None
    out = reader({
        "problem": (dag.get("graph_meta") or {}).get("problem_text", ""),
        "plan": raw,
        "symbols": spec.get("symbols") or {},
    }) or {}
    return "qwen+sympy" if same_formula(str(out.get("expression") or ""), spec) else None


def check_formula_plan(raw: str, node: Dict[str, Any], dag: Dict[str, Any], state: PlanState,
                       reader: Optional[FormulaReader] = None,
                       jev: Optional[Callable[[str, List[Dict[str, Any]]], Optional[str]]] = None,
                       ) -> Optional["PlanOutcome"]:
    """A pure-maths plan: accepted when it equals `plan_formula`; None lets the step pipeline handle it."""
    how = formula_match(raw, node, dag, reader)
    if how is None:
        return None
    return _accept(raw, node, dag, state, {}, None, how)  # formula: signals ('π(r') or default, not Jev


# ----------------------------------------------------------------------------
# State + outcome
# ----------------------------------------------------------------------------


@dataclass
class PlanState:
    """Per-session plan progress (kept in `NavigatorSession`)."""

    done: bool = False
    tries: int = 0
    found: List[str] = field(default_factory=list)          # concept ids already said
    hinted: Dict[str, int] = field(default_factory=dict)    # concept id -> hints shown
    k_index: int = 0                                        # next K-question when nothing is found
    said: List[str] = field(default_factory=list)           # earlier plan attempts (normalised)
    method_id: Optional[str] = None

    def reset(self) -> None:
        self.__init__()  # type: ignore[misc]


@dataclass
class PlanOutcome:
    status: str                    # PLAN_ACCEPTED | PLAN_PARTIAL | PLAN_WRONG | PLAN_REVEALED
    message: str = ""
    hint: Optional[str] = None
    method_id: Optional[str] = None
    found: List[str] = field(default_factory=list)
    missing: List[str] = field(default_factory=list)
    checked_by: str = "rules"      # rules | qwen


# ----------------------------------------------------------------------------
# Main entry
# ----------------------------------------------------------------------------


def reveal_plan(node: Dict[str, Any], dag: Dict[str, Any], state: PlanState) -> PlanOutcome:
    """Give the plan (`reveal` in graph.json) and move on with the default method."""
    methods = method_ids(node, dag)
    state.done = True
    state.method_id = node.get("default_path") if node.get("default_path") in methods else next(iter(methods), None)
    concepts = node.get("concepts_required") or []
    msg = node.get("reveal") or "Here is the plan: " + "; ".join(c.get("answer") or c.get("idea", "") for c in concepts)
    return PlanOutcome(status="PLAN_REVEALED", message=msg, method_id=state.method_id, found=list(state.found))


def _concept_hit(text: str, c: Dict[str, Any], earlier: str = "") -> bool:
    """Keyword in this attempt; `needs_any` may come from this or an earlier attempt ('add them' after 'volumes')."""
    if not _any(text, c.get("keywords", [])):
        return False
    needs = c.get("needs_any") or []
    return not needs or _any(f"{earlier} {text}", needs)


def _next_concept_hint(c: Dict[str, Any], state: PlanState) -> str:
    """The idea's hints in order, then the idea itself (`answer`)."""
    hints = list(c.get("hints") or ([c["hint"]] if c.get("hint") else []))
    i = state.hinted.get(c["id"], 0)
    state.hinted[c["id"]] = i + 1
    if i < len(hints):
        return hints[i]
    return c.get("answer") or (hints[-1] if hints else c.get("idea", ""))


def _next_k_hint(node: Dict[str, Any], state: PlanState) -> Optional[str]:
    ks = [k.get("question") for k in node.get("concept_hints") or [] if k.get("question")] or list(node.get("hints") or [])
    if not ks:
        return None
    q = ks[min(state.k_index, len(ks) - 1)]
    state.k_index += 1
    return q


def _pick_method(
    text: str,
    raw: str,
    node: Dict[str, Any],
    dag: Dict[str, Any],
    llm: Dict[str, Any],
    jev: Optional[Callable[[str, List[Dict[str, Any]]], Optional[str]]],
) -> Optional[str]:
    methods = method_ids(node, dag)
    hits = {mid: sum(_has(text, w) for w in signals or [])
            for mid, signals in (node.get("path_signals") or {}).items() if mid in methods}
    best = max(hits.values(), default=0)
    if best:
        return next(mid for mid in methods if hits.get(mid) == best)  # most signals; ties -> graph order
    if jev is not None and len(methods) > 1:
        node_map = dag.get("node_map") or {n["id"]: n for n in dag.get("nodes", [])}
        try:
            mid = jev(raw, [node_map[m] for m in methods])
        except Exception:
            mid = None
        if mid in methods:
            return mid
    mid = str(llm.get("method") or "")
    if mid in methods and quote_ok(str(llm.get("method_quote") or ""), raw):
        return mid
    default = node.get("default_path")
    if default in methods:
        return default
    return methods[0] if methods else None


def _accept(raw: str, node: Dict[str, Any], dag: Dict[str, Any], state: PlanState, llm: Dict[str, Any],
            jev: Optional[Callable[[str, List[Dict[str, Any]]], Optional[str]]], checked_by: str) -> PlanOutcome:
    for c in node.get("concepts_required") or []:
        if c["id"] not in state.found:
            state.found.append(c["id"])
    state.done = True
    state.method_id = _pick_method(_norm(raw), raw, node, dag, llm, jev)
    return PlanOutcome(status="PLAN_ACCEPTED", message="Good plan.", method_id=state.method_id,
                       found=list(state.found), checked_by=checked_by)


def naming_concept(node: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The plan idea about naming the unknowns ('naming the two present ages'), if this plan has one."""
    return next((c for c in node.get("concepts_required") or [] if str(c.get("idea", "")).lower().startswith("naming")), None)


def variables_undeclared(raw: str, node: Dict[str, Any], dag: Dict[str, Any], state: PlanState, letters: Dict[str, str]) -> bool:
    """An equation in letters while the plan is pending and the student never said what the letters stand for."""
    c = naming_concept(node)
    if not c or c["id"] in state.found or letters or _concept_hit(_norm(raw), c):
        return False   # named earlier, or named in this very line
    return "=" in raw and re.search(r"(?<![A-Za-z])[a-z](?![A-Za-z])", raw) is not None


def need_variables(node: Dict[str, Any], dag: Dict[str, Any], state: PlanState) -> PlanOutcome:
    """Error for working with letters before naming them: the naming hint, counted as a plan try (reveal at the limit)."""
    c = naming_concept(node) or {}
    state.tries += 1
    if state.tries >= int(node.get("max_hints") or DEFAULT_MAX_TRIES):
        return reveal_plan(node, dag, state)
    return PlanOutcome(
        status="PLAN_WRONG",
        message="Say what your letters stand for before using them in equations.",
        hint=_next_concept_hint(c, state) if c else None,
        found=list(state.found),
        missing=[x["id"] for x in node.get("concepts_required") or [] if x["id"] not in state.found],
        checked_by="variables",   # fixed wording: the tutor does not let Qwen rephrase this one
    )


def check_plan(
    raw: str,
    node: Dict[str, Any],
    dag: Dict[str, Any],
    state: PlanState,
    reader: Optional[PlanReader] = None,
    jev: Optional[Callable[[str, List[Dict[str, Any]]], Optional[str]]] = None,
    formula_reader: Optional[FormulaReader] = None,
) -> PlanOutcome:
    """Check one plan attempt against the plan node. Updates `state` in place."""
    text = _norm(raw)
    concepts = node.get("concepts_required") or []
    by_id = {c["id"]: c for c in concepts}
    max_tries = int(node.get("max_hints") or DEFAULT_MAX_TRIES)

    def fail(status: str, message: str, hint: Optional[str], missing: List[str], checked_by: str = "rules") -> PlanOutcome:
        state.tries += 1
        if state.tries >= max_tries:
            return reveal()
        return PlanOutcome(status=status, message=message, hint=hint, found=list(state.found),
                           missing=missing, checked_by=checked_by)

    def reveal() -> PlanOutcome:
        return reveal_plan(node, dag, state)

    # 1. "I don't know"
    if any(p in text for p in _DONT_KNOW) and not any(_concept_hit(text, c) for c in concepts):
        hint = _next_k_hint(node, state)
        missing = [c["id"] for c in concepts if c["id"] not in state.found]
        return fail("PLAN_WRONG", node.get("dont_know_response") or "That's fine. Think about this question.", hint, missing)

    # 2. Misconceptions
    for m in node.get("misconceptions") or []:
        if _any(text, m.get("keywords", [])):
            missing = [c["id"] for c in concepts if c["id"] not in state.found]
            return fail("PLAN_WRONG", m.get("response") or "That idea won't work here. Think again.", None, missing)

    # 3. Keywords
    earlier = " ".join(state.said)
    state.said.append(text)
    newly = [c["id"] for c in concepts if c["id"] not in state.found and _concept_hit(text, c, earlier)]
    state.found.extend(newly)
    missing = [c["id"] for c in concepts if c["id"] not in state.found]

    # 4. Qwen for what the keywords missed (accept-only, quote-checked)
    checked_by = "rules"
    llm: Dict[str, Any] = {}
    if missing and reader is not None:
        payload = {
            "problem": (dag.get("graph_meta") or {}).get("problem_text", ""),
            "plan": raw,
            "ideas": [{"id": cid, "idea": by_id[cid].get("idea") or by_id[cid].get("answer", "")} for cid in missing],
            "methods": [{"id": mid, "label": (dag.get("node_map") or {}).get(mid, {}).get("label", mid)}
                        for mid in method_ids(node, dag)],
        }
        llm = reader(payload) or {}
        quotes = llm.get("quotes") if isinstance(llm.get("quotes"), dict) else {}
        for cid in list(missing):
            if quote_ok(str(quotes.get(cid) or ""), raw, by_id[cid].get("idea", "")):
                state.found.append(cid)
                missing.remove(cid)
                checked_by = "qwen"

    # 5. A plan written as maths: SymPy decides (Qwen only rewrites names like V1 into the graph's symbols)
    if missing:
        how = formula_match(raw, node, dag, formula_reader)
        if how:
            return _accept(raw, node, dag, state, {}, None, how)

    # 6. All ideas said -> accepted, pick the method
    if not missing:
        return _accept(raw, node, dag, state, llm, jev, checked_by)

    # 6. Not yet: hint for the first missing idea, or a K-question when nothing is found
    if state.found:
        ideas = " and ".join(by_id[c].get("idea", c) for c in state.found)
        prefix = (node.get("partial_prefix") or "Good, {found} is right.").replace("{found}", ideas)
        return fail("PLAN_PARTIAL", prefix, _next_concept_hint(by_id[missing[0]], state), missing, checked_by)
    return fail("PLAN_WRONG", node.get("retry_response") or "Not quite. Think about this, then try the plan again.",
                _next_k_hint(node, state), missing, checked_by)
