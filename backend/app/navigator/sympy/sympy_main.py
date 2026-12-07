"""SymPy Verification & Chapter Plugin Manager (`navigator/sympy/sympy_main.py`).

Acts as the single entry point for symbolic validation inside Navigator:
1. Extracts/tracks custom student variable bindings (`extract_letters`).
2. Runs domain-generic truth/unit/syntax checks via `sympy_generic.check_input_truth()`.
3. Dispatches chapter-specific plugins under `sympy/plugins/` (`polynomials`, `linear_pair`)
   and generic SymPy matchers (`sympy_generic.match_generic_node()`), preserving partial
   `WORKING` progress (`have[node_id]`).
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from . import sympy_generic
from .plugins import identity, linear_pair, polynomials


# ============================================================================
# 1. Generic & Chapter Variable-Binding Extraction
# ============================================================================

_VAR_SUB_PATTERNS = (
    re.compile(r"\b(?:let|take|use|set|put|assume)\s+([a-z])\s*(?:=|be|as|for)\s+([a-z])\b", re.I),
    re.compile(r"\buse\s+([a-z])\s+instead\s+of\s+([a-z])\b", re.I),
)


def _prompt_entity_letters(prompt: str) -> Dict[str, str]:
    """Extract canonical `{entity: var}` hints mentioned inside a node prompt (e.g. 'Nuri' -> 'x')."""
    out: Dict[str, str] = {}
    if not prompt:
        return out
    for m in re.finditer(
        r"\b([A-Za-z][A-Za-z0-9_]{2,})(?:'s)?(?:\s+(?:present|current))?(?:\s+age)?\s+be\s+([a-z])\b",
        prompt,
        re.I,
    ):
        entity = m.group(1).lower()
        if entity not in ("the", "this", "that", "let"):
            out[entity] = m.group(2).lower()
    return out


def extract_letters(
    raw_input: str,
    candidates: List[Dict[str, Any]],
    dag: Optional[Dict[str, Any]] = None,
) -> Dict[str, str]:
    """Infer `{student_var: canonical_var}` declarations from `raw_input`."""
    found: Dict[str, str] = {}
    if not raw_input:
        return found

    # 1. Delegate to `linear_pair` whenever any active/candidate node carries a linear-pair block
    for nd in candidates:
        for kind in linear_pair.KINDS:
            spec = nd.get(kind)
            if spec:
                lbls = linear_pair.labels(raw_input, spec)
                if lbls:
                    found.update(lbls)

    # 2. Explicit symbol substitution phrases (`let p = x`, `use p instead of x`)
    for pat in _VAR_SUB_PATTERNS:
        for m in pat.finditer(raw_input):
            s_var, c_var = m.group(1).lower(), m.group(2).lower()
            if s_var != c_var:
                found[s_var] = c_var

    # 3. Prompt-guided entity declarations (`let meenu's age be p` when prompt defines `meenu -> x`)
    entity_map: Dict[str, str] = {}
    for nd in candidates[:3]:
        entity_map.update(_prompt_entity_letters(str(nd.get("prompt") or "")))
    if dag:
        entity_map.update(_prompt_entity_letters(str((dag.get("graph_meta") or {}).get("description") or "")))
    if entity_map:
        low = raw_input.lower().replace("’", "'")
        for entity, canon_var in entity_map.items():
            for pat in (
                rf"\b{re.escape(entity)}(?:'s)?(?:\s+(?:present|current))?(?:\s+age)?\s*(?:=|is|be|as)\s*([a-z])\b",
                rf"\b(?:let\s+)?([a-z])\s*(?:=|be|is|as)\s*(?:the\s+)?(?:present\s+)?(?:age\s+of\s+)?{re.escape(entity)}\b",
            ):
                m = re.search(pat, low)
                if m:
                    s_var = m.group(1).lower()
                    if s_var != canon_var:
                        found[s_var] = canon_var

    return found


# ============================================================================
# 2. Chapter Plugin Dispatcher
# ============================================================================


def _run_chapter_plugins(
    raw_input: str,
    node_dict: Dict[str, Any],
    existing_have: Optional[List[str]] = None,
    letters: Optional[Dict[str, str]] = None,
    dag: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """Dispatch chapter-specific verification scripts under `sympy/plugins/`."""
    node_obj = sympy_generic._node_obj_from_dict(node_dict)
    have_list = list(existing_have or [])

    # Algebra proofs with letters ('abc + bca + cab = 111(a + b + c)')
    if node_dict.get("identity_step") and dag is not None:
        r = identity.step(raw_input, node_dict["identity_step"], have_list, dag)
        if r is None:
            return {"accepted": False, "working": False}
        if r.get("accepted"):
            return {"accepted": True, "working": False, "match_type": "SYMPY_PLUGIN_MATCH"}
        return {"accepted": False, "working": True, "match_type": "SYMPY_WORKING",
                "have": r.get("have", have_list), "message": r.get("message") or ""}

    # Linear equations in two variables (NCERT Class 10 Ch. 3)
    pair = linear_pair.node_check(node_obj)
    if pair:
        r = linear_pair.step(pair[0], raw_input, pair[1], have_list, letters=letters)
        if r is not None:
            if r.get("wrong"):
                return {
                    "accepted": False,
                    "working": False,
                    "wrong_claim": True,
                    "claim": {"kind": "value", "isTrue": False, "text": raw_input, "message": r.get("message") or ""},
                }
            if r.get("skipped"):
                return {"accepted": False, "working": False, "skipped_work": True, "message": r.get("message") or ""}
            if r.get("done"):
                return {
                    "accepted": True,
                    "working": False,
                    "match_type": "SYMPY_PLUGIN_MATCH",
                    "letters": r.get("letters") or {},
                }
            if r.get("working") or r.get("found"):
                return {
                    "accepted": False,
                    "working": True,
                    "match_type": "SYMPY_WORKING",
                    "have": list(r.get("have") if r.get("have") is not None else have_list),
                    "letters": r.get("letters") or {},
                    "message": str(r.get("message") or "Good partial step — continue on this step."),
                }
            return {"accepted": False, "working": False}

    # Polynomials (NCERT Class 10 Ch. 2)
    poly_res: Optional[Dict[str, Any]] = None
    if getattr(node_obj, "value_of", None):
        poly_res = polynomials.value_step(raw_input, node_obj.value_of)
    elif getattr(node_obj, "relation_of", None):
        r = polynomials.relation_step(raw_input, node_obj.relation_of, have_list)
        if r is not None:
            poly_res = {
                "ok": bool(r.get("done")),
                "working": bool(r.get("found") or r.get("working")) and not r.get("done"),
                "have": list(r.get("have") or []),
                "message": r.get("message"),
                "plain": r.get("ok"),
            }
    elif getattr(node_obj, "quadratic_with", None):
        poly_res = polynomials.quadratic_step(raw_input, node_obj.quadratic_with)
    elif getattr(node_obj, "given_polys", None):
        poly_res = polynomials.given_polys_step(raw_input, node_obj.given_polys)
    elif getattr(node_obj, "given_pairs", None):
        poly_res = polynomials.given_pairs_step(raw_input, node_obj.given_pairs)
    elif getattr(node_obj, "zeroes_of", None):
        r = polynomials.zeroes_step(raw_input, node_obj.zeroes_of, have_list)
        if r is not None:
            poly_res = {
                "ok": bool(r.get("done")),
                "working": bool(r.get("found") or r.get("working")) and not r.get("done"),
                "have": list(r.get("have") or []),
                "message": r.get("message"),
            }

    if poly_res is not None:
        if poly_res.get("ok"):
            return {"accepted": True, "working": False, "match_type": "SYMPY_PLUGIN_MATCH"}
        if poly_res.get("working"):
            return {
                "accepted": False,
                "working": True,
                "match_type": "SYMPY_WORKING",
                "have": poly_res.get("have", have_list),
                "message": str(poly_res.get("message") or "Good partial step — finish this step."),
            }
        if not poly_res.get("plain") and poly_res.get("message"):
            return {
                "accepted": False,
                "working": False,
                "wrong_claim": True,
                "claim": {"kind": "value", "isTrue": False, "text": raw_input, "message": poly_res["message"]},
            }
        return {"accepted": False, "working": False}

    return None


# ============================================================================
# 3. Public SymPy Manager API (`check_truth`, `match_candidates`)
# ============================================================================


def check_truth(
    raw_input: str,
    dag: Dict[str, Any],
    math_ctx: Any = None,
    letters: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Run generic syntax, physical unit, and SymPy claim verification."""
    return sympy_generic.check_input_truth(raw_input, dag, math_ctx=math_ctx, letters=letters)


def match_node(
    raw_input: str,
    node_dict: Dict[str, Any],
    dag: Dict[str, Any],
    math_ctx: Any = None,
    existing_have: Optional[List[str]] = None,
    letters: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Check one candidate node via chapter plugins first, then generic SymPy matching."""
    if not node_dict:
        return {"accepted": False, "working": False}

    plugin_res = _run_chapter_plugins(
        raw_input,
        node_dict,
        existing_have=existing_have,
        letters=letters,
        dag=dag,
    )
    if plugin_res is not None:
        if plugin_res.get("accepted") or plugin_res.get("working") or plugin_res.get("wrong_claim") or plugin_res.get("skipped_work"):
            return plugin_res

    return sympy_generic.match_generic_node(
        raw_input,
        node_dict,
        dag,
        math_ctx=math_ctx,
        existing_have=existing_have,
        letters=letters,
    )


def match_candidates(
    raw_input: str,
    candidates: List[Dict[str, Any]],
    dag: Dict[str, Any],
    math_ctx: Any = None,
    have_map: Optional[Dict[str, List[str]]] = None,
    letters: Optional[Dict[str, str]] = None,
    next_node_id: Optional[str] = None,
    wrong_ids: Optional[set] = None,
) -> Tuple[Optional[Dict[str, Any]], float, str, Optional[Dict[str, Any]]]:
    """Return unified match result `(matched_node, score, match_type, extra)` across candidates.

    `wrong_ids`: other nodes whose "wrong" or "partly done" verdict counts (e.g. the steps after a pending plan).
    """
    wrong_ids = set(wrong_ids or ()) | ({next_node_id} if next_node_id else set())
    have_lookup = have_map or {}
    wrong: Optional[Dict[str, Any]] = None
    skipped: Optional[Dict[str, Any]] = None
    skipped_msg = ""

    for node in candidates:
        nid = str(node.get("id") or "")
        res = match_node(
            raw_input,
            node,
            dag,
            math_ctx=math_ctx,
            existing_have=have_lookup.get(nid),
            letters=letters,
        )
        if res.get("accepted"):
            if skipped is not None:
                # The current step's working was skipped; a later step answered by the same line waits
                return None, 0.0, "SKIPPED_WORKING", {"node": skipped, "message": skipped_msg}
            extra = {"letters": res["letters"]} if res.get("letters") else None
            return node, 1.0, str(res.get("match_type") or "SYMPY_MATCH"), extra
        if res.get("working") and (nid == next_node_id or next_node_id is None or nid in wrong_ids):
            # Active `next_node` partial progress takes priority over later nodes
            return node, 1.0, "SYMPY_WORKING", {
                "have": res.get("have", []),
                "letters": res.get("letters", {}),
                "message": res.get("message", "Partial step recorded — continue."),
            }
        if res.get("skipped_work") and nid in wrong_ids and skipped is None:
            # Right values with no working shown ('x = 50, y = 20' straight after the equations)
            skipped = node
            skipped_msg = res.get("message") or ""
        if res.get("wrong_claim") and res.get("claim") and nid in wrong_ids and wrong is None:
            # The step the student is on says this line is wrong ('-y = -30 does not follow from ...')
            wrong = res["claim"]

    if wrong is not None:
        return None, 0.0, "SYMPY_WRONG_CLAIM", {"claim": wrong}
    if skipped is not None:
        return None, 0.0, "SKIPPED_WORKING", {"node": skipped, "message": skipped_msg}
    return None, 0.0, "NO_MATCH", None
