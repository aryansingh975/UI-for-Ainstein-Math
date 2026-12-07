"""Generic SymPy Verification & Node Matching Engine (`navigator/sympy/sympy_generic.py`).

Minimalistic domain-agnostic mathematical core shared across all chapters:
- Syntax guard (`detect_syntax_error`)
- Prose stripping & verbal math cleanup (`_strip_prose`, `clean_verbal_math`, `with_pi`)
- Generic arithmetic, inequality, equality-chain, unit, and algebraic validation (`validate`, `check_input_truth`)
- Generic step matching (numeric targets, ratios, factors, formulas, single/renamed-variable equations,
  multi-equation sets with partial `WORKING` support, and conclusions)

All chapter-specific schemas (`pair_form`, `quadratic_with`, etc.) live under `sympy/plugins/`
and are coordinated by `sympy/sympy_main.py`.
"""

from __future__ import annotations

import re
from itertools import permutations
from typing import Any, Dict, List, Optional, Set, Tuple

import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    rationalize,
    split_symbols_custom,
    standard_transformations,
)

from ..graph_loader import Node, SolutionGraph


# ============================================================================
# 1. SymPy Symbols, Transforms & Constants
# ============================================================================

X = sp.Symbol("x")
A, B, C, D = sp.symbols("a b c D")
ALPHA, BETA = sp.symbols("α β")
F = sp.Function("f")

_KEEP_NAMES = {"sqrt", "gcd", "lcm", "hcf", "HCF", "GCD", "LCM", "f", "α", "β", "pi"}
_MATH_WORDS = {"sqrt", "gcd", "lcm", "hcf", "HCF", "GCD", "LCM", "pi", "f"}
_RESERVED_AUTO_VARS = frozenset({"d", "D", "α", "β", "e", "i", "π"})


def _can_split(name: str) -> bool:
    """Allow splitting glued single-letter variables (`xy` -> `x*y`) except known math words."""
    return name not in _KEEP_NAMES and name.isascii() and name.isalpha() and len(name) > 1


TRANSFORMS = standard_transformations + (
    convert_xor,
    split_symbols_custom(_can_split),
    implicit_multiplication_application,
)
_RATIONAL_TRANSFORMS = standard_transformations + (rationalize,)

LOCALS: Dict[str, Any] = {
    "x": X,
    "a": A,
    "b": B,
    "c": C,
    "D": D,
    "α": ALPHA,
    "β": BETA,
    "f": F,
    "sqrt": sp.sqrt,
    "gcd": sp.gcd,
    "hcf": sp.gcd,
    "HCF": sp.gcd,
    "GCD": sp.gcd,
    "lcm": sp.lcm,
    "LCM": sp.lcm,
    "pi": sp.pi,
    **{k: sp.Symbol(k) for k in "EISNOQ"},
}

REL = r"(<=|>=|!=|≠|≤|≥|=|<|>)"
SPLIT_WORDS = r"\b(?:or|and|so|then|therefore|hence|thus|since|because|where)\b|[,;:∴]|\n"

_LABEL = re.compile(r"^(?:p\s*\(.*\)|[a-zπ][a-zπ*()+/ ]*)$")
_NUMERIC = re.compile(r"^[\d\s.+\-*/()]+$")
_UNIT = re.compile(r"(?<=[\d)π])\s*(kg|cm|mm|km|g|m)(?:\s*\*\*\s*([23])|\s?([23])(?![\d.]))?(?![a-z])")
_FINAL = re.compile(r"^-?\d+(?:\.\d+)?(?:\s*/\s*\d+)?$")
_RUN = re.compile(r"(?<![\w₹.*])\(?-?\d+(?:\.\d+)?\)?(?:\s*(?:\*\*|[-+*/])\s*\(?-?\d+(?:\.\d+)?\)?)*(?![\w.])")
_RESULT = re.compile(r"\s*(\d+(?:\.\d+)?)(\s*(?:kg|cm|mm|km|g|m)(?:\s*\*\*\s*[23]|\s?[23](?![\d.]))?)?\s*\.?\s*")
_PRODUCT = re.compile(r"\(?\d+\)?(?:\s*\*\*\s*\d+)?(?:\s*\*\s*\(?\d+\)?(?:\s*\*\*\s*\d+)?)*")
_UNIT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*([A-Za-z]{2,})")

_UNIT_WORDS = [
    (r"\bkilo\s?grams?\b|\bkgs\b", "kg"),
    (r"\bgrams?\b|\bgms?\b", "g"),
    (r"\bcubic\s+(?:cm|centimet(?:er|re)s?)\b|\bcu\.?\s?cm\b|\bcc\b|\bcm\s+cubed?\b", "cm**3"),
    (r"\bsq(?:uare)?\.?\s+(?:cm|centimet(?:er|re)s?)\b", "cm**2"),
    (r"\bcubic\s+m(?:et(?:er|re)s?)?\b|\bm\s+cubed?\b", "m**3"),
    (r"\bsq(?:uare)?\.?\s+m(?:et(?:er|re)s?)?\b", "m**2"),
    (r"\bcentimet(?:er|re)s?\b", "cm"),
]

_STANDALONE_SELECT_RE = re.compile(
    r"\s*(?:part\s*)?(?:\(\s*(?:viii|vii|vi|iv|ix|iii|ii|v|x|i|[a-d])\s*\)|(?:viii|vii|vi|iv|ix|iii|ii|v|x|i|[a-d])\s*\))\s*[:.\-]?\s*",
    re.I,
)
_LEADING_SELECT_RE = re.compile(
    r"^\s*(?:part\s*)?(?:viii|vii|vi|iv|ix|iii|ii|v|x|i|[a-d])\s*\)\s*",
    re.I,
)
_TRIG = re.compile(r"\b(?:sin|cos|tan|cot|sec|cosec|theta)\b|θ", re.IGNORECASE)
_PROB_LABEL = re.compile(r"^\s*P\([^()=]*\)\s*=\s*(?=.*(?:=|[-+*/]))")


# ============================================================================
# 2. Cleanup, Variable Relabeling & Expression Parsing
# ============================================================================


def _latex_to_plain(s: str) -> str:
    """Convert common LaTeX constructs (`\\frac`, `\\sqrt`, `\\pm`) into plain ASCII math."""
    s = s.replace("\\(", "").replace("\\)", "").replace("$", "")
    s = re.sub(r"\\d?frac", r"\\frac", s)
    for k, v in {
        r"\pm": "±",
        r"\times": "*",
        r"\cdot": "*",
        r"\div": "/",
        r"\left": "",
        r"\right": "",
        r"\alpha": "α",
        r"\beta": "β",
        r"\neq": "≠",
        r"\leq": "≤",
        r"\geq": "≥",
        r"\Delta": "D",
        r"\therefore": "∴",
        r"\to": "→",
        r"\Rightarrow": "→",
        r"\implies": "→",
    }.items():
        s = s.replace(k, v)
    prev = None
    while prev != s:
        prev = s
        s = re.sub(r"\^\{([^{}]*)\}", r"^(\1)", s)
        s = re.sub(r"\\sqrt\{([^{}]*)\}", r"sqrt(\1)", s)
        s = re.sub(r"\\frac\{([^{}]*)\}\{([^{}]*)\}", r"((\1)/(\2))", s)
    s = re.sub(r"\\text\{([^{}]*)\}", r" \1 ", s)
    s = re.sub(r"\\[,;:! ]", " ", s)
    return s.replace("{", "(").replace("}", ")")


def _clean(s: str) -> str:
    """Normalize prefixes, LaTeX, currency, commas, Unicode operators, surds, and ratios."""
    s = re.sub(r"(?i)\b(?:step|line)\s*\d+\s*[:.)-]", "\n", s)
    s = _latex_to_plain(s)
    s = re.sub(r"[\u20B9]", "", s)
    s = re.sub(r"(?<=\d)\s*rs\.?\b|\brs\.?(?=\s*\d)|\brupees?\b", "", s, flags=re.I)
    while re.search(r"(?<=\d),(?=(?:\d{2},)*\d{3}(?!\d))", s):
        s = re.sub(r"(?<=\d),(?=(?:\d{2},)*\d{3}(?!\d))", "", s)
    for k, v in {
        "−": "-",
        "–": "-",
        "×": "*",
        "÷": "/",
        "·": "*",
        "²": "^2",
        "³": "^3",
        "√": "sqrt",
        "+/-": "±",
        "+-": "±",
        "≤": "<=",
        "≥": ">=",
        "≠": "!=",
        "→": "=",
        "⇒": "=",
        "=>": "=",
        "::": "=",
        "alpha": "α",
        "beta": "β",
        "Δ": "D",
    }.items():
        s = s.replace(k, v)
    s = re.sub(r"sqrt\s*(\d+(?:\.\d+)?|[a-zA-Z])", r"sqrt(\1)", s)
    s = re.sub(r"(\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)", r"(\1/\2)", s)
    s = re.sub(r"(?<=[\d\s)])x(?=\s*\d)", "*", s)
    s = re.sub(r"[?!]+", "", s)
    return s


def pretty(e) -> str:
    """Format a SymPy object or math string back into readable notation (`x² − 5x`)."""
    t = e if isinstance(e, str) else sp.sstr(e)
    t = t.replace("**2", "²").replace("**3", "³").replace("^2", "²").replace("^3", "³").replace("**", "^")
    t = t.replace(")*(", ")(")
    t = re.sub(r"(\d)\s*\*\s*(?=[a-zα-ω(])", r"\1", t)
    t = re.sub(r"\s*\*\s*", " × ", t)
    t = re.sub(r"(?<=[\w)²³ ])-(?=[\w( ])", "−", t)
    t = re.sub(r"(^|[\s(=])-(?=[\w(])", r"\1−", t)
    return t


def _parse(s: str):
    """Parse one clean math expression with `LOCALS` and `TRANSFORMS`."""
    return parse_expr(s.strip(), local_dict=LOCALS, transformations=TRANSFORMS, evaluate=True)


def _strip_prose(stmt: str) -> str:
    """Remove surrounding English prose while keeping math variables, functions, and operators."""
    # A unit with its power goes as one piece: '111532.8 cm³' must not leave '³' behind (it read as cubed)
    stmt = re.sub(r"(?<=[\d)\s])(?:kg|cm|mm|km|g|m)\s*(?:[²³]|\^\s*[23]|\*\*\s*[23])(?![\d.])", " ", stmt)
    stmt = re.sub(r"\bI\b(?=\s+[A-Za-z\d(])", " ", stmt)
    stmt = re.sub(r"\ba\b(?=\s+(?!(?:sqrt|gcd|lcm|hcf|pi)\b)[A-Za-z]{2,}\b)", " ", stmt)
    stmt = re.sub(r"\b[A-Za-z]{2,}\b", lambda m: m.group(0) if m.group(0) in _MATH_WORDS else " ", stmt)
    stmt = re.sub(r"\.(?!\d)", " ", stmt)
    stmt = re.sub(r"^[\s:=]+|[\s:=]+$", "", stmt)
    return re.sub(r"\s+", " ", stmt).strip()


def apply_letter_map(text: str, letters: Optional[Dict[str, str]]) -> str:
    """Substitute mapped custom variables (e.g. `{'p': 'x', 'q': 'y'}`) into standalone symbols."""
    if not letters or not text:
        return text
    # Strip multi-letter words safely via callback without altering function/unit words
    def _sub(match: re.Match[str]) -> str:
        ch = match.group(1)
        return letters.get(ch, ch)

    return re.sub(r"(?<![A-Za-z])([A-Za-z])(?![A-Za-z])", _sub, text)


def parse_algebraic_expr(raw: str) -> Optional[Tuple[sp.Expr, Set[sp.Symbol]]]:
    """Parse an arbitrary single-letter-variable math expression into SymPy."""
    s = _clean(str(raw)).lower().strip()
    if not s:
        return None
    s_no_funcs = re.sub(r"\b(?:sqrt|gcd|lcm|hcf|pi)\b", "", s)
    if re.search(r"[a-z]{2,}", s_no_funcs):
        return None
    letters = sorted(set(re.findall(r"(?<![a-z])[a-z](?![a-z])", s_no_funcs)))
    local_syms = {c: sp.Symbol(c) for c in set("abcdefghijklmnopqrstuvwxyz") | set(letters)}
    local_syms.update({"sqrt": sp.sqrt, "gcd": sp.gcd, "lcm": sp.lcm, "hcf": sp.gcd, "pi": sp.pi})
    try:
        expr = parse_expr(s, local_dict=local_syms, transformations=TRANSFORMS, evaluate=True)
    except Exception:
        return None
    if not isinstance(expr, sp.Expr):
        return None
    return expr, set(expr.free_symbols)


def _auto_rename_single_var(text: str, target_var: str, has_quad_coeffs: bool = False) -> str:
    """Map a single non-reserved student variable (e.g. `p` in `'3p + 4 = 10'`) to `target_var`."""
    stripped = _strip_prose(_clean(text))
    if not stripped or "=" not in stripped:
        return text
    parsed = parse_algebraic_expr(stripped)
    if not parsed:
        return text
    _, syms = parsed
    names = {s.name for s in syms}
    if target_var in names or len(names) != 1:
        return text
    sole = next(iter(names))
    if sole in _RESERVED_AUTO_VARS or (has_quad_coeffs and sole in {"a", "b", "c"}):
        return text
    return swap_variable(text, sole, target_var)


def swap_variable(text: str, old: str, new: str) -> str:
    """Rename standalone single-letter symbol `old` to `new` (ignoring multi-letter words)."""
    return re.sub(rf"(?<![A-Za-z]){re.escape(old)}(?![A-Za-z])", new, text)


# ============================================================================
# 3. Single-Variable Equation & Work Validator (`Problem` + `validate()`)
# ============================================================================


class Problem:
    """Symbolic problem context (polynomial, roots, quadratic coefficients) for `validate()`."""

    def __init__(self, equation: str | None):
        self.poly = None
        self.roots: list = []
        self.values: dict = {}
        if not equation:
            return
        lhs, rhs = _clean(equation).split("=")
        p = sp.expand(_parse(lhs) - _parse(rhs))
        self.poly = p
        self.roots = sorted(sp.solve(sp.Eq(p, 0), X), key=lambda r: complex(r).real)
        coeffs = sp.Poly(p, X).all_coeffs()
        if len(coeffs) == 3:
            a, b, c = coeffs
            self.values = {A: a, B: b, C: c, D: b ** 2 - 4 * a * c}


def _same_solutions(expr, prob: Problem) -> bool:
    try:
        sols = sp.solve(sp.Eq(sp.expand(expr), 0), X)
    except Exception:
        return False
    return set(map(sp.nsimplify, sols)) == set(map(sp.nsimplify, prob.roots))


def _equal(u, v) -> bool:
    try:
        d = sp.simplify(u - v)
        if d == 0:
            return True
        return bool(d.is_number) and abs(float(d)) < 1e-9 * max(1.0, abs(float(u)), abs(float(v)))
    except Exception:
        return False


def _holds(u, op: str, v) -> bool:
    if op == "=":
        return _equal(u, v)
    if op == "!=":
        return not _equal(u, v)
    try:
        return bool({"<": u < v, ">": u > v, "<=": u <= v, ">=": u >= v}[op])
    except TypeError:
        return False


def _substitute(e, prob: Problem, order):
    e = e.subs(prob.values)
    if prob.poly is not None:
        e = e.replace(F, lambda k: prob.poly.subs(X, k))
        if order:
            e = e.subs({ALPHA: order[0], BETA: order[1]})
    return e


def _check_variant(text: str, prob: Problem) -> dict:
    """Validate one relational statement without `±`."""
    tokens = re.split(REL, text)
    parts, ops = tokens[0::2], tokens[1::2]
    try:
        exprs = [_parse(p) for p in parts]
    except Exception:
        return {"status": "unchecked", "reason": "could not read this as maths"}
    if any(p.strip() == "" for p in parts):
        return {"status": "unchecked", "reason": "incomplete expression"}

    has_x = any(e.has(X) for e in exprs)

    if not ops:
        e = exprs[0]
        if has_x and prob.poly is not None and isinstance(sp.expand(e), sp.Add) and sp.degree(prob.poly, X) >= 2:
            ratio = sp.simplify(e / prob.poly)
            if ratio.free_symbols == set() and ratio != 0:
                return {"status": "valid", "kind": "rewrite of the expression"}
            return {"status": "invalid", "kind": "rewrite of the expression", "message": f"{pretty(e)} is not equal to {pretty(prob.poly)}."}
        return {"status": "unchecked", "reason": "no statement to check"}

    if has_x and len(exprs) >= 2 and exprs[0] == X and parts[0].strip() == "x" and not any(e.has(X) for e in exprs[1:]):
        vals = [sp.nsimplify(e) for e in exprs[1:]]
        if len(set(vals)) > 1:
            return {"status": "invalid", "kind": "calculation", "message": "The values in this chain are not equal."}
        return {"status": "root_claim", "values": [vals[-1]]}

    if has_x:
        if prob.poly is None:
            return {"status": "unchecked", "reason": "no equation given for the problem"}
        for i, (u, op, v) in enumerate(zip(exprs, ops, exprs[1:])):
            if op != "=":
                return {"status": "unchecked", "reason": "inequality in x"}
            if sp.expand(u - v) == 0:
                continue
            if not _same_solutions(u - v, prob):
                sols = sp.solve(sp.Eq(u, v), X)
                gives = f" It gives x = {pretty(sols[0])}, which does not fit the question." if len(sols) == 1 and len(prob.roots) == 1 else ""  # never reveal the answer
                return {
                    "status": "invalid",
                    "kind": "equation",
                    "message": f"{pretty(parts[i].strip())} = {pretty(parts[i + 1].strip())} does not have the same solutions as the original equation.{gives}",
                }
        return {"status": "valid", "kind": "equation"}

    if len(exprs) == 2 and exprs[0] in (A, B, C) and prob.values:
        true = prob.values[exprs[0]]
        if _equal(_substitute(exprs[1], prob, None), true):
            return {"status": "valid", "kind": "coefficient"}
        return {"status": "invalid", "kind": "coefficient", "message": f"{exprs[0]} should be {pretty(true)}, not {pretty(exprs[1])}."}

    orders = list(permutations(prob.roots, 2)) if (prob.roots and len(prob.roots) == 2) else [None]
    bad: List[int] = []
    vals: List[Any] = []
    for order in orders:
        vals = [_substitute(e, prob, order) for e in exprs]
        if any(v.free_symbols for v in vals):
            return {"status": "unchecked", "reason": "contains letters that can't be evaluated"}
        bad = [i for i, (u, op, v) in enumerate(zip(vals, ops, vals[1:])) if not _holds(u, op, v)]
        if not bad:
            kind = "discriminant" if any(e.has(D) for e in exprs) else "calculation"
            return {"status": "valid", "kind": kind}

    i = bad[0]
    lhs, rhs = parts[i].strip(), parts[i + 1].strip()
    if exprs[0] == D and i == 0:
        msg = f"D should be b² − 4ac = {pretty(prob.values[D])}, but {pretty(rhs)} = {pretty(vals[1])}."
    else:
        msg = f"{pretty(lhs)} {ops[i]} {pretty(rhs)} is not true ({pretty(vals[i])} vs {pretty(vals[i + 1])})."
    return {"status": "invalid", "kind": "calculation", "message": msg}


def _check_statement(text: str, prob: Problem) -> dict:
    """Expand `±` root notations and delegate each branch to `_check_variant()`."""
    if "±" in text and re.match(r"\s*x\s*=", text) and not re.search(r"[<>!]", text):
        parts = text.split("=")
        last_pm = max(i for i, p in enumerate(parts) if "±" in p)
        if last_pm < len(parts) - 1:
            head = _check_statement("=".join(parts[: last_pm + 1]), prob)
            if head["status"] != "root_claim":
                return head
            vals = list(head["values"])
            for t in parts[last_pm + 1 :]:
                r = _check_variant(f"x = {t}", prob)
                if r["status"] != "root_claim":
                    return r
                vals += r["values"]
            return {"status": "root_claim", "values": vals}
    variants = [text.replace("±", "+"), text.replace("±", "-")] if "±" in text else [text]
    results = [_check_variant(v, prob) for v in variants]
    if len(results) == 2 and all(r["status"] == "root_claim" for r in results):
        return {"status": "root_claim", "values": results[0]["values"] + results[1]["values"]}
    for r in results:
        if r["status"] != "valid" and r["status"] != "root_claim":
            return r
    return results[0]


def _mixes_units(raw: str) -> bool:
    sides = re.split(REL, raw)[0::2]
    units = set()
    for side in sides:
        for _, word in _UNIT_RE.findall(side):
            if word not in _MATH_WORDS:
                units.add(word.lower().rstrip("s"))
    return len(units) >= 2


def _protect_commas(s: str) -> str:
    out, depth = [], 0
    for ch in s:
        depth += ch == "("
        depth -= ch == ")"
        out.append("§" if ch == "," and depth > 0 else ch)
    return "".join(out)


def validate(student_work: str, equation: str | None = None) -> dict:
    """Validate multi-line student math work against an optional problem equation via SymPy."""
    prob = Problem(equation)
    lines, roots_claimed, prev_root = [], [], False

    for raw in re.split(SPLIT_WORDS, _protect_commas(_clean(student_work))):
        raw_text = raw.strip().replace("§", ",")
        trial = bool(re.search(r"(?i)\b(?:try|trying|tried|put|putting|substitut\w*|let|if|when|check\w*|test\w*)\b", raw_text))
        rejected = bool(re.search(r"(?i)\bnot\b|isn't|\bwrong\b|!=|≠", raw_text))
        stmt = _strip_prose(raw_text)

        if _mixes_units(raw_text):
            lines.append({"status": "unchecked", "reason": "unit conversion, not arithmetic", "statement": pretty(stmt)})
            prev_root = False
            continue
        if not stmt:
            continue
        if prev_root and re.fullmatch(r"[-+]?\s*[\d./()±sqrt ]+", stmt):
            stmt = f"x = {stmt}"
        prev_root = bool(re.match(r"x\s*=", stmt))
        if not re.search(r"[\d=<>]", stmt) or re.fullmatch(r"[A-Za-z\s]+", stmt):
            continue

        r = _check_statement(stmt, prob)
        r["statement"] = pretty(stmt)

        if r["status"] == "root_claim" and (trial or rejected):
            vals = r.pop("values")
            is_root = all(v in map(sp.nsimplify, prob.roots) for v in vals) if prob.roots else None
            if rejected and is_root:
                r.update(status="invalid", kind="trial", message=f"x = {pretty(vals[0])} IS a solution: both sides are equal.")
            else:
                r.update(status="valid", kind="trial")
                if is_root:
                    roots_claimed += vals
            lines.append(r)
            prev_root = False
            continue

        if r["status"] == "root_claim":
            roots_claimed += r.pop("values")
            r["status"] = "valid"
            r["kind"] = "root"
            wrong = [v for v in set(roots_claimed) if prob.roots and v not in map(sp.nsimplify, prob.roots)]
            if wrong:
                if len(prob.roots) == 1:
                    msg = f"x = {pretty(wrong[0])} does not satisfy the equation. Check your working."  # never reveal the answer
                else:
                    msg = f"x = {pretty(wrong[0])} is not a root: it gives {pretty(prob.poly.subs(X, wrong[0]))}, not 0."
                r.update(status="invalid", message=msg)

        r.pop("values", None)
        lines.append(r)

    roots_claimed = sorted(set(roots_claimed), key=lambda r: complex(r).real)
    missing = [r for r in prob.roots if sp.nsimplify(r) not in roots_claimed] if roots_claimed else []
    errors = [l for l in lines if l["status"] == "invalid"]
    return {
        "is_valid": not errors,
        "lines": lines,
        "errors": errors,
        "roots_claimed": [sp.sstr(r) for r in roots_claimed],
        "missing_roots": [sp.sstr(r) for r in missing],
        "solved": bool(roots_claimed) and not missing and not errors,
    }


def validate_work(work: str, equation: Optional[str], variable: str = "x", letters: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """Wrapper around `validate()` supporting custom graph variables and unchecked trig lines."""
    if letters:
        work = apply_letter_map(work, letters)

    def to_x(text: str) -> str:
        text = text if variable == "x" else swap_variable(text, variable, "x")
        return _auto_rename_single_var(text, "x", has_quad_coeffs=bool(equation and "x^2" in equation.replace("²", "^2"))) if equation else text

    checkable, skipped = [], []
    for line in work.split("\n"):
        line = _PROB_LABEL.sub("", line)
        if _TRIG.search(line):
            skipped.append({"status": "unchecked", "reason": "trigonometry is not checked by SymPy", "statement": line})
            continue
        try:
            validate(to_x(line), equation if variable == "x" else swap_variable(equation, variable, "x") if equation else None)
            checkable.append(line)
        except Exception:
            skipped.append({"status": "unchecked", "reason": "could not read this as maths", "statement": line})

    norm_eq = equation if (not equation or variable == "x") else swap_variable(equation, variable, "x")
    if checkable:
        result = validate(to_x("\n".join(checkable)), norm_eq)
    else:
        result = {"is_valid": True, "lines": [], "errors": [], "roots_claimed": [], "missing_roots": [], "solved": False}
    if variable != "x":
        for line in result["lines"]:
            for key in ("statement", "message"):
                if line.get(key):
                    line[key] = swap_variable(line[key], "x", variable)
    result["lines"] += skipped
    return result


# ============================================================================
# 4. Syntax, Units, Calculations, Factors, Formulas & Conclusions
# ============================================================================


def maths_clean(text: str) -> str:
    """Normalize currency, commas, units, powers, and Unicode operators for step checkers."""
    text = re.sub(r"(?<=[A-Za-z])\.(?=\d)", ". ", text)
    text = re.sub(r"[\u20B9$]", "", text)
    text = re.sub(r"(?<=\d)\s*rs\.?\b|\brs\.?(?=\s*\d)|\brupees?\b", "", text, flags=re.I)
    while re.search(r"(?<=\d),(?=(?:\d{2},)*\d{3}(?!\d))", text):
        text = re.sub(r"(?<=\d),(?=(?:\d{2},)*\d{3}(?!\d))", "", text)
    t = (
        text.lower()
        .replace("−", "-")
        .replace("–", "-")
        .replace("×", "*")
        .replace("÷", "/")
        .replace("^", "**")
        .replace("²", "**2")
        .replace("³", "**3")
        .replace("≈", "=")
    )
    for words, unit in _UNIT_WORDS:
        t = re.sub(words, unit, t)
    return t


def with_pi(raw: str, problem_text: str) -> str:
    """Substitute numerical `pi` override from problem text (e.g. `π = 3.14`) into `raw`."""
    m = re.search(r"π\s*=\s*(\d+(?:\.\d+)?(?:/\d+)?)", problem_text or "")
    return re.sub(r"π|(?<![a-z])pi(?![a-z])", f"({m.group(1)})", raw, flags=re.I) if m else raw


def sympy_exact(text: str) -> Optional[sp.Expr]:
    try:
        return sp.nsimplify(parse_expr(text, transformations=_RATIONAL_TRANSFORMS), rational=True)
    except Exception:
        return None


def sympy_unit(side: str) -> Optional[str]:
    m = _UNIT.search(side)
    return m.group(1) + (m.group(2) or m.group(3) or "") if m else None


def show_unit(unit: str) -> str:
    return unit.replace("3", "³").replace("2", "²")


def pretty_side(side: str) -> str:
    side = re.sub(r"\((\d+(?:\.\d+)?)\)", r"\1", side)
    return side.replace("**2", "²").replace("**3", "³").replace("*", "×")


def close_enough(written: str, value: sp.Expr, target: sp.Expr) -> bool:
    if sp.simplify(value - target) == 0:
        return True
    m = re.search(r"\d\.(\d{2,})(?!\d)", written)
    # a decimal rounded correctly to the places written ('204/54 = 3.78') is accepted
    try:
        return bool(m) and abs(float(value) - round(float(target), len(m.group(1)))) < 1e-9
    except (TypeError, ValueError):
        return False


def sympy_sides(text: str) -> Optional[List[Tuple[str, Optional[sp.Expr]]]]:
    out = []
    cleaned = re.sub(r"\b(hcf|lcm|gcd)\s*\([^)]*\)", r"\1", maths_clean(text))
    segments = [seg.strip() for seg in re.split(r"(?<!\d)\.\s+", cleaned) if seg.strip()]
    text = next((seg for seg in reversed(segments) if "=" in seg or re.search(r"\d", seg)), cleaned)
    for side in (s.strip() for s in text.split("=")):
        number = _UNIT.sub("", side).strip()
        if re.search(r"π|(?<![a-z])pi(?![a-z])", number):
            # 'in terms of π' answers: π is a number here ('(1/3)π × 1² × 1', '2π/3', 'π cm³')
            number = re.sub(r"(?<![a-z])pi(?![a-z])", "π", number)
            number = re.sub(r"(?<=[\d)π])\s*(?=[π(])|(?<=π)\s*(?=[\d(])", "*", number)
            if _NUMERIC.fullmatch(number.replace("π", "1").replace("**", "*")):
                value = sympy_exact(number.replace("π", "pi"))
                if value is None:
                    return None
                out.append((side, value))
                continue
        if _NUMERIC.fullmatch(number.replace("**", "*")) and re.search(r"\d", number):
            try:
                out.append((side, sp.nsimplify(parse_expr(number, transformations=_RATIONAL_TRANSFORMS), rational=True)))
            except Exception:
                return None
        elif _LABEL.fullmatch(re.sub(r"(?<=[a-z])\d+|\*\*\d", "", side)):
            out.append((side, None))
        else:
            return None
    return out


def step_values_of_node(node: Node) -> List[sp.Expr]:
    values: List[sp.Expr] = []
    for accepted in node.accept or []:
        sides = sympy_sides(accepted)
        if sides and sides[-1][1] is not None and sides[-1][1] not in values:
            values.append(sides[-1][1])
    return values


def broken_chain_check(numbers: List[Tuple[str, sp.Expr]]) -> Optional[dict]:
    for (a, va), (b, vb) in zip(numbers, numbers[1:]):
        conversion = sympy_unit(a) != sympy_unit(b) and _FINAL.fullmatch(_UNIT.sub("", a).strip())
        if not conversion and not close_enough(b, vb, va):
            a_p, b_p = pretty_side(a), pretty_side(b)
            return {
                "accepted": False,
                "wrong_claim": True,
                "claim": {
                    "kind": "arith",
                    "is_true": False,
                    "text": f"{a_p} = {b_p}",
                    "lhs": a_p,
                    "rhs": b_p,
                    "lhs_val": float(va),
                    "rhs_val": float(vb),
                },
            }
    return None


def value_check(raw: str, node: Node) -> Optional[dict]:
    if node.type != "step":
        return None
    sides, targets = sympy_sides(raw), step_values_of_node(node)
    if not sides or not targets:
        return None
    numbers = [(s, v) for s, v in sides if v is not None]
    if not numbers:
        return None
    broken = broken_chain_check(numbers)
    if broken:
        return broken
    last, value = numbers[-1]
    if any(close_enough(last, value, t) for t in targets):
        return {"accepted": True}
    if _FINAL.fullmatch(_UNIT.sub("", last).strip()):
        return {"accepted": False}
    return {
        "accepted": False,
        "wrong_claim": True,
        "claim": {
            "kind": "value",
            "isTrue": False,
            "text": raw,
            "got": str(value),
            "message": f"{last} = {value}, which is not the answer to this question.",
        },
    }


def _has_word(text: str, word: str) -> bool:
    if re.fullmatch(r"[a-z]", word):
        return re.search(rf"(?<![a-z]){word}(?![a-z])", text) is not None
    if re.fullmatch(r"[a-z]+", word):
        return re.search(rf"(?<![a-z]){re.escape(word)}", text) is not None
    if re.fullmatch(r"[\d.]+", word):
        return re.search(rf"(?<![\d.]){re.escape(word)}(?![\d])", text) is not None
    return word in text


def keywords_ok(raw: str, node: Node) -> Optional[bool]:
    keywords = getattr(node, "keywords", None) or []
    if not keywords:
        return None
    low = raw.lower().replace("−", "-").replace("–", "-")
    return all(any(_has_word(low, alt) for alt in k.lower().split("|")) for k in keywords)


def conclusion_check(raw: str, node: Node, problem_text: str) -> Optional[dict]:
    answers = [[v for v in (sympy_exact(f) for f in a.split("|")) if v is not None] for a in getattr(node, "answer_values", None) or []]
    answers = [forms for forms in answers if forms]
    if node.type != "conclusion" or not answers:
        return None

    text = re.sub(r"(\d)(kg|cm|mm|g)(?![a-z])", r"\1 \2", maths_clean(raw))
    parts = text.split("=")
    for left, right in zip(parts, parts[1:]):
        a = re.search(rf"({_RUN.pattern})\s*$", left)
        b = re.match(rf"\s*({_RUN.pattern})(\s*(?:kg|cm|mm|km|g|m)(?![a-z]))?", right)
        va, vb = (sympy_exact(a.group(1)) if a else None), (sympy_exact(b.group(1)) if b else None)
        if b and b.group(2) and _FINAL.fullmatch(a.group(1).strip() if a else ""):
            continue
        if va is not None and vb is not None and not close_enough(b.group(1), vb, va):
            lhs, rhs = pretty_side(a.group(1).strip()), pretty_side(b.group(1).strip())
            return {
                "accepted": False,
                "wrong_claim": True,
                "claim": {"kind": "arith", "is_true": False, "text": f"{lhs} = {rhs}", "lhs": lhs, "rhs": rhs, "lhs_val": float(va), "rhs_val": float(vb)},
            }

    given = set(re.findall(r"\d+(?:\.\d+)?", problem_text))
    values = [(m.group(0).strip(), sympy_exact(m.group(0))) for m in _RUN.finditer(text)]
    values = [(s, v) for s, v in values if v is not None and s not in given]

    def is_answer(written: str, value: sp.Expr, forms: List[sp.Expr]) -> bool:
        return any(close_enough(written, value, f) for f in forms)

    i = 0
    for forms in answers:
        i = next((j + 1 for j in range(i, len(values)) if is_answer(*values[j], forms)), None)
        if i is None:
            return {"accepted": False}
    if any(not any(is_answer(s, v, forms) for forms in answers) for s, v in values):
        return {"accepted": False}
    return {"accepted": keywords_ok(raw, node) is not False}


def _factors(product: str) -> Optional[List[Tuple[int, int]]]:
    t = product.replace(" ", "").replace("(", "").replace(")", "")
    if not re.fullmatch(r"\d+(?:\*\*\d+)?(?:\*\d+(?:\*\*\d+)?)*", t):
        return None
    return [(int(b), int(e or 1)) for b, e in re.findall(r"(\d+)(?:\*\*(\d+))?", t)]


def factored_numbers(raw: str, node: Node) -> Tuple[Set[int], List[Tuple[int, List[int]]], Optional[str]]:
    wanted = list(getattr(node, "factorise", None) or [])
    done, composite, wrong = set(), [], None
    text = re.sub(r"(?<=[\d)])\s*[x.]\s*(?=[\d(])", " * ", maths_clean(raw))
    text = re.sub(r"\)\s*\(", ") * (", text)

    for part in re.split(r"[,;\n]|\band\b", text):
        sides = [x.strip().rstrip(".") for x in part.split("=")]
        products = [(x, _factors(x)) for x in sides if _PRODUCT.fullmatch(x.replace(" ", "")) and "*" in x]
        if not products:
            continue
        side, factors = products[-1]
        value = 1
        for b, e in factors:
            value *= b ** e
        named = [int(x) for x in sides if re.fullmatch(r"\d+", x)]
        target = named[0] if named else value
        if named and value != target:
            wrong = wrong or f"{pretty_side(side)} = {value}, not {target}."
            continue
        if target not in wanted:
            continue
        bad = sorted({b for b, _ in factors if not sp.isprime(b)})
        if bad:
            composite.append((target, bad))
        else:
            done.add(target)
    return done, composite, wrong


def factor_check(raw: str, node: Node) -> Optional[dict]:
    wanted = list(getattr(node, "factorise", None) or [])
    if not wanted:
        return None
    done, composite, wrong = factored_numbers(raw, node)
    if wrong:
        return {"accepted": False, "wrong_claim": True, "claim": {"kind": "value", "isTrue": False, "text": raw, "message": wrong}}
    if composite and not set(wanted) <= done:
        n, bad = composite[0]
        names = " and ".join(str(b) for b in bad)
        return {
            "accepted": False,
            "wrong_claim": True,
            "claim": {
                "kind": "value",
                "isTrue": False,
                "text": raw,
                "message": f"That equals {n}, but {names} {'is' if len(bad) == 1 else 'are'} not prime. Break {'it' if len(bad) == 1 else 'them'} into primes too.",
            },
        }
    if not done and not composite:
        return None
    return {"accepted": set(wanted) <= done}


def _formula_expr(side: str, names: Set[str] = frozenset()) -> Optional[sp.Expr]:
    t = maths_clean(side).replace("π", "@").replace("pi", "@").strip().rstrip(".")
    if not re.search(r"[a-z]", t) or not re.fullmatch(r"[abcdhlrsvwxy@\d\s.*/+\-()]+", t):
        return None
    t = re.sub(r"(?<=[a-z@])(?=[a-z@])", " ", t).replace("@", " pi ")
    try:
        return parse_expr(
            t,
            transformations=standard_transformations + (implicit_multiplication_application,),
            local_dict={c: sp.Symbol(c) for c in "abcdhlrsvwxy"} | {"pi": sp.pi} | {n: sp.Symbol(n) for n in names},
        )
    except Exception:
        return None


def _replace_formula_words(side: str, words: Dict[str, str]) -> str:
    t = maths_clean(side)
    for phrase in sorted(words, key=len, reverse=True):
        t = re.sub(rf"\b{re.escape(phrase.lower())}s?\b", f" {words[phrase]} ", t)
    return t


def formula_check(raw: str, node: Node) -> Optional[dict]:
    parts = [p.strip() for p in raw.split("=")]
    if len(parts) < 2:
        return None
    label = re.sub(r"[^a-z0-9 ]", "", parts[0].lower()).strip()
    formulas = getattr(node, "formulas", None) or []
    targets = [parse_expr(f.expression, local_dict={"pi": sp.pi}) for f in formulas]
    known = {str(x) for t in targets for x in t.free_symbols}
    exact = [i for i, f in enumerate(formulas) if any(re.fullmatch(rf"{l}\d*", label) for l in f.labels)]

    for i in exact + [i for i in range(len(formulas)) if i not in exact]:
        f = formulas[i]
        if not any(re.fullmatch(rf"{l}\d*", label) or re.search(rf"\b{l}\b", label) for l in f.labels):
            continue
        target = targets[i]
        letters = {str(x) for x in target.free_symbols}
        written = [(p, _formula_expr(_replace_formula_words(p, f.words), known)) for p in parts[1:]]
        written = [
            (p, e)
            for p, e in written
            if e is not None
            and ({str(x) for x in e.free_symbols} & letters or (e.has(sp.pi) and target.has(sp.pi)))
            and not ({str(x) for x in e.free_symbols} - letters) & known
        ]
        if not written:
            continue
        bad = next((p for p, e in written if sp.simplify(e - target) != 0), None)
        if bad is None:
            return {"accepted": True}
        return {
            "accepted": False,
            "wrong_claim": True,
            "claim": {"kind": "value", "isTrue": False, "text": raw, "message": f"{bad} is not the formula for the {f.name}. Check the formula."},
        }
    return None


def _normalize_preserve_vars(value: str) -> str:
    s = str(value).lower()
    s = re.sub(r"[\u20B9$]", "", s)
    s = re.sub(r"\brs\b\.?|\brupees?\b", "", s, flags=re.I)
    s = re.sub(r"[−–—]", "-", s)
    s = s.replace("²", "^2").replace("³", "^3")
    s = re.sub(r"\s*×\s*", "*", s)
    s = re.sub(r"(?<=\d)\s+x\s+(?=\d)", "*", s)
    s = re.sub(r"\s*÷\s*", "/", s)
    s = re.sub(r"\s+", " ", s).strip()
    while re.search(r"(\d),(\d)", s):
        s = re.sub(r"(\d),(\d)", r"\1\2", s)
    return s


def detect_syntax_error(raw_input: str) -> Optional[str]:
    """Detect malformed operator sequences before SymPy parsing."""
    if not raw_input or not any(ch in raw_input for ch in "=+-*/÷×^()"):
        return None
    if _STANDALONE_SELECT_RE.fullmatch(raw_input):
        return None

    s = _normalize_preserve_vars(raw_input)
    s_no_arrows = s.replace("->", " ").replace("=>", " ").replace("<=", " ").replace(">=", " ").replace("!=", " ")

    if re.search(r"[*/+]\s*=", s_no_arrows):
        return "There looks like a misplaced operator before '=' (for example `*=` or `+=`)."
    if re.search(r"=\s*[*/^]", s_no_arrows):
        return "There looks like a missing number or variable right after '=' (for example `= *`)."

    s_no_pow = s_no_arrows.replace("**", "^")
    if re.search(r"[+*/^]\s*[*/^]", s_no_pow) or re.search(r"[+\-]\s*[*/^]", s_no_pow):
        return "Two math operators appear next to each other without a number or variable between them."
    if re.search(r"[*/^+\-]\s*$", s_no_pow) and not re.search(r"\b(?:is|equals)\s*$", s_no_pow):
        return "This math expression looks incomplete at the end."
    if re.search(r"\S\s*=\s*$", s_no_pow):
        return "Nothing is written on the right side of '='."

    s_parens = _LEADING_SELECT_RE.sub("", s_no_pow)
    depth = 0
    for ch in s_parens:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                return "There is an extra closing bracket `)` in your math expression."
    if depth != 0:
        return "There is an unclosed opening bracket `(` in your math expression."
    return None


def clean_verbal_math(raw_input: str) -> str:
    """Rewrite safe verbal arithmetic/HCF/comparator phrases into SymPy-readable expressions."""
    s = str(raw_input).strip()
    s = re.sub(
        r"\b(?:highest common factor|greatest common divisor|hcf|gcd)\b(?:\s*of\s*)?(\d+(?:\.\d+)?)\s*(?:,|and)\s*(\d+(?:\.\d+)?)",
        r"gcd(\1,\2)",
        s,
        flags=re.I,
    )
    s = re.sub(r"\b(?:multiplied by|times)\b", "*", s, flags=re.I)
    s = re.sub(r"\bdivided by\b", "/", s, flags=re.I)
    s = re.sub(r"(?<=[\d)])\s+over\s+(?=[\d(])", "/", s, flags=re.I)
    s = re.sub(r"(?<=[\d)])\s+plus\s+(?=[\d(])", "+", s, flags=re.I)
    s = re.sub(r"(?<=[\d)])\s+minus\s+(?=[\d(])", "-", s, flags=re.I)
    s = re.sub(r"\b(?:is not equal to|not equal to|does not equal|is not|are not|isn't)\b", "!=", s, flags=re.I)
    s = re.sub(r"\b(?:is equal to|equals|gives|makes)\b", "=", s, flags=re.I)
    s = re.sub(r"(?<=[\d)])\s+is\s+(?=[\d(])", "=", s, flags=re.I)
    return s


def _dag_known_units(dag: Dict[str, Any]) -> List[Tuple[sp.Expr, Optional[str]]]:
    meta = dag.get("graph_meta") or {}
    problem_text = meta.get("problem_text", "") if isinstance(meta, dict) else ""
    values: List[Tuple[sp.Expr, Optional[str]]] = []
    for n in dag.get("nodes") or []:
        if n.get("type") in ("step", "conclusion"):
            for accepted in n.get("accept") or []:
                for s, v in sympy_sides(with_pi(str(accepted), problem_text)) or []:
                    if v is not None:
                        values.append((v, sympy_unit(s)))
            for answer in n.get("answer_values") or []:
                for part in str(answer).split("|"):
                    v = sympy_exact(part)
                    if v is not None:
                        values.append((v, None))
    return values


def _check_dict_units(prepared: str, dag: Dict[str, Any]) -> Optional[dict]:
    t = maths_clean(prepared)
    parts = t.split("=")
    sides = parts if len(parts) == 1 or _RESULT.fullmatch(parts[0]) else parts[1:]
    known = _dag_known_units(dag)
    if not known:
        return None
    what = "calculation" if re.search(r"\d\s*[-+*/]", t) else "value"

    for side in sides:
        m = _RESULT.fullmatch(side)
        value = sympy_exact(m.group(1)) if m else None
        if value is None:
            continue
        number, written = m.group(1), sympy_unit("0" + m.group(2)) if m.group(2) else None
        expected = {u for k, u in known if u and close_enough(number, value, k)}
        if not expected or written in expected:
            continue
        if written is not None:
            return {"kind": "value", "isTrue": False, "text": prepared, "message": f"The {what} is correct, but {number} is not in {show_unit(written)}. Check the unit."}
        if "=" in prepared and what == "calculation":
            all_target_units = [u for k, u in known if close_enough(number, value, k)]
            if all(u is not None for u in all_target_units):
                return {"kind": "value", "isTrue": False, "text": prepared, "message": f"The {what} is correct, but the unit is missing after {number}."}
    return None


_PROPORTION = re.compile(r"([\w.]+)\s*:\s*([\w.]+)\s*::\s*([\w.]+)\s*:\s*([\w.]+)")


def proportion_to_equation(text: str) -> str:
    """The book's rule-of-three notation '120 : 15 :: 80 : x' means 120/15 = 80/x."""
    return _PROPORTION.sub(r"(\1)/(\2) = (\3)/(\4)", text or "")


def check_input_truth(
    raw_input: str,
    dag: Dict[str, Any],
    math_ctx: Any = None,
    letters: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Run generic syntax, unit, equality-chain, and SymPy truth verification."""
    # 'x − 5/2 = ±1/2' stands for two statements: each must give only roots of the problem's equation
    if "±" in (raw_input or "") and "=" in raw_input:
        versions = [check_input_truth(raw_input.replace("±", sign), dag, math_ctx, letters) for sign in ("+", "-")]
        if all(v["status"] in ("valid", "unchecked") for v in versions):
            return {"status": "valid"}
        eq = getattr(math_ctx, "equation", None) or ((dag.get("graph_meta") or {}).get("equation"))
        if eq and "=" in eq:
            x = sp.Symbol(str(getattr(math_ctx, "primary_variable", None) or (dag.get("graph_meta") or {}).get("variable") or "x"))
            try:
                l, r = eq.split("=", 1)
                roots = set(sp.solve(sp.sympify(l) - sp.sympify(r), x))
                found = set()
                for sign in ("+", "-"):
                    a, b = maths_clean(raw_input.replace("±", sign)).split("=")[-2:]
                    found |= set(sp.solve(sp.sympify(a, locals={str(x): x}) - sp.sympify(b, locals={str(x): x}), x))
                if found and found <= roots:
                    return {"status": "valid"}
            except Exception:
                pass
        return next(v for v in versions if v["status"] not in ("valid", "unchecked"))
    # Algebra proofs with letters: each '=' must be a true identity ('abc + bca + cab = 111(a + b + c)')
    from .plugins import identity
    if identity.active(dag):
        verdict = identity.truth(raw_input, dag)
        if verdict is not None:
            if verdict["status"] == "wrong":
                return {"status": "wrong_claim", "claim": {"kind": "identity", "isTrue": False, "text": verdict["text"], "message": verdict["message"]}}
            return {"status": "valid"}
    syntax_err = detect_syntax_error(raw_input)
    if syntax_err:
        return {
            "status": "wrong_claim",
            "claim": {"kind": "value", "isTrue": False, "text": raw_input, "message": syntax_err},
        }

    meta = dag.get("graph_meta") or {}
    problem_text = meta.get("problem_text", "") if isinstance(meta, dict) else ""
    prepared = with_pi(clean_verbal_math(proportion_to_equation(raw_input)), problem_text)
    if letters:
        prepared = apply_letter_map(prepared, letters)

    sides = sympy_sides(prepared)
    if sides:
        nums = [(s, v) for s, v in sides if v is not None]
        broken = broken_chain_check(nums) if nums else None
        if broken:
            return {"status": "wrong_claim", "claim": broken["claim"]}
        if len(nums) >= 2 and len(nums) == len(sides):
            # only numbers, and each '=' holds (a correctly rounded decimal counts: '204/54 = 3.78')
            return {"status": "valid"}

    unit_err = _check_dict_units(prepared, dag)
    if unit_err:
        return {"status": "unit_issue", "claim": unit_err}

    var = str(getattr(math_ctx, "primary_variable", None) or meta.get("variable") or "x")
    eq = getattr(math_ctx, "equation", None) or (meta.get("equation") if isinstance(meta, dict) else None)
    if not re.search(r"[=<>!≠≤≥]", _clean(prepared)):
        return {"status": "unchecked"}

    try:
        res = validate_work(prepared, eq, var, letters=None)
    except Exception:
        return {"status": "unchecked"}

    if res.get("errors"):
        e = res["errors"][0]
        return {
            "status": "wrong_claim",
            "claim": {
                "kind": e.get("kind", "arith"),
                "isTrue": False,
                "text": e.get("statement", raw_input),
                "message": e.get("message", ""),
            },
        }

    has_valid = any(l.get("status") == "valid" or l.get("kind") == "root" for l in res.get("lines", []))
    return {"status": "valid" if has_valid else "unchecked"}


# ============================================================================
# 5. Generic Node Matching (Scalar, Equation, Variable-Renamed & Multi-Equation)
# ============================================================================


def _expected_targets_for_dict(node_dict: Dict[str, Any], problem_text: str = "") -> List[sp.Expr]:
    targets: List[sp.Expr] = []
    for a in node_dict.get("accept") or []:
        raw_a = str(a).strip()
        cleaned = with_pi(clean_verbal_math(raw_a), problem_text)
        sides = sympy_sides(cleaned)
        if sides:
            for _, v in reversed(sides):
                if v is not None:
                    targets.append(v)
                    break
            continue

        m_ratio = re.fullmatch(
            r"\s*(\d+(?:\.\d+)?)\s*(?::|/|\bto\b)\s*(\d+(?:\.\d+)?)\s*",
            cleaned,
            flags=re.I,
        )
        if m_ratio:
            v = sympy_exact(f"({m_ratio.group(1)})/({m_ratio.group(2)})")
            if v is not None:
                targets.append(v)
            continue

        m_scalar = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*", maths_clean(cleaned))
        if m_scalar:
            v = sympy_exact(m_scalar.group(1))
            if v is not None:
                targets.append(v)

    uniq: List[sp.Expr] = []
    for t in targets:
        if all(sp.simplify(t - u) != 0 for u in uniq):
            uniq.append(t)
    return uniq


def _parse_equation_diff(eq_str: str) -> Optional[Tuple[sp.Expr, Set[sp.Symbol]]]:
    """Parse `'lhs = rhs'` into canonical `sp.expand(lhs - rhs)` and its free symbols."""
    cleaned = _strip_prose(_clean(eq_str))
    if "=" not in cleaned:
        return None
    parts = [p.strip() for p in cleaned.split("=") if p.strip()]
    if len(parts) != 2:
        return None
    pl = parse_algebraic_expr(parts[0])
    pr = parse_algebraic_expr(parts[1])
    if not pl or not pr:
        return None
    diff = sp.expand(sp.nsimplify(pl[0], rational=True) - sp.nsimplify(pr[0], rational=True))
    return diff, (pl[1] | pr[1])


def _equivalent_equations(student_expr: sp.Expr, student_syms: Set[sp.Symbol], target_expr: sp.Expr, target_syms: Set[sp.Symbol]) -> bool:
    """Check algebraic equation equivalence (`k * student == target`), auto-mapping 1-var renames."""
    if not target_syms and not student_syms:
        return False
    se = student_expr
    # 1-variable safe auto-renaming (`3p + 4 = 10` matches `3x + 4 = 10`)
    if len(target_syms) == 1 and len(student_syms) == 1:
        s_sym = next(iter(student_syms))
        t_sym = next(iter(target_syms))
        if s_sym != t_sym and s_sym.name not in _RESERVED_AUTO_VARS:
            se = se.subs(s_sym, t_sym)
            student_syms = {t_sym}

    if student_syms != target_syms:
        return False
    syms = sorted(target_syms, key=lambda s: s.name)
    try:
        k = sp.Symbol("_k_eq")
        poly = sp.Poly(sp.expand(se - k * target_expr), *syms)
        sol = sp.solve(poly.coeffs(), k)
        if sol and k not in getattr(sol, "free_symbols", set()):
            return True
    except Exception:
        pass
    try:
        if sp.expand(se - target_expr) == 0 or sp.expand(se + target_expr) == 0:
            return True
    except Exception:
        return False
    return False


def _match_symbolic_equations(
    prepared: str,
    node_dict: Dict[str, Any],
    existing_have: Optional[List[str]] = None,
) -> Optional[Dict[str, Any]]:
    """Generically match 1- or multi-equation algebraic `accept` targets (with partial `WORKING` support)."""
    if node_dict.get("type") not in ("step", "conclusion") or "=" not in prepared:
        return None

    student_segments = [s.strip() for s in re.split(r"[;\n]|\band\b", prepared) if "=" in s]
    parsed_student = [p for seg in student_segments if (p := _parse_equation_diff(seg)) and p[1]]
    if not parsed_student:
        return None

    have_set = set(existing_have or [])
    best_partial: Optional[Dict[str, Any]] = None

    for phrase in node_dict.get("accept") or []:
        if "=" not in str(phrase):
            continue
        target_segments = [s.strip() for s in re.split(r"[;\n]|\band\b", str(phrase)) if "=" in s]
        parsed_targets = [p for seg in target_segments if (p := _parse_equation_diff(seg)) and p[1]]
        if not parsed_targets:
            continue

        matched_indices = set(have_set)
        hit_new = False
        for se, s_syms in parsed_student:
            for idx, (te, t_syms) in enumerate(parsed_targets):
                if _equivalent_equations(se, s_syms, te, t_syms):
                    if str(idx) not in matched_indices:
                        hit_new = True
                    matched_indices.add(str(idx))
                    break

        if not hit_new:
            continue

        if len(matched_indices) >= len(parsed_targets):
            return {"accepted": True}

        ordered_have = [str(i) for i in range(len(parsed_targets)) if str(i) in matched_indices]
        missing = [target_segments[i] for i in range(len(parsed_targets)) if str(i) not in matched_indices]
        candidate = {
            "accepted": False,
            "working": True,
            "have": ordered_have,
            "message": f"Right: that matches one equation. Now form the remaining equation ({len(ordered_have)}/{len(parsed_targets)} done).",
        }
        if best_partial is None or len(candidate["have"]) > len(best_partial["have"]):
            best_partial = candidate

    return best_partial


def equation_check(raw: str, equation: Optional[str]) -> Optional[dict]:
    if not equation or "=" not in raw:
        return None
    norm = _auto_rename_single_var(raw, "x")
    if not re.search(r"(?<![a-z])x(?![a-z])", norm.lower()):
        return None
    try:
        lines = validate(norm, equation).get("lines", [])
    except Exception:
        return None
    bad = next((l for l in lines if l.get("status") == "invalid"), None)
    if bad:
        return {
            "accepted": False,
            "wrong_claim": True,
            "claim": {"kind": "equation", "isTrue": False, "text": raw, "message": bad.get("message") or ""},
        }
    if lines and all(l.get("status") == "valid" for l in lines):
        return {"accepted": True}
    return None


def _node_obj_from_dict(node_dict: Dict[str, Any]) -> Node:
    ntype = node_dict.get("type", "step")
    if ntype not in ("start", "extraction", "concept", "choice", "method", "step", "conclusion"):
        ntype = "step"
    return Node.model_validate({
        **node_dict,
        "type": ntype,
        "label": str(node_dict.get("label") or node_dict.get("id") or ""),
    })


def match_generic_node(
    raw_input: str,
    node_dict: Dict[str, Any],
    dag: Dict[str, Any],
    math_ctx: Any = None,
    existing_have: Optional[List[str]] = None,
    letters: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Run domain-generic SymPy checks against one node dictionary.

    Returns `{"accepted": bool, "working": bool, "have": list[str], "match_type": str, "message": str}`.
    """
    ntype = node_dict.get("type", "step")
    if ntype in ("start", "method"):
        return {"accepted": False, "working": False}

    low = (raw_input or "").lower()
    for w in node_dict.get("forbidden") or []:
        if _has_word(low, str(w).lower()):
            return {"accepted": False, "working": False}

    meta = dag.get("graph_meta") or {}
    problem_text = meta.get("problem_text", "") if isinstance(meta, dict) else ""
    prepared = with_pi(clean_verbal_math(raw_input), problem_text)
    if letters:
        prepared = apply_letter_map(prepared, letters)
    node_obj = _node_obj_from_dict(node_dict)

    if ntype == "conclusion":
        negated = bool(re.search(r"not proportional|not equal|≠|isn't|are not|is not|doesn't hold", low))
        if negated:
            for a in node_dict.get("accept") or []:
                if any(tok in str(a).lower() for tok in ("proportional", "yes", "equal")) and "not" not in str(a).lower():
                    return {"accepted": False, "working": False}
        cc = conclusion_check(prepared, node_obj, problem_text)
        if cc is not None and cc.get("accepted"):
            return {"accepted": True, "working": False, "match_type": "SYMPY_MATCH"}
        first_pair = getattr(math_ctx, "first_pair", None) if math_ctx else None
        second_pair = getattr(math_ctx, "second_pair", None) if math_ctx else None
        if first_pair and second_pair and not negated:
            ratios = [(float(m.group(1)), float(m.group(2))) for m in re.finditer(r"(\d+(?:\.\d+)?)\s*[:/]\s*(\d+(?:\.\d+)?)", prepared)]
            has1 = any(abs(a - first_pair[0]) < 1e-6 and abs(b - first_pair[1]) < 1e-6 for a, b in ratios)
            has2 = any(abs(a - second_pair[0]) < 1e-6 and abs(b - second_pair[1]) < 1e-6 for a, b in ratios)
            if has1 and has2 and (abs(first_pair[0] * second_pair[1] - first_pair[1] * second_pair[0]) < 1e-6):
                return {"accepted": True, "working": False, "match_type": "SYMPY_MATCH"}
        return {"accepted": False, "working": False}

    if ntype != "step":
        return {"accepted": False, "working": False}

    for checker in (
        lambda: factor_check(prepared, node_obj),
        lambda: formula_check(prepared, node_obj),
        lambda: value_check(prepared, node_obj),
    ):
        res = checker()
        if res and res.get("accepted"):
            return {"accepted": True, "working": False, "match_type": "SYMPY_MATCH"}

    eq = getattr(math_ctx, "equation", None) or (meta.get("equation") if isinstance(meta, dict) else None)
    var = str(getattr(math_ctx, "primary_variable", None) or meta.get("variable") or "x")
    if eq and "=" in prepared:
        norm_in = _auto_rename_single_var(prepared if var == "x" else swap_variable(prepared, var, "x"), "x", has_quad_coeffs=("x^2" in str(eq).replace("²", "^2")))
        eq_x = eq if var == "x" else swap_variable(eq, var, "x")
        eq_res = equation_check(norm_in, eq_x)
        if eq_res and eq_res.get("accepted"):
            # A step whose answer is a value ('x = 6') is done only when that value is written;
            # an equivalent equation on the way ('5x + 6 = 3x + 18', '2x = 12') is working
            targets = _expected_targets_for_dict(node_dict, problem_text)
            last = (sympy_sides(prepared) or [(None, None)])[-1][1]
            if targets and not (last is not None and any(close_enough(str(last), last, t) for t in targets)):
                return {"accepted": False, "working": True, "match_type": "SYMPY_WORKING", "have": [], "message": ""}
            return {"accepted": True, "working": False, "match_type": "SYMPY_MATCH"}

    # Generic single/multi-equation target comparison (handles `3p + q = 12` when letters={p:x,q:y} or partial equations)
    sym_eq_res = _match_symbolic_equations(prepared, node_dict, existing_have=existing_have)
    if sym_eq_res:
        if sym_eq_res.get("accepted"):
            return {"accepted": True, "working": False, "match_type": "SYMPY_MATCH"}
        if sym_eq_res.get("working"):
            return {
                "accepted": False,
                "working": True,
                "match_type": "SYMPY_WORKING",
                "have": sym_eq_res.get("have", []),
                "message": sym_eq_res.get("message", ""),
            }

    targets = _expected_targets_for_dict(node_dict, problem_text)
    if not targets:
        return {"accepted": False, "working": False}

    sides = sympy_sides(prepared)
    if sides and sides[-1][1] is not None:
        if any(close_enough(sides[-1][0], sides[-1][1], t) for t in targets):
            return {"accepted": True, "working": False, "match_type": "SYMPY_MATCH"}

    m_ratio = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*[:/]\s*(\d+(?:\.\d+)?)\s*", prepared)
    if m_ratio:
        rv = sympy_exact(f"({m_ratio.group(1)})/({m_ratio.group(2)})")
        if rv is not None and any(sp.simplify(rv - t) == 0 for t in targets):
            return {"accepted": True, "working": False, "match_type": "SYMPY_MATCH"}

    expr_clean = re.sub(r"cm\*\*?[23]|kg|cm|mm|km|g|m\b", "", maths_clean(prepared)).strip()
    if expr_clean and re.fullmatch(r"[\d\s.+\-*/()^]+", expr_clean):
        ev = sympy_exact(expr_clean)
        if ev is not None and any(close_enough(expr_clean, ev, t) for t in targets):
            return {"accepted": True, "working": False, "match_type": "SYMPY_MATCH"}

    return {"accepted": False, "working": False}
