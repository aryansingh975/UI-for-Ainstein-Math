"""General formula as the first part of a step (`navigator/step_formula.py`).

At "What is the volume of the big cylinder?" the student may write the formula first:
    "volume of big cylinder = pir^2h"  ->  WORKING ("Right formula. Now put in the values.")
and then the calculation, which the normal step pipeline accepts. A direct calculation is accepted as before.

Generic, no new graph fields. A step's formulas come from graph.json:
1. symbolic sides of the step's own `accept` / `hints`   ('V1 = π r² h = ...', 'Mass = total volume × 8')
2. the graph's `formulas` list (any node) whose label best matches the step's label / prompt
   ('total volume' -> v1 + v2 with words 'volume of the big cylinder' -> v1)
SymPy decides: the student's expression must equal one of them (π, 3.14 or 22/7 all mean π).
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

import sympy as sp

from .plan_matcher import _parse  # same parser as plan formulas (×, ·, ², π, implicit multiplication)

# Worked numbers: '12² × 220', or a numeric result '= 99475.2 cm³' (not a coefficient like '= 8V')
_CALCULATION = re.compile(
    r"\d[\d.]*[²³]?\s*(?:[×*·⋅/+\-^]|\*\*)\s*[\d(]"
    r"|=\s*-?\d[\d.]*\s*(?:(?:cm|mm|m|km|g|kg|l|ml)[²³]?)?\s*(?:$|=)"
)
_PI_WORDS = re.compile(r"(?<![a-z])pi(?=r|\(|\s|[×*]|$)")


def _clean(text: str) -> str:
    t = text.lower().replace("^2", "²").replace("**2", "²").replace("^3", "³").replace("**3", "³")
    t = _PI_WORDS.sub("π", t)
    t = re.sub(r"\b3\.14\b|\b22\s*/\s*7\b", "π", t)
    return t


def _words_map(dag: Dict[str, Any]) -> Dict[str, str]:
    """Phrase -> symbol from every `formulas[].words` in the graph, longest phrase first."""
    words: Dict[str, str] = {}
    for n in dag.get("nodes", []):
        for f in n.get("formulas") or []:
            words.update({k.lower(): v for k, v in (f.get("words") or {}).items()})
    return dict(sorted(words.items(), key=lambda kv: -len(kv[0])))


def _apply_words(side: str, words: Dict[str, str]) -> str:
    for phrase, sym in words.items():
        side = re.sub(rf"\b{re.escape(phrase)}\b", f" {sym} ", side)
    return side


def _symbolic(side: str, words: Dict[str, str]) -> Optional[sp.Expr]:
    """A formula side: letters (and constants like 8, 2), no worked numbers like 12 or 220."""
    side = _apply_words(_clean(side), words).strip().rstrip(".,;: ")   # 'pi*r^2*h,' (trailing punctuation)
    if not side or "," in side or not re.search(r"[a-zπ]", side):   # 'a = 1, b = -5' is a list, not a formula
        return None
    if re.search(r"\d+\.\d+|\d{2,}", side):         # 99475.2, 220: a calculation, not a formula
        return None
    if re.search(r"[a-z]{4,}", side):                # leftover prose ('the number you just found')
        return None
    names = {s: sp.Symbol(s) for s in set(re.findall(r"[a-z]\d*", side))}
    expr = _parse(side, names)
    if expr is None or not expr.free_symbols:
        return None
    return expr


def _sides(text: str) -> List[str]:
    return [s for s in re.split(r"=|≈", text)]


def _from_graph_formulas(node: Dict[str, Any], dag: Dict[str, Any], words: Dict[str, str]) -> List[sp.Expr]:
    """Graph `formulas` whose label fits this step best (the longest label found in its label/prompt)."""
    target = f"{node.get('label', '')} {node.get('prompt', '')}".lower()
    best_len, picked = 0, []
    for n in dag.get("nodes", []):
        for f in n.get("formulas") or []:
            hits = [lab for lab in f.get("labels") or [] if len(lab) > 1 and re.search(rf"\b{re.escape(lab.lower())}\b", target)]
            if not hits:
                continue
            length = max(len(h) for h in hits)
            expr = _symbolic(f.get("expression", ""), words)
            if expr is None:
                continue
            if length > best_len:
                best_len, picked = length, [expr]
            elif length == best_len:
                picked.append(expr)
    return picked


def step_formulas(node: Dict[str, Any], dag: Dict[str, Any]) -> List[sp.Expr]:
    """Every formula that counts as the first part of this step."""
    words = _words_map(dag)
    out: List[sp.Expr] = []
    # accept: 'V1 = π r² h = 3.14 × 12 × 12 × 220 = 99475.2' -- a formula side followed by its calculation
    for text in node.get("accept") or []:
        sides = _sides(str(text))
        for i, side in enumerate(sides[1:-1], start=1):
            expr = _symbolic(side, words)
            # the next side must be a real calculation ('3.14 × 12 × 12 × 220'), not a value list ('-5 c')
            if expr is not None and re.search(r"\d[\d.]*[²³]?\s*(?:[×*·⋅/+\-^]|\*\*)\s*[\d(]", sides[i + 1]):
                out.append(expr)
    # hints: 'Volume of a cylinder = π r² h.', 'Mass = total volume × 8' -- a named quantity on the left
    for text in node.get("hints") or []:
        sides = _sides(str(text))
        if len(sides) == 2 and re.fullmatch(r"\s*[A-Za-z][A-Za-z ]{2,}\s*", sides[0]):
            expr = _symbolic(sides[1], words)
            if expr is not None:
                out.append(expr)
    out.extend(_from_graph_formulas(node, dag, words))
    return out


def _same(a: sp.Expr, b: sp.Expr) -> bool:
    """Equal formulas; symbol names compared in lower case ('V' = 'v'), any order ('h π r²' = 'π r² h')."""
    try:
        return sp.simplify(a - b) == 0
    except Exception:
        return False


def is_formula_line(raw: str) -> bool:
    """'volume of big cylinder = pir^2h': an equation, no worked calculation."""
    # a fraction coefficient before letters ('(1/3)πr²h', '2/3 π r³') is part of the formula, not a calculation
    text = re.sub(r"\(?\b\d\s*/\s*\d\b\)?(?=\s*[×*·]?\s*[a-zπ(])", "k", _clean(raw))
    return "=" in raw and not _CALCULATION.search(text)


def matches_step_formula(raw: str, node: Optional[Dict[str, Any]], dag: Dict[str, Any]) -> bool:
    """True when the student's formula equals one of this step's formulas (checked by SymPy)."""
    if not node or node.get("type") not in ("step", "conclusion") or not is_formula_line(raw):
        return False
    targets = step_formulas(node, dag)
    if not targets:
        return False
    words = _words_map(dag)
    for side in _sides(raw)[1:]:
        got = _symbolic(side, words)
        if got is not None and any(_same(got, t) for t in targets):
            return True
    return False
