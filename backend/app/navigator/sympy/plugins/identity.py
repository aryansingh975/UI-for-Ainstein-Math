"""Algebra proofs with letters: "show the sum is always divisible by 37" (`plugins/identity.py`).

General SymPy cannot judge `abc + bca + cab = 111(a + b + c)`: the letters have no value, and `abc` would be
read as a × b × c. This checker uses fields from graph.json:

graph_meta
    identity_vars   ["a", "b", "c"]                      the letters of the proof
    digit_numbers   {"abc": "100*a + 10*b + c", ...}      digit strings that are numbers, not products

each step: identity_step
    value     "111*(a + b + c)"    what the line must equal (checked by SymPy); "values": [...] for either of several
    form      "factored" | "collected" | "any"
              factored  = written as a product with a bracket, e.g. 111(a + b + c)
              collected = like terms collected, each letter once, e.g. 111a + 111b + 111c
    contains  ["37"]               text the line must show, e.g. the factor 37
    contains_any ["÷ 7", "/7"]     at least one of these (an example worked out with numbers)
    defines   {"bca": "...", ...}  the student writes what each name equals (bca = 100b + 10c + a)
    equation  "8*x - 7*k"          an equation step: (left - right) is a multiple of it ('8x - 6k = k')
    isolate   "c"                  ...and one side is just that letter ('c = 8x/7')

graph_meta identity_truth: false   for equation problems (shrines, genie): lines need not hold for every value

Every line is first checked for truth: each '=' in it must be a true identity (truth()).
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

_TRANSFORMS = standard_transformations + (implicit_multiplication_application, convert_xor)
_SPLIT = re.compile(r"[;\n]|,(?![^()]*\))|\b(?:so|then|hence|therefore|thus|and|which gives|gives)\b", re.I)


def _meta(dag: Dict[str, Any]) -> Dict[str, Any]:
    meta = dag.get("graph_meta") or {}
    return meta if isinstance(meta, dict) else {}


def active(dag: Dict[str, Any]) -> bool:
    """The 'true for every value' check runs for proofs; equation problems set identity_truth: false."""
    meta = _meta(dag)
    return bool(meta.get("identity_vars")) and meta.get("identity_truth", True) is not False


def _clean(text: str) -> str:
    t = text.replace("×", "*").replace("·", "*").replace("−", "-").replace("–", "-").replace("÷", "/")
    t = t.replace("²", "^2").replace("³", "^3")
    return t


def _expand_names(text: str, dag: Dict[str, Any]) -> str:
    """'abc' -> '(100*a + 10*b + c)', longest names first ('abcabc' before 'abc')."""
    names = _meta(dag).get("digit_numbers") or {}
    for name in sorted(names, key=len, reverse=True):
        text = re.sub(rf"(?<![A-Za-z]){re.escape(name)}(?![A-Za-z])", f"({names[name]})", text)
    return text


def _side(side: str, dag: Dict[str, Any], evaluate: bool = True) -> Optional[sp.Expr]:
    """One side of an equation over the proof's letters; None for prose or anything else."""
    letters = _meta(dag).get("identity_vars") or []
    s = _expand_names(_clean(side), dag).split(":")[-1]           # 'after round 1: 2x - 8' -> '2x - 8'
    s = re.sub(r"[A-Za-z]{2,}", " ", s).strip(" .:?!")          # leftover words ('sum', 'let')
    if not s or re.search(r"[A-Za-z]", re.sub("|".join(map(re.escape, letters)) or "^$", "", s)):
        return None
    if not re.search(r"[\d" + "".join(letters) + r"]", s):
        return None
    try:
        return parse_expr(s, local_dict={v: sp.Symbol(v) for v in letters}, transformations=_TRANSFORMS, evaluate=evaluate)
    except Exception:
        return None


def _claims(text: str) -> List[str]:
    return [c.strip() for c in _SPLIT.split(text or "") if c and "=" in c]


def truth(raw: str, dag: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """'wrong' for the first '=' that is not a true identity; 'valid' if some were checked; None otherwise."""
    checked = False
    for claim in _claims(raw):
        sides = claim.split("=")
        exprs = [_side(s, dag) for s in sides]
        if any(e is None for e in exprs):
            continue
        for (a, ea), (b, eb) in zip(zip(sides, exprs), list(zip(sides, exprs))[1:]):
            checked = True
            if sp.simplify(ea - eb) != 0:
                return {
                    "status": "wrong",
                    "text": f"{a.strip()} = {b.strip()}",
                    "message": f'"{a.strip()} = {b.strip()}" is not true for every number. Check your algebra.',
                }
    return {"status": "valid"} if checked else None


def _is_factored(e: sp.Expr) -> bool:
    return isinstance(e, sp.Mul) and any(isinstance(f, sp.Add) for f in e.args)


def _is_collected(e: sp.Expr) -> bool:
    if not isinstance(e, sp.Add) or any(_is_factored(t) for t in e.args):
        return False
    per_term = [t.free_symbols for t in e.args if t.free_symbols]
    seen = [s for fs in per_term for s in fs]
    return all(len(fs) == 1 for fs in per_term) and len(seen) == len(set(seen))


def _pieces(text: str) -> List[str]:
    return [c.strip() for c in re.split(r"[;\n→]|,(?![^()]*\))|\b(?:so|then|hence|therefore|thus|and)\b", text or "") if c and c.strip()]


def _equation_step(raw: str, spec: Dict[str, Any], dag: Dict[str, Any]) -> bool:
    """A claim whose (left - right) is a non-zero multiple of spec['equation'] ('8x - 6k = k' for 8x - 7k)."""
    target = _side(spec["equation"], dag)
    if target is None:
        return False
    for claim in _claims(raw):
        sides = claim.split("=")
        for a, b in zip(sides, sides[1:]):
            ea, eb = _side(a, dag), _side(b, dag)
            if ea is None or eb is None:
                continue
            ratio = sp.simplify((ea - eb) / target)
            if ratio.is_number and ratio != 0:
                letter = spec.get("isolate")
                if letter and not any(re.fullmatch(rf"\s*{re.escape(letter)}\s*", x) for x in (a.split(":")[-1], b)):
                    continue
                return True
    return False


def step(raw: str, spec: Dict[str, Any], have: List[str], dag: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """accepted / working / None for one step (truth() has already rejected false lines)."""
    if spec.get("equation"):
        return {"accepted": True} if _equation_step(raw, spec, dag) else None
    claims = _claims(raw) or _pieces(raw)          # a line with no '=' is checked as expressions ('2x + 4')
    if not claims:
        return None
    defines = spec.get("defines") or {}
    if defines:
        got = list(have)
        for claim in claims:
            parts = [p.strip() for p in claim.split("=")]
            for name, value in defines.items():
                if any(re.fullmatch(rf"(?:[A-Za-z ]*\s)?{re.escape(name)}", p) for p in parts):
                    target = _side(value, dag)
                    others = [_side(p, dag) for p in parts if p != name and not p.endswith(name)]
                    if target is not None and any(o is not None and sp.simplify(o - target) == 0 for o in others):
                        if name not in got:
                            got.append(name)
        if not got or got == list(have):
            return None
        if all(n in got for n in defines):
            return {"accepted": True, "have": got}
        return {"working": True, "have": got, "message": ""}

    values = spec.get("values") or ([spec["value"]] if spec.get("value") else [])
    targets = [t for t in (_side(v, dag) for v in values) if t is not None]   # 'values': either of them
    flat = re.sub(r"\s+", "", raw)
    # every expression in every chain counts ('abc + bca + cab = 111a + 111b + 111c = 111(a + b + c)')
    sides = [side for claim in reversed(claims) for side in reversed(claim.split("=")[1:] or [claim])]
    for last in sides:
        value = _side(last, dag)
        shape = _side(last, dag, evaluate=False)
        if value is None:
            continue
        if targets and not any(sp.simplify(value - t) == 0 for t in targets):
            continue
        form = spec.get("form", "any")
        if form == "factored" and not (shape is not None and _is_factored(shape)):
            continue
        if form == "collected" and not (shape is not None and _is_collected(sp.expand(shape)) and "(" not in last):
            continue
        if any(re.sub(r"\s+", "", c) not in flat for c in spec.get("contains") or []):
            continue
        if spec.get("contains_any") and not any(re.sub(r"\s+", "", c) in flat for c in spec["contains_any"]):
            continue
        return {"accepted": True}
    return None
