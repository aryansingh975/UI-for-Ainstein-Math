"""Pair of linear equations in two variables, checked with SymPy (NCERT Class 10 Chapter 3 plugin).

Moved from legacy `app/engine/linear_pair.py` into `navigator/plugins/`.
Supports node specifications:
- `pair_form`: form one equation per condition in any equivalent order/form
- `pair_solve`: elimination (`m1`) or substitution (`m2`) steps and variable solutions
- `pair_verify`: check found values back into both problem conditions
Plus variable relabeling (`"Sonu = x, Nuri = y"`) across turns and hints.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

import sympy as sp

from .polynomials import _show, expr

# ============================================================================
# 1. Constants & Node Spec Lookup
# ============================================================================

KINDS = ("pair_form", "pair_solve", "pair_verify")
_JOINS = re.compile(r"[;\n]|⇒|=>|→|,|\.(?!\d)|\band\b|\b(?:so|hence|therefore|thus|then|which gives|gives|i\.e\.)\b", re.I)
_REF = re.compile(r"(?<![\w)])\(\s*[12]\s*\)")


def node_check(node) -> Optional[Tuple[str, Dict]]:
    """Return `(kind, spec)` if the graph node carries a linear-pair validation block."""
    for kind in KINDS:
        spec = getattr(node, kind, None)
        if spec:
            return kind, spec
    return None


def _symbols(spec: Dict) -> List[sp.Symbol]:
    return [sp.Symbol(v) for v in spec["vars"]]


def _people(spec: Dict) -> Dict[str, str]:
    return {k: v for k, v in spec.get("names", {}).items() if len(k) > 1}


# ============================================================================
# 2. Variable Labeling & Prose Cleaning
# ============================================================================


def _label_patterns(spec: Dict):
    """Build regexes recognizing student variable declarations like 'let Sonu = x'."""
    names = "|".join(map(re.escape, _people(spec)))
    age = r"(?:'s)?(?:\s+(?:present|current))?(?:\s+age)?"
    return [
        re.compile(
            rf"(?:^|\s)(?:let\s+)?(?:the\s+)?(?:present\s+|current\s+)?(?:(?:age|number)\s+of\s+)?(?:the\s+)?({names}){age}"
            rf"\s*(?:=|is|be|as)\s*([a-z])\s*(?:years?)?\s*$"
        ),
        re.compile(
            rf"(?:^|\s)(?:let\s+)?([a-z])\s*(?:=|be|is|as)\s*(?:the\s+)?(?:present\s+)?(?:(?:age|number)\s+of\s+)?(?:the\s+)?"
            rf"({names}){age}\s*$"
        ),
    ]


def _label(claim: str, spec: Dict) -> Optional[Tuple[str, str]]:
    """Extract `(name, letter)` from one variable assignment phrase, or None."""
    low = re.sub(r"\([^()]*\)", " ", claim.lower().replace("’", "'")).strip(" .:")   # '(chickens)'
    low = re.sub(r"\s+", " ", low).strip()
    first, second = _label_patterns(spec)
    m = first.search(low)
    if m:
        return m.group(1), m.group(2)
    m = second.search(low)
    return (m.group(2), m.group(1)) if m else None


def labels(answer: str, spec: Dict) -> Dict[str, str]:
    """Map student's variable letters to canonical graph letters (e.g. `{x: y, y: x}`)."""
    people = _people(spec)
    chosen = dict(l for c in _JOINS.split(answer) if c and (l := _label(c, spec)))
    out: Dict[str, str] = {}
    for name, letter in chosen.items():
        if letter != people[name]:
            out[letter] = people[name]
    if len(chosen) == 1 and out:
        (name, letter), = chosen.items()
        other = next(n for n in people if people[n] != people[name])  # 'horse'/'horses' are one name
        if letter == people[other]:
            out[people[name]] = people[other]
    return out


def _relabel(text: str, letters: Dict[str, str]) -> str:
    """Substitute standalone lowercase symbols according to `letters`."""
    if not letters:
        return text
    return re.sub(r"(?<![a-z'])([a-z])(?![a-z])", lambda m: letters.get(m.group(1), m.group(1)), text)


def _prepare(claim: str, spec: Dict) -> str:
    """Convert named entities and English filler into clean equations over the spec's symbols."""
    # Strip leading conversational lead-ins (e.g. 'I think that the equation is ') when an '=' follows
    raw_low = claim.lower().replace("’", "'")
    if "=" in raw_low:
        raw_low = re.sub(
            r"^\s*(?:i\s+)?(?:think|guess|believe|feel)?\s*(?:that\s+)?(?:the\s+)?(?:equation|equations|answer)\s*(?:is|are|=|:)\s*",
            "",
            raw_low,
        )
    t = _relabel(raw_low, spec.get("letters") or {})
    for name, var in sorted(spec.get("names", {}).items(), key=lambda kv: -len(kv[0])):
        if len(name) > 1:
            t = re.sub(rf"\b{re.escape(name)}(?:'s)?(?:\s+age)?\b", f" {var} ", t)
    t = _REF.sub(" ", t)
    t = re.sub(rf"(?<![a-z])([{''.join(spec['vars'])}])\s+(?:is|was|will be)\s+(?=[-−\d(])", r"\1 = ", t)
    t = re.sub(r"\b(?:age|ages|years?|yrs?|old|now|present|let|be|is|are|was|will|the|of|we|get)\b", " ", t)
    return t.strip(" :.")


def _equations(claim: str, spec: Dict) -> Optional[List[Tuple[sp.Expr, str]]]:
    """Parse every '=' segment in a claim into canonical `lhs - rhs` SymPy expressions."""
    t = _prepare(claim, spec)
    if "=" not in t:
        return None
    letters = "".join(spec["vars"]) + "".join(k for k in spec.get("names", {}) if len(k) == 1)
    sides = [s for s in t.split("=")]
    exprs = [expr(s, letters) for s in sides]
    if any(e is None for e in exprs):
        return None
    swap = {sp.Symbol(k): sp.Symbol(v) for k, v in spec.get("names", {}).items() if len(k) == 1}
    exprs = [e.subs(swap) for e in exprs]
    out = []
    for (a, sa), (b, sb) in zip(zip(exprs, sides), list(zip(exprs, sides))[1:]):
        e = sp.expand(a - b)
        if e != 0:
            out.append((e, f"{sa.strip()} = {sb.strip()}"))
    return out


def _linear(e: sp.Expr, xs: List[sp.Symbol]) -> bool:
    try:
        return sp.Poly(e, *xs).total_degree() <= 1
    except Exception:
        return False


def _holds(e: sp.Expr, spec: Dict) -> bool:
    values = {sp.Symbol(k): sp.sympify(v) for k, v in spec["solution"].items()}
    return sp.simplify(e.subs(values)) == 0


def _proportional(e: sp.Expr, t: sp.Expr, xs: List[sp.Symbol]) -> bool:
    """Return True if linear equation `e = 0` is a non-zero scalar multiple of `t = 0`."""
    k = sp.Symbol("k_")
    return bool(sp.solve(sp.Poly(sp.expand(e - k * t), *xs).coeffs(), k)) or sp.expand(e - t) == 0


_SPEC: Dict = {}


def _describes_age(claim: str, spec: Dict) -> bool:
    """'Nuri age = x + 10', "Sonu's age = y - 5": a person's age then, written with their own letter.

    It names an expression; it is not the equation 'x = x + 10'.
    """
    names = "|".join(map(re.escape, sorted(_people(spec), key=len, reverse=True)))
    if not names:
        return False
    m = re.match(rf"\s*(?:then|now|so)?\s*({names})(?:'s)?(?:\s+age)?\s*(?:=|is|was|will be)\s*(.+)$", claim.lower().replace("’", "'"))
    if not m:
        return False
    own = _people(spec)[m.group(1)]
    rhs = expr(_relabel(m.group(2), spec.get("letters") or {}).strip(" ."), "".join(spec["vars"]))
    return rhs is not None and {str(v) for v in rhs.free_symbols} == {own} and sp.Poly(rhs, sp.Symbol(own)).degree() == 1


def _claims(answer: str) -> List[str]:
    return [
        c for c in _JOINS.split(answer)
        if c and c.strip() and not (_SPEC and (_label(c, _SPEC) or _describes_age(c, _SPEC)))
    ]


# ============================================================================
# 3. Phase 1: Form Equations (`pair_form`)
# ============================================================================


def form_step(answer: str, spec: Dict, have: List[str]) -> Optional[dict]:
    """Validate that equations formed by the student match both linear problem conditions."""
    xs = _symbols(spec)
    targets = [sp.sympify(t, locals={v: sp.Symbol(v) for v in spec["vars"]}) for t in spec["equations"]]
    got, seen = list(have), False

    for claim in _claims(answer):
        eqs = _equations(claim, spec)
        if not eqs:
            continue
        for e, text in eqs:
            if not e.free_symbols & set(xs):
                continue
            seen = True
            if not _linear(e, xs):
                return {
                    "wrong": True,
                    "message": f"{text} is not linear: each unknown appears on its own, never multiplied by the other.",
                }
            match = next((i for i, t in enumerate(targets) if _proportional(e, t, xs)), None)
            if match is not None:
                if str(match) not in got:
                    got.append(str(match))
                continue
            if _holds(e, spec):
                continue
            relations = [sp.sympify(r, locals={v: sp.Symbol(v) for v in spec["vars"]}) for r in spec.get("relations", [])]
            rel = next((i for i, r in enumerate(relations) if _proportional(e, r, xs)), None)
            if rel is not None:
                return {
                    "wrong": True,
                    "relation": rel,
                    "message": (
                        f'{text} says "thrice" for their ages today. {spec["relation_next"][rel]}'
                        if rel == 0
                        else f'{text} says "twice" for their ages today. {spec["relation_next"][rel]}'
                    ),
                }
            swapped = e.subs({xs[0]: xs[1], xs[1]: xs[0]}, simultaneous=True)
            back = next((i for i, t in enumerate(targets) if _proportional(swapped, t, xs)), None)
            if back is not None:
                return {
                    "wrong": True,
                    "message": (
                        f'{text} has the two unknowns the wrong way round for "{spec["conditions"][back]}". '
                        + spec.get("swap_hint", "Check which letter stands for which.")
                    ),
                }
            k = _closest(e, targets, xs)
            return {"wrong": True, "message": f'{text} does not say "{spec["conditions"][k]}". {spec["ask"][k]}'}

    if not seen:
        return None
    if len(got) >= len(targets):
        return {"done": True, "have": got}
    if not got:
        # True, but solving work (or the answer) before the two equations: the forming step was skipped
        solved = solve_step(answer, spec, [])
        return {
            "skipped": True,
            "have": got,
            "message": (
                "Your answer is correct, but you can't skip forming the equations. Write one equation for each sentence first."
                if solved and (solved.get("done") or solved.get("skipped"))
                else "Your working is correct, but you can't skip forming the equations. Write one equation for each sentence first."
            ),
        }
    left = next(i for i in range(len(targets)) if str(i) not in got)
    return {
        "found": True,
        "have": got,
        "message": f'Right: that is the equation for "{spec["conditions"][1 - left]}". Now the other one: "{spec["conditions"][left]}".',
    }


def _closest(e: sp.Expr, targets, xs) -> int:
    def ratio(f):
        p = sp.Poly(f, *xs)
        a, b = p.coeff_monomial(xs[0]), p.coeff_monomial(xs[1])
        return float(b / a) if a else 0.0

    try:
        r = ratio(e)
        return min(range(len(targets)), key=lambda i: abs(ratio(targets[i]) - r))
    except Exception:
        return 0


def stage(answer: str, spec: Dict, have: List[str], letters: Optional[Dict[str, str]] = None) -> str:
    """Identify student stage (`past`, `first`, or `second`) for staged equation-forming hints."""
    if "0" in have:
        return "second"
    t = _prepare(answer, {**spec, "letters": dict(letters or {})}).replace("−", "-").replace("–", "-")
    n = spec.get("past", 5)
    past = re.search(rf"(?<![a-z])[{''.join(spec['vars'])}]\s*-\s*{n}(?![\d.])", t)
    return "first" if past else "past"


def past_ages(answer: str, spec: Dict, letters: Optional[Dict[str, str]] = None) -> bool:
    """Return True when student wrote both past-age expressions (e.g. `x - 5` and `y - 5`)."""
    t = _prepare(answer, {**spec, "letters": dict(letters or {})}).replace("−", "-").replace("–", "-")
    n = spec.get("past", 5)
    return all(re.search(rf"(?<![a-z]){v}\s*-\s*{n}(?![\d.])", t) for v in spec["vars"])


def relabel_for(text: str, letters: Dict[str, str]) -> str:
    """Wrapper translating feedback/hints from canonical graph letters into the student's letters."""
    return _relabel_case(text, {v: k for k, v in (letters or {}).items()})


# ============================================================================
# 4. Phase 2: Solve System (`pair_solve`)
# ============================================================================

_ELIMINATE = re.compile(r"subtract|add|eliminat|\(\s*[12]\s*\)\s*[-−+]\s*\(\s*[12]\s*\)", re.I)
_SUBSTITUTE = re.compile(r"substitut|put|plug|replace", re.I)


def _method(claim: str, e: sp.Expr, spec: Dict) -> Optional[str]:
    """Infer elimination (`m1`) or substitution (`m2`) method from algebraic structure or words."""
    if _SUBSTITUTE.search(claim):
        return "m2"
    if _ELIMINATE.search(claim):
        return "m1"
    t = _prepare(claim, spec)
    xs = spec["vars"]
    lhs = t.split("=")[0].strip()
    if lhs in xs and any(v in t.split("=", 1)[1] for v in xs if v != lhs):
        return "m2"
    brackets = re.findall(r"\(([^()]*)\)", t)
    if any(all(v in b for v in xs) for b in brackets):
        return "m1"
    if any(any(v in b for v in xs) for b in brackets) and len(e.free_symbols) == 1:
        return "m2"
    return None


def solve_step(answer: str, spec: Dict, have: List[str]) -> Optional[dict]:
    """Validate intermediate elimination/substitution steps and track solved variables."""
    xs = _symbols(spec)
    got, seen, method, last, one = list(have), False, None, None, None
    shown = " and ".join(spec["shown"])
    # Real working: a true step that is neither a given equation rearranged nor just 'x = 50'
    worked = "work" in got
    givens = [sp.sympify(g) for g in spec["equations"]]

    for claim in _claims(answer):
        eqs = _equations(claim, spec)
        if not eqs:
            continue
        for e, text in eqs:
            if not e.free_symbols & set(xs):
                lbls = re.search(rf"(?<![a-z])[{''.join(spec['vars'])}](?![a-z])", _prepare(text, spec))
                if sp.simplify(e) != 0 and not lbls:
                    return {"wrong": True, "method": method, "message": f"{text} is not true: check the arithmetic."}
                continue
            seen = True
            method = _method(claim, e, spec) or method
            if not _linear(e, xs) or not _holds(e, spec):
                return {
                    "wrong": True,
                    "method": method,
                    "message": (
                        f"{text} does not follow from {shown}. Check the signs when you "
                        f"{'substitute' if method == 'm2' else 'add or subtract'}."
                    ),
                }
            sides0 = [x.strip() for x in _prepare(text, {**spec, "letters": {}}).split("=")]
            just_value = len(sides0) == 2 and any(
                a in spec["vars"] and re.fullmatch(r"-?\d+(?:\.\d+)?", b.replace(" ", ""))
                for a, b in (sides0, sides0[::-1])
            )
            if not just_value and not any(_proportional(e, g, xs) for g in givens):
                worked = True
            if len(e.free_symbols) == 1:
                v = next(iter(e.free_symbols))
                sides = [x.strip() for x in _prepare(text, {**spec, "letters": {}}).split("=")]
                if v.name in sides and v.name not in got:
                    got.append(v.name)
                    last = v
                elif v.name not in got:
                    one = v.name

    if not seen:
        return None
    if worked and "work" not in got:
        got.append("work")
    if all(v in got for v in spec["vars"]):
        if not worked:
            # Right values, but no solving shown: a skipped step, not a mistake
            return {"skipped": True, "have": got, "method": method}
        return {"done": True, "have": got, "method": method}
    if last is not None or any(v in got for v in spec["vars"]):
        v = next(x for x in spec["vars"] if x in got)  # 'work' is not a variable
        other = next(x for x in spec["vars"] if x not in got)
        return {
            "found": True,
            "have": got,
            "method": method,
            "message": f"Right: {v} = {spec['solution'][v]}. Now put it into one of the equations to find {other}.",
        }
    if one:
        return {
            "working": True,
            "method": method,
            "have": got,
            "message": f"Right: only {one} is left. Now solve it: what is {one}?",
        }
    nxt = "Now put it into the other equation." if method == "m2" else "Keep going: you want an equation with only one letter."
    return {"working": True, "method": method, "message": f"Right. {nxt}"}


# ============================================================================
# 5. Phase 3: Verification (`pair_verify`) & Dispatcher Wrapper (`step`)
# ============================================================================


def verify_step(answer: str, spec: Dict, have: List[str]) -> Optional[dict]:
    """Verify student checks by substituting numeric solution values back into each condition."""
    got, seen = list(have), False
    checks = spec["checks"]
    for claim in _claims(answer):
        t = _prepare(claim, spec)
        if "=" not in t:
            continue
        values = {sp.Symbol(k): sp.sympify(v) for k, v in spec["solution"].items()}
        sides = [expr(s, "".join(spec["vars"])) for s in t.split("=")]
        if any(s is None for s in sides):
            continue
        nums = [sp.simplify(s.subs(values)) for s in sides]
        seen = True
        times = re.search(r"[×*(]|times|twice|thrice", claim.lower())
        for (a, va), (b, vb) in zip(zip(t.split("="), nums), list(zip(t.split("="), nums))[1:]):
            if sp.simplify(va - vb) != 0:
                return {
                    "wrong": True,
                    "message": f"{a.strip()} = {_show(va)}, but {b.strip()} = {_show(vb)}: they are not equal. Check your ages or your working.",
                }
        for i, ok in enumerate(checks):
            if times and any(sp.simplify(nums[0] - sp.sympify(v)) == 0 for v in ok) and str(i) not in got:
                got.append(str(i))
                break
    if not seen:
        return None
    if len(got) >= len(checks):
        return {"done": True, "have": got}
    left = next(i for i in range(len(checks)) if str(i) not in got)
    return {"found": True, "have": got, "message": f'Right. Now check the other sentence: "{spec["conditions"][left]}".'}


def step(
    kind: str,
    answer: str,
    spec: Dict,
    have: List[str],
    letters: Optional[Dict[str, str]] = None,
) -> Optional[dict]:
    """Wrapper function dispatching `pair_form` / `pair_solve` / `pair_verify` with variable relabeling.

    Detects custom student variable choices (e.g. 'Let Sonu = x'), maps input letters to graph
    letters for validation, and maps feedback messages back into the student's chosen letters.
    """
    global _SPEC
    found = labels(answer, spec)
    letters = found or dict(letters or {})
    spec = {**spec, "letters": letters}
    _SPEC = spec
    try:
        r = {"pair_form": form_step, "pair_solve": solve_step, "pair_verify": verify_step}[kind](answer, spec, have)
    finally:
        _SPEC = {}
    back = {v: k for k, v in letters.items()}
    if r is None and any(_label(c, spec) for c in _JOINS.split(answer) if c):
        people = _people(spec)
        named = ", ".join(f"{n.title()} = {v}" for n, v in people.items())
        r = {"working": True, "message": f"OK: {named}. Now write the equations."}
    if r is not None:
        r["letters"] = letters
        if r.get("message"):
            r["message"] = _relabel_case(r["message"], back)
    return r


def _relabel_case(text: str, letters: Dict[str, str]) -> str:
    """Substitute standalone lowercase variables in feedback messages while leaving names untouched."""
    if not letters:
        return text
    return re.sub(r"(?<![A-Za-z'])([a-z])(?![A-Za-z])", lambda m: letters.get(m.group(1), m.group(1)), text)
