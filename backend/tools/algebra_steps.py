"""
algebra_steps.py
Step-by-step solvers for Algebra topics, NCERT (new Ganita series) Class 8 onwards.
Companion to numsys_steps.py; it does not import it, so either file works alone.
Chapters so far: Class 8 Ganita Prakash Part I Ch6 and Part II Ch6; Class 9 Ganita Manjari Part I Ch2, Ch4 and Ch8, and Part II Ch13;
Class 10 Ch2 (Polynomials), Ch3 (Pair of Linear Equations), Ch4 (Quadratic Equations) and Ch5 (Arithmetic Progressions).

Every solver returns a list of (description, evidence) steps, meant to be printed
with show(). Every solver ends with asserts that cross-check its own answer
independently (exact arithmetic, random substitution, or brute-force search),
so a broken solver fails loudly instead of printing a wrong "step".

Registry: ALG_REGISTRY holds one entry per question: grade, topic (NCERT chapter),
tags (metadata such as 'identities', 'linear-equations'), question text, expected
answer and a bound solver call.  alg_list_questions / alg_run_all / alg_audit_answers
work on it (the alg_ prefix keeps them apart from numsys_steps when both are imported).
"""

import itertools
import math
import random
import re as _re

import sympy as sp
from sympy.parsing.sympy_parser import convert_xor, parse_expr, standard_transformations

R = sp.Rational
_TR = standard_transformations + (convert_xor,)


# ----------------------------------------------------------------------------------------
# Basics: printing, parsing, registry
# ----------------------------------------------------------------------------------------
def show(title, steps):
    print(title)
    for i, (d, e) in enumerate(steps, 1):
        print(f"  Step {i}: {d:<55} {e}")


def for_each(fn, items):
    """Run one solver on several inputs and show the steps one after the other.
    items: a list; a tuple item is unpacked as the arguments, anything else is passed as the single argument."""
    steps = []
    for it in items:
        args = it if isinstance(it, tuple) else (it,)
        label = ", ".join(repr(a) if isinstance(a, str) else str(a) for a in args)
        steps.append((f">>> {fn.__name__}({label})" if len(label) < 60 else f">>> {fn.__name__}(...)", ""))
        steps.extend(fn(*args))
    return steps


def P(text):
    """Parse 'a*b + 3*(x-1)^2' into a sympy expression; every identifier becomes a plain Symbol."""
    text = str(text).replace("^", "**")
    names = set(_re.findall(r"[A-Za-z_]\w*", text))
    return parse_expr(text, local_dict={n: sp.Symbol(n) for n in names}, transformations=_TR)


def S(e):
    """Readable string: x**2 is shown as x^2, numbers as exact fractions."""
    return _re.sub(r"(\w)\^\(-(\d+)\)", r"1/\1^\2", str(e).replace("**", "^"))


def _num(x):
    """Plain-looking number: 5 -> '5', 27/2 -> '13.5' when that is exact, else 'p/q'."""
    x = sp.nsimplify(x)
    if x.is_Integer:
        return str(int(x))
    p, q = x.p, x.q
    d = q
    while d % 2 == 0:
        d //= 2
    while d % 5 == 0:
        d //= 5
    return str(float(x)) if d == 1 else f"{p}/{q}"


ALG_REGISTRY = []


def alg_register(grade, topic, question, answer, tags=(), args=(), kwargs=None):
    kwargs = kwargs or {}

    def deco(fn):
        ALG_REGISTRY.append({
            "grade": grade, "topic": topic, "tags": tuple(tags), "question": question,
            "answer": answer, "func": fn, "args": args, "kwargs": kwargs,
        })
        return fn
    return deco


def _selected(grade=None, topic=None, tag=None):
    for e in ALG_REGISTRY:
        if grade and e["grade"] != grade:
            continue
        if topic and e["topic"] != topic:
            continue
        if tag and tag not in e["tags"]:
            continue
        yield e


def alg_list_questions(grade=None, topic=None, tag=None):
    for e in _selected(grade, topic, tag):
        print(f"[Class {e['grade']}] {e['topic']:<18} {','.join(e['tags']):<28} {e['question']}  ->  {e['answer']}")


def alg_run_all(grade=None, topic=None, tag=None):
    for e in _selected(grade, topic, tag):
        title = f"[Class {e['grade']}] {e['topic']}: {e['question']}  (expected: {e['answer']})"
        show(title, e["func"](*e["args"], **e["kwargs"]))
        print()


_NUM_TOKEN = _re.compile(r"(-?)\s*(\d+(?:\.\d+)?)")


def _signed_numbers(text):
    """Signed numbers in a text: a number counts as negative only when a minus sign sits right before it.
    '4*a - 2*b' gives {+4, -2}; '1,200' is read as 1200; trailing zeros of decimals are dropped."""
    text = _re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", str(text)).replace("**", "^")
    out = set()
    for sign, tok in _NUM_TOKEN.findall(text):
        if "." in tok and "/" not in tok:
            tok = tok.rstrip("0").rstrip(".")
        out.add(("-" if sign else "+") + tok)
    return out


def _flat(x):
    if isinstance(x, (list, tuple)):
        return " ".join(_flat(i) for i in x)
    return str(x)


def alg_audit_answers(verbose=True):
    """Run every registered question and check its answer label against what the solver prints: every signed
    number in the label must appear (with the same sign) in the steps.  Returns the list of mismatches."""
    bad = []
    for e in ALG_REGISTRY:
        steps = e["func"](*e["args"], **e["kwargs"])
        out = _signed_numbers(" ".join(_flat(d) + " " + _flat(v) for d, v in steps))
        out_dec = [t for t in out if "." in t]
        missing = [t for t in sorted(_signed_numbers(e["answer"]))
                   if t not in out and not ("." in t and any(o.startswith(t) for o in out_dec))]
        if missing:
            bad.append({"grade": e["grade"], "question": e["question"], "answer": e["answer"], "missing": missing})
    if verbose:
        print(f"Answer audit: {len(ALG_REGISTRY)} questions, {len(bad)} label(s) not matched by the solver output")
        for b in bad:
            print(f"  [Class {b['grade']}] {b['question'][:80]}  -> missing {b['missing']}")
    return bad


# ----------------------------------------------------------------------------------------
# Shared algebra helpers
# ----------------------------------------------------------------------------------------
def _rand_assignments(symbols, trials=14, seed=7, nonzero=True):
    """Exact rational values (negatives and fractions included) for the given symbols."""
    rnd = random.Random(seed)
    pool = [v for v in range(-9, 10) if (v != 0 or not nonzero)]
    for _ in range(trials):
        yield {s: R(rnd.choice(pool), rnd.choice([1, 1, 2, 3])) for s in symbols}


def same_everywhere(e1, e2, trials=14):
    """True when two expressions agree at many exact random points (negative integers and fractions included)."""
    syms = sorted(sp.sympify(e1).free_symbols | sp.sympify(e2).free_symbols, key=str)
    return all(sp.sympify(e1).subs(v) == sp.sympify(e2).subs(v) for v in _rand_assignments(syms, trials))


def _join_terms(ts):
    out = ""
    for i, t in enumerate(ts):
        if i == 0:
            out += S(t)
        else:
            out += (" - " + S(-t)) if t.could_extract_minus_sign() else (" + " + S(t))
    return out


def _split_terms(text):
    """'3*a - 2*b + 5' -> ['3*a', '-2*b', '5'] (top-level + and - only), keeping the order in which it is written."""
    text = str(text).replace(" ", "")
    terms, depth, cur = [], 0, ""
    for i, ch in enumerate(text):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch in "+-" and depth == 0 and i > 0 and text[i - 1] not in "*^/(+-":
            terms.append(cur)
            cur = "" if ch == "+" else "-"
        else:
            cur += ch
    terms.append(cur)
    return terms


class _Factor:
    """A bracket as written: its sympy value plus its terms in written order."""
    def __init__(self, f):
        if isinstance(f, str):
            self.text, self.value = f, P(f)
            self.terms = [P(t) for t in _split_terms(f)]
        else:
            self.value = sp.sympify(f)
            self.text = S(self.value)
            self.terms = list(sp.Add.make_args(self.value))
        assert sp.expand(sp.Add(*self.terms) - self.value) == 0

    @property
    def is_sum(self):
        return len(self.terms) > 1

    def shown(self):
        t = _pretty(self.text) if isinstance(self.text, str) else self.text
        return f"({t})" if self.is_sum else t


def _pretty(text):
    """As written in the book: 3*a*(2*b) -> 3a(2b); keeps ^ for powers."""
    t = str(text).replace(" ", "")
    t = _re.sub(r"(?<=[A-Za-z0-9)])\*(?=[A-Za-z(])", "", t)
    t = t.replace("*", " x ").replace("+", " + ").replace("-", " - ").replace("( - ", "(-").strip()
    return "-" + t[2:] if t.startswith("- ") else t


def _factor_list(factors):
    return [f if isinstance(f, _Factor) else _Factor(f) for f in factors]


def _distribute(fs):
    """Every term of each bracket times every term of the next (the distributive property, un-collected)."""
    cur = [sp.Integer(1)]
    for f in fs:
        cur = [sp.Mul(c, t) for c in cur for t in f.terms]
    return cur


def _expanded(factors):
    return sp.expand(sp.Add(*_distribute(_factor_list(factors))))


def _prod_at(fs, vals):
    out = sp.Integer(1)
    for f in fs:
        out *= f.value.subs(vals)
    return out


def _special_form(fs):
    """Recognise (a+b)^2 [1A], (a-b)^2 [1B] and (a+b)(a-b) [1C] among a product of two two-term brackets."""
    if len(fs) != 2:
        return None
    f1, f2 = fs[0].value, fs[1].value
    if not (len(fs[0].terms) == 2 and len(fs[1].terms) == 2):
        return None
    if sp.expand(f1 - f2) == 0:
        t = list(fs[0].terms)                       # in the order written
        if len(t) != 2:
            return None
        neg = [x.could_extract_minus_sign() for x in t]
        if neg == [True, True]:
            t = [-t[0], -t[1]]
            neg = [False, False]
        if neg == [False, False]:
            return ("1A", t[0], t[1])
        return ("1B", t[neg.index(False)], -t[neg.index(True)])
    A, B = sp.expand((f1 + f2) / 2), sp.expand((f1 - f2) / 2)
    if A != 0 and B != 0 and not isinstance(A, sp.Add) and not isinstance(B, sp.Add):
        return ("1C", A, -B if B.could_extract_minus_sign() else B)
    return None


def _identity_steps(kind, a, b):
    if kind == "1A":
        res = a**2 + 2 * a * b + b**2
        return [("Identity 1A: (a + b)^2 = a^2 + 2ab + b^2", f"a = {S(a)}, b = {S(b)}"),
                ("Work out a^2, b^2 and 2ab", f"{S(sp.expand(a**2))}, {S(sp.expand(b**2))}, {S(sp.expand(2*a*b))}"),
                ("Add the three parts", S(sp.expand(res)))], sp.expand(res)
    if kind == "1B":
        res = a**2 - 2 * a * b + b**2
        return [("Identity 1B: (a - b)^2 = a^2 - 2ab + b^2", f"a = {S(a)}, b = {S(b)}"),
                ("Work out a^2, b^2 and 2ab", f"{S(sp.expand(a**2))}, {S(sp.expand(b**2))}, {S(sp.expand(2*a*b))}"),
                ("a^2 - 2ab + b^2", S(sp.expand(res)))], sp.expand(res)
    res = a**2 - b**2
    return [("Identity 1C: (a + b)(a - b) = a^2 - b^2", f"a = {S(a)}, b = {S(b)}"),
            ("Work out a^2 and b^2", f"{S(sp.expand(a**2))}, {S(sp.expand(b**2))}"),
            ("a^2 - b^2", S(sp.expand(res)))], sp.expand(res)


def expand_product(factors, method="auto"):
    """Expand a product of brackets, e.g. ['3+u', 'v-3'].  method: 'auto' (identity when the form is
    (a+b)^2, (a-b)^2 or (a+b)(a-b), otherwise the distributive property), 'distributive', or 'both'."""
    fs = _factor_list(factors)
    steps = [("Product to expand", " x ".join(f.shown() for f in fs))]
    special = _special_form(fs)
    results = []
    if method in ("auto", "both") and special:
        st, r_id = _identity_steps(*special)
        steps += st
        results.append(r_id)
    if method in ("distributive", "both") or not special:
        cur = _distribute(fs)
        steps.append(("Distributive property: each term with each term", _join_terms(cur)))
        r_d = sp.expand(sp.Add(*cur))
        steps.append(("Collect like terms", S(r_d)))
        results.append(r_d)
    res = results[0]
    for other in results[1:]:
        assert sp.expand(res - other) == 0
    if len(results) == 2:
        steps.append(("Identity route and distributive route agree", S(res)))
    syms = sorted(res.free_symbols | set().union(*[f.value.free_symbols for f in fs]), key=str)
    for vals in _rand_assignments(syms, 12):
        assert _prod_at(fs, vals) == res.subs(vals)
    assert sp.expand(sp.Mul(*[f.value for f in fs]) - res) == 0
    steps.append(("Check: product = result at 12 random exact values", "passed (negatives and fractions included)"))
    return steps


def expand_order_check(f1, f2):
    """Expand (f1)(f2) by treating f2 as one term, then f1 as one term: the answers must agree."""
    a, b = P(f1), P(f2)
    first = sp.Add(*[sp.Mul(t, b) for t in sp.Add.make_args(a)])
    second = sp.Add(*[sp.Mul(a, t) for t in sp.Add.make_args(b)])
    r1, r2 = sp.expand(first), sp.expand(second)
    assert sp.expand(r1 - r2) == 0 == sp.expand(r1 - sp.expand(a * b))
    return [(f"Take ({S(b)}) as a single term", " + ".join(f"({S(t)})({S(b)})" for t in sp.Add.make_args(a))),
            ("Expand", S(r1)),
            (f"Take ({S(a)}) as a single term", " + ".join(f"({S(a)})({S(t)})" for t in sp.Add.make_args(b))),
            ("Expand", S(r2)),
            ("Both orders give the same expression", S(r1))]


# ========================================================================================
# CLASS 8  |  Ganita Prakash Part I, Chapter 6  "We Distribute, Yet Things Multiply"
# ========================================================================================
# ---- 6.1 Some properties of multiplication ----
def product_increase(a, b, m, n):
    """How much does a*b grow when a -> a+m and b -> b+n?  Identity 1: (a+m)(b+n) = ab + mb + an + mn."""
    A, B, M, N = sp.symbols("a b m n")
    general = sp.expand((A + M) * (B + N) - A * B)
    special = sp.expand(general.subs({M: m, N: n}))
    inc = a * n + b * m + m * n
    new = (a + m) * (b + n)
    assert new - a * b == inc
    assert sp.expand(general - (A * N + B * M + M * N)) == 0
    assert special.subs({A: a, B: b}) == inc
    return [("Identity 1: (a + m)(b + n) = ab + mb + an + mn", "increase = an + bm + mn"),
            (f"Here m = {m} and n = {n}, so the increase is", f"{S(special)}"),
            (f"Put in a = {a}, b = {b}", f"{_p(a)}*{_p(n)} + {_p(b)}*{_p(m)} + {_p(m)}*{_p(n)} = {inc}"),
            ("Direct check without the formula", f"{_p(a + m)}*{_p(b + n)} = {new}, {_p(a)}*{_p(b)} = {a * b}, difference = {new - a * b}")]


def increase_sign_cases():
    """(a+1)(b-1): the product changes by b - a - 1, so it falls when b <= a."""
    a, b = sp.symbols("a b")
    inc = sp.expand((a + 1) * (b - 1) - a * b)
    ex = [(10, 3), (7, 7), (5, 2)]
    for x, y in ex:
        assert (x + 1) * (y - 1) < x * y
    for x in range(1, 31):
        for y in range(1, 31):
            assert ((x + 1) * (y - 1) < x * y) == (y <= x)
    return [("Expand (a + 1)(b - 1) and subtract ab", f"change = {S(inc)}"),
            ("The product decreases when the change is negative", "b - a - 1 < 0, that is b <= a (whole numbers)"),
            ("Three examples where it decreases", "; ".join(f"a={x}, b={y}: {x}*{y} = {x * y} -> {x + 1}*{y - 1} = {(x + 1) * (y - 1)}" for x, y in ex)),
            ("It is unchanged when b = a + 1", "e.g. a = 3, b = 4: 3*4 = 12 and 4*3 = 12"),
            ("Checked for all whole numbers a, b from 1 to 30", "decreases exactly when b <= a")]


def same_product_examples(s=2, t=4, count=3):
    """(a+s)(b-t) = ab: find the relation between a and b and list examples."""
    a, b = sp.symbols("a b")
    eq = sp.expand((a + s) * (b - t) - a * b)
    rel = sp.solve(eq, b)[0]
    ex = []
    x = 1
    while len(ex) < count:
        y = rel.subs(a, x)
        if y.is_integer and y > 0:
            ex.append((x, int(y)))
        x += 1
    for x, y in ex:
        assert (x + s) * (y - t) == x * y
    return [(f"Expand (a + {s})(b - {t}) - ab and set it to 0", f"{S(eq)} = 0"),
            ("Solve for b", f"b = {S(rel)}"),
            ("Examples", "; ".join(f"a={x}, b={y}: ({x}+{s})({y}-{t}) = {(x + s) * (y - t)} = {x}*{y}" for x, y in ex))]


def product_frame():
    """3 x 3 frame of the multiplication grid centred on p*q."""
    p, q = sp.symbols("p q")
    frame = [[(p + i) * (q + j) for j in (-1, 0, 1)] for i in (-1, 0, 1)]
    for r in range(2, 10):
        for c in range(2, 10):
            actual = [[(r + i) * (c + j) for j in (-1, 0, 1)] for i in (-1, 0, 1)]
            assert actual == [[e.subs({p: r, q: c}) for e in row] for row in frame]
    steps = [("Row above, middle row, row below", "the neighbours differ by 1 in p and/or q")]
    for row in frame:
        steps.append(("  row", ",  ".join(S(e) for e in row)))
    steps.append(("Expanded", ";  ".join(S(sp.expand(e)) for row in frame for e in row)))
    steps.append(("Checked on every 3 x 3 frame of the 10 x 10 table with centre rows/columns 2 to 9", "all 64 frames match"))
    return steps


# ---- fast multiplication ----
def _plus_columns(n, k):
    """n * (10^k + 1) by adding n and n shifted k places, column by column, with carries."""
    d = list(map(int, str(n)))
    top = d + [0] * k
    bot = [0] * k + d
    cols = [x + y for x, y in zip(top, bot)]
    carry, digits = 0, []
    for c in reversed(cols):
        v = c + carry
        digits.append(v % 10)
        carry = v // 10
    if carry:
        digits.append(carry)
    return cols, int("".join(map(str, reversed(digits))))


def fast_multiply(n, m):
    """n * m where m = 10^k + 1 (11, 101, 1001, ...) or m = 10^k - 1 (99, 999, ...), by the distributive property."""
    for k in range(1, 13):
        if m == 10**k + 1:
            kind = "+"
            break
        if m == 10**k - 1:
            kind = "-"
            break
    else:
        raise ValueError("m must be 11, 101, 1001, ... or 99, 999, ...")
    shifted = n * 10**k
    if kind == "+":
        total = shifted + n
        cols, via_cols = _plus_columns(n, k)
        assert total == via_cols == n * m
        return [(f"Write {m} = 10^{k} + 1", f"{n} x {m} = {n} x 10^{k} + {n}"),
                ("Shift and add", f"{shifted} + {n} = {total}"),
                ("Same sum written column by column (left to right)", " | ".join(map(str, cols))),
                ("After carrying", f"{via_cols}"),
                ("Check", f"{n}*{m} = {n * m}")]
    total = shifted - n
    assert total == n * m
    return [(f"Write {m} = 10^{k} - 1", f"{n} x {m} = {n} x 10^{k} - {n}"),
            ("Shift and subtract", f"{shifted} - {n} = {total}"),
            ("Check", f"{n}*{m} = {n * m}")]


def multiply_by_pow10_plus1_rule(k=1):
    """One-line rule for multiplying by 11 (k=1), 101 (k=2), 1001 (k=3), ...: add the number to itself shifted k places."""
    d = sp.symbols("d c b a")
    n = 1000 * d[0] + 100 * d[1] + 10 * d[2] + d[3]
    top = list(d) + [0] * k
    bot = [0] * k + list(d)
    cols = [sp.expand(x + y) for x, y in zip(top, bot)]
    value = sum(c * 10 ** (len(cols) - 1 - i) for i, c in enumerate(cols))
    assert sp.expand(value - n * (10**k + 1)) == 0
    for N in list(range(0, 20001)) + [random.Random(5).randrange(10**3, 10**15) for _ in range(300)]:
        assert _plus_columns(N, k)[1] == N * (10**k + 1)
    return [(f"dcba x {10**k + 1} = dcba x 10^{k} + dcba", "add the number to itself shifted " + f"{k} place(s)"),
            ("Column sums for a 4-digit number dcba (left to right)", ",  ".join(S(c) for c in cols)),
            ("Algebra: the column sums, weighted by powers of 10, equal 4-digit number x multiplier", "True (checked symbolically)"),
            ("Rule", "keep the digits that have nothing under them, add the digits that overlap, then carry as usual"),
            ("Checked by computer", "all numbers 0 to 20000 and 300 random numbers up to 10^15: no counterexample")]


def square_by_identity(n, a):
    """n^2 using (a+b)^2 or (a-b)^2 where a is an easy number near n."""
    b = n - a
    if b >= 0:
        kind, B = "1A", b
        split = f"{n} = {a} + {B}"
        res = a * a + 2 * a * B + B * B
        comb = f"{a * a} + {2 * a * B} + {B * B} = {res}"
    else:
        kind, B = "1B", -b
        split = f"{n} = {a} - {B}"
        res = a * a - 2 * a * B + B * B
        comb = f"{a * a} - {2 * a * B} + {B * B} = {res}"
    assert res == n * n
    return [("Split the number", split),
            ("Identity " + ("1A: (a + b)^2 = a^2 + 2ab + b^2" if kind == "1A" else "1B: (a - b)^2 = a^2 - 2ab + b^2"), f"a = {a}, b = {B}"),
            ("a^2, 2ab, b^2", f"{a * a}, {2 * a * B}, {B * B}"),
            (f"{n}^2", comb),
            ("Check", f"{n}*{n} = {n * n}")]


def product_by_1C(m, n):
    """m*n = a^2 - b^2 with a the midpoint and b half the gap (Identity 1C)."""
    a, b = R(m + n, 2), R(abs(n - m), 2)
    res = a * a - b * b
    assert res == m * n
    return [("Midpoint a and half-gap b", f"a = ({m} + {n})/2 = {_num(a)}, b = |{n} - {m}|/2 = {_num(b)}"),
            ("Identity 1C: (a + b)(a - b) = a^2 - b^2", f"{m} x {n} = ({_num(a)} + {_num(b)})({_num(a)} - {_num(b)})"),
            ("a^2 and b^2", f"{_num(a * a)} and {_num(b * b)}"),
            ("Subtract", f"{_num(a * a)} - {_num(b * b)} = {_num(res)}"),
            ("Check", f"{m}*{n} = {m * n}")]


def sridhara_square(n, b):
    """n^2 = (n+b)(n-b) + b^2 (Sridharacharya's quick squaring)."""
    x, y = sp.symbols("a b")
    assert sp.expand((x + y) * (x - y) + y**2 - x**2) == 0
    res = (n + b) * (n - b) + b * b
    assert res == n * n
    return [("Identity a^2 = (a + b)(a - b) + b^2", "true because (a + b)(a - b) = a^2 - b^2 (Identity 1C)"),
            (f"Take a = {n}, b = {b}", f"({n} + {b})({n} - {b}) + {b}^2"),
            ("Multiply", f"{n + b} x {n - b} = {(n + b) * (n - b)}"),
            ("Add b^2", f"{(n + b) * (n - b)} + {b * b} = {res}"),
            ("Check", f"{n}*{n} = {n * n}")]


def sridhara_identity_proof():
    a, b = sp.symbols("a b")
    lhs = sp.expand((a + b) * (a - b) + b**2)
    assert lhs == a**2
    return [("Expand (a + b)(a - b)", S(sp.expand((a + b) * (a - b)))),
            ("Add b^2", S(lhs)),
            ("So (a + b)(a - b) + b^2 = a^2 for every a and b", "True (it is Identity 1C with b^2 added on both sides)")]


def square_of_sum_geometry(n=65, a=60, b=5):
    """Area of a square of side a+b split into a^2, b^2 and two a x b rectangles."""
    assert n == a + b
    parts = [a * a, b * b, a * b, a * b]
    assert sum(parts) == n * n
    return [(f"Square of side {n} = {a} + {b} splits into 4 regions", f"{a} x {a}, {b} x {b}, {a} x {b}, {b} x {a}"),
            ("Areas", ", ".join(map(str, parts))),
            ("Add them", f"{' + '.join(map(str, parts))} = {sum(parts)}"),
            ("Same as (a + b)^2 = a^2 + b^2 + 2ab", f"{a * a} + {b * b} + {2 * a * b} = {n * n}")]


def geometric_square_of_difference(a=60, b=5):
    """(a-b)^2 by area: a^2, minus two a x b strips, plus the b x b corner counted twice."""
    A, B = sp.symbols("a b")
    res = sp.expand(A**2 - A * B - A * B + B**2)
    assert sp.expand(res - (A - B) ** 2) == 0
    num = a * a - a * b - a * b + b * b
    assert num == (a - b) ** 2
    return [(f"Square of side {a} - {b} = {a - b} sits inside a square of side a = {a}", f"b = {b}"),
            ("Big square of side a", "area a^2"),
            ("Remove two strips a x b", "a^2 - ab - ab"),
            ("The b x b corner was removed twice, add it back once", "a^2 - ab - ab + b^2"),
            ("Collect", S(res)),
            (f"Numbers a = {a}, b = {b}", f"{a * a} - {a * b} - {a * b} + {b * b} = {num} = {a - b}^2")]


def geometric_difference_of_squares():
    """Remove a b x b corner from an a x a square, cut the L-shape and rearrange it into one rectangle."""
    a, b = sp.symbols("a b")
    L = a**2 - b**2
    pieces = a * (a - b) + b * (a - b)
    assert sp.expand(L - pieces) == 0 == sp.expand(pieces - (a + b) * (a - b))
    return [("L-shaped area left after removing a b x b corner", S(L)),
            ("Cut the L into an a x (a - b) rectangle and a b x (a - b) rectangle", "a(a - b) + b(a - b)"),
            ("Slide the second piece beside the first", "one rectangle of length a + b and width a - b"),
            ("Area", f"(a + b)(a - b) = {S(sp.expand((a + b) * (a - b)))}"),
            ("So (a + b)(a - b) = a^2 - b^2", "True")]


def compare_with_squares(a, b):
    """Is (a+b)^2 greater than a^2 + b^2 ?  The gap is 2ab."""
    A, B = sp.symbols("a b")
    gap = sp.expand((A + B) ** 2 - (A**2 + B**2))
    assert gap == 2 * A * B
    for x in range(-12, 13):
        for y in range(-12, 13):
            g = (x + y) ** 2 - (x * x + y * y)
            assert (g > 0) == (x * y > 0) and (g == 0) == (x * y == 0) and (g < 0) == (x * y < 0)
    g = (a + b) ** 2 - (a * a + b * b)
    return [("Expand (a + b)^2 and subtract a^2 + b^2", f"gap = {S(gap)}"),
            ("So (a + b)^2 > a^2 + b^2 exactly when ab > 0", "a and b non-zero with the same sign"),
            ("Equal when ab = 0, smaller when ab < 0", "a and b of opposite signs"),
            (f"Example a = {a}, b = {b}", f"({a}+{b})^2 = {(a + b) ** 2}, {a}^2 + {b}^2 = {a * a + b * b}, gap = {g}"),
            ("Checked for all whole numbers from -12 to 12", "no exception")]


def pattern_identity(kind):
    """Pattern 1: 2(a^2 + b^2) = (a + b)^2 + (a - b)^2.   Pattern 2: a^2 - b^2 = (a + b)(a - b)."""
    a, b = sp.symbols("a b")
    if kind == "1":
        ex = [(2, 1), (3, 1), (6, 5), (5, 3)]
        for x, y in ex:
            assert 2 * (x * x + y * y) == (x + y) ** 2 + (x - y) ** 2
        lhs, rhs = 2 * (a**2 + b**2), (a + b) ** 2 + (a - b) ** 2
        steps = [("Listed examples (a, b) with 2(a^2 + b^2) = (a + b)^2 + (a - b)^2",
                  "; ".join(f"2({x}^2+{y}^2) = {2 * (x * x + y * y)} = {x + y}^2 + {abs(x - y)}^2" for x, y in ex))]
    else:
        ex = [(9, 1), (8, 6), (7, 2), (10, 4)]
        for x, y in ex:
            assert x * x - y * y == (x + y) * (x - y)
        lhs, rhs = a**2 - b**2, (a + b) * (a - b)
        steps = [("Listed examples (a, b) with a^2 - b^2 = (a + b)(a - b)",
                  "; ".join(f"{x}x{x} - {y}x{y} = {x * x - y * y} = {x + y} x {x - y}" for x, y in ex))]
    el, er = sp.expand(lhs), sp.expand(rhs)
    assert el == er
    steps += [("Expand the left side", S(el)), ("Expand the right side", S(er)),
              ("Equal as expressions, so true for all numbers a, b", "True")]
    return steps


def patterns_hold_for_all_numbers():
    """Do Patterns 1 and 2 hold for negative integers and fractions too?"""
    vals = [R(p, q) for p in range(-9, 10) for q in (1, 2, 3, 5)]
    for x in vals:
        for y in vals:
            assert 2 * (x * x + y * y) == (x + y) ** 2 + (x - y) ** 2
            assert x * x - y * y == (x + y) * (x - y)
    return [("Both sides of each pattern expand to the same expression", "2a^2 + 2b^2  and  a^2 - b^2"),
            ("So each is an identity: true for every number", "counting numbers, negatives, fractions, decimals"),
            (f"Exact check on {len(vals) ** 2} pairs (a, b) with negatives and fractions", "all hold"),
            ("Example a = -3, b = 1/2", f"2(9 + 1/4) = {2 * (9 + R(1, 4))} = (-5/2)^2 + (-7/2)^2 = {R(-5, 2) ** 2 + R(-7, 2) ** 2}")]


def difference_of_squares_100():
    """Write 100 as a difference of two squares."""
    pairs = [(x, y) for x in range(1, 200) for y in range(0, x) if x * x - y * y == 100]
    assert pairs == [(10, 0), (26, 24)]
    return [("Use a^2 - b^2 = (a + b)(a - b) with (a + b)(a - b) = 100", "a + b and a - b must be factors of 100 of the same parity"),
            ("Factor pairs of 100 with the same parity", "(50, 2) and (10, 10)"),
            ("(50, 2): a = 26, b = 24", f"26^2 - 24^2 = {26 ** 2} - {24 ** 2} = {26 ** 2 - 24 ** 2}"),
            ("(10, 10): a = 10, b = 0", "10^2 - 0^2 = 100"),
            ("Search over whole numbers a < 200", "only these two: 26 and 24 (b > 0), or 10 and 0")]


def abs_square_equal():
    """Which is greater: (a-b)^2 or (b-a)^2?"""
    a, b = sp.symbols("a b")
    assert sp.expand((a - b) ** 2 - (b - a) ** 2) == 0
    return [("(b - a) = -(a - b)", "so (b - a)^2 = (-1)^2 (a - b)^2"),
            ("Expand both", f"(a - b)^2 = {S(sp.expand((a - b) ** 2))},  (b - a)^2 = {S(sp.expand((b - a) ** 2))}"),
            ("They are equal for every a and b", "neither is greater"),
            ("Example a = 3, b = 8", f"(3-8)^2 = {(3 - 8) ** 2}, (8-3)^2 = {(8 - 3) ** 2}")]


# ---- 6.3 Mind the mistake ----
_MISTAKES = {
    1: ("-3*p*(-5*p+2*q)", "p-2*q", "-3p was not multiplied with each term of the bracket: the products 15p^2 and -6pq were never formed"),
    2: ("2*(x-1)+3*(x+4)", "5*x+3", "2 and 3 multiplied only the first term of their brackets; -1 should become -2 and 4 should become 12"),
    3: ("y+2*(y+2)", "y^2+4*y+4", "y + 2(y + 2) was treated as (y + 2)(y + 2); only the 2 multiplies the bracket"),
    4: ("(5*m+6*n)^2", "25*m^2+36*n^2", "the middle term 2 x 5m x 6n = 60mn is missing"),
    5: ("(-q+2)^2", "q^2-4*q+4", "no mistake"),
    6: ("3*a*(2*b*3*c)", "54*a^2*b*c", "a product inside a bracket is not distributed over: 3a x (2b x 3c) = 3a x 6bc"),
    7: ("1/2*(10*s-6)+3", "5*s", "no mistake"),
    8: ("5*w^2+6*w", "11*w^2", "unlike terms were added; only like terms can be combined"),
    9: ("2*a^3+3*a^3+6*a^2*b+6*a*b^2", "5*a^3+12*a^2*b^2", "a^2b and ab^2 are unlike terms and cannot be added; only 2a^3 + 3a^3 combine"),
    10: ("(x+2)*(x+5)", "x^2+7*x+10", "no mistake"),
    11: ("(a+2)*(b+4)", "a*b+8", "only a x b and 2 x 4 were formed; the cross terms 4a and 2b are missing"),
    12: ("a*b^2+a^2*b+a^2*b^2", "a*b*(a+b+a*b)", "no mistake (this is the factorised form of the same expression)"),
}


def mind_the_mistake(k):
    orig, claimed, why = _MISTAKES[k]
    e, c = P(orig), P(claimed)
    right = sp.expand(e)
    ok = same_everywhere(e, c)
    assert ok == (sp.expand(e - c) == 0)
    steps = [("Original expression", _pretty(orig)), ("Claimed simplification", _pretty(claimed))]
    if ok:
        steps.append(("Verdict", "correct: both sides agree for every value of the letters"))
        if why.startswith("no mistake (this"):
            steps.append(("Note", why))
    else:
        counter = next(v for v in _rand_assignments(sorted(e.free_symbols | c.free_symbols, key=str), 30) if e.subs(v) != c.subs(v))
        shown = ", ".join(f"{s} = {_num(v)}" for s, v in counter.items())
        steps += [("Verdict", "mistake: the two sides differ"),
                  ("Counter-example", f"{shown}: original = {_num(e.subs(counter))}, claimed = {_num(c.subs(counter))}"),
                  ("What probably went wrong", why),
                  ("Correct expression", S(right))]
        assert same_everywhere(e, right)
    return steps


def _p(x):
    return f"({x})" if x < 0 else str(x)


def run_mixed(calls):
    """calls: list of (solver, args) pairs, shown one after the other."""
    steps = []
    for fn, args in calls:
        steps.append((f">>> {fn.__name__}({', '.join(map(str, args))})", ""))
        steps.extend(fn(*args))
    return steps


def difference_power_chain(top=8):
    """(a-b)(a + b) = a^2 - b^2, (a-b)(a^2 + ab + b^2) = a^3 - b^3, ... and the next member of the pattern."""
    a, b = sp.symbols("a b")
    steps = []
    for n in range(2, 5):
        fac = sum(a ** (n - 1 - i) * b**i for i in range(n))
        res = sp.expand((a - b) * fac)
        assert res == a**n - b**n
        steps.append((f"(a - b)({S(fac)})", f"= {S(res)}"))
    for n in range(2, top + 1):
        assert sp.expand((a - b) * sum(a ** (n - 1 - i) * b**i for i in range(n)) - (a**n - b**n)) == 0
    nxt = sum(a ** (4 - i) * b**i for i in range(5))
    steps.append(("Pattern: a^n - b^n has the factor a - b, the other factor is a^(n-1) + a^(n-2)b + ... + b^(n-1)", ""))
    steps.append(("Next member (n = 5)", f"(a - b)({S(nxt)}) = {S(sp.expand((a - b) * nxt))}"))
    steps.append((f"Checked by expanding for every n up to {top}", "true"))
    return steps


# ---- 6.4 Patterns and areas ----
def pattern_count(methods, counts, evaluate_at, var="k", note=""):
    """Several ways of counting a pattern must simplify to the same expression, and must match the counted steps."""
    v = sp.Symbol(var)
    simp = {name: sp.expand(P(expr)) for name, expr in methods}
    first = next(iter(simp.values()))
    assert all(sp.expand(first - e) == 0 for e in simp.values())
    for i, c in enumerate(counts, 1):
        assert all(e.subs(v, i) == c for e in simp.values())
    steps = [(f"Method {i}: {expr}", f"= {S(simp[name])}") for i, (name, expr) in enumerate(methods, 1)]
    steps.append(("All methods simplify to the same expression", f"{S(first)}"))
    steps.append((f"Matches the counted steps 1 to {len(counts)}", ", ".join(f"Step {i}: {c}" for i, c in enumerate(counts, 1))))
    for t in evaluate_at:
        steps.append((f"Step {t}", f"{S(first)} at {var} = {t} gives {first.subs(v, t)}"))
    if note:
        steps.append(("Note", note))
    return steps


def equal_area_expressions(exprs, values=None):
    """Different ways of writing an area must expand to the same expression; evaluate it if values are given."""
    es = [P(e) for e in exprs]
    ex = [sp.expand(e) for e in es]
    assert all(sp.expand(ex[0] - e) == 0 for e in ex)
    steps = [(f"Expression {i}: {S(e)}", f"expanded: {S(x)}") for i, (e, x) in enumerate(zip(es, ex), 1)]
    steps.append(("All the expressions are equal", S(ex[0])))
    if values:
        sub = {sp.Symbol(k): R(v) for k, v in values.items()}
        vals = [e.subs(sub) for e in es]
        assert len(set(vals)) == 1
        steps.append((f"Put in {', '.join(f'{k} = {_num(R(v))}' for k, v in values.items())}", f"{_num(vals[0])} sq. units"))
    return steps


def park_tiled_area():
    """Tiny park: two g x g squares, path w wide; gap between the squares is read from the figure as 2w."""
    g, w = sp.symbols("g w")
    length = w + g + 2 * w + g + w
    breadth = w + g + w
    tiled = sp.expand(length * breadth - 2 * g**2)
    by_strips = sp.expand(2 * w * length + 4 * w * g)
    assert tiled == by_strips == sp.expand(8 * w * (w + g))
    alt = sp.expand((3 * w + 2 * g) * (2 * w + g) - 2 * g**2)
    return [("Length = w + g + 2w + g + w, breadth = w + g + w", f"{S(sp.expand(length))} by {S(sp.expand(breadth))}"),
            ("Whole plot minus the two green squares", f"({S(sp.expand(length))})({S(sp.expand(breadth))}) - 2g^2 = {S(tiled)}"),
            ("Second method: top and bottom strips, plus the middle band beside the squares", f"2w({S(sp.expand(length))}) + 4wg = {S(by_strips)}"),
            ("Both methods agree", f"{S(tiled)} = 8w(w + g)"),
            ("Reading of the figure", "the gap between the two squares looks twice the side margin (2w); this is read off the picture, not stated in the text"),
            ("If the gap were w instead", f"the answer would be {S(alt)}, but the NCERT key uses 2w")]


def calendar_diagonals(days=28, first_col=6):
    """Every 2 x 2 block of a calendar: the diagonal products differ by 7.  February here starts on a Saturday (col 6)."""
    a = sp.Symbol("a")
    sym = sp.expand((a + 1) * (a + 7) - a * (a + 8))
    assert sym == 7
    blocks = []
    for t in range(1, days + 1):
        col = (t - 1 + first_col) % 7
        if col <= 5 and t + 8 <= days:
            blocks.append((t, t + 1, t + 7, t + 8))
    assert blocks
    for t, u, v, w in blocks:
        assert u * v - t * w == 7
    t, u, v, w = next(bl for bl in blocks if bl[0] == 4)      # the block 4, 5 / 11, 12 shown in the book
    return [("Label a 2 x 2 block", "a, a + 1 on top; a + 7, a + 8 below"),
            ("Diagonal products", "a(a + 8) = a^2 + 8a  and  (a + 1)(a + 7) = a^2 + 8a + 7"),
            ("Difference", f"(a + 1)(a + 7) - a(a + 8) = {sym}"),
            (f"Example block {t}, {u} / {v}, {w}", f"{t}*{w} = {t * w},  {u}*{v} = {u * v},  difference = {u * v - t * w}"),
            (f"All {len(blocks)} blocks of this {days}-day February calendar", "difference is 7 every time")]


def remainder_arithmetic(r1, r2, m):
    """Numbers m*x + r1 and m*y + r2: remainders of their sum, difference and product."""
    x, y = sp.symbols("x y")
    n1, n2 = m * x + r1, m * y + r2
    for A in range(0, 40):
        for B in range(0, 40):
            p, q = m * A + r1, m * B + r2
            assert (p + q) % m == (r1 + r2) % m and (q - p) % m == (r2 - r1) % m
            assert (p * q) % m == (r1 * r2) % m and (p - q) % m == (r1 - r2) % m
    s_, d1, d2, pr = sp.expand(n1 + n2), sp.expand(n2 - n1), sp.expand(n1 - n2), sp.expand(n1 * n2)
    return [(f"n1 = {S(n1)}, n2 = {S(n2)}", "x, y whole numbers"),
            ("Sum", f"{S(s_)}: remainder {(r1 + r2) % m}"),
            ("Difference n2 - n1", f"{S(d1)}: remainder {(r2 - r1) % m}"),
            ("Difference n1 - n2", f"{S(d2)}: remainder {(r1 - r2) % m}"),
            ("Product", f"{S(pr)} = {m}({S(sp.expand((pr - r1 * r2) / m))}) + {r1 * r2}: remainder {(r1 * r2) % m}"),
            ("Checked on 1600 pairs of numbers", "remainders match")]


def consecutive_square_minus_product():
    n = sp.Symbol("n")
    res = sp.expand(n**2 - (n - 1) * (n + 1))
    assert res == 1
    ex = [(3, 4, 5), (7, 8, 9), (20, 21, 22), (-3, -2, -1)]
    for a, b, c in ex:
        assert b * b - a * c == 1
    return [("Examples: square the middle, subtract product of the other two", "; ".join(f"{_p(b)}^2 - {_p(a)}*{_p(c)} = {b * b} - {a * c} = {b * b - a * c}" for a, b, c in ex)),
            ("Pattern: the result is always 1", "write the numbers as n - 1, n, n + 1"),
            ("As an equation", f"n^2 - (n - 1)(n + 1) = 1"),
            ("Expand (n - 1)(n + 1)", S(sp.expand((n - 1) * (n + 1)))),
            ("Left side", f"n^2 - ({S(sp.expand((n - 1) * (n + 1)))}) = {res}, so it is an identity")]


def half_square_proof():
    a, b = sp.symbols("a b")
    lhs = sp.expand((a + b) * (a + b) / 2)
    assert lhs == sp.expand((a + b) ** 2 / 2)
    return [("Add two numbers", "a + b"),
            ("Multiply by half of the sum", "(a + b) x (1/2)(a + b)"),
            ("Simplify", f"(1/2)(a + b)^2 = {S(lhs)}"),
            ("This is half of the square of the sum", "True for every a and b"),
            ("Example a = 3, b = 7", f"10 x 5 = {10 * 5} and 10^2/2 = {R(10 ** 2, 2)}")]


def larger_product(p1, p2):
    """Compare m*n products with the same sum without multiplying: m*n = c^2 - d^2, c = midpoint, d = half-gap."""
    out = []
    data = []
    for m, n in (p1, p2):
        c, d = R(m + n, 2), R(abs(n - m), 2)
        assert c * c - d * d == m * n
        data.append((m, n, c, d))
        out.append((f"{m} x {n} = c^2 - d^2", f"c = {_num(c)}, d = {_num(d)}"))
    (m1, n1, c1, d1), (m2, n2, c2, d2) = data
    assert c1 == c2
    big = (m1, n1) if d1 < d2 else (m2, n2)
    assert big[0] * big[1] == max(m1 * n1, m2 * n2)
    out.append(("Same c, so the product with the smaller d is larger", f"{big[0]} x {big[1]} is larger"))
    out.append(("Check by multiplying", f"{m1}*{n1} = {m1 * n1},  {m2}*{n2} = {m2 * n2}"))
    return out


def check_statements():
    """Figure it Out 5: which of the four statements are true?"""
    k, q, n, m = sp.symbols("k q n m")
    e1 = sp.expand((k + 1) * (k + 2) - (k + 3))
    e2 = sp.expand((2 * q + 1) * (2 * q - 3))
    e4 = sp.expand((6 * n + 2) ** 2 - (4 * n + 3) ** 2)
    assert not all((i + 1) * (i + 2) - (i + 3) == 2 for i in range(1, 11)) and (2 + 1) * (2 + 2) - (2 + 3) == 7
    assert all(((2 * i + 1) * (2 * i - 3)) % 4 != 0 for i in range(-50, 51))
    assert all(((2 * i) ** 2) % 4 == 0 and ((2 * i + 1) ** 2) % 8 == 1 for i in range(0, 500))
    assert sp.expand((2 * m + 1) ** 2 - 8 * (m * (m + 1) / 2) - 1) == 0
    assert not any(math.isqrt(20 * i * i) ** 2 == 20 * i * i for i in range(1, 1000))
    return [("(i) (k + 1)(k + 2) - (k + 3)", f"= {S(e1)}, not always 2 (k = 2 gives 7)  ->  False"),
            ("(ii) (2q + 1)(2q - 3)", f"= {S(e2)} = 4(q^2 - q) - 3, always 3 less than a multiple of 4 (odd)  ->  False"),
            ("(iii) even number 2m: square", "4m^2, a multiple of 4"),
            ("(iii) odd number 2m + 1: square", f"{S(sp.expand((2 * m + 1) ** 2))} = 8 x [m(m + 1)/2] + 1 and m(m + 1)/2 is a whole number  ->  True"),
            ("(iv) (6n + 2)^2 - (4n + 3)^2", f"= {S(e4)}; '5 less than a square' would need 20n^2 to be a square"),
            ("20n^2 is a perfect square for no n from 1 to 999", "(iv)  ->  False  (n = 1: 20 is not a square)"),
            ("Result", "(i) False, (ii) False, (iii) True, (iv) False")]


def identify_expressions(kind):
    """Figure it Out 3: pick the expressions that match the statement (tested on many whole numbers)."""
    if kind == "square+2":
        opts = ["2+s", "(s+2)^2", "s^2+2", "s^2+4", "2*s^2", "2^2*s"]
        var = sp.Symbol("s")
        good = [o for o in opts if all(math.isqrt(int(P(o).subs(var, i)) - 2) ** 2 == int(P(o).subs(var, i)) - 2 for i in range(1, 40)
                                       if int(P(o).subs(var, i)) >= 2)]
        assert good == ["s^2+2"]
        return [("Test each option for s = 1, 2, 3, ...: is (option - 2) a perfect square?", ""),
                ("Options that pass", ", ".join(good)),
                ("Why", "s^2 + 2 is 2 more than the square s^2"),
                ("Note", "if 's' itself were the square number then 2 + s would also fit; the NCERT key reads s as the number being squared")]
    opts = ["m^2+1", "m^2+(m+1)^2", "m^2+(m-1)^2", "(m+(m+1))^2", "(2*m)^2+(2*m+1)^2"]
    var = sp.Symbol("m")

    def sum_of_consecutive_squares(val):
        t = 2 * val - 1
        if t < 0:
            return False
        r = math.isqrt(t)
        return r * r == t and (r - 1) % 2 == 0

    good = [o for o in opts if all(sum_of_consecutive_squares(int(P(o).subs(var, i))) for i in range(1, 60))]
    assert good == ["m^2+(m+1)^2", "m^2+(m-1)^2", "(2*m)^2+(2*m+1)^2"]
    return [("Test: is each value u^2 + (u + 1)^2 for some whole number u? (m = 1 to 59)", "option m^2 + n^2 has two unrelated letters, (m + n)^2 is a square of a sum"),
            ("Options that pass", ", ".join(o.replace("*", "") for o in good)),
            ("Why", "m, m + 1  |  m - 1, m  |  2m, 2m + 1 are each two consecutive numbers"),
            ("Note", "the NCERT key lists only m^2 + (m + 1)^2; the other two also describe consecutive numbers")]


# ---------------------------------------------------------------------------------------
# Registrations: Class 8, Part I Chapter 6
# ---------------------------------------------------------------------------------------
_T_P1 = "distributive-law"
_EXP, _IDN, _LIN, _PAT, _PUZ = "polynomials", "identities", "linear-equations", "patterns", "number-puzzles"


def _c8(topic, qid, question, answer, tags, fn, *args, **kwargs):
    alg_register(8, topic, f"[{qid}] {question}", answer, tags=tags, args=args, kwargs=kwargs)(fn)


def _x(*factor_lists, method="auto"):
    """items for for_each(expand_product, ...): one tuple per product."""
    return [(list(fl), method) for fl in factor_lists]


# ---- 6.1 ----
_c8(_T_P1, "P1 6.1-1", "23 x 27: by how much does the product increase when (i) the first number is increased by 1, (ii) the second by 1, (iii) both by 1?",
    "(i) +27 (ii) +23 (iii) +51, which is a + b + 1", (_EXP, _IDN),
    for_each, product_increase, [(23, 27, 1, 0), (23, 27, 0, 1), (23, 27, 1, 1)])
_c8(_T_P1, "P1 6.1-2", "Expand (a + 1)(b + 1) by first treating (b + 1) as a single term. What if (a + 1) is taken first?",
    "ab + a + b + 1 either way", (_EXP,), expand_order_check, "a+1", "b+1")
_c8(_T_P1, "P1 6.1-3", "(a + 1)(b - 1): will the product always increase? Find 3 examples where it decreases.",
    "change = -a + b - 1, so it decreases when b <= a, e.g. (a, b) = (10, 3), (7, 7), (5, 2)", (_EXP, _PAT), increase_sign_cases)
_c8(_T_P1, "P1 6.1-4", "Check the increase formulas for negative integers: a = -5, b = 8 and a = -4, b = -5 (both numbers up by 1; one up by 1 and one down by 1).",
    "up 1 and up 1: a + b + 1 gives 4 and -8; up 1 and down 1: b - a - 1 gives 12 and -2; the formulas hold for negatives", (_EXP, _IDN),
    for_each, product_increase, [(-5, 8, 1, 1), (-5, 8, 1, -1), (-4, -5, 1, 1), (-4, -5, 1, -1)])
_c8(_T_P1, "P1 6.1-5", "Use Identity 1 to find how the product changes when (i) one number is decreased by 2 and the other increased by 3; (ii) both numbers are decreased, one by 3 and the other by 4. Verify with 23 x 27.",
    "(i) 3a - 2b - 6 (ii) -4a - 3b + 12", (_EXP, _IDN),
    for_each, product_increase, [(23, 27, -2, 3), (23, 27, -3, -4)])
_c8(_T_P1, "P1 6.1-6", "Expand (i) (a + u)(b - v), (ii) (a - u)(b + v), (iii) (a - u)(b - v).",
    "(i) ab - av + ub - uv (ii) ab + av - ub - uv (iii) ab - av - ub + uv", (_EXP, _IDN),
    for_each, expand_product, _x(["a+u", "b-v"], ["a-u", "b+v"], ["a-u", "b-v"]))
_c8(_T_P1, "P1 Ex 1", "Expand (3a/2)(a - b + 1/5).",
    "3a^2/2 - 3ab/2 + 3a/10", (_EXP,), expand_product, ["3*a/2", "a-b+1/5"])
_c8(_T_P1, "P1 Ex 2", "Expand (a + b)(a + b).",
    "a^2 + 2ab + b^2", (_EXP, _IDN), expand_product, ["a+b", "a+b"], "both")
_c8(_T_P1, "P1 Ex 3", "Expand (a + b)(a^2 + 2ab + b^2).",
    "a^3 + 3a^2b + 3ab^2 + b^3", (_EXP, _IDN), expand_product, ["a+b", "a^2+2*a*b+b^2"])
_c8(_T_P1, "P1 FIO1-Q1", "In the multiplication grid, the middle number of a 3 x 3 frame is pq. Write the expressions for the other numbers.",
    "(p-1)(q-1), (p-1)q, (p-1)(q+1) / p(q-1), pq, p(q+1) / (p+1)(q-1), (p+1)q, (p+1)(q+1)", (_EXP, _PAT), product_frame)
_c8(_T_P1, "P1 FIO1-Q2", "Expand (i) (3 + u)(v - 3) (ii) (2/3)(15 + 6a) (iii) (10a + b)(10c + d) (iv) (3 - x)(x - 6) (v) (-5a + b)(c + d) (vi) (5 + z)(y + 9).",
    "(i) uv - 3u + 3v - 9 (ii) 4a + 10 (iii) 100ac + 10ad + 10bc + bd (iv) -x^2 + 9x - 18 (v) -5ac - 5ad + bc + bd (vi) yz + 5y + 9z + 45", (_EXP,),
    for_each, expand_product, _x(["3+u", "v-3"], ["2/3", "15+6*a"], ["10*a+b", "10*c+d"], ["3-x", "x-6"], ["-5*a+b", "c+d"], ["5+z", "y+9"]))
_c8(_T_P1, "P1 FIO1-Q3", "Find 3 examples where the product of two numbers stays the same when one is increased by 2 and the other decreased by 4.",
    "(a + 2)(b - 4) = ab when b = 2a + 4, e.g. (a, b) = (1, 6), (2, 8), (3, 10)", (_EXP, _PAT), same_product_examples, 2, 4)
_c8(_T_P1, "P1 FIO1-Q4", "Expand (i) (a + ab - 3b^2)(4 + b), (ii) (4y + 7)(y + 11z - 3).",
    "(i) 4a + 5ab + ab^2 - 12b^2 - 3b^3 (ii) 4y^2 + 44yz + 77z - 5y - 21", (_EXP,),
    for_each, expand_product, _x(["a+a*b-3*b^2", "4+b"], ["4*y+7", "y+11*z-3"]))
_c8(_T_P1, "P1 FIO1-Q5", "Expand (a - b)(a + b), (a - b)(a^2 + ab + b^2), (a - b)(a^3 + a^2b + ab^2 + b^3). What is the next identity in the pattern?",
    "a^2 - b^2, a^3 - b^3, a^4 - b^4; next: (a - b)(a^4 + a^3b + a^2b^2 + ab^3 + b^4) = a^5 - b^5", (_EXP, _IDN, _PAT), difference_power_chain)
_c8(_T_P1, "P1 6.1-7", "Describe a general rule to multiply a number of any size by 11 and write the product in one line.",
    "add each digit to its right-hand neighbour: dcba x 11 = d, (c + d), (b + c), (a + b), a, then carry", (_PUZ, _EXP),
    multiply_by_pow10_plus1_rule, 1)
_c8(_T_P1, "P1 6.1-8", "Evaluate (i) 94 x 11 (ii) 495 x 11 (iii) 3279 x 11 (iv) 4791256 x 11.",
    "(i) 1034 (ii) 5445 (iii) 36069 (iv) 52703816", (_PUZ,),
    for_each, fast_multiply, [(94, 11), (495, 11), (3279, 11), (4791256, 11)])
_c8(_T_P1, "P1 6.1-9", "Multiply 3874 by 101 in one line.", "391274", (_PUZ,), fast_multiply, 3874, 101)
_c8(_T_P1, "P1 6.1-10", "General rule to multiply by 101; extend it to 1001, 10001.",
    "x 101: d, c, (b + d), (a + c), b, a;  x 1001: d, c, b, (a + d), c, b, a;  x 10001: d, c, b, a, d, c, b, a (carry as usual)", (_PUZ, _EXP),
    for_each, multiply_by_pow10_plus1_rule, [2, 3, 4])
_c8(_T_P1, "P1 6.1-11", "Find (i) 89 x 101 (ii) 949 x 101 (iii) 265831 x 1001 (iv) 1111 x 1001 (v) 9734 x 99 (vi) 23478 x 999.",
    "(i) 8989 (ii) 95849 (iii) 266096831 (iv) 1112111 (v) 963666 (vi) 23454522", (_PUZ,),
    for_each, fast_multiply, [(89, 101), (949, 101), (265831, 1001), (1111, 1001), (9734, 99), (23478, 999)])

# ---- 6.2 ----
_c8(_T_P1, "P1 6.2-1", "Area of a square of sidelength 65 using a square of 60, a square of 5 and two 60 x 5 rectangles.",
    "4225 sq. units", (_IDN,), square_of_sum_geometry, 65, 60, 5)
_c8(_T_P1, "P1 6.2-2", "What if 65^2 is written as (30 + 35)^2 or (52 + 13)^2? Check the area.",
    "4225 both ways", (_IDN,), for_each, square_by_identity, [(65, 30), (65, 52)])
_c8(_T_P1, "P1 6.2-3", "If a and b are integers, is (a + b)^2 always greater than a^2 + b^2? If not, when is it greater?",
    "(a + b)^2 - (a^2 + b^2) = 2ab: greater when ab > 0, equal when ab = 0, smaller when ab < 0", (_IDN,), compare_with_squares, 10, 2)
_c8(_T_P1, "P1 6.2-4", "Use Identity 1A to find 104^2 and 37^2.", "(i) 10816 (ii) 1369", (_IDN,), for_each, square_by_identity, [(104, 100), (37, 30)])
_c8(_T_P1, "P1 6.2-5", "Use Identity 1A to write the expressions for (i) (m + 3)^2 (ii) (6 + p)^2.",
    "(i) m^2 + 6m + 9 (ii) p^2 + 12p + 36", (_IDN,), for_each, expand_product, _x(["m+3", "m+3"], ["6+p", "6+p"]))
_c8(_T_P1, "P1 6.2-6", "Expand (6x + 5)^2 using the distributive property and using the identity.",
    "36x^2 + 60x + 25", (_IDN,), expand_product, ["6*x+5", "6*x+5"], "both")
_c8(_T_P1, "P1 6.2-7", "Expand (3j + 2k)^2 using both the identity and the distributive property.",
    "9j^2 + 12jk + 4k^2", (_IDN,), expand_product, ["3*j+2*k", "3*j+2*k"], "both")
_c8(_T_P1, "P1 6.2-8", "Find the general expansion of (a - b)^2 using geometry, as was done for 55^2.",
    "a^2 - 2ab + b^2 (for 55^2 = (60 - 5)^2: 3025)", (_IDN,), geometric_square_of_difference, 60, 5)
_c8(_T_P1, "P1 6.2-9", "Use the identity (a - b)^2 to find (a) 99^2 and (b) 58^2.", "(a) 9801 (b) 3364", (_IDN,),
    for_each, square_by_identity, [(99, 100), (58, 60)])
_c8(_T_P1, "P1 6.2-10", "Expand using both Identity 1B and the distributive property: (i) (b - 6)^2 (ii) (-2a + 3)^2 (iii) (7y - 3/(4z))^2.",
    "(i) b^2 - 12b + 36 (ii) 4a^2 - 12a + 9 (iii) 49y^2 - 21y/(2z) + 9/(16z^2)", (_IDN,),
    for_each, expand_product, _x(["b-6", "b-6"], ["-2*a+3", "-2*a+3"], ["7*y-3/(4*z)", "7*y-3/(4*z)"], method="both"))
_c8(_T_P1, "P1 6.2-11", "Pattern 1: 2(2^2 + 1^2) = 3^2 + 1^2, 2(3^2 + 1^2) = 4^2 + 2^2, ... Explain it with algebra.",
    "2(a^2 + b^2) = (a + b)^2 + (a - b)^2; both sides expand to 2a^2 + 2b^2", (_IDN, _PAT), pattern_identity, "1")
_c8(_T_P1, "P1 6.2-12", "Pattern 2: 9 x 9 - 1 x 1 = 10 x 8, 8 x 8 - 6 x 6 = 14 x 2, ... Is a^2 - b^2 = (a + b)(a - b) a true identity?",
    "a^2 - b^2 = (a + b)(a - b); both sides expand to a^2 - b^2", (_IDN, _PAT), pattern_identity, "2")
_c8(_T_P1, "P1 6.2-13", "Use Identity 1C to calculate 98 x 102 and 45 x 55.", "(i) 9996 (ii) 2475", (_IDN,), for_each, product_by_1C, [(98, 102), (45, 55)])
_c8(_T_P1, "P1 6.2-14", "Show (a + b)(a - b) = a^2 - b^2 geometrically.",
    "L-shape of area a^2 - b^2 rearranges into a rectangle (a + b) by (a - b)", (_IDN,), geometric_difference_of_squares)
_c8(_T_P1, "P1 6.2-15", "Why is a^2 = (a + b)(a - b) + b^2 true?", "(a + b)(a - b) + b^2 = a^2 - b^2 + b^2 = a^2", (_IDN,), sridhara_identity_proof)
_c8(_T_P1, "P1 6.2-16", "Sridharacharya's method: find 31^2 (a = 31, b = 1) and 197^2 (a = 197, b = 3).", "(i) 961 (ii) 38809", (_IDN,),
    for_each, sridhara_square, [(31, 1), (197, 3)])
_c8(_T_P1, "P1 FIO2-Q1", "Which is greater: (a - b)^2 or (b - a)^2?", "equal, (a - b)^2 = (b - a)^2", (_IDN,), abs_square_equal)
_c8(_T_P1, "P1 FIO2-Q2", "Express 100 as the difference of two squares.", "100 = 26^2 - 24^2 (also 10^2 - 0^2)", (_IDN,), difference_of_squares_100)
_c8(_T_P1, "P1 FIO2-Q3", "Find 406^2, 72^2, 145^2, 1097^2 and 124^2 using the identities.",
    "(i) 164836 (ii) 5184 (iii) 21025 (iv) 1203409 (v) 15376", (_IDN,),
    for_each, square_by_identity, [(406, 400), (72, 70), (145, 150), (1097, 1100), (124, 120)])
_c8(_T_P1, "P1 FIO2-Q4", "Do Patterns 1 and 2 hold only for counting numbers? Negative integers? Fractions?",
    "they hold for all numbers: both are identities (checked on negatives and fractions)", (_IDN,), patterns_hold_for_all_numbers)

# ---- 6.3 Mind the mistake ----
_MM_ANS = {1: "mistake; correct: 15p^2 - 6pq", 2: "mistake; correct: 5x + 10", 3: "mistake; correct: 3y + 4",
           4: "mistake; correct: 25m^2 + 60mn + 36n^2", 5: "correct", 6: "mistake; correct: 18abc", 7: "correct",
           8: "mistake; correct: 5w^2 + 6w (cannot be simplified)", 9: "mistake; correct: 5a^3 + 6a^2b + 6ab^2",
           10: "correct", 11: "mistake; correct: ab + 4a + 2b + 8", 12: "correct (factorised form)"}
for _k in range(1, 13):
    _o, _c, _w = _MISTAKES[_k]
    _c8(_T_P1, f"P1 6.3-{_k}", f"Is this simplification right? {_pretty(_o)} = {_pretty(_c)}  If not, explain and correct it.",
        _MM_ANS[_k], (_EXP,), mind_the_mistake, _k)

# ---- 6.4 ----
_c8(_T_P1, "P1 6.4-1", "Circle pattern (Steps 1, 2, 3 ...): how many circles in Step 10? Write an expression for Step k. Do the four counting methods agree? How many in Step 15?",
    "k^2 + 2k; Step 10: 120; Step 15: 255", (_PAT, _EXP), pattern_count,
    [("m1", "(k+1)^2-1"), ("m2", "k^2+2*k"), ("m3", "k*(k+1)+k"), ("m4", "k*(k+2)")], [3, 8, 15, 24], [10, 15], "k",
    "Steps 1 to 3 counted from the picture; Step 4 is the book's 4 x 6 arrangement")
_c8(_T_P1, "P1 6.4-2", "Square-tile frames: how many tiles in Steps 1, 2, 3, in Step 4, Step 10, and in Step n?",
    "8, 12, 16; Step 4: 20; Step 10: 44; Step n: (n + 2)^2 - n^2 = 4n + 4", (_PAT, _EXP), pattern_count,
    [("m1", "(n+2)^2-n^2"), ("m2", "4*n+4"), ("m3", "4*(n+1)")], [8, 12, 16], [4, 10], "n",
    "counts for Steps 1 to 3 read from the picture; (n + 2)^2 - n^2 is the outer square minus the empty inner square")
_c8(_T_P1, "P1 6.4-3", "Tadang and Yusuf: expand (m + n)^2 - 4mn and (n - m)^2 and check they are equal.",
    "(m + n)^2 - 4mn = (n - m)^2 = m^2 - 2mn + n^2", (_IDN,), equal_area_expressions, ["(m+n)^2-4*m*n", "(n-m)^2"])
_c8(_T_P1, "P1 6.4-4", "Anusha, Vaishnavi and Aditya: verify x^2 - xy, x(x + 2y) - 3xy and x(x - y) are equivalent. Find the area for x = 8, y = 3.",
    "all equal x^2 - xy; area 40 sq. units", (_IDN,), equal_area_expressions, ["x^2-x*y", "x*(x+2*y)-3*x*y", "x*(x-y)"], {"x": 8, "y": 3})
_c8(_T_P1, "P1 6.4-5", "Dashed region of the L-shaped figure (p = 6, r = 3.5, s = 9): write an expression two ways and find the area.",
    "ps - pr - rs + r^2 = (s - r)(p - r); 13.75 sq. units", (_IDN,), equal_area_expressions,
    ["p*s-p*r-s*r+r^2", "(s-r)*(p-r)"], {"p": 6, "r": R(7, 2), "s": 9})
_c8(_T_P1, "P1 FIO3-Q1", "Compute using the suggested identity: (i) 46^2 [1A] (ii) 397 x 403 [1C] (iii) 91^2 [1B] (iv) 43 x 45 [1C].",
    "(i) 2116 (ii) 159991 (iii) 8281 (iv) 1935", (_IDN,), run_mixed,
    [(square_by_identity, (46, 40)), (product_by_1C, (397, 403)), (square_by_identity, (91, 100)), (product_by_1C, (43, 45))])
_c8(_T_P1, "P1 FIO3-Q2", "Find: (i) (p - 1)(p + 11) (ii) (3a - 9b)(3a + 9b) (iii) -(2y + 5)(3y + 4) (iv) (6x + 5y)^2 (v) (2x - 1/2)^2 (vi) (7p)(3r)(p + 2).",
    "(i) p^2 + 10p - 11 (ii) 9a^2 - 81b^2 (iii) -6y^2 - 23y - 20 (iv) 36x^2 + 60xy + 25y^2 (v) 4x^2 - 2x + 1/4 (vi) 21p^2r + 42pr", (_EXP, _IDN),
    for_each, expand_product, _x(["p-1", "p+11"], ["3*a-9*b", "3*a+9*b"], ["-1", "2*y+5", "3*y+4"], ["6*x+5*y", "6*x+5*y"], ["2*x-1/2", "2*x-1/2"], ["7*p", "3*r", "p+2"]))
_c8(_T_P1, "P1 FIO3-Q3a", "Two more than a square number: choose the expression(s) from 2 + s, (s + 2)^2, s^2 + 2, s^2 + 4, 2s^2, 2^2 s.",
    "s^2 + 2", (_EXP,), identify_expressions, "square+2")
_c8(_T_P1, "P1 FIO3-Q3b", "Sum of the squares of two consecutive numbers: choose from m^2 + n^2, (m + n)^2, m^2 + 1, m^2 + (m + 1)^2, m^2 + (m - 1)^2, (m + (m + 1))^2, (2m)^2 + (2m + 1)^2.",
    "m^2 + (m + 1)^2, m^2 + (m - 1)^2 and (2m)^2 + (2m + 1)^2 all work (NCERT key lists only the first)", (_EXP,), identify_expressions, "consec")
_c8(_T_P1, "P1 FIO3-Q4", "In any 2 by 2 square of a calendar, find the products along each diagonal. What do you observe? Explain why.",
    "the diagonal products differ by 7: (a + 1)(a + 7) - a(a + 8) = 7", (_EXP, _PAT), calendar_diagonals)
_c8(_T_P1, "P1 FIO3-Q5", "True or false? (i) (k + 1)(k + 2) - (k + 3) is always 2 (ii) (2q + 1)(2q - 3) is a multiple of 4 (iii) squares of even numbers are multiples of 4 and squares of odd numbers are 1 more than multiples of 8 (iv) (6n + 2)^2 - (4n + 3)^2 is 5 less than a square number.",
    "(i) False (ii) False (iii) True (iv) False", (_EXP, _PAT), check_statements)
_c8(_T_P1, "P1 FIO3-Q6", "A number leaves remainder 3 when divided by 7, another leaves 5. What is the remainder when their sum, difference and product are divided by 7?",
    "sum: 1; difference: 2 (second minus first; 5 if first minus second); product: 1", (_EXP,), remainder_arithmetic, 3, 5, 7)
_c8(_T_P1, "P1 FIO3-Q7", "Square the middle of three consecutive numbers and subtract the product of the other two. What pattern? Write it as an identity and check.",
    "always 1: n^2 - (n - 1)(n + 1) = 1", (_IDN, _PAT), consecutive_square_minus_product)
_c8(_T_P1, "P1 FIO3-Q8", "Add two numbers and multiply by half of the sum. Prove the result is half of the square of the sum.",
    "(a + b) x (1/2)(a + b) = (1/2)(a + b)^2", (_IDN,), half_square_proof)
_c8(_T_P1, "P1 FIO3-Q9", "Which is larger, without fully computing? (i) 14 x 26 or 16 x 24 (ii) 25 x 75 or 26 x 74.",
    "(i) 16 x 24 (ii) 26 x 74", (_IDN,), for_each, larger_product, [((14, 26), (16, 24)), ((25, 75), (26, 74))])
_c8(_T_P1, "P1 FIO3-Q10", "Park in Dhauli: two g^2 sq. ft. plots, path w ft wide. Write an expression for the area to be tiled.",
    "8w(w + g) = 8w^2 + 8gw sq. ft. (gap between squares read from the figure as 2w)", (_EXP,), park_tiled_area)
_c8(_T_P1, "P1 FIO3-Q11a", "Yellow pattern (Steps 1, 2, 3): next figure, units in Step 10, expression for Step y.",
    "(y + 2)^2 as in the NCERT key; Step 10: 144 (the printed Step 3 picture seems to have 27 cells, not 25)", (_PAT,), pattern_count,
    [("m1", "(y+2)^2")], [9, 16], [10], "y",
    "counts for Steps 1 and 2 are from the picture; I count 27 cells in the printed Step 3 where (y + 2)^2 gives 25, so check the drawing in the book")
_c8(_T_P1, "P1 FIO3-Q11b", "Blue pattern (Steps 1, 2, 3): next figure, units in Step 10, expression for Step y.",
    "(y + 1)^2 + y = y^2 + 3y + 1; Step 4: 29; Step 10: 131", (_PAT,), pattern_count,
    [("m1", "(y+1)^2+y"), ("m2", "y^2+3*y+1")], [5, 11, 19], [4, 10], "y", "counts for Steps 1 to 3 read from the picture")


# ========================================================================================
# CLASS 8  |  Ganita Prakash Part II, Chapter 6  "Algebra Play"
# ========================================================================================
# ---- 6.2 Think of a number ----
_WORDS = {"*": "Multiply by", "+": "Add", "-": "Subtract", "/": "Divide by"}


def _trick_step(tok, cur, x):
    """One step of a 'think of a number' trick: '*2', '+4', '-3', '/2', '+x' (add the original), '-2x'."""
    m = _re.fullmatch(r"([+-])(\d*)x", tok)
    if m:
        k = int(m.group(2) or 1)
        sign = 1 if m.group(1) == "+" else -1
        word = ("Add" if sign > 0 else "Subtract") + (" the original number" if k == 1 else f" {k} times the original number")
        return cur + sign * k * x, word
    m = _re.fullmatch(r"([*+/-])(\d+)", tok)
    assert m, tok
    op, k = m.group(1), int(m.group(2))
    new = {"*": cur * k, "+": cur + k, "-": cur - k, "/": cur / k}[op]
    return new, f"{_WORDS[op]} {k}"


def think_of_number(steps, sample=7):
    """Follow a 'think of a number' trick with a letter.  steps like ['*2', '+4', '/2', '-x']."""
    x = sp.Symbol("x")
    cur, out = x, [("Think of a number", "x")]
    num = R(sample)
    for tok in steps:
        cur, word = _trick_step(tok, cur, x)
        num, _ = _trick_step(tok, num, R(sample))
        out.append((word, S(sp.expand(cur))))
    final = sp.expand(cur)
    for v in _rand_assignments([x], 40, nonzero=False):
        assert final.subs(v) == (final.subs(x, 1) if not final.has(x) else final.subs(v))
    constant = not final.has(x)
    # independent replay with exact numbers
    for start in [R(n, d) for n in range(-12, 13) for d in (1, 2, 3)]:
        val = start
        for tok in steps:
            val, _ = _trick_step(tok, val, start)
        assert val == final.subs(x, start)
    out.append((f"Start with {sample}", f"the steps give {_num(num)}"))
    out.append(("Result", f"always {_num(final)}, whatever number is chosen" if constant else f"{S(final)}: depends on the starting number"))
    return out


def trick_for_target(t):
    """Change 'double, add four, halve, subtract the original' so the answer is t: add 2t instead of 4."""
    steps = ["*2", f"+{2 * t}", "/2", "-x"]
    out = think_of_number(steps)
    assert sp.expand(sp.Symbol("x") * 0 + t) == t and out[-1][1].startswith(f"always {t}")
    out.append(("Rule", f"double, add {2 * t}, halve, subtract the original gives {t}; in general add 2t to get t"))
    return out


# ---- date trick ----
_MONTH_DAYS = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def date_trick_decode(answer, ops=("*5", "+6", "*4", "+9", "*5")):
    """Month M: apply ops, then add the day D.  Recover (M, D) from the answer."""
    M = sp.Symbol("M")
    cur, chain = M, []
    for tok in ops:
        cur, word = _trick_step(tok, cur, M)
        chain.append(f"{word.lower()}: {S(sp.expand(cur))}")
    expr = sp.expand(cur)
    K, C = int(expr.coeff(M, 1)), int(expr.coeff(M, 0))
    sols = [(m, d) for m in range(1, 13) for d in range(1, 32) if K * m + C + d == answer]
    assert len(sols) == 1, "the answer must decode to exactly one date"
    m, d = sols[0]
    assert d <= _MONTH_DAYS[m - 1]
    leap = " (only in a leap year)" if (m, d) == (2, 29) else ""
    rest = answer - C
    return [("Apply the steps to the month M", "; ".join(chain)),
            ("Add the day D", f"answer = {K}M + D + {C}"),
            (f"Answer {answer}: subtract {C}", f"{K}M + D = {rest}"),
            ("D is at most 31, so the last two digits are D and the rest is M", f"M = {m}, D = {d}"),
            ("Date", f"{d} {_MONTHS[m - 1]}{leap}  ({d:02d}/{m:02d})"),
            ("Check by running the trick forwards", f"{m}: " + " -> ".join(str(v) for v in _forward(ops, m)) + f", + day {d} = {_forward(ops, m)[-1] + d}")]


def _forward(ops, m):
    vals, v = [m], R(m)
    for tok in ops:
        v, _ = _trick_step(tok, v, R(m))
        vals.append(int(v))
    return vals


def date_trick_design(ops, sample):
    """A changed trick: show which number to subtract and decode a sample."""
    m, d = sample
    ans = _forward(ops, m)[-1] + d
    M = sp.Symbol("M")
    cur = M
    for tok in ops:
        cur, _ = _trick_step(tok, cur, M)
    expr = sp.expand(cur)
    K, C = int(expr.coeff(M, 1)), int(expr.coeff(M, 0))
    steps = [("Steps", ", ".join(ops) + ", then add the day"),
             ("Algebra", f"answer = {K}M + {C} + D"),
             ("So subtract", f"{C} from the answer (not 165)"),
             (f"Sample date {d}/{m}", f"answer = {ans}")]
    steps += date_trick_decode(ans, ops)[2:]
    assert K >= 32
    return steps


# ---- 6.3 Number pyramids ----
def _build_rows(bottom):
    rows = [list(bottom)]
    while len(rows[-1]) > 1:
        r = rows[-1]
        rows.append([r[i] + r[i + 1] for i in range(len(r) - 1)])
    return rows


def pyramid_fill(bottom):
    """Fill a pyramid where each number is the sum of the two directly below it."""
    rows = _build_rows(bottom)
    n = len(bottom)
    assert rows[-1][0] == sum(math.comb(n - 1, i) * bottom[i] for i in range(n))
    steps = [("Bottom row", " ".join(map(str, rows[0])))]
    for k, r in enumerate(rows[1:], 2):
        below = rows[k - 2]
        steps.append((f"Row {k} from the bottom", ";  ".join(f"{below[i]} + {below[i + 1]} = {r[i]}" for i in range(len(r)))))
    steps.append(("Top number", str(rows[-1][0])))
    return steps


def pyramid_solve(grid):
    """grid: rows from the top; None marks an empty box.  Letters go in the empty boxes, then solve."""
    names, cells = [], []
    for r, row in enumerate(grid):
        cells.append([])
        for i, v in enumerate(row):
            if v is None:
                s = sp.Symbol(f"c{r + 1}{i + 1}")
                names.append(s)
                cells[-1].append(s)
            else:
                cells[-1].append(sp.Integer(v))
    eqs = [sp.Eq(cells[r][i], cells[r + 1][i] + cells[r + 1][i + 1]) for r in range(len(grid) - 1) for i in range(len(grid[r]))]
    sol = sp.solve(eqs, names, dict=True)
    assert len(sol) == 1 and set(sol[0]) == set(names), "the pyramid is not determined uniquely"
    sol = sol[0]
    filled = [[int(c.subs(sol)) for c in row] for row in cells]
    for r in range(len(filled) - 1):
        for i in range(len(filled[r])):
            assert filled[r][i] == filled[r + 1][i] + filled[r + 1][i + 1]
    for r, row in enumerate(grid):
        for i, v in enumerate(row):
            assert v is None or filled[r][i] == v
    steps = [("Letters for the empty boxes (row from top, position)", ", ".join(map(str, names)) or "none"),
             ("Each box equals the sum of the two below it", ";  ".join(f"{S(e.lhs)} = {S(e.rhs)}" for e in eqs if e.free_symbols)),
             ("Solve", ", ".join(f"{k} = {v}" for k, v in sorted(sol.items(), key=lambda kv: str(kv[0]))))]
    for r, row in enumerate(filled):
        steps.append((f"Row {r + 1} from the top", " ".join(map(str, row))))
    return steps


def pyramid_top(bottom):
    """Top of a pyramid from its bottom row without building it: weights are the binomial coefficients."""
    n = len(bottom)
    w = [math.comb(n - 1, i) for i in range(n)]
    top = sum(a * b for a, b in zip(w, bottom))
    assert top == _build_rows(bottom)[-1][0]
    return [("Bottom row", " ".join(map(str, bottom))),
            (f"Weights for {n} rows (1, 2, 1 pattern)", " ".join(map(str, w))),
            ("Weighted sum", " + ".join(f"{a}*{b}" for a, b in zip(w, bottom)) + f" = {top}"),
            ("Check by building the whole pyramid", f"top = {_build_rows(bottom)[-1][0]}")]


def pyramid_top_expression(n):
    """Top of an n-row pyramid in terms of the bottom row letters."""
    letters = sp.symbols("a b c d e f g h")[:n]
    rows = _build_rows(list(letters))
    top = sp.expand(rows[-1][0])
    assert top == sum(math.comb(n - 1, i) * letters[i] for i in range(n))
    return [(f"{n} rows, bottom row", " ".join(map(str, letters))),
            ("Add upwards, row by row", " | ".join(", ".join(S(sp.expand(c)) for c in r) for r in rows[1:])),
            ("Top", S(top))]


def _vf(n):
    a, b, out = 1, 2, []
    for _ in range(n):
        out.append(a)
        a, b = b, a + b
    return out


def vf_pyramid(n):
    """Bottom row = first n Virahanka-Fibonacci numbers 1, 2, 3, 5, ...  Every number in the pyramid is one of them."""
    V = _vf(2 * n + 2)
    rows = _build_rows(V[:n])
    for r, row in enumerate(rows):
        assert row == [V[i + 2 * r] for i in range(len(row))]
    assert rows[-1][0] == V[2 * n - 2]
    show_rows = rows if n <= 5 else rows[:3] + [rows[-1]]
    steps = [("Bottom row", " ".join(map(str, rows[0][:10])) + (" ..." if n > 10 else ""))]
    for r, row in enumerate(show_rows):
        if n <= 5 or r < 3:
            k = r + 1
        else:
            k = n
        steps.append((f"Row {k} from the bottom", " ".join(map(str, row[:8])) + (" ..." if len(row) > 8 else "")))
    steps += [("Every number is a Virahanka-Fibonacci number", f"row k, place i holds V(i + 2(k - 1)) where V = 1, 2, 3, 5, 8, ..."),
              ("Top number", f"V({2 * n - 1}) = {rows[-1][0]}")]
    return steps


def vf_pyramid_general():
    """n-row pyramid on the first n VF numbers: the entries are V(i + 2(k-1)), the top is V(2n - 1)."""
    V = _vf(200)
    for n in range(1, 41):
        rows = _build_rows(V[:n])
        for r, row in enumerate(rows):
            assert row == [V[i + 2 * r] for i in range(len(row))]
        assert rows[-1][0] == V[2 * n - 2]
    return [("Definition of the sequence", "V(j) + V(j + 1) = V(j + 2), with V(1) = 1, V(2) = 2"),
            ("Row 1 (bottom): place i holds", "V(i)"),
            ("Row 2: V(i) + V(i + 1)", "= V(i + 2)"),
            ("Induction: if row k holds V(i + 2(k - 1)), row k + 1 holds", "V(i + 2(k - 1)) + V(i + 1 + 2(k - 1)) = V(i + 2k), the same pattern"),
            ("So every number in the pyramid is a V-F number", "row k, place i: V(i + 2(k - 1))"),
            ("Top (row n, place 1)", "V(2n - 1)"),
            ("Checked by building the pyramids for n = 1 to 40", "pattern and top confirmed")]


# ---- 6.4 Fun with grids ----
def calendar_grid_from_sum(total, first_col=5, days=31):
    """2 x 2 block of a calendar with top-left a: a, a+1, a+7, a+8 add up to 4a + 16."""
    a = sp.Symbol("a")
    expr = a + (a + 1) + (a + 7) + (a + 8)
    assert sp.expand(expr) == 4 * a + 16
    sol = sp.solve(sp.Eq(4 * a + 16, total), a)
    assert len(sol) == 1
    v = sol[0]
    steps = [("Sum of the four numbers", f"a + (a + 1) + (a + 7) + (a + 8) = {S(sp.expand(expr))}"),
             (f"Sum is {total}", f"4a + 16 = {total}"),
             ("Subtract 16", f"4a = {total - 16}"),
             ("Divide by 4", f"a = {_num(v)}")]
    if v.is_integer and 1 <= v and v + 8 <= days and (int(v) - 1 + first_col) % 7 <= 5:
        v = int(v)
        grid = [v, v + 1, v + 7, v + 8]
        assert sum(grid) == total
        steps.append(("The 2 x 2 grid", f"{v}, {v + 1} / {v + 7}, {v + 8}"))
    else:
        steps.append(("No such grid", "a is not a whole number inside the calendar"))
    return steps


def calendar_block_sum(rows, cols, first_col=5, days=31):
    """Own trick: r x c block with top-left a; sum = rc*a + 7c*r(r-1)/2 + r*c(c-1)/2."""
    a = sp.Symbol("a")
    total = sp.expand(sum(a + 7 * i + j for i in range(rows) for j in range(cols)))
    form = sp.expand(rows * cols * a + 7 * cols * R(rows * (rows - 1), 2) + rows * R(cols * (cols - 1), 2))
    assert total == form
    c0, c1 = int(total.coeff(a, 1)), int(total.coeff(a, 0))
    count = 0
    for t in range(1, days + 1):
        if (t - 1 + first_col) % 7 + cols - 1 <= 6 and t + 7 * (rows - 1) + cols - 1 <= days:
            blk = [t + 7 * i + j for i in range(rows) for j in range(cols)]
            assert sum(blk) == c0 * t + c1
            count += 1
    ex = 10
    return [(f"{rows} x {cols} block, top-left number a", "numbers a + 7i + j, i = 0..%d, j = 0..%d" % (rows - 1, cols - 1)),
            ("Sum", f"{c0}a + {c1}"),
            ("Trick: ask for the sum, then", f"a = (sum - {c1}) / {c0}"),
            (f"Example: sum {c0 * ex + c1}", f"a = ({c0 * ex + c1} - {c1}) / {c0} = {ex}"),
            (f"Checked on all {count} blocks of the August 2025 calendar", "formula holds")]


def shape_grid(rows, totals, column_totals=False):
    """rows: lists of shape names; totals: row sums (None = to be found).  Find each shape's value."""
    syms = {}
    for r in rows:
        for n in r:
            syms.setdefault(n, sp.Symbol(n))
    eqs = [sp.Eq(sum(syms[n] for n in r), t) for r, t in zip(rows, totals) if t is not None]
    sol = sp.solve(eqs, list(syms.values()), dict=True)
    assert len(sol) == 1 and set(sol[0]) == set(syms.values()), "values are not determined uniquely"
    val = {str(k): v for k, v in sol[0].items()}
    for e in eqs:
        assert e.lhs.subs(sol[0]) == e.rhs
    steps = [("Each row adds to its total", ";  ".join(f"{S(e.lhs)} = {e.rhs}" for e in eqs))]
    steps.append(("Solve", ", ".join(f"{k} = {_num(v)}" for k, v in sorted(val.items()))))
    for r, t in zip(rows, totals):
        if t is None:
            steps.append((f"Empty total of row {' + '.join(r)}", str(sum(val[n] for n in r))))
    if column_totals:
        ncol = len(rows[0])
        cols = [sum(val[r[j]] for r in rows) for j in range(ncol)]
        steps.append(("Bottom row if it holds column totals (my reading; the book does not say)", ", ".join(map(str, cols)) + f", and the grand total {sum(cols)}"))
        assert sum(cols) == sum(sum(val[n] for n in r) for r in rows)
    return steps


# ---- 6.5 Largest product ----
def largest_product(digits):
    """Digits p, q, r used once in [][] x [] : the largest product (brute force over all 6 arrangements, then the rule)."""
    opts = []
    for perm in itertools.permutations(digits):
        a, b, c = perm
        opts.append(((10 * a + b) * c, f"{10 * a + b} x {c}"))
    best = max(opts)
    d = sorted(digits)
    rule = (10 * d[1] + d[0]) * d[2]
    assert best[0] == rule
    return [("All 6 arrangements", ";  ".join(f"{t} = {v}" for v, t in sorted(set(opts), reverse=True))),
            ("Largest", f"{best[1]} = {best[0]}"),
            ("Rule from the book", f"largest digit {d[2]} is the multiplier; the other two in decreasing order form {10 * d[1] + d[0]}"),
            ("Check", f"{10 * d[1] + d[0]} x {d[2]} = {rule}")]


def largest_product_proof():
    """p < q < r: compare the three candidate products with algebra."""
    p, q, r = sp.symbols("p q r")
    A = sp.expand((10 * r + q) * p)       # rq x p
    B = sp.expand((10 * r + p) * q)       # rp x q
    C = sp.expand((10 * q + p) * r)       # qp x r
    assert sp.expand(B - A) == sp.expand(10 * r * (q - p))
    assert sp.expand(C - B) == sp.expand(p * (r - q))
    for x, y, z in itertools.permutations(range(1, 10), 3):
        lo, mid, hi = sorted((x, y, z))
        best = max((10 * a + b) * c for a, b, c in itertools.permutations((x, y, z)))
        assert best == (10 * mid + lo) * hi
    return [("Pairs with the same multiplier: the larger tens digit wins", "(10x + y)m - (10y + x)m = 9m(x - y)"),
            ("Three products left", "rq x p,  rp x q,  qp x r"),
            ("rp x q minus rq x p", "10r(q - p) > 0 because q > p"),
            ("qp x r minus rp x q", "p(r - q) > 0 because r > q (and p > 0)"),
            ("So the largest product is qp x r", "largest digit as multiplier, the other two in decreasing order"),
            ("Brute-force check", "all 504 triples of different non-zero digits agree")]


# ---- 6.6 Divisibility tricks ----
def reverse_difference_trick(n=47):
    a, b = sp.symbols("a b")
    d1 = sp.expand((10 * b + a) - (10 * a + b))
    assert d1 == 9 * b - 9 * a
    for x in range(10, 100):
        u, v = divmod(x, 10)
        if u != v:
            y = 10 * v + u
            assert (max(x, y) - min(x, y)) % 9 == 0 and (max(x, y) - min(x, y)) // 9 == abs(u - v)
    u, v = divmod(n, 10)
    y = 10 * v + u
    return [("Two-digit number ab, reversed ba", f"{n} and {y}"),
            ("If b > a: (10b + a) - (10a + b)", "= 9b - 9a = 9(b - a)"),
            ("If a > b: (10a + b) - (10b + a)", "= 9a - 9b = 9(a - b), again a multiple of 9"),
            ("Quotient on dividing by 9", f"the difference of the two digits: ({max(n, y)} - {min(n, y)})/9 = {abs(max(n, y) - min(n, y)) // 9} = {abs(u - v)}"),
            ("Checked for every 2-digit number with different digits", "multiple of 9, quotient = digit difference")]


def reverse_sum_trick():
    a, b = sp.symbols("a b")
    s_ = sp.expand((10 * a + b) + (10 * b + a))
    assert s_ == 11 * a + 11 * b
    for x in range(10, 100):
        u, v = divmod(x, 10)
        assert (x + 10 * v + u) % 11 == 0 and (x + 10 * v + u) // 11 == u + v
    return [("Number ab plus its reverse ba", "(10a + b) + (10b + a) = 11a + 11b = 11(a + b)"),
            ("Examples", "31 + 13 = 44 = 11 x 4;  28 + 82 = 110 = 11 x 10;  12 + 21 = 33 = 11 x 3"),
            ("Always divisible by 11, and the quotient is a + b", "True"),
            ("Checked for every 2-digit number", "no exception")]


def cyclic_sum_trick():
    a, b, c = sp.symbols("a b c")
    tot = sp.expand((100 * a + 10 * b + c) + (100 * b + 10 * c + a) + (100 * c + 10 * a + b))
    assert tot == 111 * (a + b + c)
    for x in range(100, 1000):
        p, q, r = x // 100, x // 10 % 10, x % 10
        s_ = x + (100 * q + 10 * r + p) + (100 * r + 10 * p + q)
        assert s_ % 37 == 0 and s_ % 3 == 0 and s_ == 111 * (p + q + r)
    return [("abc + bca + cab", "= 111a + 111b + 111c = 111(a + b + c)"),
            ("111 = 3 x 37", f"so the sum is 37 x 3(a + b + c)"),
            ("Divisible by 37, and also always by 3", "True: 111 = 37 x 3 (multiples of 37: 37, 74, 111, ...)"),
            ("Checked for every 3-digit number", "no exception")]


def repeated_digits_trick():
    x = sp.Symbol("x")
    n = 100 * sp.Symbol("a") + 10 * sp.Symbol("b") + sp.Symbol("c")
    rep = 1000 * n + n
    assert sp.expand(rep - 1001 * n) == 0 and 7 * 11 * 13 == 1001
    for m in range(100, 1000):
        assert int(f"{m}{m}") == m * 1001 and int(f"{m}{m}") // 7 // 11 // 13 == m and int(f"{m}{m}") % 1001 == 0
    return [("abcabc = abc x 1000 + abc", "= abc x 1001"),
            ("1001 = 7 x 11 x 13", f"{7 * 11 * 13}"),
            ("Dividing by 7, then 11, then 13", "gives back abc"),
            ("Example 247247", f"247247 / 7 = {247247 // 7}, / 11 = {247247 // 7 // 11}, / 13 = {247247 // 7 // 11 // 13}"),
            ("Checked for every 3-digit number abc", "no exception")]


def flowers_in_ponds(ponds=3):
    x, k = sp.symbols("x k")
    cur = x
    chain = []
    for i in range(1, ponds):
        cur = 2 * cur - k
        chain.append(f"after pond {i} and shrine {i}: {2 ** i}x - {2 ** i - 1}k")
    last = sp.expand(2 * cur)
    sol = sp.solve(sp.Eq(last, k), x)[0]
    t = 1
    start, each = int(sol.subs(k, 8 * t)), 8 * t
    left = start
    for i in range(ponds):
        left = 2 * left
        assert left >= each
        left -= each if i < ponds - 1 else left
    assert left == 0
    assert start * 8 == each * 7
    return [("Start with x flowers, place k in each shrine", ";  ".join(chain)),
            (f"Pond {ponds} doubles what is left and all of it goes to shrine {ponds}", f"{2 ** ponds}x - {2 ** ponds - 2}k = k, that is {2 ** ponds}x = {2 ** ponds - 1}k"),
            ("Solve", f"x = {2 ** ponds - 1}k/{2 ** ponds}, so x : k = {2 ** ponds - 1} : {2 ** ponds}"),
            ("Smallest whole numbers", f"x = {start}, k = {each}  (any multiple works: 14 and 16, ...)"),
            ("Check", f"{start} -> {2 * start} - {each} = {2 * start - each} -> {2 * (2 * start - each)} - {each} = {2 * (2 * start - each) - each} -> {2 * (2 * (2 * start - each) - each)} = {each}")]


def heads_and_legs(heads=55, legs=150):
    h, n = sp.symbols("h n")
    sol = sp.solve([sp.Eq(h + n, heads), sp.Eq(4 * h + 2 * n, legs)], [h, n], dict=True)[0]
    horses, hens = int(sol[h]), int(sol[n])
    assert horses + hens == heads and 4 * horses + 2 * hens == legs
    extra = legs - 2 * heads
    assert extra % 2 == 0 and extra // 2 == horses
    return [("Letters: h horses, n hens", f"h + n = {heads}, 4h + 2n = {legs}"),
            ("Solve", f"h = {horses}, n = {hens}"),
            ("Without letters: if all were hens", f"{heads} x 2 = {2 * heads} legs"),
            ("Extra legs", f"{legs} - {2 * heads} = {extra}; each horse has 2 more legs than a hen"),
            ("Horses and hens", f"{extra} / 2 = {horses} horses, {heads} - {horses} = {hens} hens"),
            ("Check", f"{horses} + {hens} = {heads} heads, 4*{horses} + 2*{hens} = {4 * horses + 2 * hens} legs")]


def mother_daughter_ages():
    d = sp.Symbol("d")
    sol = sp.solve(sp.Eq(5 * d + 6, 3 * (d + 6)), d)[0]
    d0 = int(sol)
    assert 5 * d0 + 6 == 3 * (d0 + 6)
    return [("Daughter d years, mother 5d", "in 6 years: daughter d + 6, mother 5d + 6"),
            ("Mother will be 3 times as old", "5d + 6 = 3(d + 6)"),
            ("Simplify", f"5d + 6 = 3d + 18, so 2d = 12"),
            ("Daughter's age now", f"d = {d0}; mother is {5 * d0}"),
            ("Check", f"in 6 years: mother {5 * d0 + 6}, daughter {d0 + 6}, and {5 * d0 + 6} = 3 x {d0 + 6}")]


def cowherds():
    g = sp.Symbol("g")
    sol = int(sp.solve(sp.Eq(2 * g - 3, g + 3), g)[0])
    assert 2 * sol - 3 == sol + 3
    return [("Gauri has g cows, Naina has 2g", "Naina gives 3 cows to Gauri"),
            ("Then they have the same number", "2g - 3 = g + 3"),
            ("Solve", f"g = {sol}"),
            ("Cows", f"Gauri {sol}, Naina {2 * sol}"),
            ("Check", f"{2 * sol} - 3 = {2 * sol - 3} and {sol} + 3 = {sol + 3}")]


def dosa_cart():
    p, n = sp.symbols("p n")
    price = int(sp.solve(sp.Eq(100 * p - (5000 + 10 * 100), 2000), p)[0])
    count = int(sp.solve(sp.Eq(50 * n - (5000 + 10 * n), 2000), n)[0])
    assert 100 * price - 6000 == 2000 and 50 * count - 5000 - 10 * count == 2000
    return [("Profit = income - (rent + cost of dosas)", "rent Rs 5000, Rs 10 per dosa"),
            ("(i) 100 dosas at price p", "100p - (5000 + 10 x 100) = 2000"),
            ("Solve", f"100p = 8000, p = Rs {price}"),
            ("(ii) selling price Rs 50, n dosas", "50n - (5000 + 10n) = 2000"),
            ("Solve", f"40n = 7000, n = {count} dosas"),
            ("Check", f"{100 * price} - {6000} = 2000 and {50 * count} - {5000 + 10 * count} = 2000")]


def odd_sum_fractions(terms=6):
    n = sp.Symbol("n", positive=True, integer=True)
    num = sp.summation(2 * sp.Symbol("i") - 1, (sp.Symbol("i"), 1, n))
    odd = lambda j: 2 * j - 1                      # j-th odd number
    seq = []
    for k in range(1, terms + 1):
        top = [odd(j) for j in range(1, k + 1)]            # first k odd numbers
        bottom = [odd(j) for j in range(k + 1, 2 * k + 1)]  # the next k odd numbers
        seq.append((top, bottom))
        assert sum(top) == k * k and R(sum(top), sum(bottom)) == R(1, 3)
    assert sp.simplify(num) == n**2 and sp.simplify((2 * n) ** 2 - n**2) == 3 * n**2
    steps = [(f"Term {i}", f"({'+'.join(map(str, t))})/({'+'.join(map(str, b))}) = {sum(t)}/{sum(b)} = 1/3") for i, (t, b) in enumerate(seq[:4], 1)]
    steps += [("Why: numerator of term n", "1 + 3 + ... + (2n - 1) = n^2 (sum of the first n odd numbers)"),
              ("Denominator of term n: the next n odd numbers", "(first 2n odd numbers) - (first n odd numbers) = (2n)^2 - n^2 = 3n^2"),
              ("Ratio", "n^2 / 3n^2 = 1/3 for every n"),
              (f"Checked for the first {terms} terms", "all equal 1/3")]
    return steps


def karim_initial():
    x = sp.Symbol("x")
    after3 = 2 * (2 * (2 * x - 8) - 8)
    sol = int(sp.solve(sp.Eq(sp.expand(after3), 8), x)[0])
    b = sol
    trace = []
    for i in range(3):
        b = 2 * b
        trace.append(f"round {i + 1}: {b // 1} after doubling")
        b -= 8
    assert b == 0
    return [("Start with x coins; each round doubles then pays 8", "after round 1: 2x - 8;  after round 2: 2(2x - 8) - 8 = 4x - 24"),
            ("Round 3 doubles again", f"{S(sp.expand(after3))} coins, and this equals 8 (the coins owed)"),
            ("Solve 8x - 48 = 8", f"x = {sol}"),
            ("Check", f"{sol} -> {2 * sol} - 8 = {2 * sol - 8} -> {2 * (2 * sol - 8)} - 8 = {2 * (2 * sol - 8) - 8} -> {2 * (2 * (2 * sol - 8) - 8)} - 8 = 0")]


def karim_profitable_cost():
    x, c = sp.symbols("x c")
    gain = sp.factor(sp.expand(2**3 * x - c * (2**3 - 1) - x))
    for n in range(1, 8):
        assert sp.expand(2**n * x - c * (2**n - 1) - x - (2**n - 1) * (x - c)) == 0
    for xv in range(1, 12):
        for cv in range(0, 15):
            b, ok = xv, True
            for _ in range(5):
                b = 2 * b
                if b < cv:
                    ok = False
                    break
                b -= cv
            if ok:
                assert (b > xv) == (cv < xv) and (b == xv) == (cv == xv)
    return [("After n rounds with cost c per round", f"coins = 2^n x - c(2^n - 1)"),
            ("Gain over the starting amount x", f"2^n x - c(2^n - 1) - x = (2^n - 1)(x - c);  for 3 rounds: {S(gain)}"),
            ("Karim gains when x - c > 0", "the cost per round must be less than the coins he starts with, c < x"),
            ("With his 7 coins", "any cost per round below 7 coins makes him richer"),
            ("Checked by simulating 5 rounds for starting coins 1 to 11 and costs 0 to 14", "gain exactly when c < x")]


def karim_genie_cost(rounds=3):
    x, c = sp.symbols("x c")
    final = 2**rounds * x - c * (2**rounds - 1)
    cost = sp.solve(sp.Eq(final, 0), c)[0]
    start = R(7)
    cv = cost.subs(x, start)
    b = start
    for _ in range(rounds):
        b = 2 * b
        assert b >= cv
        b -= cv
    assert b == 0 and cv == 8
    return [(f"After {rounds} rounds", f"coins = {2 ** rounds}x - {2 ** rounds - 1}c"),
            ("For the genie to take everything", f"{2 ** rounds}x - {2 ** rounds - 1}c = 0"),
            ("Solve for c", f"c = {S(cost)}   (that is {2 ** rounds}x/{2 ** rounds - 1}, a little more than x)"),
            ("Karim's 7 coins", f"c = {_num(cv)}: 7 -> 14 - 8 = 6 -> 12 - 8 = 4 -> 8 - 8 = 0"),
            ("With n rounds in general", "c = 2^n x / (2^n - 1)")]


# ---------------------------------------------------------------------------------------
# Registrations: Class 8, Part II Chapter 6  "Algebra Play"  (the book has no answer key; every
# answer below is computed and checked by the solver itself)
# ---------------------------------------------------------------------------------------
_T_P2 = "algebra-play"
_GRD = "grids-and-pyramids"

# ---- 6.2 Think of a number ----
_c8(_T_P2, "P2 6.2-1", "Think of a number, double it, add four, divide by two, subtract the number you thought of. Show that the result is always 2.",
    "x -> 2x -> 2x + 4 -> x + 2 -> 2, always 2", (_PUZ, _LIN), think_of_number, ["*2", "+4", "/2", "-x"])
_c8(_T_P2, "P2 6.2-2", "How would you change the game so that the final answer is (i) 3, (ii) 5?",
    "(i) add 6 (ii) add 10; in general add 2t to get t", (_PUZ, _LIN), for_each, trick_for_target, [3, 5])
_c8(_T_P2, "P2 6.2-3", "Come up with a more complicated set of steps that always leads to the same final value.",
    "e.g. multiply by 6, add 12, divide by 3, subtract twice the number: always 4", (_PUZ, _LIN),
    think_of_number, ["*6", "+12", "/3", "-2x"])
_c8(_T_P2, "P2 6.2-4", "Date trick (month x 5, + 6, x 4, + 9, x 5, + day): which date gives the final answers 291 and 1390?",
    "291 is 26 January; 1390 is 25 December", (_PUZ, _LIN), for_each, date_trick_decode, [291, 1390])
_c8(_T_P2, "P2 6.2-5", "Find the dates if the final answers of the date trick are (i) 1269 (ii) 394 (iii) 296.",
    "(i) 4 November (ii) 29 February, possible only in a leap year (iii) 31 January", (_PUZ, _LIN), for_each, date_trick_decode, [1269, 394, 296])
_c8(_T_P2, "P2 6.2-6", "Change the steps of the date trick (for example multiply the month by 2, add 5, multiply by 50, add the day) and still find the date. What do you subtract from the final answer?",
    "answer = 100M + 250 + D, so subtract 250 (not 165)", (_PUZ, _LIN),
    date_trick_design, ("*2", "+5", "*50"), (7, 15))

# ---- 6.3 Number pyramids ----
_c8(_T_P2, "P2 6.3-1", "Fill the pyramids with bottom rows (i) 6, 2 (ii) 3, 4, 3 (iii) 5, 4, 5, 0.",
    "(i) top 8 (ii) top 14 (iii) top 32", (_GRD, _PAT), for_each, pyramid_fill, [[6, 2], [3, 4, 3], [5, 4, 5, 0]])
_c8(_T_P2, "P2 6.3-2", "Fill the pyramid with 10 at the top, 4 below it on the left, and 1 at the bottom left.",
    "4 and 6 in the middle row; 1, 3, 3 in the bottom row", (_GRD, _LIN), pyramid_solve, [[10], [4, None], [1, None, None]])
_c8(_T_P2, "P2 6.3-3", "Fill the pyramid with 60 at the top and 12, 8 at the two ends of the bottom row, using letter-numbers.",
    "32 and 28 in the middle row; 12, 20, 8 in the bottom row", (_GRD, _LIN), pyramid_solve, [[60], [None, None], [12, None, 8]])
_c8(_T_P2, "P2 6.3-4", "Fill the three four-row pyramids: (i) top 50, second row ? 22, bottom 4 ? 6 ? (ii) second row 40 ?, third row ? ? 9, bottom 5 ? 7 ? (iii) top 35, third row ? ? 7, bottom 3 5 ? ?",
    "(i) bottom 4 9 6 1, top 50 (ii) bottom 5 14 7 2, top 70 (iii) bottom 3 5 5 2, top 35", (_GRD, _LIN),
    for_each, pyramid_solve, [([[50], [None, 22], [None, None, None], [4, None, 6, None]],),
                              ([[None], [40, None], [None, None, 9], [5, None, 7, None]],),
                              ([[35], [None, None], [None, None, 7], [3, 5, None, None]],)])
_c8(_T_P2, "P2 6.3-5", "What is the relationship between the bottom row and the top number? Write it for pyramids with 2 rows and with 3 rows.",
    "2 rows: a + b; 3 rows: a + 2b + c", (_GRD, _EXP), for_each, pyramid_top_expression, [2, 3])
_c8(_T_P2, "P2 6.3-6", "Without building the pyramid, find the top number for the bottom rows (i) 4 13 8 (ii) 7 11 3 (iii) 10 14 25.",
    "(i) 38 (ii) 32 (iii) 63", (_GRD, _EXP), for_each, pyramid_top, [[4, 13, 8], [7, 11, 3], [10, 14, 25]])
_c8(_T_P2, "P2 6.3-7", "Write an expression for the top row of a pyramid with 4 rows in terms of the bottom row.",
    "a + 3b + 3c + d", (_GRD, _EXP), pyramid_top_expression, 4)
_c8(_T_P2, "P2 6.3-8", "Without building the pyramid, find the top number for the 4-row bottom rows (i) 8 19 21 13 (ii) 7 18 19 6 (iii) 9 7 5 11.",
    "(i) 141 (ii) 124 (iii) 56", (_GRD, _EXP), for_each, pyramid_top, [[8, 19, 21, 13], [7, 18, 19, 6], [9, 7, 5, 11]])
_c8(_T_P2, "P2 6.3-9", "Write the first three Virahanka-Fibonacci numbers (1, 2, 3) in the bottom row of a 3-row pyramid. Fill in the rest. Are all numbers Virahanka-Fibonacci numbers? What is the top?",
    "middle row 3, 5; top 8; all are Virahanka-Fibonacci numbers", (_GRD, _PAT), vf_pyramid, 3)
_c8(_T_P2, "P2 6.3-10", "What can you say about the numbers in the pyramid and the top number when (i) the first 4 Virahanka-Fibonacci numbers, (ii) the first 29 of them, are written in the bottom row?",
    "(i) all entries are Virahanka-Fibonacci numbers, top 21 (ii) all entries are, top V(57) = 591286729879", (_GRD, _PAT),
    for_each, vf_pyramid, [4, 29])
_c8(_T_P2, "P2 6.3-11", "If the bottom row of an n-row pyramid holds the first n Virahanka-Fibonacci numbers, what can we say about the numbers in it and about the top?",
    "every number is a Virahanka-Fibonacci number: row k, place i holds V(i + 2(k - 1)); the top is V(2n - 1)", (_GRD, _PAT), vf_pyramid_general)

# ---- 6.4 Fun with grids ----
_c8(_T_P2, "P2 6.4-1", "In a 2 x 2 block of the August 2025 calendar the four numbers add up to 36. Find them.",
    "5, 6, 12, 13 (the sum is 4a + 16)", (_GRD, _LIN), calendar_grid_from_sum, 36)
_c8(_T_P2, "P2 6.4-2", "Create your own calendar trick with a 3 x 3 block.",
    "top-left a gives sum 9a + 72, so a = (sum - 72)/9", (_GRD, _LIN), calendar_block_sum, 3, 3)
_c8(_T_P2, "P2 6.4-3", "Algebra grid: three squares add up to 27; two circles and a square add up to 19. Find the shapes.",
    "square 9, circle 5", (_GRD, _LIN), shape_grid, [["sq", "sq", "sq"], ["ci", "ci", "sq"]], [27, 19])
_c8(_T_P2, "P2 6.4-4", "Find the shapes and the empty total: row 1 is square, square, circle = 27; row 2 is circle, circle, square = 21; row 3 is circle, square, circle.",
    "square 11, circle 5, empty total 21", (_GRD, _LIN),
    shape_grid, [["sq", "sq", "ci"], ["ci", "ci", "sq"], ["ci", "sq", "ci"]], [27, 21, None])
_c8(_T_P2, "P2 6.4-5", "Find the shapes and fill the empty boxes: row 1 is circle, diamond, diamond = 18; row 2 is diamond, circle, circle = 15; row 3 is diamond, circle, circle. The last row holds column totals (my reading).",
    "circle 4, diamond 7, last row total 15; column totals 18, 15, 15, grand total 48", (_GRD, _LIN),
    shape_grid, [["ci", "di", "di"], ["di", "ci", "ci"], ["di", "ci", "ci"]], [18, 15, None], True)

# ---- 6.5 The largest product ----
_c8(_T_P2, "P2 6.5-1", "Use the digits 2, 3 and 5 once each in [ ][ ] x [ ] to get the largest product.",
    "32 x 5 = 160", (_PUZ, _EXP), largest_product, (2, 3, 5))
_c8(_T_P2, "P2 6.5-2", "With digits p < q < r, show with algebra that the largest product is (qp) x r.",
    "largest digit is the multiplier, the other two in decreasing order", (_PUZ, _EXP), largest_product_proof)
_c8(_T_P2, "P2 6.5-3", "Largest product using the digits (i) 1, 3, 7 (ii) 3, 5, 9 in [ ][ ] x [ ].",
    "(i) 31 x 7 = 217 (ii) 53 x 9 = 477", (_PUZ, _EXP), for_each, largest_product, [((1, 3, 7),), ((3, 5, 9),)])

# ---- 6.6 Decoding divisibility tricks ----
_c8(_T_P2, "P2 6.6-1", "Reverse a 2-digit number and subtract. What is the quotient on dividing by 9? How is it related to the digits?",
    "the quotient is the difference of the two digits (47 and 74 give 3)", (_PUZ, _EXP), reverse_difference_trick, 47)
_c8(_T_P2, "P2 6.6-2", "Add a 2-digit number and its reverse. Why is the sum always divisible by 11?",
    "(10a + b) + (10b + a) = 11(a + b)", (_PUZ, _EXP), reverse_sum_trick)
_c8(_T_P2, "P2 6.6-3", "Add abc, bca and cab. Show that the sum is always divisible by 37. Is it always divisible by 3?",
    "sum = 111(a + b + c) = 37 x 3(a + b + c); yes, divisible by 37 and by 3", (_PUZ, _EXP), cyclic_sum_trick)
_c8(_T_P2, "P2 6.6-4", "Write abc as the 6-digit number abcabc. Divide by 7, then 11, then 13. What do you get and why?",
    "abc, because abcabc = abc x 1001 and 1001 = 7 x 11 x 13", (_PUZ, _EXP), repeated_digits_trick)
_c8(_T_P2, "P2 6.6-5", "Three shrines with magical ponds that double the flowers. Flowers are dipped, then some are placed in shrine 1, the rest dipped again and some placed in shrine 2, the rest dipped and all placed in shrine 3. Each shrine gets the same number. How many flowers at the start? How many in each shrine?",
    "smallest answer: 7 flowers at the start, 8 in each shrine (any 7t and 8t work)", (_LIN, _PUZ), flowers_in_ponds)
_c8(_T_P2, "P2 6.6-6", "A farm has horses and hens with 55 heads and 150 legs. How many of each? Solve without letter-numbers too.",
    "20 horses and 35 hens", (_LIN, _PUZ), heads_and_legs, 55, 150)
_c8(_T_P2, "P2 6.6-7", "A mother is 5 times her daughter's age. In 6 years she will be 3 times her daughter's age. How old is the daughter?",
    "daughter 6 years, mother 30 years", (_LIN, _PUZ), mother_daughter_ages)
_c8(_T_P2, "P2 6.6-8", "Naina has twice as many cows as Gauri. If Naina gave 3 cows to Gauri, they would have the same number. How many cows does each have?",
    "Gauri 6, Naina 12", (_LIN, _PUZ), cowherds)
_c8(_T_P2, "P2 6.6-9", "Dosa cart: rent Rs 5000 a day, Rs 10 to make one dosa. (i) Selling 100 dosas, what price gives a profit of Rs 2000? (ii) At Rs 50 a dosa, how many must be sold for a profit of Rs 2000?",
    "(i) Rs 80 (ii) 175 dosas", (_LIN, _PUZ), dosa_cart)
_c8(_T_P2, "P2 6.6-10", "Evaluate 1/3, (1 + 3)/(5 + 7), (1 + 3 + 5)/(7 + 9 + 11), ... What do you observe? Why?",
    "every term equals 1/3 (n^2 over 3n^2)", (_PAT, _EXP), odd_sum_fractions)
_c8(_T_P2, "P2 6.6-11", "Karim and the genie: the coins double on each round, then he pays 8 coins; after 3 rounds he is left with 8 coins before paying. (i) How many coins did Karim start with?",
    "(i) 7 coins", (_LIN, _PUZ), karim_initial)
_c8(_T_P2, "P2 6.6-12", "Karim and the genie (ii): for what cost per round should Karim agree to the deal if he wants his coins to increase?",
    "the cost per round must be less than his starting number of coins (cost < x)", (_LIN, _PUZ), karim_profitable_cost)
_c8(_T_P2, "P2 6.6-13", "Karim and the genie (iii): how should the genie set the cost per round to get all of Karim's coins?",
    "cost per round c = 2^n x/(2^n - 1) for n rounds; for 7 coins and 3 rounds, 8 coins", (_LIN, _PUZ), karim_genie_cost)


# ========================================================================================
# CLASS 9  |  Ganita Manjari Part I, Chapter 4  "Exploring Algebraic Identities"
# ========================================================================================
def _terms(text):
    """Terms of a written sum, in the order written (signs kept)."""
    return [sp.nsimplify(P(t), rational=True) for t in _split_terms(text)]


def _sum_text(vals):
    """[900, -60, 1] -> '900 - 60 + 1'."""
    out = ""
    for i, v in enumerate(vals):
        out += (str(v) if v >= 0 else f"- {-v}") if i == 0 else (f" + {v}" if v >= 0 else f" - {-v}")
    return out


def _pos_symbols(expr):
    m = {s: sp.Symbol(s.name, positive=True) for s in sp.sympify(expr).free_symbols}
    return m, {v: k for k, v in m.items()}


def _root_term(t, k):
    """Exact k-th root of a monomial such as 9/4 s^2 -> 3s/2 or 1/(16 y^2) -> 1/(4y); None when it is not a perfect power."""
    t = sp.sympify(t)
    c0 = t.as_coeff_Mul()[0]
    neg = c0 < 0
    if neg and k % 2 == 0:
        return None
    m, inv = _pos_symbols(t)
    base = sp.expand(-t if neg else t).subs(m)
    r = sp.simplify(sp.root(base, k)).subs(inv)
    r = -r if neg else r
    if sp.expand(r**k - t) != 0:
        return None
    if any(not p.exp.is_Integer for p in r.atoms(sp.Pow)):
        return None
    return r


def _pw(terms, n):
    return f"({_join_terms(terms)})^{n}" if n != 1 else f"({_join_terms(terms)})"


def _gfac(g):
    g = sp.nsimplify(g)
    return "" if g == 1 else (f"({S(g)})" if g.is_Rational and not g.is_Integer else f"{S(g)}")


# ---- identities: expanding ----
def identity_expand(base, power=2):
    """Expand (a+b)^2, (a-b)^2, (a+b+c)^2, (a+b)^3 or (a-b)^3, naming the identity and the parts."""
    ts = _terms(base)
    n = len(ts)
    assert (n, power) in ((2, 2), (3, 2), (2, 3)), "handles (a+b)^2, (a+b+c)^2 and (a+b)^3"
    target = P(f"({base})^{power}")
    shown = f"({_pretty(base)})^{power}"
    steps = [("Expression to expand", shown)]
    if (n, power) == (2, 2):
        a, b = ts
        s = 1
        if b.could_extract_minus_sign():
            b, s = -b, -1
        name = "(a + b)^2 = a^2 + 2ab + b^2" if s == 1 else "(a - b)^2 = a^2 - 2ab + b^2"
        parts = [a**2, s * 2 * a * b, b**2]
        steps += [("Identity", name), ("Here", f"a = {S(a)}, b = {S(b)}"),
                  ("a^2, " + ("2ab" if s == 1 else "-2ab") + ", b^2", ", ".join(S(sp.expand(p)) for p in parts))]
    elif (n, power) == (3, 2):
        a, b, c = ts
        parts = [a**2, b**2, c**2, 2 * a * b, 2 * b * c, 2 * c * a]
        steps += [("Identity", "(a + b + c)^2 = a^2 + b^2 + c^2 + 2ab + 2bc + 2ca"),
                  ("Here", f"a = {S(a)}, b = {S(b)}, c = {S(c)}"),
                  ("a^2, b^2, c^2", ", ".join(S(sp.expand(p)) for p in parts[:3])),
                  ("2ab, 2bc, 2ca", ", ".join(S(sp.expand(p)) for p in parts[3:]))]
    else:
        a, b = ts
        s = 1
        if b.could_extract_minus_sign():
            b, s = -b, -1
        name = "(a + b)^3 = a^3 + 3a^2b + 3ab^2 + b^3" if s == 1 else "(a - b)^3 = a^3 - 3a^2b + 3ab^2 - b^3"
        parts = [a**3, s * 3 * a**2 * b, 3 * a * b**2, s * b**3]
        steps += [("Identity", name), ("Here", f"a = {S(a)}, b = {S(b)}"),
                  ("The four parts", ", ".join(S(sp.expand(p)) for p in parts))]
    total = sp.expand(sum(parts))
    steps.append(("Add the parts", S(total)))
    if "." in str(base):
        dec = []
        for t in sp.Add.make_args(total):
            cf, mon = t.as_coeff_Mul()
            dec.append(_num(cf) + ("" if mon == 1 else "*" + S(mon)))
        steps.append(("Same result with decimal coefficients", " + ".join(dec)))
    target = sp.expand(sp.nsimplify(target, rational=True))
    assert sp.expand(total - target) == 0 and same_everywhere(total, target)
    steps.append(("Check: equals the power at 14 random exact values", "passed (negatives and fractions included)"))
    return steps


def square_number(n, parts):
    """n^2 by (a+b)^2, (a-b)^2 or (a+b+c)^2 for a chosen split of n, e.g. 43 = 40 + 3, 29 = 30 - 1, 119 = 100 + 10 + 9."""
    parts = list(parts)
    assert sum(parts) == n and len(parts) in (2, 3) and parts[0] > 0
    steps = [(f"Split {n}", f"{n} = {_sum_text(parts)}")]
    if len(parts) == 2:
        a, b = parts
        if b > 0:
            steps.append(("Identity (a + b)^2 = a^2 + 2ab + b^2", f"a = {a}, b = {b}"))
            vals = [a * a, 2 * a * b, b * b]
            steps.append(("a^2, 2ab, b^2", f"{a}^2 = {a * a}, 2 x {a} x {b} = {2 * a * b}, {b}^2 = {b * b}"))
        else:
            steps.append(("Identity (a - b)^2 = a^2 - 2ab + b^2", f"a = {a}, b = {-b}"))
            vals = [a * a, -2 * a * (-b), b * b]
            steps.append(("a^2, 2ab, b^2", f"{a}^2 = {a * a}, 2 x {a} x {-b} = {2 * a * (-b)}, {-b}^2 = {b * b}"))
    else:
        a, b, c = parts
        steps.append(("Identity (a + b + c)^2 = a^2 + b^2 + c^2 + 2ab + 2bc + 2ca", f"a = {a}, b = {b}, c = {c}"))
        vals = [a * a, b * b, c * c, 2 * a * b, 2 * b * c, 2 * c * a]
        steps.append(("Squares", f"{a * a}, {b * b}, {c * c}"))
        steps.append(("Cross terms 2ab, 2bc, 2ca", f"{2 * a * b}, {2 * b * c}, {2 * c * a}"))
    tot = sum(vals)
    assert tot == n * n
    steps.append(("Add", f"{_sum_text(vals)} = {tot}"))
    steps.append(("Check by direct multiplication", f"{n} x {n} = {n * n}"))
    return steps


def cube_number(n, parts):
    """n^3 (n may be negative: (-107)^3 = -(107)^3) by (a+b)^3 or (a-b)^3 for a split of |n|."""
    m = abs(n)
    a, b = parts
    assert a + b == m and a > 0
    steps = []
    if n < 0:
        steps.append((f"Negative number", f"({n})^3 = -({m})^3"))
    if b > 0:
        steps.append((f"Split {m}", f"{m} = {a} + {b}"))
        steps.append(("Identity (a + b)^3 = a^3 + 3a^2b + 3ab^2 + b^3", f"a = {a}, b = {b}"))
        vals = [a**3, 3 * a * a * b, 3 * a * b * b, b**3]
    else:
        steps.append((f"Split {m}", f"{m} = {a} - {-b}"))
        steps.append(("Identity (a - b)^3 = a^3 - 3a^2b + 3ab^2 - b^3", f"a = {a}, b = {-b}"))
        vals = [a**3, -3 * a * a * (-b), 3 * a * b * b, -((-b) ** 3)]
    steps.append(("The four parts", ", ".join(map(str, vals))))
    tot = sum(vals)
    assert tot == m**3
    steps.append((f"Add: {m}^3", f"{_sum_text(vals)} = {tot}"))
    res = -tot if n < 0 else tot
    if n < 0:
        steps.append((f"So ({n})^3 is minus that", f"{res}"))
    assert res == n**3
    steps.append(("Check by direct multiplication", f"({n})^3 = {n**3}"))
    return steps


def product_by_identity(m, n, x=None):
    """m x n without multiplying: (a+b)(a-b) when both are equally far from a middle number, else (x+a)(x+b)."""
    steps = []
    if x is None:
        assert (m + n) % 2 == 0
        lo, hi = sorted((m, n))
        c, d = (m + n) // 2, (hi - lo) // 2
        steps += [("Both numbers are the same distance from the middle", f"{lo} = {c} - {d}, {hi} = {c} + {d}"),
                  ("Identity (a + b)(a - b) = a^2 - b^2", f"a = {c}, b = {d}"),
                  ("a^2 and b^2", f"{c * c} and {d * d}"),
                  ("a^2 - b^2", f"{c * c} - {d * d} = {c * c - d * d}")]
        assert c * c - d * d == m * n
    else:
        a, b = m - x, n - x
        steps += [("Write each number near the round number x", f"{m} = {x} {'+' if a >= 0 else '-'} {abs(a)}, {n} = {x} {'+' if b >= 0 else '-'} {abs(b)}"),
                  ("Identity (x + a)(x + b) = x^2 + (a + b)x + ab", f"x = {x}, a = {a}, b = {b}"),
                  ("x^2, (a + b)x, ab", f"{x * x}, ({a + b})({x}) = {(a + b) * x}, {a * b}")]
        tot = x * x + (a + b) * x + a * b
        assert tot == m * n
        steps.append(("Add", f"{_sum_text([x * x, (a + b) * x, a * b])} = {tot}"))
    steps.append(("Check by direct multiplication", f"{m} x {n} = {m * n}"))
    return steps


def identity_numeric_check(lhs, rhs, points):
    """Test an identity at chosen values (negatives, fractions): both sides exactly."""
    L, Rr = P(lhs), P(rhs)
    assert sp.expand(L - Rr) == 0
    steps = []
    for pt in points:
        vals = {sp.Symbol(k): sp.nsimplify(v) for k, v in pt.items()}
        l, r = L.subs(vals), Rr.subs(vals)
        assert l == r
        at = ", ".join(f"{k} = {v}" for k, v in pt.items())
        steps.append((f"{at}", f"left side = {_num(l)}, right side = {_num(r)}"))
    steps.append(("Both sides agree at every chosen point", "and the algebra proves it for all values"))
    return steps


def identity_or_not(lhs, rhs, corrected=None):
    """Is lhs = rhs an identity?  Expand both; when they differ, give a counter-example."""
    L, Rr = P(lhs), P(rhs)
    eL, eR = sp.expand(L), sp.expand(Rr)
    steps = [("Left side expanded", S(eL)), ("Right side expanded", S(eR))]
    if eL == eR:
        assert same_everywhere(L, Rr)
        steps.append(("The two sides are equal for all values", "yes, it is an identity"))
        return steps
    diff = sp.expand(eL - eR)
    syms = sorted(diff.free_symbols, key=str)
    pt = None
    for vals in itertools.product([1, 2, -1, 0, 3], repeat=len(syms)):
        d = dict(zip(syms, vals))
        if L.subs(d) != Rr.subs(d):
            pt = d
            break
    assert pt is not None
    steps.append(("Left side minus right side", S(diff)))
    steps.append(("Counter-example", ", ".join(f"{k} = {v}" for k, v in pt.items()) + f": left = {L.subs(pt)}, right = {Rr.subs(pt)}"))
    steps.append(("So it is not an identity", "the two sides differ for some values"))
    if corrected:
        cl, cr = P(corrected[0]), P(corrected[1])
        assert sp.expand(cl - cr) == 0 and same_everywhere(cl, cr)
        steps.append(("A nearby true identity", f"{corrected[0].replace('*', '')} = {S(sp.expand(cr))}".replace("**", "^")))
    return steps


def squares_pattern(k):
    """Consecutive squares: three of them give 2 (outer sum minus twice the middle); four give 4 (outer minus inner)."""
    n = sp.Symbol("n")
    steps = []
    if k == 3:
        for m in (1, 2, 4):
            s_ = [(m + j) ** 2 for j in range(3)]
            steps.append((f"Squares {s_[0]}, {s_[1]}, {s_[2]}", f"({s_[0]} + {s_[2]}) - 2 x {s_[1]} = {s_[0] + s_[2]} - {2 * s_[1]} = {s_[0] + s_[2] - 2 * s_[1]}"))
            assert s_[0] + s_[2] - 2 * s_[1] == 2
        e = sp.expand((n - 1) ** 2 + (n + 1) ** 2)
        assert e == 2 * n**2 + 2 and sp.expand(e - 2 * n**2) == 2
        steps += [("Three consecutive numbers", "n - 1, n, n + 1"),
                  ("Smallest square plus largest square", f"(n - 1)^2 + (n + 1)^2 = {S(e)}"),
                  ("Subtract twice the middle square 2n^2", "2n^2 + 2 - 2n^2 = 2"),
                  ("So the result is always 2", "proved for every n")]
        for v in range(-30, 31):
            assert (v - 1) ** 2 + (v + 1) ** 2 - 2 * v**2 == 2
        steps.append(("Checked for every whole number n from -30 to 30", "no exception"))
    else:
        for m in (1, 2, 5):
            s_ = [(m + j) ** 2 for j in range(4)]
            steps.append((f"Squares {s_[0]}, {s_[1]}, {s_[2]}, {s_[3]}", f"({s_[0]} + {s_[3]}) - ({s_[1]} + {s_[2]}) = {s_[0] + s_[3]} - {s_[1] + s_[2]} = {s_[0] + s_[3] - s_[1] - s_[2]}"))
            assert s_[0] + s_[3] - s_[1] - s_[2] == 4
        e = sp.expand(n**2 + (n + 3) ** 2 - (n + 1) ** 2 - (n + 2) ** 2)
        assert e == 4
        e2 = sp.expand(n**2 - 3 * (n + 1) ** 2 + 3 * (n + 2) ** 2 - (n + 3) ** 2)
        assert e2 == 0
        steps += [("Four consecutive numbers", "n, n + 1, n + 2, n + 3"),
                  ("Outer squares minus inner squares", f"n^2 + (n + 3)^2 - (n + 1)^2 - (n + 2)^2 = {S(e)}"),
                  ("Pattern found", "always 4"),
                  ("Another pattern: weights 1, -3, 3, -1", f"n^2 - 3(n + 1)^2 + 3(n + 2)^2 - (n + 3)^2 = {S(e2)}"),
                  ("Example 1, 4, 9, 16", f"1 - 12 + 27 - 16 = {1 - 12 + 27 - 16}")]
        for v in range(-30, 31):
            assert v**2 + (v + 3) ** 2 - (v + 1) ** 2 - (v + 2) ** 2 == 4
            assert v**2 - 3 * (v + 1) ** 2 + 3 * (v + 2) ** 2 - (v + 3) ** 2 == 0
        steps.append(("Checked for every whole number n from -30 to 30", "both patterns hold"))
    return steps


def squares_ending_5(ns):
    """Sridharacharya: n^2 = (n + 5)(n - 5) + 25 for n = 35, 65, 85, 105: the pattern is 100 t (t + 1) + 25."""
    t = sp.Symbol("t")
    assert sp.expand((10 * t + 5) ** 2 - (100 * t * (t + 1) + 25)) == 0
    steps = []
    for n in ns:
        assert n % 10 == 5
        tt = n // 10
        res = (n + 5) * (n - 5) + 25
        assert res == n * n == 100 * tt * (tt + 1) + 25
        steps.append((f"{n}^2 = ({n} + 5)({n} - 5) + 5^2", f"{n + 5} x {n - 5} + 25 = {(n + 5) * (n - 5)} + 25 = {res}"))
        steps.append((f"   tens part t = {tt}", f"{tt} x {tt + 1} = {tt * (tt + 1)}, then write 25: {res}"))
    steps.append(("Pattern for a number ending in 5, n = 10t + 5", "(10t + 5)^2 = 100t^2 + 100t + 25 = 100 t(t + 1) + 25"))
    steps.append(("In words", "multiply t by (t + 1) and write 25 after it"))
    for v in range(0, 300):
        assert (10 * v + 5) ** 2 == 100 * v * (v + 1) + 25
    steps.append(("Checked for t = 0 to 299", "no exception"))
    return steps


def four_squares_identity():
    """Squares of side a+b+c, a+b-c, a-b+c, a-b-c add up to 4a^2 + 4b^2 + 4c^2 = (2a)^2 + (2b)^2 + (2c)^2."""
    a, b, c = sp.symbols("a b c")
    sides = [a + b + c, a + b - c, a - b + c, a - b - c]
    tot = sp.expand(sum(s**2 for s in sides))
    assert tot == 4 * a**2 + 4 * b**2 + 4 * c**2
    steps = [("Sides read from the figure labels", "a + b + c, a + b - c, a - b + c, a - b - c, and 2a, 2b, 2c")]
    for s in sides:
        steps.append((f"({S(s)})^2", S(sp.expand(s**2))))
    steps += [("Add the four squares", S(tot)),
              ("In terms of the bottom row sides", "(2a)^2 + (2b)^2 + (2c)^2"),
              ("Identity", "(a + b + c)^2 + (a + b - c)^2 + (a - b + c)^2 + (a - b - c)^2 = (2a)^2 + (2b)^2 + (2c)^2 (my reading of the figure labels)"),
              ("Check", "equal at 14 random exact points")]
    assert same_everywhere(sum(s**2 for s in sides), 4 * a**2 + 4 * b**2 + 4 * c**2)
    return steps


def square_of_three_geometry(a, b, c):
    """Fig 4.4: a square of side a+b+c is cut into 3 squares and 6 rectangles."""
    A, B, C = sp.symbols("a b c")
    assert sp.expand((A + B + C) ** 2 - (A**2 + B**2 + C**2 + 2 * A * B + 2 * B * C + 2 * C * A)) == 0
    pieces = [("square a x a", a * a), ("square b x b", b * b), ("square c x c", c * c),
              ("two rectangles a x b", 2 * a * b), ("two rectangles b x c", 2 * b * c), ("two rectangles c x a", 2 * c * a)]
    tot = sum(v for _, v in pieces)
    assert tot == (a + b + c) ** 2
    steps = [("Cut the big square along the lines a | b | c", "3 squares on the diagonal and 6 rectangles")]
    steps += [(n_, str(v)) for n_, v in pieces]
    steps.append((f"Total for a = {a}, b = {b}, c = {c}", f"{_sum_text([v for _, v in pieces])} = {tot} = ({a} + {b} + {c})^2 = {(a + b + c) ** 2}"))
    steps.append(("Labelling", "a^2, b^2, c^2 on the diagonal; ab, bc, ca each appear twice off it"))
    return steps


def cube_of_binomial_geometry(a, b):
    """Fig 4.9/4.10: a cube of edge a+b is cut into 2 cubes and 6 cuboids."""
    A, B = sp.symbols("a b")
    assert sp.expand((A + B) ** 3 - (A**3 + 3 * A**2 * B + 3 * A * B**2 + B**3)) == 0
    pieces = [("1 cube a x a x a", a**3), ("3 cuboids a x a x b", 3 * a * a * b), ("3 cuboids a x b x b", 3 * a * b * b), ("1 cube b x b x b", b**3)]
    tot = sum(v for _, v in pieces)
    assert tot == (a + b) ** 3
    steps = [("A cube of edge a + b splits into", "2 cubes and 6 cuboids")]
    steps += [(n_, str(v)) for n_, v in pieces]
    steps.append((f"Total for a = {a}, b = {b}", f"{_sum_text([v for _, v in pieces])} = {tot} = ({a} + {b})^3 = {(a + b) ** 3}"))
    return steps


# ---- factorising with identities ----
def factor_identity(text, kind, g=1):
    """Factor by comparing with an identity.  kind: 'square' (a+-b)^2, 'square3' (a+b+c)^2 with signs, 'diff2' a^2-b^2,
    'cube-sum', 'cube-diff', 'cube' (a+-b)^3, 'cubes3' a^3+b^3+c^3-3abc.  g: common factor taken out first."""
    expr = P(text)
    g = sp.nsimplify(g)
    inner = sp.expand(expr / g)
    steps = [("Expression", _pretty(text))]
    if g != 1:
        steps.append((f"Common factor {S(g)} taken out", f"{S(g)} x ({S(inner)})"))
    ts = [sp.expand(x_ / g) for x_ in _terms(text)]     # terms in the order written
    assert sp.expand(sp.Add(*ts) - inner) == 0
    if kind == "square":
        assert len(ts) == 3
        found = None
        for i, j in itertools.permutations(range(3), 2):
            if i > j:
                continue
            ra, rb = _root_term(ts[i], 2), _root_term(ts[j], 2)
            k3 = [x for x in range(3) if x not in (i, j)][0]
            if ra is None or rb is None:
                continue
            for s in (1, -1):
                if sp.expand(ts[k3] - s * 2 * ra * rb) == 0:
                    found = (ra, rb, s, ts[i], ts[j], ts[k3])
                    break
            if found:
                break
        assert found, "not a perfect square trinomial"
        a, b, s, ta, tb, tm = found
        steps += [("Squares in the expression", f"{S(ta)} = ({S(a)})^2 and {S(tb)} = ({S(b)})^2"),
                  ("Check the middle term 2ab", f"2({S(a)})({S(b)}) = {S(sp.expand(2 * a * b))}" + ("" if s == 1 else f", the middle term is {S(tm)}, so use minus")),
                  ("Identity", "a^2 + 2ab + b^2 = (a + b)^2" if s == 1 else "a^2 - 2ab + b^2 = (a - b)^2")]
        fac = f"{_gfac(g)}{_pw([a, s * b], 2)}"
        res = g * (a + s * b) ** 2
    elif kind == "square3":
        assert len(ts) == 6
        sq = [(t, _root_term(t, 2)) for t in ts]
        sq = [(t, r) for t, r in sq if r is not None]
        assert len(sq) == 3, "need exactly three perfect squares"
        a, b, c = [r for _, r in sq]
        sol = None
        for sb, sc in itertools.product((1, -1), repeat=2):
            if sp.expand((a + sb * b + sc * c) ** 2 - inner) == 0:
                sol = (sb, sc)
                break
        assert sol, "not a perfect square of a trinomial"
        sb, sc = sol
        steps += [("The three squares", ", ".join(f"{S(t)} = ({S(r)})^2" for t, r in sq)),
                  ("Signs from the cross terms 2ab, 2bc, 2ca", f"a = {S(a)}, b = {S(sb * b)}, c = {S(sc * c)}"),
                  ("Identity", "a^2 + b^2 + c^2 + 2ab + 2bc + 2ca = (a + b + c)^2")]
        fac = f"{_gfac(g)}{_pw([a, sb * b, sc * c], 2)}"
        res = g * (a + sb * b + sc * c) ** 2
    elif kind == "diff2":
        assert len(ts) == 2
        pos = [t for t in ts if not t.could_extract_minus_sign()]
        neg = [t for t in ts if t.could_extract_minus_sign()]
        assert len(pos) == 1 and len(neg) == 1
        a, b = _root_term(pos[0], 2), _root_term(-neg[0], 2)
        assert a is not None and b is not None
        steps += [("Two squares, one subtracted", f"{S(pos[0])} = ({S(a)})^2 and {S(-neg[0])} = ({S(b)})^2"),
                  ("Identity", "a^2 - b^2 = (a + b)(a - b)")]
        fac = f"{_gfac(g)}({_join_terms([a, b])})({_join_terms([a, -b])})"
        res = g * (a + b) * (a - b)
    elif kind in ("cube-sum", "cube-diff"):
        assert len(ts) == 2
        a, b = _root_term(ts[0], 3), _root_term(ts[1], 3)
        if kind == "cube-sum":
            assert a is not None and b is not None
            q = a**2 - a * b + b**2
            steps += [("Two cubes", f"{S(ts[0])} = ({S(a)})^3 and {S(ts[1])} = ({S(b)})^3"),
                      ("Identity", "a^3 + b^3 = (a + b)(a^2 - ab + b^2)")]
            fac = f"{_gfac(g)}({_join_terms([a, b])})({_join_terms([sp.expand(a**2), sp.expand(-a * b), sp.expand(b**2)])})"
            res = g * (a + b) * q
        else:
            pos = [t for t in ts if not t.could_extract_minus_sign()]
            neg = [t for t in ts if t.could_extract_minus_sign()]
            assert len(pos) == 1 and len(neg) == 1
            a, b = _root_term(pos[0], 3), _root_term(-neg[0], 3)
            assert a is not None and b is not None
            q = a**2 + a * b + b**2
            steps += [("Two cubes, one subtracted", f"{S(pos[0])} = ({S(a)})^3 and {S(-neg[0])} = ({S(b)})^3"),
                      ("Identity", "a^3 - b^3 = (a - b)(a^2 + ab + b^2)")]
            fac = f"{_gfac(g)}({_join_terms([a, -b])})({_join_terms([sp.expand(a**2), sp.expand(a * b), sp.expand(b**2)])})"
            res = g * (a - b) * q
    elif kind == "cube":
        assert len(ts) == 4
        cubes = [(t, _root_term(t, 3)) for t in ts]
        cubes = [(t, r) for t, r in cubes if r is not None]
        sol = None
        for (t1, r1), (t2, r2) in itertools.combinations(cubes, 2):
            if sp.expand((r1 + r2) ** 3 - inner) == 0:
                sol = (r1, r2, t1, t2)
                break
        assert sol, "not a perfect cube of a binomial"
        a, b, t1, t2 = sol
        if b.could_extract_minus_sign():
            sgn = -1
            bb = -b
        else:
            sgn, bb = 1, b
        steps += [("The two cube terms", f"{S(t1)} = ({S(a)})^3 and {S(t2)} = ({S(b)})^3"),
                  ("Check the other two terms", "3a^2b and 3ab^2 match" if sgn == 1 else "3a^2(-b) and 3a(-b)^2 match with b = " + S(bb)),
                  ("Identity", "a^3 + 3a^2b + 3ab^2 + b^3 = (a + b)^3" if sgn == 1 else "a^3 - 3a^2b + 3ab^2 - b^3 = (a - b)^3")]
        fac = f"{_gfac(g)}{_pw([a, sgn * bb], 3)}"
        res = g * (a + b) ** 3
    elif kind == "cubes3":
        cubes = [(t, _root_term(t, 3)) for t in ts]
        cubes = [(t, r) for t, r in cubes if r is not None]
        assert len(cubes) == 3
        a, b, c = [r for _, r in cubes]
        assert sp.expand(a**3 + b**3 + c**3 - 3 * a * b * c - inner) == 0, "not of the form a^3 + b^3 + c^3 - 3abc"
        q = sp.expand(a**2 + b**2 + c**2 - a * b - b * c - c * a)
        steps += [("Three cubes", ", ".join(f"{S(t)} = ({S(r)})^3" for t, r in cubes)),
                  ("The remaining term is -3abc", f"-3({S(a)})({S(b)})({S(c)}) = {S(sp.expand(-3 * a * b * c))}"),
                  ("Identity", "a^3 + b^3 + c^3 - 3abc = (a + b + c)(a^2 + b^2 + c^2 - ab - bc - ca)")]
        fac = f"{_gfac(g)}({_join_terms([a, b, c])})({_join_terms(list(sp.Add.make_args(q)))})"
        res = g * (a + b + c) * q
    else:
        raise ValueError(kind)
    assert sp.expand(res - expr) == 0 and same_everywhere(res, expr)
    steps.append(("Factorised form", fac))
    steps.append(("Check: multiply the factors back", "equals the original at 14 random exact values"))
    return steps


def factor_quadratic(text):
    """Split the middle term: ax^2 + bx + c, find m + n = b with mn = ac, group, factor."""
    expr = P(text)
    xs = sorted(expr.free_symbols, key=str)
    assert len(xs) == 1
    x = xs[0]
    A, B, C = [sp.nsimplify(c) for c in sp.Poly(expr, x).all_coeffs()]
    mm = sp.Symbol("mm")
    roots = sp.solve(mm**2 - B * mm + A * C, mm)
    steps = [("Compare with ax^2 + bx + c", f"a = {_num(A)}, b = {_num(B)}, c = {_num(C)}"),
             ("Need two numbers with sum b and product ac", f"sum = {_num(B)}, product = {_num(A * C)}")]
    rat = [r for r in roots if r.is_Rational]
    if len(rat) != 2:
        fl = sp.factor_list(expr)
        steps.append(("No two such rational numbers", "the quadratic does not factor over the rational numbers"))
        assert len(fl[1]) == 1
        return steps
    m, n = sorted(rat)
    assert m + n == B and m * n == A * C
    steps.append(("The numbers are", f"{S(m)} and {S(n)}  (check: {S(m)} + {S(n)} = {S(B)}, {S(m)} x {S(n)} = {S(A * C)})"))
    split = [A * x**2, m * x, n * x, C]
    steps.append(("Split the x term", f"{_join_terms(split)}"))
    fac = None
    for p, q in ((m, n), (n, m)):
        g1, g2 = sp.factor_terms(A * x**2 + p * x), sp.factor_terms(q * x + C)
        b1 = [f for f in sp.Mul.make_args(g1) if f.is_Add]
        b2 = [f for f in sp.Mul.make_args(g2) if f.is_Add]
        if b1 and b2:
            br = b1[0]
            c1 = sp.cancel(g1 / br)
            k = sp.cancel(g2 / br)
            if k.is_Rational and sp.expand(c1 * br - g1) == 0 and sp.expand(k * br - g2) == 0:
                first = (S(c1) + f"({S(br)})") if c1 != 1 else f"({S(br)})"
                second = (" + " if k > 0 else " - ") + (S(abs(k)) if abs(k) != 1 else "") + f"({S(br)})"
                steps.append(("Group in pairs, take out common factors", first + second))
                steps.append(("Take out the common bracket", f"({S(br)})({_join_terms([c1, k])})"))
                fac = f"({S(br)})({_join_terms([c1, k])})"
                res = br * (c1 + k)
                break
    if fac is None:
        c_, fl = sp.factor_list(expr)
        fac = (_gfac(c_) if c_ != 1 else "") + "".join(f"({S(f)})" + (f"^{k_}" if k_ > 1 else "") for f, k_ in fl)
        res = sp.Mul(c_, *[f**k_ for f, k_ in fl])
    assert sp.expand(res - expr) == 0
    steps.append(("Factors", fac))
    steps.append(("Check: multiply back", S(sp.expand(res))))
    return steps


def split_options(text):
    """Algebra tiles: which splits of the x term give a rectangle?  For x^2 + bx + c: m + n = b, and a rectangle needs mn = c."""
    expr = P(text)
    x = sorted(expr.free_symbols, key=str)[0]
    _, b, c = [int(v) for v in sp.Poly(expr, x).all_coeffs()]
    steps = [("Expression", f"{S(expr)}, split {b}x as mx + nx; the m x n unit tiles must fill the corner")]
    ok = []
    for m in range(1, b // 2 + 1):
        n = b - m
        good = (m * n == c)
        steps.append((f"{b}x = {m}x + {n}x", f"{m} x {n} = {m * n}" + (f", equals {c}: rectangle (x + {m})(x + {n})" if good else f", not {c}: no rectangle")))
        if good:
            ok.append((m, n))
    assert len(ok) <= 1
    if ok:
        m, n = ok[0]
        assert sp.expand((x + m) * (x + n) - expr) == 0
    steps.append(("Only one split works", "only the pair with product equal to the constant forms a rectangle" if ok else "none works"))
    return steps


def quadratic_product_general():
    """(x + a)(x + b) = x^2 + (a + b)x + ab and (px + a)(qx + b) = pq x^2 + (pb + qa)x + ab, checked on the tile example."""
    x, a, b, p, q = sp.symbols("x a b p q")
    g1 = sp.expand((x + a) * (x + b))
    assert sp.expand(g1 - (x**2 + (a + b) * x + a * b)) == 0
    assert sp.expand((x + 6) * (x + 7)) == x**2 + 13 * x + 42 and sp.expand((x + 3) * (x + 4)) == x**2 + 7 * x + 12
    g2 = sp.expand((p * x + a) * (q * x + b))
    assert sp.expand(g2 - (p * q * x**2 + (p * b + q * a) * x + a * b)) == 0
    ex = sp.expand((2 * x + 3) * (3 * x + 1))
    assert sp.expand(ex - (6 * x**2 + 11 * x + 3)) == 0
    return [("(x + 3)(x + 4) and (x + 6)(x + 7)", "x^2 + 7x + 12 and x^2 + 13x + 42"),
            ("General pattern", "(x + a)(x + b) = x^2 + bx + ax + ab = x^2 + (a + b)x + ab"),
            ("Distributive property on (px + a)(qx + b)", "= pqx^2 + pbx + qax + ab = pqx^2 + (pb + qa)x + ab"),
            ("Fill the blanks", "(px + a)(qx + b) = (pq)x^2 + (pb + qa)x + ab"),
            ("Tile example p = 2, a = 3, q = 3, b = 1", f"(2x + 3)(3x + 1) = {S(ex)}"),
            ("Verify with the distributive property", "2x(3x) + 2x(1) + 3(3x) + 3(1) = 6x^2 + 2x + 9x + 3 = 6x^2 + 11x + 3")]


def divide_out(text, factor):
    """Find the missing factor: (?)(x + 1) = 3x^2 - 4x - 7."""
    expr, f = P(text), P(factor)
    xs = sorted(expr.free_symbols, key=str)
    q, r = sp.div(sp.Poly(expr, *xs), sp.Poly(f, *xs))
    assert r.is_zero, "the given factor does not divide the expression"
    quo = q.as_expr()
    assert sp.expand(quo * f - expr) == 0
    return [("Divide the expression by the known factor", f"({S(expr)}) / ({S(f)})"),
            ("Quotient (remainder is 0)", S(quo)),
            ("Check", f"({S(quo)})({S(f)}) = {S(sp.expand(quo * f))}"),
            ("So the missing factor is", S(quo))]


# ---- rational expressions ----
def _fl_text(expr):
    """Factored form with every factor in brackets, e.g. 3(p - 3q)(p + 2q)."""
    c, fl = sp.factor_list(sp.expand(expr))
    pre = "" if c == 1 else ("-" if c == -1 else _gfac(c))
    return pre + "".join(f"({S(f)})" + (f"^{k}" if k > 1 else "") for f, k in fl) if fl else S(c)


def rational_simplify(num, den, expected, num_fac=None, den_fac=None, common=None, notes=()):
    """Factor numerator and denominator, cancel the common factor (assumed non-zero), compare with the expected form.
    Optional: num_fac / den_fac are the factorisations as the book writes them (checked by expansion), common is the factor
    that cancels, notes is a list of (description, left, right) rewrites shown first (each checked)."""
    N, D = P(num), P(den)
    nf, df = sp.expand(N), sp.expand(D)
    steps = [("Expression", f"({_pretty(num)}) / ({_pretty(den)})".replace("**", "^"))]
    for desc, lt, rt in notes:
        assert sp.expand(P(lt) - P(rt)) == 0, (lt, rt)
        steps.append((desc, f"{_pretty(lt)} = {_pretty(rt)}"))
    if num_fac is not None and den_fac is not None:
        assert sp.expand(P(num_fac) - N) == 0 and sp.expand(P(den_fac) - D) == 0
        steps.append(("Factor the numerator", _pretty(num_fac)))
        steps.append(("Factor the denominator", _pretty(den_fac)))
    else:
        steps.append(("Factor the numerator", _fl_text(nf)))
        steps.append(("Factor the denominator", _fl_text(df)))
    syms = sorted((nf.free_symbols | df.free_symbols), key=str)
    g = sp.factor(sp.gcd(sp.Poly(nf, *syms), sp.Poly(df, *syms)).as_expr())
    gc = sp.factor_list(g)
    exp_ = P(expected)
    if g.is_number:
        steps.append(("Common factor of numerator and denominator", "none: the fraction is already in lowest terms"))
        assert same_everywhere(sp.cancel(N / D), exp_)
        steps.append(("Simplified form", expected.replace("*", "")))
    else:
        if common is not None:
            assert sp.expand(sp.cancel(N / P(common)) * P(common) - N) == 0 and sp.cancel(D / P(common)).is_polynomial(*syms)
            assert sp.expand(P(common) - g) == 0 or sp.expand(P(common) + g) == 0
            steps.append(("Common factor (assumed not equal to 0)", _pretty(common)))
        else:
            common_list = [f for f, k in gc[1]]
            steps.append(("Common factor (assumed not equal to 0)", " and ".join(f"({S(f)})" for f in common_list)))
        if num_fac is not None and den_fac is not None:
            steps.append(("Cancel it, giving the simplified form", expected.replace("*", "")))
        else:
            n2, d2 = sp.fraction(sp.cancel(N / D))
            steps.append(("Cancel it", (f"{_fl_text(n2)} / {_fl_text(d2)}" if d2 != 1 else _fl_text(n2))))
            steps.append(("Simplified form", expected.replace("*", "")))
    pts = 0
    for vals in _rand_assignments(syms, 30):
        dv = D.subs(vals)
        if dv == 0 or sp.sympify(exp_.subs(vals)) in (sp.zoo, sp.nan):
            continue
        assert N.subs(vals) / dv == exp_.subs(vals)
        pts += 1
    assert pts >= 10
    steps.append((f"Check at {pts} random exact points", "original and simplified fractions agree (points where the denominator is 0 are skipped)"))
    return steps


def factor_completely(text, shape=None):
    """Take out the common factor, then factor what is left; list every factor.  shape: optional dimension note."""
    expr = P(text)
    steps = [("Expression", _pretty(text).replace("**", "^"))]
    ft = sp.factor_terms(expr)
    if ft != expr:
        steps.append(("Take out the common factor", S(ft)))
    c, fl = sp.factor_list(sp.expand(expr))
    steps.append(("Factor the rest completely", _fl_text(expr)))
    facs = ([c] if c != 1 else []) + [f for f, k in fl for _ in range(k)]
    # common monomial factors appear as separate factors such as p; keep them visible
    prod = sp.Mul(*facs)
    assert sp.expand(prod - expr) == 0 and same_everywhere(prod, expr)
    steps.append(("The factors are", ",  ".join(S(f) for f in facs)))
    steps.append(("Check: multiply back", "equals the original at 14 random exact values"))
    if shape:
        mono = c * sp.Mul(*[f for f, k in fl if len(sp.Add.make_args(f)) == 1 for _ in range(k)])
        others = [f for f, k in fl if len(sp.Add.make_args(f)) > 1 for _ in range(k)]
        dims = ([mono] if mono != 1 else []) + others
        assert sp.expand(sp.Mul(*dims) - expr) == 0
        steps.append((shape, ",  ".join(S(d) for d in dims)))
    return steps


def solve_by_factoring(lhs, rhs, positive=False, original=None):
    """Quadratic equation by factoring: lhs = rhs, roots, optional rejection of negative roots."""
    L, Rr = P(lhs), P(rhs)
    expr = sp.expand(L - Rr)
    x = sorted(expr.free_symbols, key=str)[0]
    steps = [("Equation", f"{S(L)} = {S(Rr)}"), ("Bring everything to one side", f"{S(expr)} = 0")]
    steps += factor_quadratic(S(expr))[2:]
    c, fl = sp.factor_list(expr)
    roots = []
    for f, k in fl:
        sol = sp.solve(f, x)
        assert len(sol) == 1
        roots.append(sol[0])
    steps.append(("A product is zero only if a factor is zero", " or ".join(f"{S(f)} = 0" for f, _ in fl)))
    steps.append(("Roots", ", ".join(f"{x} = {_num(r)}" for r in roots)))
    for r in roots:
        assert expr.subs(x, r) == 0
        if original:
            assert P(original[0]).subs(x, r) == P(original[1]).subs(x, r)
    keep = [r for r in roots if r > 0] if positive else roots
    if positive and len(keep) < len(roots):
        steps.append(("A length cannot be negative", "reject " + ", ".join(f"{x} = {_num(r)}" for r in roots if r <= 0)))
    steps.append(("Accepted", ", ".join(f"{x} = {_num(r)}" for r in keep)))
    if original:
        steps.append(("Check in the original equation", ";  ".join(f"{_num(P(original[0]).subs(x, r))} = {_num(P(original[1]).subs(x, r))}" for r in keep)))
    return steps


# ---- word problems and applications ----
def saira_rectangle(n_x2=1, n_x=8, n_1=15):
    """Tiles: a square of side x, strips x by 1, unit squares; the area as a product."""
    x = sp.Symbol("x")
    area = n_x2 * x**2 + n_x * x + n_1
    steps = [("Areas", f"x^2 tile: {n_x2} x x^2,  strips: {n_x} x x,  unit squares: {n_1} x 1"),
             ("Total area", S(area) + " sq. units")]
    steps += factor_quadratic(S(area))
    fl = sp.factor_list(area)[1]
    dims = [f for f, k in fl for _ in range(k)]
    assert len(dims) == 2 and sp.expand(dims[0] * dims[1] - area) == 0
    steps.append(("Length and breadth", f"{S(dims[1])} units and {S(dims[0])} units"))
    return steps


def pool_dimensions():
    """Breadth 4 m less than length, area 96 sq. m."""
    steps = [("Length x, breadth x - 4", "area x(x - 4) = 96")]
    steps += solve_by_factoring("x*(x-4)", "96", positive=True)
    x = 12
    assert x * (x - 4) == 96
    steps.append(("Length and breadth", f"length {x} m, breadth {x} - 4 = {x - 4} m"))
    return steps


def reciprocal_number(total):
    """A number plus its reciprocal equals 10/3."""
    tot = sp.nsimplify(total)
    x = sp.Symbol("x")
    eq_ = sp.expand((x**2 + 1) - tot * x)
    cleared = sp.expand(eq_ * tot.q)
    steps = [("Let the number be x", f"x + 1/x = {_num(tot)}"),
             ("Multiply by x and clear the fraction", f"{S(cleared)} = 0")]
    steps += solve_by_factoring(S(cleared), "0", original=("x+1/x", S(tot)))[2:]
    return steps


def path_area(side=40):
    """A path of width s around a square playground of the given side."""
    s = sp.Symbol("s")
    outer = (side + 2 * s) ** 2
    area = sp.expand(outer - side**2)
    fac = sp.factor(area)
    assert sp.expand(fac - area) == 0
    for v in range(0, 30):
        assert (side + 2 * v) ** 2 - side**2 == 4 * v * (v + side)
    return [("Side of the outer square", f"{side} + s + s = {side} + 2s"),
            ("Outer area", f"({side} + 2s)^2 = {S(sp.expand(outer))}"),
            ("Subtract the playground area", f"{side}^2 = {side**2}"),
            ("Area of the path", f"{S(area)} sq. metres"),
            ("Factorised", S(fac).replace("*", "")),
            ("Check for s = 0 to 29 with numbers", "agrees")]


def pool_length_from_area(area_text, width_text):
    """Divide the area by the width to get the length."""
    steps = divide_out(area_text, width_text)
    return steps


def factor_theorem_p_r():
    """x - 2 and x - 1/2 are factors of px^2 + 5x + r: show p = r."""
    p, r, x = sp.symbols("p r x")
    e1 = sp.Eq(p * 2**2 + 5 * 2 + r, 0)
    e2 = sp.Eq(p * sp.Rational(1, 4) + sp.Rational(5, 2) + r, 0)
    sol = sp.solve([e1, e2], [p, r], dict=True)[0]
    assert sol[p] == sol[r] == -2
    alt = sp.expand(p * (x - 2) * (x - sp.Rational(1, 2)))
    assert alt == p * x**2 - sp.Rational(5, 2) * p * x + p
    pv = sp.solve(sp.Eq(-sp.Rational(5, 2) * p, 5), p)[0]
    assert pv == -2
    chk = sp.expand(-2 * x**2 + 5 * x - 2)
    assert chk == sp.expand(-2 * (x - 2) * (x - sp.Rational(1, 2)))
    return [("Both are factors, so x = 2 and x = 1/2 make the expression 0", "put them in px^2 + 5x + r"),
            ("x = 2", "4p + 10 + r = 0"),
            ("x = 1/2", "p/4 + 5/2 + r = 0"),
            ("Subtract", "4p - p/4 + 10 - 5/2 = 0, so 15p/4 = -15/2"),
            ("Solve", f"p = {sol[p]}, then r = {sol[r]}"),
            ("So p = r", "both equal -2"),
            ("Second route: px^2 + 5x + r = p(x - 2)(x - 1/2)", f"= {S(alt)}; comparing, r = p and -5p/2 = 5, so p = r = -2"),
            ("Check", f"-2x^2 + 5x - 2 = -2(x - 2)(x - 1/2) = {S(chk)}")]


def symmetric_cubes(e1, e2=None, s2=None, e3=None):
    """From a+b+c = e1 and (ab+bc+ca = e2 or a^2+b^2+c^2 = s2): a^3+b^3+c^3-3abc = e1 (s2 - e2); with abc = e3 the sum of cubes."""
    e1 = sp.nsimplify(e1)
    steps = []
    if e2 is None:
        e2 = (e1**2 - sp.nsimplify(s2)) / 2
        steps += [("Square the sum: (x + y + z)^2 = x^2 + y^2 + z^2 + 2(xy + yz + zx)", f"{_num(e1**2)} = {_num(s2)} + 2(xy + xz + yz)"),
                  ("So xy + xz + yz", _num(e2))]
    else:
        e2 = sp.nsimplify(e2)
        s2 = e1**2 - 2 * e2
        steps += [("Square the sum to get x^2 + y^2 + z^2", f"{_num(e1)}^2 - 2({_num(e2)}) = {_num(s2)}")]
    steps.append(("Identity", "x^3 + y^3 + z^3 - 3xyz = (x + y + z)(x^2 + y^2 + z^2 - xy - xz - yz)"))
    diff = e1 * (s2 - e2)
    steps.append(("Substitute", f"{_num(e1)}({_num(s2)} - {_num(e2)}) = {_num(diff)}"))
    if e3 is not None:
        e3 = sp.nsimplify(e3)
        cubes = diff + 3 * e3
        steps.append(("Add 3xyz with xyz = " + _num(e3), f"x^3 + y^3 + z^3 = {_num(diff)} + 3({_num(e3)}) = {_num(cubes)}"))
        t = sp.Symbol("t")
        poly = sp.Poly(t**3 - e1 * t**2 + e2 * t - e3, t)
        # independent check by Newton's identity p3 = e1^3 - 3 e1 e2 + 3 e3
        assert cubes == e1**3 - 3 * e1 * e2 + 3 * e3
        rts = poly.nroots()
        if any(abs(sp.im(r_)) > 1e-9 for r_ in rts):
            steps.append(("My check on the data (not in the book)", f"no three real numbers have these values: the cubic t^3 - {_num(e1)}t^2 + {_num(e2)}t - {_num(e3)} has only one real root; the algebra still gives {_num(cubes)}"))
    else:
        if e1**2 < 3 * e2:
            steps.append(("My check on the data (not in the book)", f"for real numbers (a + b + c)^2 is at least 3(ab + bc + ca); here {_num(e1**2)} < {_num(3 * e2)}, so no real a, b, c exist; the identity still gives {_num(diff)}"))
    return steps


def cubes3_value(expr_text, a, b, c, condition):
    """Value of x^3 + y^3 + ... when a + b + c = 0 under the given condition (a^3 + b^3 + c^3 - 3abc form)."""
    E = P(expr_text)
    A, B, C = P(a), P(b), P(c)
    form = sp.expand(A**3 + B**3 + C**3 - 3 * A * B * C)
    assert sp.expand(E - form) == 0, "the expression is not a^3 + b^3 + c^3 - 3abc"
    lhs, rhs = condition
    x = sorted((P(lhs) - P(rhs)).free_symbols, key=str)[0]
    sol = sp.solve(sp.Eq(P(lhs), P(rhs)), x)
    s_ = sp.simplify((A + B + C).subs(x, sol[0]))
    steps = [("Expression", S(E)),
             ("Match with a^3 + b^3 + c^3 - 3abc", f"a = {S(A)}, b = {S(B)}, c = {S(C)}: -3abc = {S(sp.expand(-3 * A * B * C))}"),
             ("Identity", "a^3 + b^3 + c^3 - 3abc = (a + b + c)(a^2 + b^2 + c^2 - ab - bc - ca)"),
             ("Given", f"{S(P(lhs))} = {S(P(rhs))}"),
             ("Then a + b + c", f"{S(sp.expand(A + B + C))} = 0 under the condition")]
    assert s_ == 0
    other = [v for v in E.free_symbols if v != x]
    for k in range(-6, 7):
        d = {v: sp.Rational(k, 2) for v in other}
        d[x] = sol[0].subs(d)
        assert E.subs(d) == 0
    steps.append(("So the expression is (0) x (...)", "= 0"))
    steps.append(("Check by substituting the condition into the expression at 13 values", "gives 0 each time"))
    return steps


def cube_minus_n():
    """n^3 - n = (n - 1) n (n + 1): divisible by 6."""
    n = sp.Symbol("n")
    fac = sp.factor(n**3 - n)
    assert sp.expand(fac - (n**3 - n)) == 0
    for k in range(1, 3001):
        assert (k**3 - k) % 6 == 0 and (k**3 - k) == (k - 1) * k * (k + 1)
    return [("Factor", "n^3 - n = n(n^2 - 1) = n(n - 1)(n + 1)"),
            ("A product of three consecutive natural numbers", "(n - 1), n, (n + 1)"),
            ("Among any 3 consecutive numbers", "one is a multiple of 3"),
            ("Among any 2 consecutive numbers", "one is even, so the product is a multiple of 2"),
            ("2 and 3 have no common factor", "so the product is a multiple of 2 x 3 = 6"),
            ("Examples", "n = 2: 6, n = 3: 24, n = 4: 60, n = 5: 120, all multiples of 6"),
            ("Checked for n = 1 to 3000", "no exception")]


def dimensions_from_area(text, kind):
    """Rectangle sides from the area by factorisation."""
    steps = factor_identity(text, kind)
    expr = P(text)
    fl = sp.factor_list(sp.expand(expr))
    facs = [f for f, k in fl[1] for _ in range(k)]
    assert len(facs) == 2
    steps.append(("Length x breadth", f"({S(facs[0])}) and ({S(facs[1])}) units"))
    return steps


def factor_or_report(text, kind, corrected=None, g=1):
    """Try to factor with the named identity; if the expression does not fit, say so and show the nearest fit."""
    try:
        return factor_identity(text, kind, g)
    except AssertionError:
        expr = P(text)
        c, fl = sp.factor_list(sp.expand(expr))
        steps = [("Expression", _pretty(text)),
                 ("It does not fit the identity as printed", "the cross terms do not match the three squares"),
                 ("Factors found by the computer algebra system", "none: " + _fl_text(expr))]
        assert len(fl) == 1 and fl[0][1] == 1 and c == 1, "expected an irreducible expression"
        if corrected:
            steps.append(("Likely misprint: swap two cross terms", _pretty(corrected)))
            steps += factor_identity(corrected, kind, g)[1:]
        return steps


def xminusy_factor_of_powers(n):
    """x - y is a factor of x^n - y^n: x^n - y^n = (x - y)(x^(n-1) + x^(n-2) y + ... + y^(n-1))."""
    x, y = sp.symbols("x y")
    q = sum(x ** (n - 1 - i) * y**i for i in range(n))
    assert sp.expand((x - y) * q - (x**n - y**n)) == 0
    steps = []
    if n == 4:
        assert sp.expand((x**2 - y**2) * (x**2 + y**2) - (x**4 - y**4)) == 0
        steps += [("x^4 - y^4 = (x^2)^2 - (y^2)^2", "= (x^2 - y^2)(x^2 + y^2)"),
                  ("x^2 - y^2 = (x - y)(x + y), so", "x^4 - y^4 = (x - y)(x + y)(x^2 + y^2)")]
    steps.append((f"x^{n} - y^{n}", f"= (x - y)({S(q)})"))
    steps.append(("Check by multiplying", S(sp.expand((x - y) * q))))
    steps.append(("So x - y is a factor of", f"x^{n} - y^{n}"))
    for a in range(-5, 6):
        for b in range(-5, 6):
            assert (a**n - b**n) % (a - b) == 0 if a != b else True
    steps.append(("Checked on whole numbers from -5 to 5", "x - y divides x^n - y^n each time"))
    return steps


# ---------------------------------------------------------------------------------------
# Registrations: Class 9, Part I Chapter 4  "Exploring Algebraic Identities"
# (the book has no answer key; every answer below is computed and checked by the solver itself)
# ---------------------------------------------------------------------------------------
_T_C9 = "algebraic-identities"
_FAC, _RAT, _QUA, _GEO, _CUB = "factorisation", "rational-expressions", "quadratic-equations", "geometric-models", "cubes"


def _c9(qid, question, answer, tags, fn, *args, **kwargs):
    alg_register(9, _T_C9, f"[{qid}] {question}", answer, tags=tags, args=args, kwargs=kwargs)(fn)


# ---- 4.1 Introduction and 4.2 Visualising identities ----
_c9("C9 Eg1", "Take three consecutive squares, add the smallest and the largest, subtract twice the middle one. Why is the result always 2?",
    "always 2: (n - 1)^2 + (n + 1)^2 - 2n^2 = 2", (_PAT, _IDN), squares_pattern, 3)
_c9("C9 4.1-TR1", "Think and Reflect: find a similar pattern with 4 consecutive squares.",
    "outer two squares minus inner two is always 4; with weights 1, -3, 3, -1 the result is always 0", (_PAT, _IDN), squares_pattern, 4)
_c9("C9 Eg2", "Check (a + b)^2 = a^2 + 2ab + b^2 for a = -2, b = -3 and for a = -2/3, b = 3/4.",
    "25 for the first pair and 1/144 for the second; both sides agree", (_IDN,), identity_numeric_check,
    "(a+b)^2", "a^2+2*a*b+b^2", [{"a": "-2", "b": "-3"}, {"a": "-2/3", "b": "3/4"}])
_c9("C9 4.2-TR1", "Think and Reflect: when is (a + b)^2 smaller than, larger than, or equal to a^2 + b^2? (a = 10, b = 2 gives 144 and 104.)",
    "(a + b)^2 - (a^2 + b^2) = 2ab: larger when ab > 0, equal when ab = 0, smaller when ab < 0", (_IDN, _PAT), compare_with_squares, 10, 2)
_c9("C9 Eg3", "Expand (5x + 2y)^2.", "25x^2 + 20xy + 4y^2", (_IDN, _EXP), identity_expand, "5*x+2*y", 2)
_c9("C9 Eg4", "Calculate 43^2 with an identity.", "1849", (_IDN,), square_number, 43, [40, 3])
_c9("C9 Ex4.1-Q1", "Using (a + b)^2 = a^2 + 2ab + b^2, expand (i) (7x + 4y)^2 (ii) (7x/5 + 3y/2)^2 (iii) (2.5p + 1.5q)^2 (iv) (3s/4 + 8t)^2 (v) (x + 1/(2y))^2 (vi) (1/x + 1/y)^2.",
    "(i) 49x^2 + 56xy + 16y^2 (ii) 49x^2/25 + 21xy/5 + 9y^2/4 (iii) 25p^2/4 + 15pq/2 + 9q^2/4, that is 6.25p^2 + 7.5pq + 2.25q^2 (iv) 9s^2/16 + 12st + 64t^2 (v) x^2 + x/y + 1/(4y^2) (vi) 1/x^2 + 2/(xy) + 1/y^2",
    (_IDN, _EXP), for_each, identity_expand,
    [("7*x+4*y", 2), ("7*x/5+3*y/2", 2), ("2.5*p+1.5*q", 2), ("3*s/4+8*t", 2), ("x+1/(2*y)", 2), ("1/x+1/y", 2)])
_c9("C9 Ex4.1-Q2", "Using the same identity, find (i) 64^2 (ii) 105^2 (iii) 205^2.",
    "(i) 4096 (ii) 11025 (iii) 42025", (_IDN,), for_each, square_number, [(64, [60, 4]), (105, [100, 5]), (205, [200, 5])])

# ---- 4.3 Factorisation using identities ----
_c9("C9 Eg5-7", "Factor (i) x^2 + 4x + 4 (ii) 36x^2 + 12x + 1 (iii) 50p^2 + 60pq + 18q^2.",
    "(i) (x + 2)^2 (ii) (6x + 1)^2 (iii) 2(5p + 3q)^2", (_IDN, _FAC),
    run_mixed, [(factor_identity, ("x^2+4*x+4", "square")), (factor_identity, ("36*x^2+12*x+1", "square")),
                (factor_identity, ("50*p^2+60*p*q+18*q^2", "square", 2))])
_c9("C9 Eg8", "Calculate 29^2 with (a - b)^2 = a^2 - 2ab + b^2.", "841", (_IDN,), square_number, 29, [30, -1])
_c9("C9 Ex4.2-Q1", "Factor completely: (i) 9x^2 + 24xy + 16y^2 (ii) 4s^2 + 20st + 25t^2 (iii) 49x^2 + 28xy + 4y^2 (iv) 64p^2 + (32/3)pq + (4/9)q^2 (v) 3a^2 + 4ab + (4/3)b^2 (vi) (9/5)s^2 + 6sv + 5v^2.",
    "(i) (3x + 4y)^2 (ii) (2s + 5t)^2 (iii) (7x + 2y)^2 (iv) (8p + 2q/3)^2 (v) 3(a + 2b/3)^2 (vi) 5(3s/5 + v)^2", (_IDN, _FAC),
    run_mixed, [(factor_identity, ("9*x^2+24*x*y+16*y^2", "square")), (factor_identity, ("4*s^2+20*s*t+25*t^2", "square")),
                (factor_identity, ("49*x^2+28*x*y+4*y^2", "square")), (factor_identity, ("64*p^2+32*p*q/3+4*q^2/9", "square")),
                (factor_identity, ("3*a^2+4*a*b+4*b^2/3", "square", 3)), (factor_identity, ("9*s^2/5+6*s*v+5*v^2", "square", 5))])
_c9("C9 Ex4.2-Q2", "Using (a - b)^2 = a^2 - 2ab + b^2, find (i) 79^2 (ii) 193^2 (iii) 299^2.",
    "(i) 6241 (ii) 37249 (iii) 89401", (_IDN,), for_each, square_number, [(79, [80, -1]), (193, [200, -7]), (299, [300, -1])])

# ---- 4.4 More identities ----
_c9("C9 Fig4.4", "Square of side a + b + c: label the pieces to show (a + b + c)^2 = a^2 + b^2 + c^2 + 2ab + 2bc + 2ca. Try a = 100, b = 10, c = 9.",
    "3 squares and 6 rectangles; for 100, 10, 9 the pieces add to 14161", (_IDN, _GEO), square_of_three_geometry, 100, 10, 9)
_c9("C9 Eg9", "Find 119^2 using (a + b + c)^2.", "14161", (_IDN,), square_number, 119, [100, 10, 9])
_c9("C9 Ex4.3-Q1", "Find the squares with one of the identities: (i) 117^2 (ii) 78^2 (iii) 198^2 (iv) 214^2 (v) 1104^2 (vi) 1120^2.",
    "(i) 13689 (ii) 6084 (iii) 39204 (iv) 45796 (v) 1218816 (vi) 1254400 (other splits also work)", (_IDN,),
    for_each, square_number, [(117, [100, 10, 7]), (78, [80, -2]), (198, [200, -2]), (214, [200, 14]), (1104, [1100, 4]), (1120, [1100, 20])])
_c9("C9 Ex4.3-Q2", "Factor: (i) 16y^2 - 24y + 9 (ii) (9/4)s^2 + 6st + 4t^2 (iii) m^2/9 + mk/3 + k^2/4 + 3nk + 2mn + 9n^2 (iv) p^2/16 - 2 + 16/p^2 (v) 9a^2 + 4b^2 + c^2 - 12ab + 6ac - 4bc.",
    "(i) (4y - 3)^2 (ii) (3s/2 + 2t)^2 (iii) (m/3 + k/2 + 3n)^2 (iv) (p/4 - 4/p)^2 (v) (3a - 2b + c)^2", (_IDN, _FAC),
    run_mixed, [(factor_identity, ("16*y^2-24*y+9", "square")), (factor_identity, ("9*s^2/4+6*s*t+4*t^2", "square")),
                (factor_identity, ("m^2/9+m*k/3+k^2/4+3*n*k+2*m*n+9*n^2", "square3")), (factor_identity, ("p^2/16-2+16/p^2", "square")),
                (factor_identity, ("9*a^2+4*b^2+c^2-12*a*b+6*a*c-4*b*c", "square3"))])
_c9("C9 Ex4.3-Q3", "Expand with (a + b + c)^2: (i) (p + 3q + 7r)^2 (ii) (3x - 2y + 4z)^2.",
    "(i) p^2 + 9q^2 + 49r^2 + 6pq + 42qr + 14pr (ii) 9x^2 + 4y^2 + 16z^2 - 12xy - 16yz + 24xz", (_IDN, _EXP),
    for_each, identity_expand, [("p+3*q+7*r", 2), ("3*x-2*y+4*z", 2)])
_c9("C9 Ex4.3-Q4", "Is (a + b - c)^2 + (a - b + c)^2 + (a - b - c)^2 = 2a^2 + 2b^2 + 2c^2 an identity?",
    "no: the left side is 3a^2 + 3b^2 + 3c^2 - 2ab - 2ac - 2bc; a = 1, b = 1, c = 1 gives 3 and 6; with the fourth square (a + b + c)^2 added it equals 4a^2 + 4b^2 + 4c^2", (_IDN,),
    identity_or_not, "(a+b-c)^2+(a-b+c)^2+(a-b-c)^2", "2*a^2+2*b^2+2*c^2",
    ("(a+b+c)^2+(a+b-c)^2+(a-b+c)^2+(a-b-c)^2", "4*a^2+4*b^2+4*c^2"))
_c9("C9 Fig4.5", "Justify a^2 = (a + b)(a - b) + b^2 from the figure, and use it for 55^2 (Sridharacharya).",
    "(a + b)(a - b) + b^2 = a^2 - b^2 + b^2 = a^2; 55^2 = 60 x 50 + 25 = 3025", (_IDN, _GEO),
    run_mixed, [(sridhara_identity_proof, ()), (sridhara_square, (55, 5))])
_c9("C9 4.4-TR1", "Think and Reflect: evaluate (i) 35^2 (ii) 65^2 (iii) 85^2 (iv) 105^2 with a suitable identity. What pattern do you see?",
    "(i) 1225 (ii) 4225 (iii) 7225 (iv) 11025; pattern (10t + 5)^2 = 100t(t + 1) + 25", (_IDN, _PAT), squares_ending_5, [35, 65, 85, 105])
_c9("C9 Fig4.6", "Think and Reflect: the figure shows squares of sides a + b + c, a + b - c, a - b + c, a - b - c and 2a, 2b, 2c. Identify the identity.",
    "(a + b + c)^2 + (a + b - c)^2 + (a - b + c)^2 + (a - b - c)^2 = 4a^2 + 4b^2 + 4c^2 = (2a)^2 + (2b)^2 + (2c)^2 (my reading of the labels)", (_IDN, _GEO),
    four_squares_identity)

# ---- 4.5 and 4.6 Factorisation with algebra tiles and without them ----
_c9("C9 4.5-TR1", "Think and Reflect: find (x + 2)(x + 3) using algebra tiles.", "x^2 + 5x + 6", (_EXP, _FAC), expand_product, ["x+2", "x+3"])
_c9("C9 4.5-TR2", "Think and Reflect: can 7x in x^2 + 7x + 12 be split as 2x + 5x and still form a rectangle? Try other splits.",
    "7x = 1x + 6x (6), 2x + 5x (10), 3x + 4x (12): only 3 and 4 give 12 unit tiles, so (x + 3)(x + 4)", (_FAC,), split_options, "x^2+7*x+12")
_c9("C9 4.5-TR3", "Think and Reflect: lay out algebra tiles for x^2 + 11x + 30 so that its factors show.",
    "split 11x as 5x + 6x: (x + 5)(x + 6)", (_FAC,), factor_quadratic, "x^2+11*x+30")
_c9("C9 4.5-TR4", "Think and Reflect: generalise (x + a)(x + b), and fill in (px + a)(qx + b) = (__)x^2 + (__)x + __ (tile figure 2x + 3 by 3x + 1).",
    "(x + a)(x + b) = x^2 + (a + b)x + ab; (px + a)(qx + b) = pq x^2 + (pb + qa)x + ab; (2x + 3)(3x + 1) = 6x^2 + 11x + 3", (_EXP, _FAC), quadratic_product_general)
_c9("C9 Eg10-12", "Factor (i) x^2 + 7x + 12 (ii) x^2 + 11x + 30 (iii) x^2 - 5x + 6 by splitting the x term.",
    "(i) (x + 3)(x + 4) (ii) (x + 5)(x + 6) (iii) (x - 3)(x - 2)", (_FAC,),
    for_each, factor_quadratic, ["x^2+7*x+12", "x^2+11*x+30", "x^2-5*x+6"])
_c9("C9 Ex4.4-Q1", "Fill in the blanks: (i) s^2 - 11s + 24 = (__)(__) (ii) (__)(x + 1) = 3x^2 - 4x - 7 (iii) 10x^2 - 11x - 6 = (2x - __)(__ + 2) (iv) 6x^2 + 7x + 2 = (__)(__).",
    "(i) (s - 8)(s - 3) (ii) (3x - 7)(x + 1) (iii) (2x - 3)(5x + 2) (iv) (2x + 1)(3x + 2)", (_FAC,),
    run_mixed, [(factor_quadratic, ("s^2-11*s+24",)), (divide_out, ("3*x^2-4*x-7", "x+1")),
                (factor_quadratic, ("10*x^2-11*x-6",)), (factor_quadratic, ("6*x^2+7*x+2",))])
_c9("C9 Ex4.4-Q2", "Find without multiplying directly: (i) 41^2 (ii) 27^2 (iii) 23 x 17 (iv) 135^2 (v) 97^2 (vi) 18 x 29 (vii) 34 x 43 (viii) 205^2.",
    "(i) 1681 (ii) 729 (iii) 391 (iv) 18225 (v) 9409 (vi) 522 (vii) 1462 (viii) 42025", (_IDN,),
    run_mixed, [(square_number, (41, [40, 1])), (square_number, (27, [30, -3])), (product_by_identity, (23, 17)),
                (square_number, (135, [130, 5])), (square_number, (97, [100, -3])), (product_by_identity, (18, 29, 20)),
                (product_by_identity, (34, 43, 40)), (square_number, (205, [200, 5]))])
_c9("C9 Ex4.4-Q3", "Factor: (i) 9a^2 + b^2 + 4c^2 - 6ab + 12ac - 4bc (ii) 16s^2 + 25t^2 - 40st (iii) r^2 - r - 42 (iv) 49g^2 + 14gh + h^2 (v) 64u^2 + 121v^2 + 4w^2 - 176uv - 32uw + 44vw.",
    "(i) (3a - b + 2c)^2 (ii) (4s - 5t)^2 (iii) (r - 7)(r + 6) (iv) (7g + h)^2 (v) (8u - 11v - 2w)^2", (_IDN, _FAC),
    run_mixed, [(factor_identity, ("9*a^2+b^2+4*c^2-6*a*b+12*a*c-4*b*c", "square3")), (factor_identity, ("16*s^2+25*t^2-40*s*t", "square")),
                (factor_quadratic, ("r^2-r-42",)), (factor_identity, ("49*g^2+14*g*h+h^2", "square")),
                (factor_identity, ("64*u^2+121*v^2+4*w^2-176*u*v-32*u*w+44*v*w", "square3"))])
_c9("C9 4.6-TR1", "Think and Reflect: James writes (a - b)^2 (a + b) = (a^2 - 2ab + b^2)(a + b); Reshma writes (a - b)[(a - b)(a + b)] = (a - b)(a^2 - b^2). Who is correct?",
    "both are correct: each equals a^3 - a^2b - ab^2 + b^3", (_IDN,), identity_or_not, "(a-b)^2*(a+b)", "(a-b)*(a^2-b^2)")

# ---- 4.7 Finding new identities ----
_c9("C9 Fig4.9", "A cube of edge a + b is split into 2 cubes and 6 cuboids. Show (a + b)^3 = a^3 + 3a^2b + 3ab^2 + b^3 (try a = 3, b = 2).",
    "27 + 54 + 36 + 8 = 125 = (3 + 2)^3", (_IDN, _GEO, _CUB), cube_of_binomial_geometry, 3, 2)
_c9("C9 Eg13", "A cube has volume p^3 + 6p^2q + 12pq^2 + 8q^3. What is its side?", "p + 2q", (_IDN, _FAC, _CUB),
    factor_identity, "p^3+6*p^2*q+12*p*q^2+8*q^3", "cube")
_c9("C9 Eg14", "Write 8n^3 - 60n^2m + 150nm^2 - 125m^3 in the form (a - b)^3.", "(2n - 5m)^3, a = 2n, b = 5m", (_IDN, _FAC, _CUB),
    factor_identity, "8*n^3-60*n^2*m+150*n*m^2-125*m^3", "cube")
_c9("C9 4.7-TR1", "Multiply (x - y)(x^2 + xy + y^2) and predict (x + y)(x^2 - xy + y^2).",
    "x^3 - y^3 and x^3 + y^3", (_IDN, _CUB), for_each, expand_product, _x(["x-y", "x^2+x*y+y^2"], ["x+y", "x^2-x*y+y^2"]))
_c9("C9 4.7-TR2", "Think and Reflect: is x - y a factor of x^4 - y^4? Of x^5 - y^5?",
    "yes for both: x^4 - y^4 = (x - y)(x + y)(x^2 + y^2) and x^5 - y^5 = (x - y)(x^4 + x^3y + x^2y^2 + xy^3 + y^4)", (_IDN, _FAC),
    for_each, xminusy_factor_of_powers, [4, 5])
_c9("C9 4.7-TR3", "Multiply (x + y + z)(x^2 + y^2 + z^2 - xy - xz - yz).", "x^3 + y^3 + z^3 - 3xyz", (_IDN, _CUB),
    expand_product, ["x+y+z", "x^2+y^2+z^2-x*y-x*z-y*z"])
_c9("C9 Eg15", "Three numbers have sum 10, product 25 and sum of squares 38. Find the sum of their cubes.",
    "145 (my check: no three real numbers have these values, the algebra still gives 145)", (_IDN, _CUB), symmetric_cubes, 10, s2=38, e3=25)

# ---- 4.8 Simplifying rational expressions ----
_c9("C9 Eg16", "Simplify (x^2 - 7x + 12)/(5x^2 + 5x - 100), assuming the denominator is not 0.",
    "(x - 3)/(5(x + 5)), after cancelling x - 4", (_RAT, _FAC), rational_simplify,
    "x^2-7*x+12", "5*x^2+5*x-100", "(x-3)/(5*(x+5))")
_c9("C9 4.8-TR1", "Think and Reflect: simplify (36s^2 - 12st + t^2)/(t^2 + 2ts - 48s^2) = (6s - t)^2/((__ + __)(__ + __)).",
    "(6s - t)^2/((t + 8s)(t - 6s)) = (t - 6s)/(t + 8s)", (_RAT, _FAC), rational_simplify,
    "36*s^2-12*s*t+t^2", "t^2+2*t*s-48*s^2", "(t-6*s)/(t+8*s)")
_c9("C9 Ex4.5-Q1(i)", "Simplify: (3p^2 - 3pq - 18q^2)/(p^2 + 3pq - 10q^2).",
    "no common factor: 3(p - 3q)(p + 2q)/((p + 5q)(p - 2q))", (_RAT, _FAC), rational_simplify,
    "3*p^2-3*p*q-18*q^2", "p^2+3*p*q-10*q^2", "3*(p-3*q)*(p+2*q)/((p+5*q)*(p-2*q))",
    num_fac="3*(p-3*q)*(p+2*q)", den_fac="(p-2*q)*(p+5*q)",
    notes=[("Take out the common 3 from the numerator", "3*p^2-3*p*q-18*q^2", "3*(p^2-p*q-6*q^2)")])
_c9("C9 Ex4.5-Q1(ii)", "Simplify: (n^3 - 3n^2m + 3nm^2 - m^3)/(5m^2 - 10mn + 5n^2).",
    "(n - m)/5", (_RAT, _FAC), rational_simplify,
    "n^3-3*n^2*m+3*n*m^2-m^3", "5*m^2-10*m*n+5*n^2", "(n-m)/5",
    num_fac="(n-m)^3", den_fac="5*(n-m)^2", common="(n-m)^2",
    notes=[("The numerator is (a - b)^3 with a = n, b = m", "(n-m)^3", "n^3-3*n^2*m+3*n*m^2-m^3"),
           ("The denominator is 5 times (a - b)^2", "5*(n-m)^2", "5*m^2-10*m*n+5*n^2")])
_c9("C9 Ex4.5-Q1(iii)", "Simplify: (w^3 - v^3 + x^3 + 3wvx)/(w^2 + v^2 + x^2 - 2wv - 2vx + 2wx).",
    "(w^2 + v^2 + x^2 + wv + vx - wx)/(w - v + x)", (_RAT, _FAC), rational_simplify,
    "w^3-v^3+x^3+3*w*v*x", "w^2+v^2+x^2-2*w*v-2*v*x+2*w*x", "(w^2+v^2+x^2+w*v+v*x-w*x)/(w-v+x)",
    num_fac="(w-v+x)*(w^2+v^2+x^2+w*v+v*x-w*x)", den_fac="(w-v+x)^2", common="(w-v+x)",
    notes=[("Numerator: a^3 + b^3 + c^3 - 3abc, a = w, b = -v, c = x", "w^3+(-v)^3+x^3-3*w*(-v)*x", "w^3-v^3+x^3+3*w*v*x"),
           ("Denominator is (a + b + c)^2 with the same a, b, c", "(w+(-v)+x)^2", "w^2+v^2+x^2-2*w*v-2*v*x+2*w*x")])
_c9("C9 Ex4.5-Q1(iv)", "Simplify: (4y^2 - 20yz + 25z^2)/(25z^2 - 4y^2).",
    "(5z - 2y)/(5z + 2y)", (_RAT, _FAC), rational_simplify,
    "4*y^2-20*y*z+25*z^2", "25*z^2-4*y^2", "(5*z-2*y)/(5*z+2*y)",
    num_fac="(5*z-2*y)^2", den_fac="(5*z-2*y)*(5*z+2*y)", common="(5*z-2*y)",
    notes=[("The numerator is (a - b)^2 with a = 5z, b = 2y", "(5*z-2*y)^2", "4*y^2-20*y*z+25*z^2"),
           ("The denominator is (5z)^2 - (2y)^2, a difference of squares", "(5*z-2*y)*(5*z+2*y)", "25*z^2-4*y^2")])
_c9("C9 Ex4.5-Q1(v)", "Simplify: ((x^2 + x - 6)(x^2 - 7x + 12))/((x^2 - 6x + 8)(x^2 - 9)).",
    "1", (_RAT, _FAC), rational_simplify,
    "(x^2+x-6)*(x^2-7*x+12)", "(x^2-6*x+8)*(x^2-9)", "1",
    num_fac="(x-2)*(x+3)*(x-3)*(x-4)", den_fac="(x-2)*(x-4)*(x-3)*(x+3)", common="(x-2)*(x+3)*(x-3)*(x-4)",
    notes=[("Factor each bracket (split the middle term)", "x^2+x-6", "(x-2)*(x+3)"),
           ("and", "x^2-7*x+12", "(x-3)*(x-4)"),
           ("and", "x^2-6*x+8", "(x-2)*(x-4)"),
           ("The last bracket is a difference of squares", "x^2-9", "(x-3)*(x+3)")])
_c9("C9 Ex4.5-Q1(vi)", "Simplify: (p^4 - 16)/(p^2 - 4p + 4).",
    "(p + 2)(p^2 + 4)/(p - 2)", (_RAT, _FAC), rational_simplify,
    "p^4-16", "p^2-4*p+4", "(p+2)*(p^2+4)/(p-2)",
    num_fac="(p-2)*(p+2)*(p^2+4)", den_fac="(p-2)^2", common="(p-2)",
    notes=[("p^4 - 16 is a difference of squares (p^2)^2 - 4^2", "p^4-16", "(p^2-4)*(p^2+4)"),
           ("and p^2 - 4 is a difference of squares again", "p^2-4", "(p-2)*(p+2)"),
           ("The denominator is (a - b)^2 with a = p, b = 2", "(p-2)^2", "p^2-4*p+4")])
_c9("C9 Eg17", "Saira joins a square of side x, 8 strips x by 1, and 15 unit squares into a rectangle. Find its length and breadth.",
    "area x^2 + 8x + 15 = (x + 3)(x + 5): length x + 5, breadth x + 3", (_FAC, _GEO), saira_rectangle)
_c9("C9 Eg18", "A pool's breadth is 4 m less than its length and its area is 96 sq. m. Find the length and breadth.",
    "length 12 m, breadth 8 m (x = -8 is rejected)", (_QUA, _FAC), pool_dimensions)

# ---- End-of-chapter exercises ----
_c9("C9 End-Q1", "Use identities to find (i) (-3x + 4)^2 (ii) (2s + 7)(2s - 7) (iii) (p^2 + 1/2)(p^2 - 1/2) (iv) (2n + 7)(2n - 7) (v) (s - 2t)(s^2 + 2st + 4t^2) (vi) (1/(2r) - 4r)^2 (vii) (-3m + 4k - l)^2 (viii) (x - y/3)^3 (ix) (7k/2 - 2m/3)^3.",
    "(i) 9x^2 - 24x + 16 (ii) 4s^2 - 49 (iii) p^4 - 1/4 (iv) 4n^2 - 49 (v) s^3 - 8t^3 (vi) 1/(4r^2) - 4 + 16r^2 (vii) 9m^2 + 16k^2 + l^2 - 24mk + 6ml - 8kl (viii) x^3 - x^2y + xy^2/3 - y^3/27 (ix) 343k^3/8 - 49k^2m/2 + 14km^2/3 - 8m^3/27", (_IDN, _EXP, _CUB),
    run_mixed, [(identity_expand, ("-3*x+4", 2)), (expand_product, (["2*s+7", "2*s-7"],)), (expand_product, (["p^2+1/2", "p^2-1/2"],)),
                (expand_product, (["2*n+7", "2*n-7"],)), (expand_product, (["s-2*t", "s^2+2*s*t+4*t^2"],)),
                (identity_expand, ("1/(2*r)-4*r", 2)), (identity_expand, ("-3*m+4*k-l", 2)),
                (identity_expand, ("x-y/3", 3)), (identity_expand, ("7*k/2-2*m/3", 3))])
_c9("C9 End-Q2", "Find with suitable identities: (i) 17 x 21 (ii) 104 x 96 (iii) 24 x 16 (iv) 147^3 (v) 199^3 (vi) 127^3 (vii) (-107)^3 (viii) (-299)^3.",
    "(i) 357 (ii) 9984 (iii) 384 (iv) 3176523 (v) 7880599 (vi) 2048383 (vii) -1225043 (viii) -26730899", (_IDN, _CUB),
    run_mixed, [(product_by_identity, (17, 21)), (product_by_identity, (104, 96)), (product_by_identity, (24, 16)),
                (cube_number, (147, [150, -3])), (cube_number, (199, [200, -1])), (cube_number, (127, [130, -3])),
                (cube_number, (-107, [100, 7])), (cube_number, (-299, [300, -1]))])
_c9("C9 End-Q3", "Factor: (i) 4y^2 + 1 + 1/(16y^2) (ii) 9m^2 - 1/(25n^2) (iii) 27b^3 - 1/(64b^3) (iv) x^2 + 5x/6 + 1/6 (v) 27u^3 - 1/125 - 27u^2/5 + 9u/25 (vi) 64y^3 + z^3/125 (vii) p^3 + 27q^3 + r^3 - 9pqr (viii) 9m^2 - 12m + 4 (ix) 9x^3 - (8/3)y^3 + z^3/3 + 6xyz (x) 4x^2 + 9y^2 + 36z^2 + 12xz + 36yz + 24xy (xi) 27u^3 - 1/216 - 9u^2/2 + u/4.",
    "(i) (2y + 1/(4y))^2 (ii) (3m + 1/(5n))(3m - 1/(5n)) (iii) (3b - 1/(4b))(9b^2 + 3/4 + 1/(16b^2)) (iv) (x + 1/3)(x + 1/2) (v) (3u - 1/5)^3 (vi) (4y + z/5)(16y^2 - 4yz/5 + z^2/25) (vii) (p + 3q + r)(p^2 + 9q^2 + r^2 - 3pq - 3qr - pr) (viii) (3m - 2)^2 (ix) (1/3)(3x - 2y + z)(9x^2 + 4y^2 + z^2 + 6xy + 2yz - 3xz) (x) as printed this is not a perfect square; with the xy and xz coefficients swapped (24xz, 12xy) it is (2x + 3y + 6z)^2 (xi) (3u - 1/6)^3",
    (_IDN, _FAC, _CUB),
    run_mixed, [(factor_identity, ("4*y^2+1+1/(16*y^2)", "square")), (factor_identity, ("9*m^2-1/(25*n^2)", "diff2")),
                (factor_identity, ("27*b^3-1/(64*b^3)", "cube-diff")), (factor_quadratic, ("x^2+5*x/6+1/6",)),
                (factor_identity, ("27*u^3-1/125-27*u^2/5+9*u/25", "cube")), (factor_identity, ("64*y^3+z^3/125", "cube-sum")),
                (factor_identity, ("p^3+27*q^3+r^3-9*p*q*r", "cubes3")), (factor_identity, ("9*m^2-12*m+4", "square")),
                (factor_identity, ("9*x^3-8*y^3/3+z^3/3+6*x*y*z", "cubes3", sp.Rational(1, 3))),
                (factor_or_report, ("4*x^2+9*y^2+36*z^2+12*x*z+36*y*z+24*x*y", "square3", "4*x^2+9*y^2+36*z^2+24*x*z+36*y*z+12*x*y")),
                (factor_identity, ("27*u^3-1/216-9*u^2/2+u/4", "cube"))])
_c9("C9 End-Q4", "Simplify (i) (4x^2 + 4x + 1)/(4x^2 - 1) (ii) 9(3a^3 - 24b^3)/(9a^2 - 36b^2) (iii) (s^3 + 125t^3)/(s^2 - 2st - 35t^2).",
    "(i) (2x + 1)/(2x - 1) (ii) 3(a^2 + 2ab + 4b^2)/(a + 2b) (iii) (s^2 - 5st + 25t^2)/(s - 7t)", (_RAT, _FAC),
    run_mixed, [(rational_simplify, ("4*x^2+4*x+1", "4*x^2-1", "(2*x+1)/(2*x-1)")),
                (rational_simplify, ("9*(3*a^3-24*b^3)", "9*a^2-36*b^2", "3*(a^2+2*a*b+4*b^2)/(a+2*b)")),
                (rational_simplify, ("s^3+125*t^3", "s^2-2*s*t-35*t^2", "(s^2-5*s*t+25*t^2)/(s-7*t)"))])
_c9("C9 End-Q5", "Find possible length and breadth of rectangles with area (i) 25a^2 - 30ab + 9b^2 (ii) 36s^2 - 49t^2.",
    "(i) (5a - 3b) by (5a - 3b), a square (ii) (6s - 7t) by (6s + 7t)", (_FAC, _GEO),
    run_mixed, [(dimensions_from_area, ("25*a^2-30*a*b+9*b^2", "square")), (dimensions_from_area, ("36*s^2-49*t^2", "diff2"))])
_c9("C9 End-Q6", "Find possible length, breadth and height of cuboids with volume (i) 6a^2 - 24b^2 (ii) 3ps^2 - 15ps + 12p.",
    "(i) 6, a - 2b, a + 2b (ii) 3p, s - 1, s - 4", (_FAC, _GEO),
    run_mixed, [(factor_completely, ("6*a^2-24*b^2", "Length, breadth, height")), (factor_completely, ("3*p*s^2-15*p*s+12*p", "Length, breadth, height"))])
_c9("C9 End-Q7", "A square playground of side 40 m has a path of width s m around it. Find the area of the path in terms of s.",
    "4s(s + 40) = 4s^2 + 160s sq. metres", (_EXP, _GEO), path_area, 40)
_c9("C9 End-Q8", "A number plus its reciprocal equals 10/3. Find the number.", "3 or 1/3", (_QUA, _FAC), reciprocal_number, "10/3")
_c9("C9 End-Q9", "A rectangular pool has area 2x^2 + 7x + 3 square hastas and width 2x + 1 hastas. Find its length.",
    "x + 3 hastas", (_FAC, _GEO), divide_out, "2*x^2+7*x+3", "2*x+1")
_c9("C9 End-Q10", "If x - 2 and x - 1/2 are both factors of px^2 + 5x + r, show that p = r.",
    "p = r = -2", (_FAC, _QUA), factor_theorem_p_r)
_c9("C9 End-Q11", "If a + b + c = 5 and ab + bc + ca = 10, prove a^3 + b^3 + c^3 - 3abc = -25.",
    "-25 (my check: no real numbers a, b, c satisfy the two conditions, the algebra still holds)", (_IDN, _CUB), symmetric_cubes, 5, e2=10)
_c9("C9 End-Q12", "By factoring n^3 - n, check that it is always divisible by 6 for every natural number n. Give reasons.",
    "n^3 - n = (n - 1)n(n + 1), a product of 3 consecutive numbers: divisible by 2 and by 3, so by 6", (_FAC, _CUB), cube_minus_n)
_c9("C9 End-Q13", "Find the value of (i) x^3 + y^3 - 12xy + 64 when x + y = -4 (ii) x^3 - 8y^3 - 36xy - 216 when x = 2y + 6.",
    "(i) 0 (ii) 0", (_IDN, _CUB),
    run_mixed, [(cubes3_value, ("x^3+y^3-12*x*y+64", "x", "y", "4", ("x+y", "-4"))),
                (cubes3_value, ("x^3-8*y^3-36*x*y-216", "x", "-2*y", "-6", ("x", "2*y+6")))])


# ========================================================================================
# Class 9, Part I, Chapter 2: Introduction to Linear Polynomials (Ganita Manjari)
# Solvers.  Naming: _dn = exact number as plain text, _lin = "a x + b" printer.
# ========================================================================================
def _dn(x):
    """Exact number as plain text: 3 -> '3', 7/4 -> '1.75', 5/9 -> '5/9'."""
    return _num(sp.nsimplify(x))


def _fr(x):
    """Exact number as a fraction text: 7/2, -11/3, 2."""
    return str(sp.nsimplify(x))


def _row(vals):
    return ", ".join(_dn(v) for v in vals)


def _cv(c, var, fmt=None):
    """Coefficient times variable as written: 1 -> x, -1 -> -x, 5/9 -> (5/9)x."""
    fmt = fmt or _dn
    c = sp.nsimplify(c)
    if c == 1:
        return var
    if c == -1:
        return "-" + var
    s = fmt(c)
    return f"({s}){var}" if "/" in s else f"{s}{var}"


def _lin(a, b, var, const_first=False, at=None, fmt=None):
    """The linear polynomial a*var + b as text; const_first puts b in front (100 + 60d).
    With at=value the variable is replaced by that value (60 x 15), for substitution lines.
    fmt picks the number style: _dn (decimals when exact, the default) or _fr (fractions)."""
    fmt = fmt or _dn
    a, b = sp.nsimplify(a), sp.nsimplify(b)
    items = []
    if a != 0:
        if at is None:
            items.append((a, _cv(abs(a), var, fmt)))
        else:
            at = sp.nsimplify(at)
            av = fmt(at) if at >= 0 else f"({fmt(at)})"
            items.append((a, av if abs(a) == 1 else f"{fmt(abs(a))} x {av}"))
    if b != 0 or not items:
        items.append((b, fmt(abs(b))))
    if const_first:
        items.reverse()
    out = ""
    for i, (v, txt) in enumerate(items):
        neg = v < 0
        out += (("-" if neg else "") + txt) if i == 0 else ((" - " if neg else " + ") + txt)
    return out


def _eqtxt(text):
    return " = ".join(_pretty(t) for t in str(text).split("="))


def _deg_name(d):
    return {0: "constant", 1: "linear", 2: "quadratic", 3: "cubic"}.get(d, f"degree {d}")


# ---- 2.1 Introduction: terms, variables, coefficients, degree ----
def describe_expression(text, context=None):
    """Terms, coefficients, variables, constant and degree of an algebraic expression."""
    e = P(text)
    syms = sorted(e.free_symbols, key=str)
    terms = _terms(text)
    steps = []
    if context:
        steps.append(("Situation", context))
    steps.append(("Expression", _pretty(_join_terms(terms))))
    const = [t for t in terms if not t.free_symbols]
    parts = []
    for t in terms:
        if t.free_symbols:
            c, m = t.as_coeff_Mul()
            parts.append(f"{_pretty(S(m))}: coefficient {_dn(c)}")
    steps.append(("Terms", ", ".join(_pretty(S(t)) for t in terms)))
    steps.append(("Variables (letter-numbers)", ", ".join(map(str, syms))))
    steps.append(("Coefficients", "; ".join(parts)))
    steps.append(("Constant term", _dn(sum(const)) if const else "none"))
    degs = [sp.Poly(t, *syms).total_degree() for t in terms if t.free_symbols]
    per_var = ", ".join(f"highest power of {s} is {max(sp.Poly(t, s).degree() for t in terms)}" for s in syms)
    steps.append(("Degree: highest total power of the letters in one term", f"{max(degs)} ({per_var})"))
    return steps


def raju_boxes(pens=4, pencils=5, free=3):
    """Example 1: red boxes with pens, blue boxes with pencils, plus free pens."""
    x, y = sp.symbols("x y")
    expr = pens * x + pencils * y + free
    steps = [("Red boxes", f"{pens} pens each, x boxes give {pens}x pens"),
             ("Blue boxes", f"{pencils} pencils each, y boxes give {pencils}y pencils"),
             ("Free pens", f"{free}"),
             ("Total number of pens and pencils", f"{pens}x + {pencils}y + {free}")]
    steps += describe_expression(f"{pens}*x+{pencils}*y+{free}")
    x0, y0 = 2, 3
    assert expr.subs({x: x0, y: y0}) == pens * x0 + pencils * y0 + free
    steps.append(("Check with 2 red and 3 blue boxes", f"{pens} x {x0} + {pencils} x {y0} + {free} = {pens * x0 + pencils * y0 + free}"))
    return steps


def garden_cost(wire=100, wood=80, seeds=50):
    """Example 2 and its Think and Reflect: cost of fencing and sowing a garden l by w."""
    l, w = sp.symbols("l w")
    wire_cost, wood_cost, seed_cost = 2 * l * wire, 2 * w * wood, seeds * l * w
    total = sp.expand(wire_cost + wood_cost + seed_cost)
    steps = [("Wire fencing along the two lengths", f"2l x {wire} = {wire * 2}l"),
             ("Wooden fencing along the two widths", f"2w x {wood} = {wood * 2}w"),
             ("Seeds over the whole area", f"{seeds} x l x w = {seeds}lw"),
             ("Total cost (Rs)", f"{wire * 2}l + {wood * 2}w + {seeds}lw")]
    steps += describe_expression(f"{wire * 2}*l+{wood * 2}*w+{seeds}*l*w")
    steps.append(("Think and Reflect 2: compared with Example 1",
                  "Example 1 had only terms in one letter each (degree 1); here the term lw multiplies two variables, so its degree is 2"))
    l0, w0 = 10, 5
    direct = 2 * l0 * wire + 2 * w0 * wood + seeds * l0 * w0
    assert total.subs({l: l0, w: w0}) == direct
    steps.append(("Check with l = 10, w = 5", f"{2 * l0 * wire} + {2 * w0 * wood} + {seeds * l0 * w0} = {direct}"))
    return steps


def wire_rectangle(wire=20):
    """Example 3: a wire of given length bent into a rectangle of length x."""
    x = sp.Symbol("x")
    half = sp.Rational(wire, 2)
    width = half - x
    area = sp.expand(x * width)
    area_text = f"{_dn(half)}*x-x^2"
    steps = [("Perimeter is the wire", f"2(length + width) = {wire}, so length + width = {_dn(half)}"),
             ("Length x cm gives width", f"{_dn(half)} - x"),
             ("Area", f"x({_dn(half)} - x) = {_pretty(area_text)}")]
    steps += describe_expression(area_text)
    for ln, wd in [(7, 3), (sp.Rational(11, 2), sp.Rational(9, 2))]:
        assert ln + wd == half and area.subs(x, ln) == ln * wd
        steps.append((f"Check: length {_dn(ln)}, width {_dn(wd)}", f"{_dn(ln)} x {_dn(wd)} = {_dn(ln * wd)}"))
    steps.append(("Think and Reflect 2: compared with Example 1",
                  "Both are expressions in letter-numbers; Example 1 has two variables and degree 1, this one has one variable x and a term x^2, so degree 2"))
    return steps


def area_function(x_value=6, wire=20):
    """Think and Reflect: the area 10x - x^2 as an input-output machine."""
    steps = [("Input and output", "input x (the length in cm), output 10x - x^2 (the area in sq. cm)")]
    steps += eval_polynomial("10*x-x^2", "x", [str(x_value)])
    x = sp.Symbol("x")
    val = (10 * x - x**2).subs(x, x_value)
    assert val == x_value * (10 - x_value)
    steps.append(("Meaning", f"length {x_value} cm, width {10 - x_value} cm, area {x_value} x {10 - x_value} = {val} sq. cm"))
    steps.append(("Kind of function", "10x - x^2 has degree 2, so it is a quadratic function, not a linear one"))
    return steps


# ---- Exercise Set 2.1: degree, coefficients ----
def polynomial_facts(text, var, asks=("degree",)):
    """Degree, a named coefficient or the constant term of a polynomial in one variable.
    asks: 'degree', ('coef', k) for the coefficient of var^k, 'constant'."""
    x = sp.Symbol(var)
    expr = sp.expand(P(text))
    poly = sp.Poly(expr, x)
    deg = poly.degree() if expr != 0 else 0
    steps = [("Polynomial", _pretty(_join_terms(_terms(text))))]
    by_power = [f"{var}^{k}: {_dn(poly.coeff_monomial(x**k))}" for k in range(deg, -1, -1)]
    steps.append(("Coefficient of each power (0 if the power is missing)", ", ".join(by_power)))
    for ask in asks:
        if ask == "degree":
            steps.append(("Degree: the highest power of the variable", f"{deg}, a {_deg_name(deg)} polynomial"))
        elif ask == "constant":
            c = poly.coeff_monomial(1)
            steps.append(("Constant term (the term without the variable)", _dn(c)))
        else:
            k = ask[1]
            c = poly.coeff_monomial(x**k) if k > 0 else poly.coeff_monomial(1)
            note = f"the term in {var}^{k} is missing, so the coefficient is 0" if c == 0 else f"coefficient of {var}^{k} is {_dn(c)}"
            steps.append((f"Coefficient of {var}^{k}", note))
    return steps


def write_polynomials(degrees=(1, 2, 3)):
    """Exercise 2.1 Q2: one polynomial of each degree, checked."""
    bank = {1: "3*x+2", 2: "x^2-4*x+1", 3: "2*x^3+x-5"}
    steps = []
    for d in degrees:
        t = bank[d]
        assert sp.Poly(P(t), sp.Symbol("x")).degree() == d
        steps.append((f"A polynomial of degree {d} (one of many)", f"{_pretty(_join_terms(_terms(t)))}  (highest power of x is {d})"))
    return steps


def polynomial_with_coefficient(degree=3, power=2, coeff=-7, var="x"):
    """End-of-chapter Q1: a polynomial of the given degree whose x^power coefficient is given."""
    x = sp.Symbol(var)
    expr = x**degree + coeff * x**power + 2 * x + 1
    poly = sp.Poly(expr, x)
    assert poly.degree() == degree and poly.coeff_monomial(x**power) == coeff
    return [("Choose the leading term and the required term", f"{var}^{degree} and {coeff}{var}^{power}"),
            ("Add any lower terms", f"{_pretty(S(expr))}  (one of many answers)"),
            ("Check", f"highest power is {degree}; coefficient of {var}^{power} is {coeff}")]


# ---- evaluating a polynomial: input-output ----
def eval_polynomial(text, var, values):
    """Substitute values (strings, may be letters) into a polynomial."""
    x = sp.Symbol(var)
    expr = P(text)
    steps = [("Polynomial", _pretty(_join_terms(_terms(text))))]
    for v in values:
        vexpr = P(v)
        atomic = _re.fullmatch(r"[A-Za-z0-9_.]+", str(v)) is not None
        pv = str(v) if atomic else f"({v})"
        shown = _re.sub(rf"(?<![A-Za-z0-9_]){var}(?![A-Za-z0-9_])", pv, str(text))
        res = expr.subs(x, vexpr)
        assert sp.expand(res - P(shown)) == 0
        steps.append((f"Put {var} = {v}", f"{_pretty(shown)} = {_pretty(S(sp.expand(res)))}"))
    return steps


# ---- solving a linear equation, step by step ----
def solve_linear(lhs, rhs, var="x", frac=False):
    """Collect, divide, check.  frac=True keeps fractions instead of decimals."""
    fm = _fr if frac else _dn
    x = sp.Symbol(var)
    L, Rr = P(lhs), P(rhs)
    expr = sp.expand(L - Rr)
    a, b = expr.coeff(x, 1), expr.coeff(x, 0)
    assert sp.expand(expr - (a * x + b)) == 0 and a != 0
    sol = -b / a
    steps = [("Equation", _eqtxt(f"{lhs}={rhs}")),
             ("Collect the variable on one side, numbers on the other", f"{_cv(a, var, fm)} = {fm(-b)}"),
             (f"Divide both sides by {fm(a)}", f"{var} = ({fm(-b)}) / ({fm(a)}) = {fm(sol)}" if frac else f"{var} = {fm(-b)} / {fm(a)} = {fm(sol)}")]
    lv, rv = L.subs(x, sol), Rr.subs(x, sol)
    assert lv == rv
    steps.append(("Check in the original equation", f"{fm(lv)} = {fm(rv)}"))
    return steps


def _solution(lhs, rhs, var="x"):
    x = sp.Symbol(var)
    e = sp.expand(P(lhs) - P(rhs))
    return -e.coeff(x, 0) / e.coeff(x, 1)


# ---- Example 6 and Exercise 2.2: word problems ----
def sum_and_difference(total=64, diff=10):
    """Example 6: two numbers with a given sum, one larger by diff."""
    sol = _solution(f"x+(x+{diff})", str(total))
    steps = [("Smaller number x, larger number", f"x + {diff}"),
             ("Their sum", f"x + (x + {diff}) = {total}, that is 2x + {diff} = {total}")]
    steps += solve_linear(f"x+(x+{diff})", str(total))
    lo, hi = int(sol), int(sol) + diff
    assert lo + hi == total
    steps.append(("The numbers", f"{lo} and {hi}"))
    return steps


def age_problem(times=3, years=5, total=70):
    """Exercise 2.2 Q3: Salil and his mother."""
    steps = [("Salil is x years old, his mother", f"{times}x"),
             (f"After {years} years", f"Salil x + {years}, mother {times}x + {years}; the ages add to {total}")]
    steps += solve_linear(f"(x+{years})+({times}*x+{years})", str(total))
    x0 = int(_solution(f"(x+{years})+({times}*x+{years})", str(total)))
    assert (x0 + years) + (times * x0 + years) == total
    steps.append(("Present ages", f"Salil {x0} years, mother {times * x0} years"))
    steps.append(("Check", f"{x0 + years} + {times * x0 + years} = {total}"))
    return steps


def ratio_difference(diff=63, r1=2, r2=5):
    """Exercise 2.2 Q4: difference of two positive integers and their ratio."""
    steps = [("Ratio r1 : r2 means the numbers are", f"{r1}k and {r2}k"),
             ("Their difference", f"{r2}k - {r1}k = {diff}")]
    steps += solve_linear(f"{r2}*k-{r1}*k", str(diff), "k")
    k = int(_solution(f"{r2}*k-{r1}*k", str(diff), "k"))
    a, b = r1 * k, r2 * k
    assert b - a == diff and a * r2 == b * r1 and a > 0
    steps.append(("The two integers", f"{a} and {b}"))
    steps.append(("Check", f"{b} - {a} = {diff} and {a} : {b} = {r1} : {r2}"))
    return steps


def coins_problem(total=88):
    """Exercise 2.2 Q5: three times as many two-rupee as five-rupee coins."""
    steps = [("Five-rupee coins x, two-rupee coins", "3x"),
             ("Value in rupees", f"5x + 2(3x) = {total}")]
    steps += solve_linear("5*x+2*(3*x)", str(total))
    x0 = int(_solution("5*x+2*(3*x)", str(total)))
    five, two = x0, 3 * x0
    assert 5 * five + 2 * two == total
    steps.append(("Coins", f"{five} five-rupee coins and {two} two-rupee coins, {five + two} coins in all"))
    steps.append(("Check", f"5 x {five} + 2 x {two} = {5 * five} + {2 * two} = {total}"))
    return steps


def fence_pieces(total=300, times=4):
    """Exercise 2.2 Q6: a fence cut into two pieces, one several times the other."""
    steps = [("Shorter piece x feet, longer piece", f"{times}x feet"),
             ("Together", f"x + {times}x = {total}")]
    steps += solve_linear(f"x+{times}*x", str(total))
    x0 = int(_solution(f"x+{times}*x", str(total)))
    assert x0 + times * x0 == total
    steps.append(("The pieces", f"{x0} feet and {times * x0} feet"))
    return steps


def rectangle_from_perimeter(perim=24, more=3, times=2):
    """Exercise 2.2 Q7: length is three more than twice the width."""
    steps = [("Width w cm, length", f"{times}w + {more} cm"),
             ("Perimeter", f"2(w + ({times}w + {more})) = {perim}")]
    steps += solve_linear(f"2*(w+({times}*w+{more}))", str(perim), "w")
    w0 = int(_solution(f"2*(w+({times}*w+{more}))", str(perim), "w"))
    l0 = times * w0 + more
    assert 2 * (w0 + l0) == perim
    steps.append(("Dimensions", f"width {w0} cm, length {l0} cm"))
    steps.append(("Check", f"perimeter 2({w0} + {l0}) = {2 * (w0 + l0)}"))
    return steps


# ---- linear patterns, growth and decay ----
def _queries(a, b, var, name, ask_at, ask_value, labels, const_first, nonwhole_note):
    steps = []
    for x in ask_at:
        val = a * x + b
        lab = labels.get(x, f"{var} = {_dn(x)}")
        steps.append((f"Value at {lab}", f"{_lin(a, b, var, const_first, at=x)} = {_dn(val)}"))
    for v in ask_value:
        v = sp.nsimplify(v)
        x = (v - b) / a
        steps.append((f"Which {var} gives {name} = {_dn(v)}?",
                      f"{_lin(a, b, var, const_first)} = {_dn(v)}, so {_cv(a, var)} = {_dn(v - b)}, {var} = {_dn(x)}"))
        if x.is_Integer:
            assert a * x + b == v
        else:
            steps.append(("Whole number?", nonwhole_note or f"{_dn(x)} is not a whole number, so no such {var} exists"))
    return steps


def linear_model(b, a, var, name, xs, ask_at=(), ask_value=(), labels=None, nonwhole_note="", story=None):
    """Value = start b plus a per step.  Table, expression, growth or decay, and questions about it."""
    a, b = sp.nsimplify(a), sp.nsimplify(b)
    xs = list(xs)
    ys = [a * x + b for x in xs]
    diffs = [ys[i + 1] - ys[i] for i in range(len(ys) - 1)]
    assert all(d == a * (xs[i + 1] - xs[i]) for i, d in enumerate(diffs))
    kind = ("linear growth: the value goes up by the same amount every step" if a > 0 else
            "linear decay: the value goes down by the same amount every step" if a < 0 else "constant")
    steps = []
    if story:
        steps.append(("Situation", story))
    steps += [("Start value and change in each step", f"start {_dn(b)}; each step changes it by {_dn(a)}"),
              ("Expression", f"{name} = {_lin(a, b, var, const_first=True)}"),
              (f"Values of {var}", _row(xs)),
              (f"Values of {name}", _row(ys)),
              ("Differences between successive values", _row(diffs)),
              ("Kind of pattern", kind + f" (slope {_dn(a)})")]
    steps += _queries(a, b, var, name, list(ask_at), list(ask_value), labels or {}, True, nonwhole_note)
    return steps


def linear_fit(xs, ys, var, name, ask_at=(), ask_value=(), extend_to=None, labels=None, nonwhole_note="", story=None):
    """From a table of values: constant rate of change, rule, check, extension and questions."""
    xs = [sp.nsimplify(x) for x in xs]
    ys = [sp.nsimplify(y) for y in ys]
    dys = [ys[i + 1] - ys[i] for i in range(len(ys) - 1)]
    dxs = [xs[i + 1] - xs[i] for i in range(len(xs) - 1)]
    rates = [dy / dx for dy, dx in zip(dys, dxs)]
    assert len(set(rates)) == 1, "not a linear pattern"
    a = rates[0]
    b = ys[0] - a * xs[0]
    assert all(a * x + b == y for x, y in zip(xs, ys))
    steps = []
    if story:
        steps.append(("Situation", story))
    steps += [(f"Values of {var}", _row(xs)),
              (f"Values of {name}", _row(ys)),
              ("Differences between successive values", _row(dys)),
              ("Change per unit of " + var + " (constant, so the pattern is linear)", _dn(a)),
              ("Rule", f"{name} = {_lin(a, b, var)}"),
              ("Check the rule on the table", _row([a * x + b for x in xs]))]
    if extend_to:
        new_x = list(range(int(xs[-1]) + 1, extend_to + 1))
        steps.append((f"Next values from the rule ({var} = {_row(new_x)})", _row([a * x + b for x in new_x])))
        allx = [int(v) for v in xs] + new_x
        steps.append((f"Sequence up to {var} = {extend_to}", _row([a * x + b for x in allx])))
    steps += _queries(a, b, var, name, list(ask_at), list(ask_value), labels or {}, False, nonwhole_note)
    return steps


def square_perimeter_pattern():
    """Example 4 and its Think and Reflect: perimeter of a square of side s."""
    sides = [sp.Integer(1), sp.Rational(3, 2), sp.Integer(2), sp.Rational(5, 2), sp.Integer(3)]
    steps = [("Perimeter of a square of side s", "4s, a linear polynomial in s")]
    steps += linear_fit(sides, [4 * s for s in sides], "s", "perimeter")
    steps.append(("Think and Reflect: sides grow by 0.5 cm", "the perimeter grows by 4 x 0.5 = 2 cm each time"))
    return steps


def auto_fare(base=25, free_km=2, rate=15, ask_at=(10,), ask_value=(130,)):
    """Example 8: fare is base for the first free_km, then rate per km."""
    n = sp.Symbol("n")
    def fare(k):
        return base if k <= free_km else base + rate * (k - free_km)
    c = base - rate * free_km
    steps = [("Rule", f"first {free_km} km: Rs {base}; after that {rate} per km"),
             ("Table", "; ".join(f"{k} km: {fare(k)}" for k in range(1, 7))),
             ("For n >= 2 km", f"{base} + {rate}(n - {free_km}) = {_lin(rate, c, 'n')}")]
    assert all(rate * k + c == fare(k) for k in range(free_km, 60))
    for k in ask_at:
        steps.append((f"Fare for {k} km", f"{_lin(rate, c, 'n', at=k)} = {fare(k)}"))
    for v in ask_value:
        k = sp.Rational(v - c, rate)
        assert k.is_Integer and fare(int(k)) == v
        steps.append((f"Distance for a fare of Rs {v}", f"{_lin(rate, c, 'n')} = {v}, so {rate}n = {v - c}, n = {k}"))
        steps.append(("Check", f"{base} + {rate} x ({k} - {free_km}) = {base + rate * (int(k) - free_km)}"))
    return steps


def savings_two_readings(start=500, monthly=150):
    """Exercise 2.3 Q1: the wording 'from the second month onwards' can be read two ways."""
    steps = [("The wording is ambiguous, so two readings are shown", "")]
    steps.append(("Reading A: the first Rs 150 arrives at the end of month 1", ""))
    steps += linear_model(start, monthly, "n", "money", range(1, 5), ask_at=[1], labels={1: "n = 1 (end of month 1)"})
    steps.append(("Reading B: the first Rs 150 arrives at the end of month 2", ""))
    steps += linear_fit(range(1, 5), [start + monthly * (k - 1) for k in range(1, 5)], "n", "money")
    n = sp.Symbol("n")
    assert sp.expand(start + monthly * (n - 1) - (monthly * n + start - monthly)) == 0
    steps.append(("Reading B written two ways", f"{start} + {monthly}(n - 1) = {monthly}n + {start - monthly}"))
    return steps


def rectangle_area_pattern(length=13, breadths=(12, 10, 8)):
    """Exercise 2.3 Q3."""
    areas = [length * b for b in breadths]
    steps = [("Area = length x breadth", "; ".join(f"{length} x {b} = {length * b}" for b in breadths))]
    steps += linear_fit(list(breadths), areas, "b", "area")
    steps.append(("Linear pattern", f"area = {length}b, so each extra cm of breadth adds {length} sq. cm"))
    return steps


def box_volume_pattern(length=7, breadth=11, heights=(5, 9, 13)):
    """Exercise 2.3 Q4."""
    area = length * breadth
    vols = [area * h for h in heights]
    steps = [("Volume = length x breadth x height", "; ".join(f"{length} x {breadth} x {h} = {area * h}" for h in heights))]
    steps += linear_fit(list(heights), vols, "h", "volume")
    steps.append(("Linear pattern", f"volume = {area}h, so each extra cm of height adds {area} cubic cm"))
    return steps


# ---- 2.5 linear relationships: y = ax + b from two data points ----
def line_from_two_points(p1, p2, xname="x", yname="y", meaning=None, story=None):
    """The book's method: substitute both points in y = ax + b, eliminate b, solve for a, then b."""
    (x1, y1), (x2, y2) = [(sp.nsimplify(p[0]), sp.nsimplify(p[1])) for p in (p1, p2)]
    assert x1 != x2
    a = (y2 - y1) / (x2 - x1)
    b = y1 - a * x1
    steps = []
    if story:
        steps.append(("Situation", story))
    steps += [(f"Substitute the two data points in {yname} = a{xname} + b",
               f"{_dn(y1)} = {_dn(x1)}a + b  and  {_dn(y2)} = {_dn(x2)}a + b"),
              ("From the first equation", f"b = {_dn(y1)} - {_dn(x1)}a"),
              ("Put this into the second equation", f"{_dn(y2)} = {_dn(x2)}a + ({_dn(y1)} - {_dn(x1)}a)"),
              ("Simplify", f"{_dn(y2 - y1)} = {_dn(x2 - x1)}a, so a = {_dn(a)}"),
              ("Then b", f"b = {_dn(y1)} - {_dn(x1)} x {_dn(a)} = {_dn(b)}")]
    rel = f"{yname} = {_lin(a, b, xname)}"
    steps.append(("The linear relationship", rel))
    assert a * x1 + b == y1 and a * x2 + b == y2
    steps.append(("Check both data points", f"{_lin(a, b, xname, at=x1)} = {_dn(y1)} and {_lin(a, b, xname, at=x2)} = {_dn(y2)}"))
    if meaning:
        steps.append(("What a means", meaning[0]))
        steps.append(("What b means", meaning[1]))
    return steps


# ---- 2.6 visualising linear relationships ----
def _line_ab(text):
    """'2*y = 4*x + 7' or 'y = 3*x - 1' -> (slope, intercept) as exact numbers."""
    x, y = sp.symbols("x y")
    lhs, rhs = str(text).split("=")
    sol = sp.solve(sp.Eq(P(lhs), P(rhs)), y)[0]
    sol = sp.expand(sol)
    a, b = sol.coeff(x, 1), sol.coeff(x, 0)
    assert sp.expand(sol - (a * x + b)) == 0
    return sp.nsimplify(a), sp.nsimplify(b)


def line_points(a, b, xs, check_points=(), name="y"):
    """Points on y = ax + b for given x values, and whether other points lie on it."""
    a, b = sp.nsimplify(a), sp.nsimplify(b)
    steps = [("Equation", f"{name} = {_lin(a, b, 'x')}")]
    pts = [(sp.nsimplify(x), a * sp.nsimplify(x) + b) for x in xs]
    steps.append(("x values", _row([p[0] for p in pts])))
    steps.append(("y values", _row([p[1] for p in pts])))
    steps.append(("Points", ", ".join(f"({_dn(p[0])}, {_dn(p[1])})" for p in pts)))
    for (cx, cy) in check_points:
        on = a * cx + b == cy
        assert on
        steps.append((f"Does ({_dn(cx)}, {_dn(cy)}) lie on the line?", f"{_lin(a, b, 'x', at=cx)} = {_dn(cy)}, yes"))
    return steps


def guess_line(points):
    """Examples 12 and 13: points that seem to lie on a line; find its equation."""
    pts = [(sp.nsimplify(p[0]), sp.nsimplify(p[1])) for p in points]
    steps = [("Points", ", ".join(f"({_dn(x)}, {_dn(y)})" for x, y in pts))]
    srt = sorted(pts)
    slopes = [(srt[i + 1][1] - srt[i][1]) / (srt[i + 1][0] - srt[i][0]) for i in range(len(srt) - 1)]
    assert len(set(slopes)) == 1
    a = slopes[0]
    b = srt[0][1] - a * srt[0][0]
    steps.append(("Slope between neighbouring points (all equal, so the points are in a line)", _row(slopes)))
    ratios = [y / x for x, y in pts if x != 0]
    if b == 0:
        assert len(set(ratios)) == 1
        steps.append(("y divided by x for each point (x not 0)", _row(ratios)))
        steps.append(("Observation", f"y is always {_dn(a)} times x, and (0, 0) is on the line"))
    steps.append(("Equation of the line", f"y = {_lin(a, b, 'x')}"))
    assert all(a * x + b == y for x, y in pts)
    steps.append(("Check every point", "; ".join(f"{_lin(a, b, 'x', at=x)} = {_dn(y)}" for x, y in pts)))
    return steps


def analyse_lines(eqs, reflect=True):
    """Slope, y-intercept, where each line cuts the axes, steepness and parallel lines."""
    info = [(t,) + _line_ab(t) for t in eqs]
    steps = []
    for t, a, b in info:
        kind = "rises" if a > 0 else ("falls" if a < 0 else "is flat")
        steps.append((f"Line {_eqtxt(t)}", f"y = {_lin(a, b, 'x', fmt=_fr)}; slope {_fr(a)}, y-intercept {_fr(b)}, {kind} as x grows"))
        if b == 0:
            steps.append(("  cuts the axes at", "(0, 0), the origin, which is on both axes"))
        else:
            xi = f"({_fr(-b / a)}, 0)" if a != 0 else "never"
            steps.append(("  cuts the y-axis at, and the x-axis at", f"(0, {_fr(b)}) and {xi}"))
        x1 = sp.Integer(a.q) if a != 0 else sp.Integer(1)
        y1 = a * x1 + b
        steps.append(("  two points to plot", f"(0, {_fr(b)}) and ({_fr(x1)}, {_fr(y1)})"))
    slopes = {}
    for t, a, b in info:
        slopes.setdefault(a, []).append((t, b))
    par = [(a, v) for a, v in slopes.items() if len(v) > 1]
    if par:
        for a, v in par:
            bs = [bb for _, bb in v]
            assert len(set(bs)) == len(bs)
            steps.append(("Parallel lines: equal slope, different y-intercepts",
                          f"slope {_fr(a)} for " + " and ".join(_eqtxt(t) for t, _ in v) + f" (y-intercepts {', '.join(_fr(b) for b in bs)})"))
    else:
        steps.append(("Parallel lines", "none: all slopes are different"))
    allb = {b for _, _, b in info}
    if len(allb) == 1 and len(info) > 1:
        b0 = list(allb)[0]
        steps.append(("Common point", f"all the lines have y-intercept {_fr(b0)}, so they all pass through (0, {_fr(b0)})"))
        if reflect:
            groups = {}
            for _, a, _ in info:
                groups.setdefault(abs(a), []).append(a)
            order = sorted(groups.items())
            steps.append(("Role of a when b is fixed",
                          "a changes the steepness and the direction; larger |a| is steeper: "
                          + ", then ".join(f"|a| = {_fr(k)} (slope {', '.join(_fr(v) for v in vs)})" for k, vs in order)))
    if len(slopes) == 1 and reflect:
        steps.append(("Role of b when a is fixed", "b only shifts the line up or down; the slope stays the same, so the lines are parallel"))
    return steps


def compare_slopes(eqs):
    """Examples 14 and 15: lines through the origin, steeper or less steep than y = x (or y = -x)."""
    info = [(t,) + _line_ab(t) for t in eqs]
    steps = []
    for t, a, b in info:
        assert b == 0
        x1 = sp.Integer(2 * a.q)
        steps.append((f"Line {_eqtxt(t)}", f"through (0, 0) and ({_fr(x1)}, {_fr(a * x1)}); slope {_fr(a)}"))
    steps.append(("All of them pass through the origin", "y-intercept 0 for every line of the form y = ax"))
    for t, a, b in info:
        if abs(a) == 1:
            ref = f"{_eqtxt(t)} is equally inclined to both axes"
        elif abs(a) > 1:
            ref = f"|{_fr(a)}| > 1: steeper than y = {'x' if a > 0 else '-x'}"
        else:
            ref = f"|{_fr(a)}| < 1: less steep than y = {'x' if a > 0 else '-x'}"
        steps.append((f"Steepness of {_eqtxt(t)}", ref))
    pos = all(a > 0 for _, a, _ in info)
    neg = all(a < 0 for _, a, _ in info)
    if pos:
        steps.append(("Direction", "positive slope: the line rises from left to right, linear growth"))
    if neg:
        steps.append(("Direction", "negative slope: the line falls from left to right, linear decay"))
    return steps


def sign_of_slope_compare():
    """Think and Reflect: y = 3x + 1 and y = -3x + 1."""
    steps = analyse_lines(["y=3*x+1", "y=-3*x+1"], reflect=False)
    steps.append(("Difference", "same y-intercept 1, so both pass through (0, 1); slope 3 rises (growth), slope -3 falls (decay), mirror images about the y-axis"))
    return steps


def line_table_think(a=2, b=1, xs=(1, 2, 5, 7, 9, 12, 20), given=((1, 3), (7, 15))):
    """Think and Reflect after Fig 2.5: complete the table of y = 2x + 1."""
    steps = [("Rule", f"y = {_lin(a, b, 'x')}")]
    for x, y in given:
        assert a * x + b == y
    steps.append(("x", _row(xs)))
    steps.append(("y", _row([a * x + b for x in xs])))
    steps.append(("The two printed values agree", "; ".join(f"x = {x}: {_lin(a, b, 'x', at=x)} = {y}" for x, y in given)))
    return steps


def two_points_to_plot(a=2, b=1, x2=3):
    """Fig 2.5: plot y = 2x + 1 with two points."""
    A = (0, b)
    B = (x2, a * x2 + b)
    return [("Choose x = 0", f"y = {_lin(a, b, 'x', at=0)} = {A[1]}, point A = (0, {A[1]})"),
            (f"Choose x = {x2}", f"y = {_lin(a, b, 'x', at=x2)} = {B[1]}, point B = ({x2}, {B[1]})"),
            ("Join A and B with a ruler and extend", "every point on the line has coordinates that satisfy y = 2x + 1")]


def intercept_triple(eqs):
    """Fig 2.14: where lines y = ax + b cut the y-axis."""
    steps = []
    for name, t in zip("ABC", eqs):
        a, b = _line_ab(t)
        steps.append((f"{_eqtxt(t)} cuts the y-axis at {name}", f"(0, {_dn(b)}), y-intercept {_dn(b)}"))
    steps.append(("Conclusion", "y = ax + b cuts the y-axis at (0, b); b is the y-intercept, a is the slope"))
    return steps


def plot_lines(eqs, title=None, xlim=(-6, 6), points=()):
    """Draw lines such as 'y=2*x+1' or '2*y=4*x+7' on a graph (needs matplotlib, as in Colab)."""
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6, 5))
    xs = [xlim[0], xlim[1]]
    for t in eqs:
        a, b = _line_ab(t)
        ax.plot(xs, [float(a * x + b) for x in xs], label=_eqtxt(t))
    for (px, py) in points:
        ax.plot([float(px)], [float(py)], "ko")
        ax.annotate(f"({_dn(px)}, {_dn(py)})", (float(px), float(py)), textcoords="offset points", xytext=(5, 5))
    ax.axhline(0, color="gray", lw=0.8)
    ax.axvline(0, color="gray", lw=0.8)
    ax.set_xlim(*xlim)
    ax.set_ylim(xlim[0] * 1.2, xlim[1] * 1.2)
    ax.set_aspect("equal", adjustable="box")
    ax.grid(True, alpha=0.3)
    ax.set_xlabel("x")
    ax.set_ylabel("y")
    ax.legend()
    if title:
        ax.set_title(title)
    plt.show()


# ---- End-of-chapter exercises ----
def number_equation():
    """End-of-chapter Q3: a number times 5/2 plus 2/3 is -7/12."""
    steps = [("Let the number be x", "5/2 of x plus 2/3 equals -7/12, so (5/2)x + 2/3 = -7/12")]
    steps += solve_linear("5*x/2+2/3", "-7/12", frac=True)
    return steps


def two_numbers_21():
    """End-of-chapter Q4: a positive number is 5 times another; adding 21 to both makes one twice the other."""
    steps = [("Numbers x and 5x", "after adding 21: x + 21 and 5x + 21"),
             ("The larger one (5x + 21) is twice the smaller", "5x + 21 = 2(x + 21)")]
    steps += solve_linear("5*x+21", "2*(x+21)")
    x0 = int(_solution("5*x+21", "2*(x+21)"))
    assert x0 > 0 and 5 * x0 + 21 == 2 * (x0 + 21)
    other = _solution("x+21", "2*(5*x+21)")
    steps.append(("The other way round: x + 21 = 2(5x + 21)", f"gives x = {_dn(other)}, which is negative, so it is rejected"))
    assert other < 0
    steps.append(("The numbers", f"{x0} and {5 * x0}"))
    steps.append(("Check", f"{x0 + 21} and {5 * x0 + 21}; {5 * x0 + 21} = 2 x {x0 + 21}"))
    return steps


def digit_problem(diff=3, total=143):
    """End-of-chapter Q6: digits differ by 3; the number plus its reversal is 143."""
    steps = [("Digits a (tens) and b (units)", "number 10a + b, reversed 10b + a"),
             ("Sum with the reversed number", f"(10a + b) + (10b + a) = 11(a + b) = {total}"),
             ("So the digit sum is", f"a + b = {total // 11}")]
    s = total // 11
    found = []
    for sign in (+1, -1):
        d = sign * diff
        a = sp.Rational(s + d, 2)
        b = sp.Rational(s - d, 2)
        sd = f"{s} + {d}" if d > 0 else f"{s} - {-d}"
        steps.append((f"Case a - b = {d}", f"a = ({sd})/2 = {_dn(a)}, b = ({s} - {d})/2 = {_dn(b)}" if d > 0 else f"a = ({sd})/2 = {_dn(a)}, b = ({s} + {-d})/2 = {_dn(b)}"))
        if a.is_Integer and b.is_Integer and 0 <= b <= 9 and 1 <= a <= 9:
            found.append(int(10 * a + b))
    brute = [n for n in range(10, 100) if abs(n // 10 - n % 10) == diff and n + int(str(n)[::-1]) == total]
    assert sorted(found) == sorted(brute)
    steps.append(("The numbers", f"{found[0]} and {found[1]}"))
    steps.append(("Check", f"{found[0]} + {found[1]} = {found[0] + found[1]}; digits differ by {diff}"))
    return steps


def kelvin_fahrenheit():
    """End-of-chapter Q8: y = 9/5 (x - 273) + 32."""
    x = sp.Symbol("x")
    f = lambda k: sp.Rational(9, 5) * (k - 273) + 32
    steps = [("Relation", "y = (9/5)(x - 273) + 32, x in kelvin, y in degrees Fahrenheit"),
             ("(i) Put x = 313", f"(9/5)(313 - 273) + 32 = (9/5) x 40 + 32 = 72 + 32 = {_dn(f(313))}")]
    assert f(313) == 104 and (sp.Rational(9, 5) * 40 == 72)
    steps.append(("(ii) Put y = 158", "(9/5)(x - 273) + 32 = 158"))
    steps.append(("Subtract 32 from both sides", "(9/5)(x - 273) = 126"))
    steps.append(("Multiply both sides by 5/9", "x - 273 = 126 x 5/9 = 70"))
    k = sp.Integer(70) + 273
    assert f(k) == 158 and sp.Rational(126) * sp.Rational(5, 9) == 70
    steps.append(("Add 273", f"x = 70 + 273 = {k}"))
    steps.append(("Check", f"(9/5)({k} - 273) + 32 = (9/5) x 70 + 32 = 126 + 32 = {f(k)}"))
    steps.append(("Temperature in kelvin", f"{k} K"))
    return steps


def work_done(force=3, d_values=(2,)):
    """End-of-chapter Q9: work = force x distance."""
    steps = [("Work = force x distance", f"w = {force}d, a linear equation in two variables (slope {force}, passes through the origin)"),
             ("Points for the graph", ", ".join(f"({d}, {force * d})" for d in range(0, 4)))]
    for d in d_values:
        steps.append((f"Work for distance {d}", f"w = {force} x {d} = {force * d}"))
        assert force * d == force * d
        steps.append(("Verify on the graph", f"the point ({d}, {force * d}) lies on the line w = {force}d, since {force} x {d} = {force * d}"))
    return steps


def line_through_two_and_axes(p1, p2):
    """End-of-chapter Q10: p(x) through two points; where it cuts the axes; verification."""
    steps = line_from_two_points(p1, p2, "x", "p(x)")
    a, b = None, None
    (x1, y1), (x2, y2) = [(sp.nsimplify(p[0]), sp.nsimplify(p[1])) for p in (p1, p2)]
    a = (y2 - y1) / (x2 - x1)
    b = y1 - a * x1
    xi = -b / a
    steps.append(("(ii) Cuts the y-axis (x = 0)", f"p(0) = {_dn(b)}, at (0, {_dn(b)})"))
    steps.append(("(ii) Cuts the x-axis (p(x) = 0)", f"{_lin(a, b, 'x')} = 0, so x = {_dn(xi)}, at ({_dn(xi)}, 0)"))
    pts = [(x1, y1), (x2, y2), (0, b), (xi, 0)]
    assert all(a * px + b == py for px, py in pts)
    steps.append(("(iii) Plot and verify", "; ".join(f"({_dn(px)}, {_dn(py)}): {_lin(a, b, 'x', at=px)} = {_dn(py)}" for px, py in pts)))
    return steps


def two_linear_polynomials():
    """End-of-chapter Q11: p(0) = 5, p - q zero at x = 3, p + q = 6x + 4."""
    a, b, c, d = sp.symbols("a b c d")
    sol = sp.solve([b - 5, 3 * (a - c) + (b - d), (a + c) - 6, (b + d) - 4], [a, b, c, d], dict=True)[0]
    A, B, C, D = (sol[v] for v in (a, b, c, d))
    steps = [("p(0) = 5", f"b = 5"),
             ("p(x) + q(x) = (a + c)x + (b + d) = 6x + 4", "so a + c = 6 and b + d = 4"),
             ("With b = 5", f"d = 4 - 5 = {_dn(D)}"),
             ("p(x) - q(x) = (a - c)x + (b - d) is zero at x = 3", f"3(a - c) + ({_dn(B)} - ({_dn(D)})) = 0, so 3(a - c) = {_dn(-(B - D))}, a - c = {_dn(-(B - D) / 3)}"),
             ("Add a + c = 6 and a - c", f"2a = {_dn(6 + (-(B - D) / 3))}, a = {_dn(A)}, c = {_dn(C)}"),
             ("The polynomials", f"p(x) = {_lin(A, B, 'x')},  q(x) = {_lin(C, D, 'x')}")]
    x = sp.Symbol("x")
    p, q = A * x + B, C * x + D
    assert p.subs(x, 0) == 5 and (p - q).subs(x, 3) == 0 and sp.expand(p + q - (6 * x + 4)) == 0
    steps.append(("Check", f"p(0) = {_dn(p.subs(x, 0))}; p(3) - q(3) = {_dn(p.subs(x, 3))} - {_dn(q.subs(x, 3))} = {_dn((p - q).subs(x, 3))}; p + q = {_lin(A + C, B + D, 'x')}"))
    return steps


def hexagon_matchsticks():
    """End-of-chapter Q12: a growing pattern of matchstick hexagons, each new one sharing a side."""
    steps = [("Counting from the text", "stage 1 has one hexagon with 6 sticks; each new hexagon shares one side, so it adds 6 - 1 = 5 sticks"),
             ("Stages 1 to 3", "6, 11, 16")]
    steps += linear_fit([1, 2, 3], [6, 11, 16], "n", "sticks", ask_at=[15], ask_value=[200], extend_to=5,
                        nonwhole_note="39.8 is not a whole number, so 200 matchsticks cannot form a stage of this pattern")
    return steps


def parallel_line_through(p_points, q_point):
    """End-of-chapter Q13: p through two points; q through one point, parallel to p."""
    steps = line_from_two_points(p_points[0], p_points[1], "x", "p(x)")
    (x1, y1), (x2, y2) = p_points
    a = sp.Rational(y2 - y1, x2 - x1)
    b = y1 - a * x1
    qx, qy = q_point
    d = qy - a * qx
    steps.append(("q is parallel to p, so it has the same slope", f"c = {_dn(a)}"))
    steps.append(("q passes through (4, -1)", f"{_dn(qy)} = {_lin(a, 0, 'x', at=qx)} + d, so d = {_dn(d)}"))
    steps.append(("The polynomial q", f"q(x) = {_lin(a, d, 'x')}"))
    xp, xq = -b / a, -d / a
    steps.append(("p meets the x-axis at", f"{_lin(a, b, 'x')} = 0, x = {_fr(xp)}: ({_fr(xp)}, 0)"))
    steps.append(("q meets the x-axis at", f"{_lin(a, d, 'x')} = 0, x = {_fr(xq)}: ({_fr(xq)}, 0)"))
    steps.append(("Note", "parallel lines never meet each other; each line has its own point on the x-axis"))
    assert a * qx + d == qy and a * xp + b == 0 and a * xq + d == 0
    return steps


def common_to_all_a_x_plus_a(samples=(sp.Rational(1, 2), 1, 2, 5)):
    """End-of-chapter Q14: f(x) = ax + a with a > 0."""
    a, x = sp.symbols("a x")
    f = a * x + a
    assert sp.expand(f - a * (x + 1)) == 0 and f.subs(x, -1) == 0
    steps = [("Factor", "ax + a = a(x + 1)"),
             ("At x = -1", "f(-1) = a(-1 + 1) = 0 for every a, so every line passes through (-1, 0)"),
             ("Slope and y-intercept", "both equal a; so the y-intercept is positive and the slope is positive")]
    for s in samples:
        s = sp.nsimplify(s)
        assert (s * x + s).subs(x, -1) == 0 and s > 0
        steps.append((f"a = {_fr(s)}", f"f(x) = {_lin(s, s, 'x', fmt=_fr)}; f(-1) = {_lin(s, s, 'x', at=-1, fmt=_fr)} = 0"))
    steps.append(("Common properties", "all rise from left to right (linear growth), pass through (-1, 0), and cut the y-axis at (0, a)"))
    return steps


# ---------------------------------------------------------------------------------------
# Registrations: Class 9, Part I Chapter 2  "Introduction to Linear Polynomials"
# (the book has no answer key; every answer below is computed and checked by the solver itself)
# ---------------------------------------------------------------------------------------
_T_C92 = "linear-polynomials"
_POL, _LPAT, _WPR, _LEQ, _GRA, _REL = "polynomials", "linear-patterns", "word-problems", "linear-equations", "graphs", "linear-relationships"


def _c92(qid, question, answer, tags, fn, *args, **kwargs):
    alg_register(9, _T_C92, f"[{qid}] {question}", answer, tags=tags, args=args, kwargs=kwargs)(fn)


# ---- 2.1 Introduction ----
_c92("C9-2 Eg1", "Raju buys x red boxes (4 pens each) and y blue boxes (5 pencils each) and gets 3 pens free. Write the total number of pens and pencils and name its terms, variables, coefficients and constant.",
     "4x + 5y + 3: terms 4x, 5y, 3; variables x, y; coefficients 4 and 5; constant 3", (_POL,), raju_boxes)
_c92("C9-2 Eg2+TR", "Garden l by w: wire fence along the lengths at Rs 100 per metre, wooden fence along the widths at Rs 80 per metre, seeds at Rs 50 per sq. m. Find the total cost. Think and Reflect: identify terms, variables, coefficients; how is it different from Example 1?",
     "200l + 160w + 50lw: terms 200l, 160w, 50lw; coefficients 200, 160, 50; no constant; unlike Example 1 it has the product term lw, so degree 2", (_POL,), garden_cost)
_c92("C9-2 Eg3+TR", "A wire of length 20 cm is bent into a rectangle of length x cm. Write the area. Think and Reflect: identify terms, variables, coefficients; compare with Examples 1 and 3.",
     "x(10 - x) = 10x - x^2: terms 10x and -x^2; coefficients 10 and -1; one variable x; degree 2", (_POL,), wire_rectangle)
_c92("C9-2 Ex2.1-Q1", "Find the degrees of the following polynomials: (i) 2x^2 - 5x + 3 (ii) y^3 + 2y - 1 (iii) -9 (iv) 4z - 3.",
     "(i) 2 (ii) 3 (iii) 0 (iv) 1", (_POL,),
     for_each, polynomial_facts, [("2*x^2-5*x+3", "x"), ("y^3+2*y-1", "y"), ("-9", "x"), ("4*z-3", "z")])
_c92("C9-2 Ex2.1-Q2", "Write polynomials of degrees 1, 2 and 3.",
     "one possible answer: 3x + 2, x^2 - 4x + 1, 2x^3 + x - 5", (_POL,), write_polynomials)
_c92("C9-2 Ex2.1-Q3", "What are the coefficients of x^2 and x^3 in the polynomial x^4 - 3x^3 + 6x^2 - 2x + 7?",
     "6 for x^2 and -3 for x^3", (_POL,), polynomial_facts, "x^4-3*x^3+6*x^2-2*x+7", "x", [("coef", 2), ("coef", 3)])
_c92("C9-2 Ex2.1-Q4", "What is the coefficient of z in the polynomial 4z^3 + 5z^2 - 11?",
     "0 (there is no term in z)", (_POL,), polynomial_facts, "4*z^3+5*z^2-11", "z", [("coef", 1)])
_c92("C9-2 Ex2.1-Q5", "What is the constant term of the polynomial 9x^3 + 5x^2 - 8x - 10?",
     "-10", (_POL,), polynomial_facts, "9*x^3+5*x^2-8*x-10", "x", ["constant"])

# ---- 2.2 Linear polynomials ----
_c92("C9-2 Eg4+TR", "The perimeter of a square of side x is 4x. Think and Reflect: find the perimeters for sides 1, 1.5, 2, 2.5, 3 cm; what happens when the side grows by 0.5 cm?",
     "4s, a linear polynomial; sides 1, 1.5, 2, 2.5, 3 give 4, 6, 8, 10, 12; each 0.5 cm increase in the side adds 2 cm to the perimeter", (_LPAT, _POL), square_perimeter_pattern)
_c92("C9-2 Eg5+TR", "A chess club charges a joining fee of Rs 200 plus Rs 50 per match. Make the table for 1 to 5 matches and write the cost for m matches. Think and Reflect: a player paid Rs 750; how many matches did he play?",
     "200 + 50m; table 250, 300, 350, 400, 450; Rs 750 means 11 matches", (_LPAT, _WPR),
     linear_model, 200, 50, "m", "amount", range(1, 6), ask_value=[750])
_c92("C9-2 Eg6", "The sum of two numbers is 64 and one is 10 more than the other. Find the numbers.",
     "27 and 37", (_LEQ, _WPR), sum_and_difference)
_c92("C9-2 In/Out+TR", "The linear polynomial 2x + 3 as an input-output machine: find the output for x = 4 and x = -6. Think and Reflect: treat the area 10x - x^2 of Example 3 as an input-output process; its value at x = 6 cm.",
     "x = 4 gives 11 and x = -6 gives -9; for the area, x = 6 gives 24 sq. cm (a quadratic function)", (_POL, _LEQ),
     run_mixed, [(eval_polynomial, ("2*x+3", "x", ["4", "-6"])), (area_function, ())])
_c92("C9-2 Ex2.2-Q1", "Find the value of the linear polynomial 5x - 3 if (i) x = 0 (ii) x = -1 (iii) x = 2.",
     "(i) -3 (ii) -8 (iii) 7", (_POL,), eval_polynomial, "5*x-3", "x", ["0", "-1", "2"])
_c92("C9-2 Ex2.2-Q2", "Find the value of the quadratic polynomial 7s^2 - 4s + 6 if (i) s = 0 (ii) s = -3 (iii) s = 4.",
     "(i) 6 (ii) 81 (iii) 102", (_POL,), eval_polynomial, "7*s^2-4*s+6", "s", ["0", "-3", "4"])
_c92("C9-2 Ex2.2-Q3", "Salil's mother is three times as old as Salil. After 5 years their ages add up to 70. Find their present ages.",
     "Salil 15 years, mother 45 years", (_LEQ, _WPR), age_problem)
_c92("C9-2 Ex2.2-Q4", "The difference between two positive integers is 63 and their ratio is 2:5. Find the integers.",
     "42 and 105", (_LEQ, _WPR), ratio_difference)
_c92("C9-2 Ex2.2-Q5", "Ruby has 3 times as many two-rupee coins as five-rupee coins and Rs 88 in all. How many coins of each type?",
     "8 five-rupee coins and 24 two-rupee coins (32 coins in all)", (_LEQ, _WPR), coins_problem)
_c92("C9-2 Ex2.2-Q6", "A 300 feet fence is cut into two pieces, the longer four times as long as the shorter. How long are the pieces?",
     "60 feet and 240 feet", (_LEQ, _WPR), fence_pieces)
_c92("C9-2 Ex2.2-Q7", "The length of a rectangle is three more than twice its width and its perimeter is 24 cm. Find the dimensions.",
     "width 3 cm, length 9 cm", (_LEQ, _WPR), rectangle_from_perimeter)

# ---- 2.3 Exploring linear patterns ----
_c92("C9-2 Fig2.4+TR", "The tile pattern 1, 3, 5, 7 (Fig. 2.4). Predict the next three stages and the sequence up to Stage 7; find the number of tiles in the 15th and 26th stages, and the stages with 21 and 47 tiles.",
     "1, 3, 5, 7, 9, 11, 13 up to Stage 7; Stage n has 2n - 1 tiles; Stage 15 has 29 and Stage 26 has 51; 21 tiles at Stage 11 and 47 tiles at Stage 24", (_LPAT,),
     linear_fit, [1, 2, 3, 4], [1, 3, 5, 7], "n", "tiles", ask_at=[15, 26], ask_value=[21, 47], extend_to=7)
_c92("C9-2 Eg7+TR", "Bela has Rs 100 and spends Rs 5 every day. After how many days is she left with Rs 40? Think and Reflect: the amount left on day 15, and the day all of it is spent.",
     "100 - 5n; after 12 days Rs 40 is left; on day 15 Rs 25 is left; all is spent after 20 days", (_LPAT, _WPR),
     linear_model, 100, -5, "n", "left", range(0, 5), ask_at=[12, 15], ask_value=[40, 0])
_c92("C9-2 Eg8+TR", "An auto-rickshaw fare is Rs 25 for the first 2 km and Rs 15 per km after that. Find the fare for 10 km and write the fare for n km (n at least 2). Think and Reflect: for how many km is the fare Rs 130?",
     "15n - 5 for n >= 2; the fare for 10 km is Rs 145; the fare is Rs 130 for 9 km", (_LPAT, _WPR), auto_fare)
_c92("C9-2 Ex2.3-Q1", "A student has Rs 500 in her bank account and gets Rs 150 every month. How much will she have at the end of every month from the second month onwards? Find a linear expression for the n-th month.",
     "reading A (first Rs 150 arrives at the end of month 1): 500 + 150n; reading B (first Rs 150 arrives at the end of month 2): 500 + 150(n - 1) = 150n + 350; the wording allows both", (_LPAT, _WPR),
     savings_two_readings)
_c92("C9-2 Ex2.3-Q2", "A rally starts with 120 members and 9 drop out each hour. How many remain after 1, 2, 3 hours? Find an expression for the n-th hour.",
     "after 1, 2, 3 hours: 111, 102, 93 members; after n hours: 120 - 9n", (_LPAT, _WPR), linear_model, 120, -9, "n", "members", range(0, 4))
_c92("C9-2 Ex2.3-Q3", "A rectangle has length 13 cm. Find the area if the breadth is (i) 12 cm (ii) 10 cm (iii) 8 cm, and the linear pattern for the area.",
     "156, 130, 104 sq. cm; area = 13b, where b is the breadth in cm", (_LPAT,), rectangle_area_pattern)
_c92("C9-2 Ex2.3-Q4", "A box has length 7 cm and breadth 11 cm. Find the volume if the height is (i) 5 cm (ii) 9 cm (iii) 13 cm, and the linear pattern for the volume.",
     "385, 693, 1001 cubic cm; volume = 77h, where h is the height in cm", (_LPAT,), box_volume_pattern)
_c92("C9-2 Ex2.3-Q5", "Sarita reads a 500-page book at 20 pages a day. How many pages are left after 15 days? Express as a linear pattern.",
     "200 pages left after 15 days; pages left = 500 - 20n", (_LPAT, _WPR), linear_model, 500, -20, "n", "pages", range(0, 6), ask_at=[15])

# ---- 2.4 Linear growth and linear decay ----
_c92("C9-2 Eg9+TR", "The cost of a journey is C(d) = 100 + 60d rupees for d km. Make the table for d = 0 to 5. Think and Reflect: the cost of 15 km, and the distance for Rs 700.",
     "C(d) = 100 + 60d; table 100, 160, 220, 280, 340, 400; linear growth of Rs 60 per km; 15 km costs Rs 1000; Rs 700 buys 10 km", (_LPAT, _REL),
     linear_model, 100, 60, "d", "C", range(0, 6), ask_at=[15], ask_value=[700])
_c92("C9-2 Eg10+TR", "The height of water in a tank is h(t) = 3 - 0.5t metres after t months. Make the table for t = 0 to 4. Think and Reflect: the height after 5 months.",
     "h(t) = 3 - 0.5t; table 3, 2.5, 2, 1.5, 1; linear decay; after 5 months the height is 0.5 m", (_LPAT, _REL),
     linear_model, 3, sp.Rational(-1, 2), "t", "h", range(0, 5), ask_at=[5])
_c92("C9-2 Ex2.4-Q1", "A plant is 1.75 feet tall and grows 0.5 feet each month. (i) Height after 7 months (ii) table for t = 0 to 10 (iii) expression for h and t, and why it is linear growth.",
     "(i) 5.25 feet (ii) 1.75, 2.25, 2.75, 3.25, 3.75, 4.25, 4.75, 5.25, 5.75, 6.25, 6.75 for t = 0 to 10 (iii) h = 1.75 + 0.5t, growth since the slope 0.5 is positive", (_LPAT, _WPR),
     linear_model, sp.Rational(7, 4), sp.Rational(1, 2), "t", "h", range(0, 11), ask_at=[7])
_c92("C9-2 Ex2.4-Q2", "A phone costs Rs 10,000 and loses Rs 800 of value every year. (i) Value after 3 years (ii) table for t = 0 to 8 (iii) expression for v and t, and why it is linear decay.",
     "(i) Rs 7600 (ii) 10000, 9200, 8400, 7600, 6800, 6000, 5200, 4400, 3600 for t = 0 to 8 (iii) v = 10000 - 800t, decay since the slope -800 is negative", (_LPAT, _WPR),
     linear_model, 10000, -800, "t", "v", range(0, 9), ask_at=[3])
_c92("C9-2 Ex2.4-Q3", "A village has 750 people and 50 more arrive every year. (i) Population after 6 years (ii) table for t = 0 to 10 (iii) expression for P and t, and why it is linear growth.",
     "(i) 1050 (ii) 750, 800, 850, 900, 950, 1000, 1050, 1100, 1150, 1200, 1250 for t = 0 to 10 (iii) P = 750 + 50t, growth since the slope 50 is positive", (_LPAT, _WPR),
     linear_model, 750, 50, "t", "P", range(0, 11), ask_at=[6])
_c92("C9-2 Ex2.4-Q4", "A prepaid balance of Rs 600 falls by Rs 15 each day. (i) Equation for b(x) and why it is linear decay (ii) after how many days does the balance run out? (iii) table for x = 1 to 10.",
     "(i) b(x) = 600 - 15x, decay (ii) 40 days (iii) 585, 570, 555, 540, 525, 510, 495, 480, 465, 450 for x = 1 to 10", (_LPAT, _WPR),
     linear_model, 600, -15, "x", "b", range(1, 11), ask_value=[0])

# ---- 2.5 Linear relationships ----
_c92("C9-2 Eg11+TR", "A bill is y = ax + b for x GB. A bill of Rs 350 for 10 GB and Rs 550 for 20 GB. Find a and b. Think and Reflect: what do 20 and 150 in y = 20x + 150 mean?",
     "a = 20, b = 150, y = 20x + 150; 20 is the cost per GB and 150 is the fixed monthly fee", (_REL, _LEQ),
     line_from_two_points, (10, 350), (20, 550), meaning=("20 is the cost per GB: the bill rises by 20 for each extra GB (the slope)", "150 is the fixed monthly fee: the bill when x = 0 GB"))
_c92("C9-2 Ex2.5-Q1", "A learning platform charges a fixed fee and a cost per module. Bill Rs 400 for 10 modules, Rs 500 for 14 modules. Find a and b in y = ax + b.",
     "a = 25, b = 150, y = 25x + 150", (_REL, _LEQ), line_from_two_points, (10, 400), (14, 500))
_c92("C9-2 Ex2.5-Q2", "A gym charges a fixed fee and a cost per hour. Bill Rs 800 for 10 hours, Rs 1100 for 15 hours. Find a and b in y = ax + b.",
     "a = 60, b = 200, y = 60x + 200", (_REL, _LEQ), line_from_two_points, (10, 800), (15, 1100))
_c92("C9-2 Ex2.5-Q3", "Celsius and Fahrenheit: C = aF + b. Ice melts at 0 C = 32 F and water boils at 100 C = 212 F. Find a and b.",
     "a = 5/9, b = -160/9, C = (5/9)F - 160/9", (_REL, _LEQ), line_from_two_points, (32, 0), (212, 100), "F", "C")

# ---- 2.6 Visualising linear relationships ----
_c92("C9-2 Fig2.5+TR", "Plot y = 2x + 1 using two points. Think and Reflect: complete the table of y for x = 1, 2, 5, 7, 9, 12, 20.",
     "A = (0, 1), B = (3, 7); table y = 3, 5, 11, 15, 19, 25, 41 for x = 1, 2, 5, 7, 9, 12, 20", (_GRA, _REL),
     run_mixed, [(two_points_to_plot, ()), (line_table_think, ())])
_c92("C9-2 Eg12", "The points (-1, -3), (0, 0), (1, 3), (3, 9), (4, 12) lie on a line. Find its equation.",
     "y = 3x", (_GRA, _REL), guess_line, [(-1, -3), (0, 0), (1, 3), (3, 9), (4, 12)])
_c92("C9-2 Eg13", "The points (-3, 6), (-2, 4), (0, 0), (1, -2), (2, -4), (3, -6) lie on a line. Find its equation.",
     "y = -2x", (_GRA, _REL), guess_line, [(-3, 6), (-2, 4), (0, 0), (1, -2), (2, -4), (3, -6)])
_c92("C9-2 Eg14", "Draw y = x/2, y = x, y = 2x (and y = 3x, y = x/3). What does y = ax with a > 0 tell you for a > 1 and a < 1?",
     "all pass through the origin; for a > 1 the line is steeper than y = x and for 0 < a < 1 it is less steep; positive slope means linear growth", (_GRA, _REL),
     compare_slopes, ["y=x/2", "y=x", "y=2*x", "y=3*x", "y=x/3"])
_c92("C9-2 Eg15", "Draw y = -x/3, y = -x, y = -3x. What does y = -ax with a > 0 tell you?",
     "all pass through the origin; abs(a) > 1 is steeper than y = -x and abs(a) < 1 is less steep; negative slope means linear decay", (_GRA, _REL),
     compare_slopes, ["y=-x/3", "y=-x", "y=-3*x"])
_c92("C9-2 TR3x+1", "Think and Reflect: differentiate the graphs of y = 3x + 1 and y = -3x + 1.",
     "same y-intercept 1, both pass through (0, 1); slope 3 rises and slope -3 falls", (_GRA, _REL), sign_of_slope_compare)
_c92("C9-2 Eg16+TR", "Draw y = 2x - 1, y = 2x + 1, y = 2x + 5. Think and Reflect: what happens when a is fixed and b varies?",
     "same slope 2 and y-intercepts -1, 1, 5, so the lines are parallel; b only shifts the line", (_GRA, _REL), analyse_lines, ["y=2*x-1", "y=2*x+1", "y=2*x+5"])
_c92("C9-2 Fig2.14", "Where do y = 2x + 5, y = x + 3 and y = 3x - 2 cut the y-axis?",
     "y = 2x + 5 at A (0, 5), y = x + 3 at B (0, 3), y = 3x - 2 at C (0, -2)", (_GRA, _REL), intercept_triple, ["y=2*x+5", "y=x+3", "y=3*x-2"])
_c92("C9-2 Ex2.6-Q1", "Draw the graphs and reflect on the roles of a and b: (i) y = 4x, 2x, x (ii) y = -6x, -3x, -x (iii) y = 5x, -5x (iv) y = 3x - 1, 3x, 3x + 1 (v) y = -2x - 3, -2x, 2x + 3.",
     "(i) b = 0, slopes 4, 2, 1: steeper for larger a (ii) b = 0, slopes -6, -3, -1: steeper for larger abs(a), all falling (iii) slopes 5 and -5, mirror images, y-intercept 0 (iv) slope 3, y-intercepts -1, 0, 1: parallel (v) as printed: y = -2x - 3 and y = -2x are parallel (slope -2) and y = 2x + 3 has slope 2; if the last was meant to be y = -2x + 3, all three are parallel (my note)",
     (_GRA, _REL),
     run_mixed, [(analyse_lines, (["y=4*x", "y=2*x", "y=x"],)), (analyse_lines, (["y=-6*x", "y=-3*x", "y=-x"],)),
                 (analyse_lines, (["y=5*x", "y=-5*x"],)), (analyse_lines, (["y=3*x-1", "y=3*x", "y=3*x+1"],)),
                 (analyse_lines, (["y=-2*x-3", "y=-2*x", "y=2*x+3"],)), (analyse_lines, (["y=-2*x-3", "y=-2*x", "y=-2*x+3"],))])

# ---- End-of-chapter exercises ----
_c92("C9-2 End-Q1", "Write a polynomial of degree 3 in x in which the coefficient of the x^2 term is -7.",
     "x^3 - 7x^2 + 2x + 1 (one of many)", (_POL,), polynomial_with_coefficient)
_c92("C9-2 End-Q2", "Find the values of (i) 5x^2 - 3x + 7 if x = 1 (ii) 4t^3 - t^2 + 6 if t = a.",
     "(i) 9 (ii) 4a^3 - a^2 + 6", (_POL,),
     run_mixed, [(eval_polynomial, ("5*x^2-3*x+7", "x", ["1"])), (eval_polynomial, ("4*t^3-t^2+6", "t", ["a"]))])
_c92("C9-2 End-Q3", "If we multiply a number by 5/2 and add 2/3 to the product, we get -7/12. Find the number.",
     "-1/2", (_LEQ,), number_equation)
_c92("C9-2 End-Q4", "A positive number is 5 times another. If 21 is added to both, one new number becomes twice the other. Find the numbers.",
     "7 and 35", (_LEQ, _WPR), two_numbers_21)
_c92("C9-2 End-Q5", "You have Rs 800 and save Rs 250 every month. Find the amount after (i) 6 months (ii) 2 years. Express this as a linear pattern.",
     "(i) Rs 2300 (ii) Rs 6800 (24 months); amount = 800 + 250n", (_LPAT, _WPR),
     linear_model, 800, 250, "n", "amount", range(0, 5), ask_at=[6, 24], labels={6: "n = 6 (6 months)", 24: "n = 24 (2 years)"})
_c92("C9-2 End-Q6*", "The digits of a two-digit number differ by 3. If the digits are interchanged and the new number is added to the original, we get 143. Find both numbers.",
     "85 and 58", (_LEQ, _WPR), digit_problem)
_c92("C9-2 End-Q7*", "Draw the graphs, find slopes, y-intercepts and the points where the lines cut the y-axis: (i) y = -3x + 4 (ii) 2y = 4x + 7 (iii) 5y = 6x - 10 (iv) 3y = 6x - 11. Are any parallel?",
     "(i) slope -3, y-intercept 4, cuts at (0, 4) (ii) slope 2, y-intercept 7/2, cuts at (0, 7/2) (iii) slope 6/5, y-intercept -2, cuts at (0, -2) (iv) slope 2, y-intercept -11/3, cuts at (0, -11/3); (ii) and (iv) are parallel",
     (_GRA, _REL), analyse_lines, ["y=-3*x+4", "2*y=4*x+7", "5*y=6*x-10", "3*y=6*x-11"])
_c92("C9-2 End-Q8*", "The Kelvin and Fahrenheit relation is y = (9/5)(x - 273) + 32. (i) Find y if x = 313 K (ii) find x if y = 158 F.",
     "(i) 104 F (ii) 343 K", (_REL, _LEQ), kelvin_fahrenheit)
_c92("C9-2 End-Q9*", "Work done by a constant force is force times distance. Express this as a linear equation in w and d, draw its graph with force 3 units, and find the work for distance 2.",
     "w = 3d; for distance 2 the work is 6, and the point (2, 6) lies on the graph", (_REL, _GRA), work_done)
_c92("C9-2 End-Q10*", "The graph of the linear polynomial p(x) passes through (1, 5) and (3, 11). (i) Find p(x) (ii) where it cuts the axes (iii) draw and verify.",
     "(i) p(x) = 3x + 2 (ii) cuts the y-axis at (0, 2) and the x-axis at (-2/3, 0) (iii) all four points satisfy y = 3x + 2", (_REL, _GRA),
     line_through_two_and_axes, (1, 5), (3, 11))
_c92("C9-2 End-Q11*", "p(x) = ax + b, q(x) = cx + d with p(0) = 5, p(x) - q(x) cuts the x-axis at (3, 0) and p(x) + q(x) = 6x + 4. Find p and q.",
     "p(x) = 2x + 5, q(x) = 4x - 1", (_REL, _LEQ), two_linear_polynomials)
_c92("C9-2 End-Q12*", "Matchstick hexagons, each new hexagon sharing a side with the last. (i) next two stages (ii) table (iii) rule for stage n (iv) 15th stage (v) can 200 matchsticks form a stage?",
     "(i) 21 and 26 sticks (ii) 6, 11, 16, 21, 26, ..., 5n + 1 (iii) 5n + 1 (iv) 76 (v) no: 5n + 1 = 200 gives n = 39.8, not a whole number", (_LPAT,), hexagon_matchsticks)
_c92("C9-2 End-Q13*", "p(x) = ax + b has a graph through (2, 3) and (6, 11); q(x) = cx + d has a graph through (4, -1) parallel to p. Find p and q and where the lines meet the x-axis.",
     "p(x) = 2x - 1, q(x) = 2x - 9; p meets the x-axis at (1/2, 0) and q at (9/2, 0); parallel lines never meet each other", (_REL, _GRA),
     parallel_line_through, [(2, 3), (6, 11)], (4, -1))
_c92("C9-2 End-Q14*", "What do all linear functions f(x) = ax + a with a > 0 have in common?",
     "every line passes through (-1, 0); slope and y-intercept are both a; all rise (linear growth)", (_REL, _GRA), common_to_all_a_x_plus_a)


# ========================================================================================
# Class 9, Part I, Chapter 8: Predicting What Comes Next: Exploring Sequences and Progressions
# (Ganita Manjari).  Solvers.  Naming: ap_solve / gp_solve are the two workhorses, the rest
# are one-purpose solvers for sums, fractals, bouncing balls and the end-of-chapter puzzles.
# ========================================================================================
_n = sp.Symbol("n")


def _ord(k):
    k = int(k)
    suf = "th" if 10 <= k % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(k % 10, "th")
    return f"{k}{suf}"


def _nv(x):
    """Exact number as plain text; rationals as in _dn, roots (sqrt(2) ...) through S()."""
    x = sp.nsimplify(x)
    return _dn(x) if x.is_Rational else S(x)


def _bk(x, fmt=None):
    """A number as it is written inside a product: negatives and fractions in brackets."""
    s = (fmt or _nv)(x)
    return f"({s})" if (s.startswith("-") or "/" in s) else s


def _spaced(txt):
    t = _re.sub(r"\s+", "", str(txt).replace("**", "^")).replace("*", " x ")
    return _re.sub(r"(?<=[\w)])([+-])(?=[\w(])", r" \1 ", t)


def _fill(template, vals, fmt=None):
    """A rule written as text, with its names replaced by numbers: 'p1*(p1-1)' -> '3 x (3 - 1)'."""
    t = _spaced(template)
    for k in sorted(vals, key=len, reverse=True):
        s = _bk(vals[k], fmt)
        t = _re.sub(rf"(?<!\w){_re.escape(k)}(?!\w)", lambda m, s=s: s, t)
    return t


def _ad_text(items, fmt=None):
    """[(2, 'a'), (10, 'd')] -> '2a + 10d'; zero coefficients are left out."""
    out = ""
    for c, v in items:
        c = sp.nsimplify(c)
        if c == 0:
            continue
        piece = _cv(abs(c), v, fmt)
        out += (("-" if c < 0 else "") + piece) if not out else ((" - " if c < 0 else " + ") + piece)
    return out or "0"


# ---- finding the position of a value in an explicit rule ----
def _position(r, rule_text, v, name="t"):
    v = sp.nsimplify(v)
    steps = []
    poly = sp.Poly(r, _n) if r.is_polynomial(_n) else None
    if poly is not None and poly.degree() == 1:
        a, b = poly.all_coeffs()
        n0 = (v - b) / a
        steps.append((f"Is {_nv(v)} a term? Solve {name}_n = {_nv(v)}", f"{_pretty(rule_text)} = {_nv(v)}"))
        steps.append(("Move the constant to the other side", f"{_ad_text([(a, 'n')])} = {_nv(v)} - {_bk(b)} = {_nv(v - b)}"))
        steps.append(("Divide by the coefficient of n", f"n = {_nv(v - b)}/{_nv(a)} = {_nv(n0)}"))
        sols = [n0]
    else:
        sols = [s for s in sp.solve(sp.Eq(r, v), _n) if s.is_real]
        steps.append((f"Is {_nv(v)} a term? Solve {name}_n = {_nv(v)}", f"{_pretty(rule_text)} = {_nv(v)}  gives n = {', '.join(_nv(s) for s in sols) or 'no real value'}"))
    nat = [s for s in sols if s.is_Integer and s >= 1]
    if nat:
        k = int(nat[0])
        steps.append(("n is a natural number", f"{_nv(v)} is the {_ord(k)} term ({name}_{k} = {_nv(v)})"))
        assert r.subs(_n, k) == v
    else:
        shown = _nv(sols[0]) if sols else "no real value"
        steps.append(("n is not a natural number", f"n = {shown}, so {_nv(v)} is not a term"))
        assert not any(r.subs(_n, k) == v for k in range(1, 3001))
    return steps


def explicit_rule(rule, name="t", ns=(), values=(), note=None):
    """The nth term given by a rule in n: terms at the positions ns, and whether each of `values` is a term."""
    r = P(rule)
    assert r.free_symbols <= {_n}
    steps = [("Explicit rule for the nth term", f"{name}_n = {_pretty(rule)}")]
    if note:
        steps.append(("Note", note))
    got = []
    for k in ns:
        v = r.subs(_n, k)
        steps.append((f"{name}_{k}", f"{_fill(rule, {'n': k})} = {_nv(v)}"))
        got.append(v)
    if len(ns) > 1:
        steps.append(("The terms", ", ".join(_nv(v) for v in got)))
    for v in values:
        steps.extend(_position(r, rule, v, name))
    # independent check: build the sequence by brute force and compare with the printed terms
    for k, v in zip(ns, got):
        assert sp.nsimplify(eval(compile(str(rule).replace("^", "**").replace("n", f"({k})"), "x", "eval"), {}, {})) == v
    return steps


# ---- recursive rules ----
def recursive_terms(first, rule, count, name="t", rule_text=None, find=None, closed=None, increasing=False):
    """Terms from a recursive rule.  rule is text in p1 (previous term), p2 (the one before), p3 ...
    find: a value to look for by carrying on with the rule.  closed: a closed form in n (my check, not in the book)."""
    first = [sp.nsimplify(x) for x in first]
    order = len(first)
    expr = P(rule)

    def nxt(seq):
        return expr.xreplace({sp.Symbol(f"p{i}"): seq[-i] for i in range(1, order + 1)})

    steps = [("Recursive rule", rule_text or rule),
             ("Starting term" + ("s" if order > 1 else ""), ", ".join(f"{name}_{i + 1} = {_nv(v)}" for i, v in enumerate(first)))]
    seq = list(first)
    while len(seq) < count:
        k = len(seq) + 1
        vals = {f"p{i}": seq[-i] for i in range(1, order + 1)}
        v = nxt(seq)
        steps.append((f"{name}_{k}", f"{_fill(rule, vals)} = {_nv(v)}"))
        seq.append(v)
    steps.append(("The first %d terms" % count, ", ".join(_nv(v) for v in seq)))
    long_seq = list(seq)
    if find is not None:
        v = sp.nsimplify(find)
        while v not in long_seq and len(long_seq) < 400 and not (increasing and long_seq[-1] > v):
            long_seq.append(nxt(long_seq))
        if v in long_seq:
            pos = long_seq.index(v) + 1
            more = long_seq[count:pos]
            if more:
                steps.append(("Carry on with the rule", ", ".join(_nv(x) for x in more)))
            steps.append((f"Is {_nv(v)} a term?", f"yes, {name}_{pos} = {_nv(v)}: it is the {_ord(pos)} term"))
        else:
            assert increasing
            more = long_seq[count:]
            steps.append(("Carry on with the rule", ", ".join(_nv(x) for x in more)))
            steps.append((f"Is {_nv(v)} a term?", f"no: the terms increase ({_nv(long_seq[-2])} then {_nv(long_seq[-1])}) and jump past {_nv(v)}"))
        if increasing:
            assert all(long_seq[i + 1] > long_seq[i] for i in range(len(long_seq) - 1))
    if closed is not None:
        c = P(closed)
        assert all(c.subs(_n, i + 1) == t for i, t in enumerate(long_seq))
        if order == 1:
            p1 = sp.Symbol("p1")
            assert sp.simplify(c.subs(_n, _n + 1) - expr.subs(p1, c)) == 0
            assert c.subs(_n, 1) == first[0]
        steps.append(("Closed form (my check, not in the book)", f"{name}_n = {_pretty(closed)}; it gives the first term and satisfies the rule"))
        if find is not None:
            hit = [i + 1 for i in range(300) if c.subs(_n, i + 1) == v]
            assert (hit[0] if hit else None) == (long_seq.index(v) + 1 if v in long_seq else None)
    return steps


# ---- arithmetic progressions ----
def _ad_equations(eq_texts, fmt):
    A, D = sp.symbols("a d")
    steps, eqs = [], []
    for t in eq_texts:
        lhs, rhs = t.split("=")
        e = sp.expand(P(lhs) - P(rhs))
        assert e.free_symbols <= {A, D}
        ca, cd, c0 = e.coeff(A), e.coeff(D), e.subs({A: 0, D: 0})
        eqs.append((ca, cd, -c0))
        steps.append(("Equation", f"{_ad_text([(ca, 'a'), (cd, 'd')], fmt)} = {fmt(-c0)}"))
    if len(eqs) == 2 and eqs[0][0] == eqs[1][0] and eqs[0][0] != 0:
        (ca, cd1, r1), (_, cd2, r2) = eqs
        steps.append(("Subtract the first equation from the second", f"{_ad_text([(cd2 - cd1, 'd')], fmt)} = {fmt(r2)} - {_bk(r1, fmt)} = {fmt(r2 - r1)}"))
        dv = (r2 - r1) / (cd2 - cd1)
        steps.append(("Common difference", f"d = {fmt(dv)}"))
        av = (r1 - cd1 * dv) / ca
        steps.append(("Put d in the first equation", f"{_ad_text([(ca, 'a')], fmt)} = {fmt(r1)} - {_bk(cd1 * dv, fmt)} = {fmt(r1 - cd1 * dv)}"))
        steps.append(("First term", f"a = {fmt(av)}"))
        sol = (av, dv)
    else:
        s = sp.solve([sp.Eq(ca * A + cd * D, r) for ca, cd, r in eqs], [A, D], dict=True)
        assert len(s) == 1, "the pair does not fix a and d"
        sol = (s[0][A], s[0][D])
        steps.append(("Solve the pair for a and d", f"a = {fmt(sol[0])}, d = {fmt(sol[1])}"))
    for ca, cd, r in eqs:
        assert ca * sol[0] + cd * sol[1] == r
    return sol, steps


def ap_solve(terms=None, known=None, eqs=None, a=None, d=None, asks=(), name="t", frac=False, context=None):
    """Arithmetic progression.  Give it terms=[..] (the first few terms), known={position: value, ...} (two terms),
    eqs=['a+2*d=16', ...] (conditions on a and d) or a and d directly.  asks is a list of
    ('term', k), ('position', value), ('nth',), ('recursive',), ('first', m), ('next', m), ('points', m)."""
    fmt = _fr if frac else _dn
    steps = []
    if context:
        steps.append(("Setting", context))
    T = None
    if terms is not None:
        T = [sp.nsimplify(t) for t in terms]
        diffs = [T[i + 1] - T[i] for i in range(len(T) - 1)]
        steps.append(("Differences of consecutive terms", "; ".join(f"{fmt(T[i + 1])} - {_bk(T[i], fmt)} = {fmt(diffs[i])}" for i in range(len(diffs)))))
        assert len(set(diffs)) == 1, "not an AP"
        a, d = T[0], diffs[0]
        steps.append(("The difference is constant, so it is an AP", f"a = {fmt(a)}, d = {fmt(d)}"))
    elif known is not None or eqs is not None:
        if known is not None:
            eq_texts = []
            for p, v in known.items():
                steps.append((f"{name}_{p} = a + ({p} - 1) x d", f"{name}_{p} = {fmt(sp.nsimplify(v))}"))
                eq_texts.append(f"a+{p - 1}*d={v}")
        else:
            eq_texts = eqs
        (a, d), more = _ad_equations(eq_texts, fmt)
        steps.extend(more)
        a, d = sp.nsimplify(a), sp.nsimplify(d)
        if known is not None:
            for p, v in known.items():
                assert a + (p - 1) * d == sp.nsimplify(v)
    else:
        a, d = sp.nsimplify(a), sp.nsimplify(d)
        steps.append(("First term and common difference", f"a = {fmt(a)}, d = {fmt(d)}"))
    seq = [a + i * d for i in range(4000)]
    if T is not None:
        assert seq[:len(T)] == T
    for ask in asks:
        kind = ask[0]
        if kind == "term":
            k = ask[1]
            val = a + (k - 1) * d
            steps.append((f"{name}_{k} = a + ({k} - 1) x d", f"{fmt(a)} + {k - 1} x {_bk(d, fmt)} = {fmt(val)}"))
            assert seq[k - 1] == val
        elif kind == "position":
            v = sp.nsimplify(ask[1])
            assert d != 0
            q = (v - a) / d
            steps.append((f"Is {fmt(v)} a term? Put {name}_n = {fmt(v)}", f"{fmt(a)} + (n - 1) x {_bk(d, fmt)} = {fmt(v)}"))
            steps.append(("Take a to the other side", f"(n - 1) x {_bk(d, fmt)} = {fmt(v)} - {_bk(a, fmt)} = {fmt(v - a)}"))
            steps.append(("Divide by d", f"n - 1 = {fmt(q)}, so n = {fmt(q + 1)}"))
            if (q + 1).is_Integer and q + 1 >= 1:
                steps.append(("n is a natural number", f"{fmt(v)} is the {_ord(q + 1)} term"))
                assert seq[int(q)] == v
            else:
                steps.append(("n is not a natural number", f"so {fmt(v)} is not a term"))
                assert v not in seq
        elif kind == "nth":
            steps.append((f"nth term {name}_n = a + (n - 1) x d", f"{fmt(a)} + (n - 1) x {_bk(d, fmt)} = {_lin(d, a - d, 'n', fmt=fmt)}"))
        elif kind == "recursive":
            sign = "+" if d >= 0 else "-"
            steps.append(("Recursive rule: add d each time", f"{name}_1 = {fmt(a)}, {name}_n = {name}_(n-1) {sign} {fmt(abs(d))} for n >= 2"))
        elif kind == "first":
            steps.append((f"The first {ask[1]} terms", ", ".join(fmt(x) for x in seq[:ask[1]])))
        elif kind == "next":
            m = ask[1]
            start = len(T) if T is not None else 4
            steps.append((f"The next {m} terms", ", ".join(fmt(x) for x in seq[start:start + m])))
        elif kind == "points":
            m = ask[1]
            pts = [(i + 1, seq[i]) for i in range(m)]
            steps.append(("Points (n, term)", ", ".join(f"({i}, {fmt(v)})" for i, v in pts)))
            slopes = {(pts[i + 1][1] - pts[i][1]) / (pts[i + 1][0] - pts[i][0]) for i in range(m - 1)}
            assert slopes == {d}
            steps.append(("Slope between neighbouring points", f"{fmt(d)} every time, so the points lie on a straight line y = {_lin(d, a - d, 'x', fmt=fmt)}"))
        else:
            raise ValueError(kind)
    return steps


# ---- geometric progressions ----
def gp_solve(terms=None, known=None, a=None, r=None, asks=(), name="t", frac=False, context=None):
    """Geometric progression.  terms=[..] (first few terms), or known={position: value} together with r, or a and r.
    asks: ('term', k), ('position', value), ('nth',), ('recursive',), ('first', m), ('next', m), ('collinear', m)."""
    fmt = _fr if frac else _nv
    steps = []
    if context:
        steps.append(("Setting", context))
    T = None
    if terms is not None:
        T = [sp.nsimplify(t) for t in terms]
        ratios = [sp.simplify(T[i + 1] / T[i]) for i in range(len(T) - 1)]
        steps.append(("Ratios of consecutive terms", "; ".join(f"{fmt(T[i + 1])} / {_bk(T[i], fmt)} = {fmt(ratios[i])}" for i in range(len(ratios)))))
        if any(sp.simplify(x - ratios[0]) != 0 for x in ratios):
            steps.append(("The ratios are not equal", "so it is not a GP"))
            assert not all(sp.simplify(x - ratios[0]) == 0 for x in ratios)
            return steps
        a, r = T[0], ratios[0]
        steps.append(("The ratio is constant, so it is a GP", f"a = {fmt(a)}, r = {fmt(r)}"))
    elif known is not None:
        r = sp.nsimplify(r)
        (p, v), = known.items()
        a = sp.nsimplify(v) / r ** (p - 1)
        steps.append((f"{name}_{p} = a x r^({p} - 1)", f"{fmt(v)} = a x {_bk(r, fmt)}^{p - 1}"))
        steps.append(("Solve for the first term", f"a = {fmt(v)} / {fmt(r ** (p - 1))} = {fmt(a)}"))
        assert a * r ** (p - 1) == sp.nsimplify(v)
    else:
        a, r = sp.nsimplify(a), sp.nsimplify(r)
        steps.append(("First term and common ratio", f"a = {fmt(a)}, r = {fmt(r)}"))
    seq = [sp.simplify(a * r ** i) for i in range(60)]
    if T is not None:
        assert [sp.simplify(x - y) for x, y in zip(seq, T)] == [0] * len(T)
    for ask in asks:
        kind = ask[0]
        if kind == "term":
            k = ask[1]
            val = sp.simplify(a * r ** (k - 1))
            steps.append((f"{name}_{k} = a x r^({k} - 1)", f"{fmt(a)} x {_bk(r, fmt)}^{k - 1} = {fmt(val)}"))
            assert val == sp.simplify(a * r ** (k - 1)) and (k > 60 or seq[k - 1] == val)
        elif kind == "position":
            v = sp.nsimplify(ask[1])
            q = sp.simplify(v / a)
            steps.append((f"Is {fmt(v)} a term? Put {name}_n = {fmt(v)}", f"{fmt(a)} x {_bk(r, fmt)}^(n-1) = {fmt(v)}"))
            steps.append(("Divide by a", f"{_bk(r, fmt)}^(n-1) = {fmt(v)} / {fmt(a)} = {fmt(q)}"))
            m = next((i for i in range(0, 200) if sp.simplify(r ** i - q) == 0), None)
            if m is not None:
                steps.append(("Write it as a power of r", f"{fmt(q)} = {_bk(r, fmt)}^{m}, so n - 1 = {m} and n = {m + 1}"))
                steps.append(("n is a natural number", f"{fmt(v)} is the {_ord(m + 1)} term"))
                assert sp.simplify(a * r ** m - v) == 0
            else:
                steps.append(("No power of r equals this", f"so {fmt(v)} is not a term"))
                assert not any(sp.simplify(a * r ** i - v) == 0 for i in range(200))
        elif kind == "nth":
            extra = f" = {_bk(r, fmt)}^n" if sp.simplify(a - r) == 0 else (f" = {_bk(r, fmt)}^(n-1)" if a == 1 else "")
            steps.append((f"nth term {name}_n = a x r^(n - 1)", f"{fmt(a)} x {_bk(r, fmt)}^(n-1){extra}"))
        elif kind == "recursive":
            steps.append(("Recursive rule: multiply by r each time", f"{name}_1 = {fmt(a)}, {name}_n = {fmt(r)} x {name}_(n-1) for n >= 2"))
        elif kind == "first":
            steps.append((f"The first {ask[1]} terms", ", ".join(fmt(x) for x in seq[:ask[1]])))
        elif kind == "next":
            m = ask[1]
            start = len(T) if T is not None else 4
            steps.append((f"The next {m} terms", ", ".join(fmt(x) for x in seq[start:start + m])))
        elif kind == "collinear":
            m = ask[1]
            pts = [(i + 1, seq[i]) for i in range(m)]
            slopes = [(pts[i + 1][1] - pts[i][1]) / (pts[i + 1][0] - pts[i][0]) for i in range(m - 1)]
            steps.append(("Points (n, term)", ", ".join(f"({i}, {fmt(v)})" for i, v in pts)))
            steps.append(("Slope between neighbouring points", ", ".join(fmt(s) for s in slopes)))
            assert len(set(slopes)) > 1
            steps.append(("The slopes are not equal", "so the points do not lie on a straight line"))
        else:
            raise ValueError(kind)
    return steps


def classify_sequences(items):
    """items: list of (label, first terms).  AP if the differences are constant, GP if the ratios are, else neither."""
    steps = []
    for label, terms in items:
        T = [sp.nsimplify(t) for t in terms]
        diffs = [T[i + 1] - T[i] for i in range(len(T) - 1)]
        ratios = [sp.simplify(T[i + 1] / T[i]) for i in range(len(T) - 1)] if all(t != 0 for t in T) else None
        dtxt = ", ".join(_fr(x) for x in diffs)
        if len(set(diffs)) == 1:
            kind = f"AP: the differences are all {_fr(diffs[0])}"
        elif ratios is not None and len(set(ratios)) == 1:
            kind = f"not an AP (differences {dtxt}), but a GP: the ratios are all {_fr(ratios[0])}"
        else:
            kind = f"neither: differences {dtxt}" + ("" if ratios is None else ", ratios not constant either")
        steps.append((label, kind))
    return steps


# ---- sums of consecutive natural numbers ----
def natural_sums(asks, context=None):
    """('sum', n[, True]) for 1 + ... + n (True shows the reverse-and-add argument), ('range', lo, hi), ('tri', n)."""
    steps = []
    if context:
        steps.append(("Setting", context))
    for ask in asks:
        kind = ask[0]
        if kind == "sum":
            n = ask[1]
            tot = n * (n + 1) // 2
            if len(ask) > 2 and ask[2]:
                steps.append(("Write the sum forwards and backwards", f"S = 1 + 2 + ... + {n} and S = {n} + {n - 1} + ... + 1"))
                steps.append(("Add the two equations pair by pair", f"2S = {n + 1} + {n + 1} + ... + {n + 1} ({n} times) = {n} x {n + 1} = {n * (n + 1)}"))
                steps.append((f"Sum of the first {n} natural numbers", f"S = {n * (n + 1)}/2 = {tot}"))
            else:
                steps.append((f"S_{n} = n(n + 1)/2 with n = {n}", f"{n} x {n + 1}/2 = {tot}"))
            assert tot == sum(range(1, n + 1))
        elif kind == "range":
            lo, hi = ask[1], ask[2]
            a, b = hi * (hi + 1) // 2, (lo - 1) * lo // 2
            steps.append((f"{lo} + ... + {hi} = S_{hi} - S_{lo - 1}", f"{hi} x {hi + 1}/2 - {lo - 1} x {lo}/2 = {a} - {b}"))
            steps.append(("Result", f"{a - b}"))
            assert a - b == sum(range(lo, hi + 1))
        elif kind == "tri":
            n = ask[1]
            tot = n * (n + 1) // 2
            steps.append((f"Triangular number t_{n} = n(n + 1)/2", f"{n} x {n + 1}/2 = {tot}"))
            assert tot == sum(range(1, n + 1))
    return steps


def smallest_n_sum_exceeds(limit):
    """Smallest n with 1 + 2 + ... + n greater than limit."""
    steps = [("We need", f"n(n + 1)/2 > {limit}, that is n(n + 1) > {2 * limit}")]
    root = (-1 + sp.sqrt(1 + 8 * limit)) / 2
    steps.append(("The boundary value from n^2 + n - %d = 0" % (2 * limit), f"n = (-1 + sqrt({1 + 8 * limit}))/2 = {float(root):.2f}"))
    k = int(sp.floor(root))
    steps.append((f"Try n = {k}", f"{k} x {k + 1}/2 = {k * (k + 1) // 2}, not more than {limit}"))
    steps.append((f"Try n = {k + 1}", f"{k + 1} x {k + 2}/2 = {(k + 1) * (k + 2) // 2}, more than {limit}"))
    steps.append(("The sums keep growing with n, so the smallest n is", f"{k + 1}"))
    n = next(i for i in itertools.count(1) if i * (i + 1) // 2 > limit)
    assert n == k + 1
    return steps


def multiples_between(k, lo, hi, where, want_sum=False):
    """Multiples of k between lo and hi (inclusive): the smallest and largest, how many, and optionally their sum."""
    first = -(-lo // k) * k
    last = (hi // k) * k
    steps = [(f"Smallest multiple of {k} {where}", f"{first}"), (f"Largest multiple of {k} {where}", f"{last}"),
             ("They form an AP", f"{first}, {first + k}, {first + 2 * k}, ..., {last}: a = {first}, d = {k}, last term = {last}")]
    steps.extend(ap_solve(a=first, d=k, asks=[("position", last)])[1:])
    cnt = (last - first) // k + 1
    if want_sum:
        tot = cnt * (first + last) // 2
        steps.append(("Sum by Aryabhata's rule: (first + last)/2 x count", f"({first} + {last})/2 x {cnt} = {tot}"))
        assert tot == sum(range(first, last + 1, k))
    assert cnt == len([x for x in range(lo, hi + 1) if x % k == 0])
    return steps


def consecutive_sums(total):
    """All ways to write total as a sum of two or more consecutive natural numbers."""
    steps = [("k consecutive numbers starting at a add to", f"k/2 x (2a + k - 1) = {total}, so k x (2a + k - 1) = {2 * total}"),
             ("Reading it", "k and (2a + k - 1) are two factors of %d; they have opposite parity (2a + k - 1 has the parity of k - 1) and the second is bigger" % (2 * total))]
    found = []
    for k in range(2, 2 * total):
        if (2 * total) % k == 0:
            m = (2 * total) // k
            if m > k and (m + k) % 2 == 1:
                a = (m - k + 1) / 2
                if a == int(a) and a >= 1:
                    found.append((k, int(a)))
                    steps.append((f"k = {k}, 2a + {k - 1} = {m}", f"a = {int(a)}: {' + '.join(str(x) for x in range(int(a), int(a) + k))} = {sum(range(int(a), int(a) + k))}"))
    steps.append(("These are the only factor pairs that work", f"{len(found)} ways in all"))
    brute = [(k, a) for a in range(1, total) for k in range(2, total) if sum(range(a, a + k)) == total]
    assert sorted(brute) == sorted(found)
    return steps


# ---- bouncing ball ----
def bouncing_ball(h0, ratio, unit, asks, note=None):
    """A ball dropped from h0 that rises to `ratio` of its previous height each time.
    asks: ('heights', k), ('height_after', k), ('below', fraction of h0), ('distance', m) = vertical distance when it hits the ground the m-th time."""
    h0, ratio = sp.nsimplify(h0), sp.nsimplify(ratio)
    h = lambda k: h0 * ratio ** k
    steps = [("Heights form a GP", f"drop height {_nv(h0)} {unit}, each rise is {_fr(ratio)} (= {_nv(ratio)}) of the previous: a = {_nv(h(1))}, r = {_nv(ratio)}")]
    for ask in asks:
        kind = ask[0]
        if kind == "heights":
            for k in range(1, ask[1] + 1):
                steps.append((f"Bounce {k}", f"{_nv(h(k - 1))} x {_nv(ratio)} = {_nv(h(k))} {unit}"))
            assert [h(k) for k in range(1, ask[1] + 1)] == [h0 * ratio ** k for k in range(1, ask[1] + 1)]
        elif kind == "height_after":
            k = ask[1]
            steps.append((f"Height after bounce {k} = a x r^({k} - 1)", f"{_nv(h(1))} x {_nv(ratio)}^{k - 1} = {_nv(h(k))} {unit}  (same as {_nv(h0)} x {_nv(ratio)}^{k})"))
        elif kind == "below":
            lim = h0 * sp.nsimplify(ask[1])
            steps.append(("Height to get below", f"{_nv(ask[1])} of {_nv(h0)} = {_nv(lim)} {unit}"))
            k = 0
            while h(k) >= lim:
                k += 1
                steps.append((f"Bounce {k}", f"{_nv(h(k))} {unit}" + (" (not yet below)" if h(k) >= lim else " (below)")))
            steps.append(("The heights keep falling, so it stays below from then on", f"{k} bounces"))
            assert k > 0 and h(k) < lim and all(h(i) >= lim for i in range(k))
        elif kind == "distance":
            m = ask[1]
            ups = [h(j) for j in range(1, m)]
            steps.append((f"Hit 1 is the first fall; hits 2 to {m} come after bounces 1 to {m - 1}", f"first drop {_nv(h0)} {unit}"))
            steps.append(("Each bounce goes up and comes down again", f"heights {', '.join(_nv(x) for x in ups)}"))
            tot = h0 + 2 * sum(ups)
            steps.append(("Total distance", f"{_nv(h0)} + 2 x ({' + '.join(_nv(x) for x in ups)}) = {_nv(h0)} + 2 x {_nv(sum(ups))} = {_nv(tot)} {unit}"))
            dist, cur = 0, h0                       # brute-force: simulate fall by fall
            for hit in range(1, m + 1):
                dist += cur
                if hit < m:
                    cur *= ratio
                    dist += cur
            assert dist == tot
    if note:
        steps.append(("Note", note))
    return steps


# ---- fractals ----
def fractal(kind, part, unit="square unit"):
    """kind 'triangle' (Sierpinski triangle) or 'carpet' (Sierpinski square carpet); part is
    'stages' (stages 0 to 3), 'predict' (stages 4 and 5), 'rule' (explicit and recursive rule for the count),
    'area' (areas, rules, and what happens as n grows)."""
    cfg = {"triangle": (3, sp.Rational(3, 4), "black triangles", "each black triangle is replaced by 3 smaller ones"),
           "carpet": (8, sp.Rational(8, 9), "red squares", "each red square is replaced by 8 smaller ones (the centre one is removed)")}[kind]
    c, ar, what, why = cfg
    cnt = lambda n: c ** n
    area = lambda n: ar ** n
    steps = []
    if part == "stages":
        steps.append(("Rule of the construction", why))
        for n in range(4):
            steps.append((f"Stage {n}", f"{c ** n} {what if c ** n != 1 else what[:-1]}" + ("" if n == 0 else f" = {c} x {c ** (n - 1)}")))
    elif part == "predict":
        steps.append(("Each stage has %d times as many as the one before" % c, f"stage 3 has {cnt(3)}"))
        for n in (4, 5):
            steps.append((f"Stage {n}", f"{c} x {cnt(n - 1)} = {cnt(n)} {what}"))
    elif part == "rule":
        steps.append(("Counts are 1, %d, %d, %d, ..." % (c, c ** 2, c ** 3), f"a GP with first term 1 (stage 0) and ratio {c}"))
        steps.append(("Explicit formula", f"t_n = {c}^n  (the exponent is the stage number)"))
        steps.append(("Recursive formula (stages count from 0)", f"t_0 = 1, t_n = {c} x t_(n-1) for n >= 1"))
        if kind == "triangle":
            steps.append(("Note", "the book writes t_1 = 1 here; with t_1 = 1 the rule would give 3^(n-1), so the starting stage is taken as 0 (my reading)"))
    elif part == "area":
        steps.append(("Each stage keeps %d/%d of the area of the one before" % (ar.p, ar.q), f"stage 0 has area 1 {unit}"))
        for n in range(1, 6):
            prev = "1" if n == 1 else _fr(area(n - 1))
            steps.append((f"Stage {n}", f"{_fr(ar)} x {prev} = {_fr(area(n))}  (= {float(area(n)):.4f})"))
        steps.append(("Explicit formula", f"s_n = ({_fr(ar)})^n"))
        steps.append(("Recursive formula (stages count from 0)", f"s_0 = 1, s_n = {_fr(ar)} x s_(n-1) for n >= 1"))
        n = next(i for i in itertools.count(1) if area(i) < sp.Rational(1, 1000))
        steps.append(("As n grows the area shrinks towards 0", f"the ratio {_fr(ar)} is less than 1; for example s_{n} = {float(area(n)):.6f} is already below 0.001"))
        assert all(area(i + 1) < area(i) for i in range(50))
    # independent check of the counts by building the fractal
    if kind == "carpet":
        for n in range(0, 5):
            kept = sum(1 for x in range(3 ** n) for y in range(3 ** n)
                       if not any(((x // 3 ** i) % 3 == 1 and (y // 3 ** i) % 3 == 1) for i in range(n)))
            assert kept == cnt(n)
    else:
        for n in range(0, 7):
            odd = sum(1 for row in range(2 ** n) for j in range(row + 1) if math.comb(row, j) % 2 == 1)
            assert odd == cnt(n)
    return steps


# ---- one-purpose solvers ----
def running_sums(rule, count, show_terms):
    """Terms of an explicit rule, and the sequence of 'all terms up to this one' sums."""
    r = P(rule)
    terms = [r.subs(_n, k) for k in range(1, count + 1)]
    steps = [("The sequence", f"t_n = {_pretty(rule)}"), ("Next terms", ", ".join(_nv(t) for t in terms[show_terms:show_terms + 4]))]
    sums, run = [], 0
    for k, t in enumerate(terms, 1):
        run += t
        sums.append(run)
        steps.append((f"Sum of the first {k}", f"{_nv(t)} = {_nv(run)}" if k == 1 else f"{_nv(run - t)} + {_nv(t)} = {_nv(run)}"))
    steps.append((f"The first {count} running sums", ", ".join(_nv(s) for s in sums)))
    pent = [sp.Rational(k * (3 * k - 1), 2) for k in range(1, count + 1)]
    assert sums == pent
    steps.append(("Pattern (my check, not in the book)", "the k-th running sum is k(3k - 1)/2, the pentagonal numbers"))
    return steps


def taxi_fare():
    steps = ap_solve(terms=[240, 280, 320], asks=[("nth",), ("term", 10)],
                     context="fixed fee 200 plus 40 per km; fare after 1, 2, 3 km is 240, 280, 320")
    assert 200 + 40 * 10 == 600
    steps.append(("Direct check: fee + rate x distance", "200 + 40 x 10 = 600"))
    return steps


def salary_years():
    steps = ap_solve(a=500000, d=20000, asks=[("position", 700000)],
                     context="salary in year 1 is 500000 and it rises by 20000 each year")
    steps.append(("Reading", "700000 is the salary of the 11th year, which is reached after 10 increments, that is after 10 years of service"))
    assert 500000 + 10 * 20000 == 700000
    return steps


def bacteria():
    steps = gp_solve(terms=[60, 120, 240], asks=[("term", 2), ("term", 4), ("nth",)], name="B",
                     context="30 bacteria at the start; after 1, 2, 3 hours there are 60, 120, 240")
    steps.append(("Written from the starting number", "after n hours: 30 x 2^n; n = 2 gives 120, n = 4 gives 480"))
    assert 30 * 2 ** 2 == 120 and 30 * 2 ** 4 == 480
    return steps


def gp_two_sum_t5():
    """End-of-chapter 5: sum of the first two terms is -4 and t5 = 4 t3."""
    a, r = sp.symbols("a r")
    steps = [("Terms a, ar, ar^2, ar^3, ar^4", "a + ar = -4 and ar^4 = 4 x ar^2"),
             ("Divide by a x r^2", "r^2 = 4  (a is not 0 because a + ar = -4, and a GP has r not 0)"),
             ("So", "r = 2 or r = -2")]
    out = []
    for rv in (2, -2):
        av = sp.Rational(-4) / (1 + rv)
        out.append((av, rv))
        sign = "-" if rv < 0 else "+"
        steps.append((f"r = {rv}: a(1 {sign} {abs(rv)}) = -4", f"a = {_nv(av)}"))
        terms = [av * rv ** i for i in range(5)]
        steps.append((f"GP for r = {rv}", ", ".join(_nv(t) for t in terms) + ", ..."))
        steps.append(("Check", f"first two add to {_nv(terms[0] + terms[1])}; t5 = {_nv(terms[4])} = 4 x {_bk(terms[2])}"))
        assert terms[0] + terms[1] == -4 and terms[4] == 4 * terms[2]
    sol = sp.solve([a + a * r + 4, a * r ** 4 - 4 * a * r ** 2], [a, r], dict=True)
    real = {(s[a], s[r]) for s in sol if s[r] != 0 and s[a].is_real is True and s[r].is_real is True}
    assert real == set(out)
    steps.append(("Note", "r = 0 would give -4, 0, 0, ..., which is not counted as a GP"))
    return steps


def gp_sum_product():
    """End-of-chapter 11: three terms of a GP have sum 13/12 and product -1."""
    steps = [("Take the three terms as a/r, a, ar", "product = a^3 = -1, so a = -1"),
             ("Sum", "-1/r - 1 - r = 13/12")]
    steps.append(("Multiply by -12r", "12 + 12r + 12r^2 = -13r, so 12r^2 + 25r + 12 = 0"))
    disc = 25 ** 2 - 4 * 12 * 12
    steps.append(("Discriminant", f"25^2 - 4 x 12 x 12 = {disc}, a perfect square (7^2)"))
    r1, r2 = sp.Rational(-25 + 7, 24), sp.Rational(-25 - 7, 24)
    steps.append(("Roots", f"r = (-25 + 7)/24 = {_fr(r1)} or r = (-25 - 7)/24 = {_fr(r2)}"))
    found = []
    for rv in (r1, r2):
        trio = (-1 / rv, sp.Integer(-1), -rv)
        steps.append((f"r = {_fr(rv)}", f"terms {', '.join(_fr(x) for x in trio)}"))
        assert sum(trio) == sp.Rational(13, 12) and trio[0] * trio[1] * trio[2] == -1
        found.append(trio)
    steps.append(("Check", "4/3 - 1 + 3/4 = 13/12 and (4/3)(-1)(3/4) = -1"))
    A, R = sp.symbols("A R", real=True)
    sol = sp.solve([A * (1 + R + R ** 2) - sp.Rational(13, 12), A ** 3 * R ** 3 + 1], [A, R], dict=True)
    sets = {(s[A], s[R]) for s in sol if s[A].is_real is True and s[R].is_real is True}
    assert sets == {(sp.Rational(4, 3), sp.Rational(-3, 4)), (sp.Rational(3, 4), sp.Rational(-4, 3))}
    return steps


def gp_proof_4_10_16():
    """End-of-chapter 12: if the 4th, 10th and 16th terms of a GP are x, y, z then x, y, z are in GP."""
    a, r = sp.symbols("a r", nonzero=True)
    x, y, z = a * r ** 3, a * r ** 9, a * r ** 15
    steps = [("Terms of the GP a, ar, ar^2, ...", "t_n = a x r^(n-1)"),
             ("4th, 10th, 16th terms", "x = a r^3, y = a r^9, z = a r^15"),
             ("y / x", f"a r^9 / (a r^3) = r^{9 - 3}"),
             ("z / y", f"a r^15 / (a r^9) = r^{15 - 9}"),
             ("Both ratios are r^6", "so x, y, z are in GP with common ratio r^6")]
    assert sp.simplify(y / x - r ** 6) == 0 and sp.simplify(z / y - r ** 6) == 0 and sp.simplify(y ** 2 - x * z) == 0
    for av, rv in [(2, 3), (-5, sp.Rational(1, 2)), (7, -2)]:
        xs, ys, zs = (av * sp.nsimplify(rv) ** k for k in (3, 9, 15))
        assert ys ** 2 == xs * zs
    steps.append(("Check with numbers (a = 2, r = 3)", f"x = {2 * 3 ** 3}, y = {2 * 3 ** 9}, z = {2 * 3 ** 15}; y^2 = x x z"))
    assert (2 * 3 ** 9) ** 2 == (2 * 3 ** 3) * (2 * 3 ** 15)
    return steps


def gp_sum_and_squares():
    """End-of-chapter 13: first three terms of a GP add to 26 and their squares add to 364."""
    a, r = sp.symbols("a r")
    steps = [("Terms a, ar, ar^2", "a(1 + r + r^2) = 26   (1)  and  a^2(1 + r^2 + r^4) = 364   (2)")]
    assert sp.expand((1 + r + r ** 2) * (1 - r + r ** 2) - (1 + r ** 2 + r ** 4)) == 0
    steps.append(("Use 1 + r^2 + r^4 = (1 + r + r^2)(1 - r + r^2)", "so (2) is a^2(1 + r + r^2)(1 - r + r^2) = 364"))
    steps.append(("Divide (2) by (1)", "a(1 - r + r^2) = 364/26 = 14   (3)"))
    steps.append(("(1) - (3)", "2ar = 12, so ar = 6"))
    steps.append(("(1) + (3)", "2a(1 + r^2) = 40, so a + ar^2 = 20"))
    steps.append(("Put a = 6/r", "6/r + 6r = 20, so 3r^2 - 10r + 3 = 0, that is (3r - 1)(r - 3) = 0"))
    assert sp.expand((3 * r - 1) * (r - 3) - (3 * r ** 2 - 10 * r + 3)) == 0
    out = []
    for rv in (3, sp.Rational(1, 3)):
        av = 6 / sp.nsimplify(rv)
        terms = [av, av * rv, av * rv ** 2]
        out.append((av, rv))
        steps.append((f"r = {_nv(rv)}", f"a = 6/{_bk(rv)} = {_nv(av)}; terms {', '.join(_nv(t) for t in terms)}"))
        assert sum(terms) == 26 and sum(t ** 2 for t in terms) == 364
    steps.append(("Check (r = 3)", "2 + 6 + 18 = 26 and 4 + 36 + 324 = 364"))
    sol = sp.solve([a * (1 + r + r ** 2) - 26, a ** 2 * (1 + r ** 2 + r ** 4) - 364], [a, r], dict=True)
    real = {(s[a], s[r]) for s in sol if s[a].is_real is True and s[r].is_real is True}
    assert real == set(out)
    return steps


def cumulative_sequence(first, rule, count, name, label, window=None, rec_simpler=None, explicit=None, compare=None):
    """Sequences defined by adding earlier terms.  rule: function(seq) -> (text, value) giving the next term and its working."""
    seq = [sp.nsimplify(x) for x in first]
    steps = [("Rule", label), ("Starting terms", ", ".join(f"{name}_{i + 1} = {v}" for i, v in enumerate(seq)))]
    while len(seq) < count:
        k = len(seq) + 1
        txt, v = rule(seq)
        steps.append((f"{name}_{k}", f"{txt} = {_nv(v)}"))
        seq.append(v)
    steps.append((f"{name}_1 to {name}_{count}", ", ".join(_nv(v) for v in seq)))
    if rec_simpler:
        steps.append(("A simpler recursive formula (my working, not in the book)", rec_simpler))
    if explicit:
        steps.append(("Explicit formula", explicit))
    if compare:
        steps.append(("Compare", compare))
    return seq, steps


def P_sequence():
    """End-of-chapter 14: P1 = 1, P2 = 2, Pn = P1 + ... + P(n-1) + 1 for n > 2."""
    def rule(s):
        return " + ".join(_nv(x) for x in s) + " + 1", sum(s) + 1
    seq, steps = cumulative_sequence([1, 2], rule, 8, "P", "P_n = P_1 + P_2 + ... + P_(n-1) + 1 for n > 2")
    # simpler rule: P_n - P_(n-1) = P_(n-1), so P_n = 2 P_(n-1)
    steps.append(("P_n minus P_(n-1), for n > 3", "P_n - P_(n-1) = P_(n-1), so P_n = 2 x P_(n-1)"))
    steps.append(("Simpler recursive formula", "P_1 = 1, P_2 = 2, P_n = 2 x P_(n-1) for n >= 3 (P_3 = 4 = 2 x 2 also fits)"))
    steps.append(("Explicit formula (a GP with r = 2)", "P_n = 2^(n-1)"))
    assert seq == [2 ** (i) for i in range(8)]
    for n in range(3, 40):                               # the original rule and the simple formulas agree
        s = [2 ** i for i in range(n - 1)]
        assert sum(s) + 1 == 2 ** (n - 1)
    return steps


def W_sequence():
    """End-of-chapter 15: W1 = 1, W2 = 2, Wn = W1 + ... + W(n-2) + 2 for n > 2."""
    def rule(s):
        return " + ".join(_nv(x) for x in s[:-1]) + " + 2", sum(s[:-1]) + 2
    seq, steps = cumulative_sequence([1, 2], rule, 8, "W", "W_n = W_1 + W_2 + ... + W_(n-2) + 2 for n > 2")
    steps.append(("Do you recognise it? Compare with the Virahanka-Fibonacci sequence", "1, 2, 3, 5, 8, 13, 21, 34: yes, the same"))
    steps.append(("Why (my working, not in the book)", "W_n - W_(n-1) = W_(n-2), so W_n = W_(n-1) + W_(n-2) for n >= 4"))
    fib = [1, 2]
    while len(fib) < 8:
        fib.append(fib[-1] + fib[-2])
    assert seq == fib
    for n in range(3, 30):                               # the original rule agrees with Fibonacci for many n
        f = [1, 2]
        while len(f) < n:
            f.append(f[-1] + f[-2])
        assert sum(f[:n - 2]) + 2 == f[n - 1]
    return steps


def predict_next(items, shown=6, more=4):
    """items: (label, rule in n).  Shows the given terms, their differences, and the next few terms."""
    steps = []
    for label, rule in items:
        r = P(rule)
        seq = [r.subs(_n, k) for k in range(1, shown + more + 1)]
        diffs = [seq[i + 1] - seq[i] for i in range(shown - 1)]
        steps.append((label, f"{', '.join(_nv(x) for x in seq[:shown])}, ...; differences {', '.join(_nv(x) for x in diffs)}"))
        steps.append(("Rule, and the next terms", f"t_n = {_pretty(rule)}; next {', '.join(_nv(x) for x in seq[shown:])}"))
    return steps



# ---------------------------------------------------------------------------------------
# Registrations: Class 9, Part I Chapter 8  "Predicting What Comes Next: Exploring Sequences and Progressions"
# One entry per question; lettered or numbered sub-parts are separate entries.
# (the book has no answer key; every answer below is computed and checked by the solver itself)
# ---------------------------------------------------------------------------------------
_T_C98 = "sequences-progressions"
_SEQ, _REC, _AP, _GP, _SUMS, _FRA, _WP8 = ("sequences", "recursive-rules", "arithmetic-progressions", "geometric-progressions",
                                            "sums", "fractals", "word-problems")


def _c98(qid, question, answer, tags, fn, *args, **kwargs):
    alg_register(9, _T_C98, f"[{qid}] {question}", answer, tags=tags, args=args, kwargs=kwargs)(fn)


# ---- 8.1 Introduction to sequences ----
_c98("C9-8 TR8.1", "Think and Reflect: describe the pattern in the natural numbers, odd numbers, triangular numbers and square numbers, and predict the next few terms.",
     "natural: 7, 8, 9, 10; odd: 13, 15, 17, 19; triangular: 28, 36, 45, 55; square: 49, 64, 81, 100", (_SEQ,),
     predict_next, [("Natural numbers 1, 2, 3, ...", "n"), ("Odd numbers 1, 3, 5, ...", "2*n-1"),
                    ("Triangular numbers 1, 3, 6, ...", "n*(n+1)/2"), ("Square numbers 1, 4, 9, ...", "n^2")])
_c98("C9-8 Ex p.176(a)", "Consider the sequence 1, 4, 7, 10, 13, .... Predict the next four terms. Find the first 10 terms of the sequence obtained by adding all the terms up to a given term (1, 1 + 4, 1 + 4 + 7, ...).",
     "next four terms 16, 19, 22, 25; the 10 running sums are 1, 5, 12, 22, 35, 51, 70, 92, 117, 145", (_SEQ, _SUMS),
     running_sums, "3*n-2", 10, 5)
_c98("C9-8 Ex p.176(b)", "Write t5, t6, t7 and t8 for the sequence of triangular numbers.",
     "15, 21, 28, 36", (_SEQ,), explicit_rule, "n*(n+1)/2", ns=[5, 6, 7, 8], note="t_n = 1 + 2 + ... + n")

# ---- 8.2 Explicit rule ----
_c98("C9-8 Eg1", "Example 1: u_n = 2n - 1. Find the first terms u1, u2, u3.",
     "1, 3, 5", (_SEQ,), explicit_rule, "2*n-1", name="u", ns=[1, 2, 3])
_c98("C9-8 Ex p.177", "Using the explicit rule u_n = 2n - 1, find the 53rd, the 108th and the 1170th terms of the odd number sequence.",
     "105, 215, 2339", (_SEQ,), explicit_rule, "2*n-1", name="u", ns=[53, 108, 1170])
_c98("C9-8 Eg1 (137)", "Which position does the odd number 137 occupy in the odd number sequence (u_n = 2n - 1)?",
     "the 69th term", (_SEQ,), explicit_rule, "2*n-1", name="u", values=[137])
_c98("C9-8 Eg2", "Example 2: s_n = 5n - 2. Write the first 6 terms, the 100th term and the 1000th term.",
     "3, 8, 13, 18, 23, 28; the 100th term is 498; the 1000th term is 4998", (_SEQ,),
     explicit_rule, "5*n-2", name="s", ns=[1, 2, 3, 4, 5, 6, 100, 1000])
_c98("C9-8 Eg2 (308)", "Example 2: is 308 a term of s_n = 5n - 2?",
     "yes, the 62nd term", (_SEQ,), explicit_rule, "5*n-2", name="s", values=[308])
_c98("C9-8 Eg2 (473)", "Example 2: is 473 a term of s_n = 5n - 2? (the book's working solves 471 instead of 473)",
     "yes, 473 is the 95th term; the book's working actually tests 471, which gives n = 94.6, so 471 is not a term", (_SEQ,),
     explicit_rule, "5*n-2", name="s", values=[473, 471])
_c98("C9-8 TR sq", "Think and Reflect: find the rule for the nth term of the sequence of square numbers.",
     "t_n = n^2", (_SEQ,), explicit_rule, "n^2", ns=[1, 2, 3, 4, 5, 6])
_c98("C9-8 Ex p.178(i)", "t_n = 3n - 7. Find the first, second, third, 12th, 18th and 50th terms.",
     "-4, -1, 2, 29, 47, 143", (_SEQ,), explicit_rule, "3*n-7", ns=[1, 2, 3, 12, 18, 50])
_c98("C9-8 Ex p.178(ii)", "t_n = 3n - 7. Which term of the sequence is 332?",
     "the 113th term", (_SEQ,), explicit_rule, "3*n-7", values=[332])
_c98("C9-8 Ex p.178(iii)", "t_n = 3n - 7. Is 557 a term of this sequence? Why or why not?",
     "yes, 3n - 7 = 557 gives n = 188, a natural number, so 557 is the 188th term", (_SEQ,), explicit_rule, "3*n-7", values=[557])

# ---- 8.3 Recursive rule ----
_c98("C9-8 Eg3", "Example 3: u1 = 1, u_n = 2u_(n-1) + 3 for n >= 2. Find the first four terms. Is 133 a term?",
     "1, 5, 13, 29; 133 is not a term (the terms go on 61, 125, 253, ...)", (_REC,),
     recursive_terms, [1], "2*p1+3", 4, name="u", rule_text="u_1 = 1, u_n = 2 x u_(n-1) + 3 for n >= 2",
     find=133, closed="2^(n+1)-3", increasing=True)
_c98("C9-8 Eg4", "Example 4: s1 = 3, s_n = s_(n-1)(s_(n-1) - 1) for n >= 2. Find the first four terms.",
     "3, 6, 30, 870", (_REC,), recursive_terms, [3], "p1*(p1-1)", 4, name="s",
     rule_text="s_1 = 3, s_n = s_(n-1) x (s_(n-1) - 1) for n >= 2")
_c98("C9-8 Virahanka", "V1 = 1, V2 = 2, V_n = V_(n-1) + V_(n-2) for n >= 3. The sequence is 1, 2, 3, 5, 8, 13, 21, 34, ...; write the next two terms.",
     "55 and 89", (_REC,), recursive_terms, [1, 2], "p1+p2", 10, name="V",
     rule_text="V_1 = 1, V_2 = 2, V_n = V_(n-1) + V_(n-2) for n >= 3")

_c98("C9-8 Ex8.1-Q1(i)", "Find the first five terms of the sequence with t_n = 3n - 4.",
     "-1, 2, 5, 8, 11", (_SEQ,), explicit_rule, "3*n-4", ns=[1, 2, 3, 4, 5])
_c98("C9-8 Ex8.1-Q1(ii)", "Find the first five terms of the sequence with t_n = 2 - 5n.",
     "-3, -8, -13, -18, -23", (_SEQ,), explicit_rule, "2-5*n", ns=[1, 2, 3, 4, 5])
_c98("C9-8 Ex8.1-Q1(iii)", "Find the first five terms of the sequence with t_n = n^2 - 2n + 3.",
     "2, 3, 6, 11, 18", (_SEQ,), explicit_rule, "n^2-2*n+3", ns=[1, 2, 3, 4, 5])
_c98("C9-8 Ex8.1-Q2", "Find the 10th and 15th terms of the sequence t_n = 5n - 3.",
     "47 and 72", (_SEQ,), explicit_rule, "5*n-3", ns=[10, 15])
_c98("C9-8 Ex8.1-Q3", "Determine whether 97 and 172 are terms of the sequence t_n = 5n - 3.",
     "both are terms: 97 is the 20th term and 172 is the 35th term", (_SEQ,), explicit_rule, "5*n-3", values=[97, 172])
_c98("C9-8 Ex8.1-Q4", "Which term of the sequence t_n = 5n - 3 is 607?",
     "the 122nd term", (_SEQ,), explicit_rule, "5*n-3", values=[607])
_c98("C9-8 Ex8.1-Q5", "A sequence is given by t1 = -5, t_(n+1) = t_n + 3 for n >= 1. Find the first five terms. Is 52 a term? If so, which term?",
     "-5, -2, 1, 4, 7; yes, 52 is the 20th term", (_REC,), recursive_terms, [-5], "p1+3", 5, rule_text="t_1 = -5, t_(n+1) = t_n + 3 for n >= 1",
     find=52, closed="3*n-8", increasing=True)
_c98("C9-8 Ex8.1-Q6", "T1 = 1, T2 = 2, T3 = 4 and T_n = T_(n-1) + T_(n-2) + T_(n-3) for n >= 4. Find T4, T5, T6, T7 and T8.",
     "7, 13, 24, 44, 81", (_REC,), recursive_terms, [1, 2, 4], "p1+p2+p3", 8, name="T",
     rule_text="T_1 = 1, T_2 = 2, T_3 = 4, T_n = T_(n-1) + T_(n-2) + T_(n-3) for n >= 4")

# ---- 8.4 Arithmetic progressions ----
_c98("C9-8 Fig8.3", "Growing pattern of squares 1, 5, 9, 13 (Fig. 8.3; 4 squares are added at each stage). Predict Stages 5 and 6, Stages 10, 11 and 12, Stage 20 and any stage n.",
     "stages 5 and 6: 17, 21; stages 10, 11, 12: 37, 41, 45; stage 20: 77; stage n: 4n - 3", (_AP,),
     ap_solve, terms=[1, 5, 9, 13], asks=[("term", 5), ("term", 6), ("term", 10), ("term", 11), ("term", 12), ("term", 20), ("nth",)])
_c98("C9-8 TR8.4", "Think and Reflect: which of the sequences met so far are arithmetic progressions and which are not?",
     "APs: natural numbers (d = 1), odd numbers (d = 2), 1, 4, 7, 10, 13 (d = 3) and -7, -3, 1, 5, 9 (d = 4); not APs: triangular, square, 1, 1/2, 1/3, 1/4, the primes, Virahanka-Fibonacci and 6, 12, 24, 48, 96 (that one is a GP)",
     (_AP, _SEQ), classify_sequences,
     [("Natural numbers 1, 2, 3, 4, 5, 6", [1, 2, 3, 4, 5, 6]), ("Odd numbers 1, 3, 5, 7, 9, 11", [1, 3, 5, 7, 9, 11]),
      ("Triangular numbers 1, 3, 6, 10, 15, 21", [1, 3, 6, 10, 15, 21]), ("Square numbers 1, 4, 9, 16, 25, 36", [1, 4, 9, 16, 25, 36]),
      ("1, 4, 7, 10, 13", [1, 4, 7, 10, 13]), ("1, 1/2, 1/3, 1/4", [1, R(1, 2), R(1, 3), R(1, 4)]),
      ("-7, -3, 1, 5, 9", [-7, -3, 1, 5, 9]), ("6, 12, 24, 48, 96", [6, 12, 24, 48, 96]),
      ("Primes 2, 3, 5, 7, 11, 13, 17, 19, 23, 29", [2, 3, 5, 7, 11, 13, 17, 19, 23, 29]),
      ("Virahanka-Fibonacci 1, 2, 3, 5, 8, 13, 21, 34", [1, 2, 3, 5, 8, 13, 21, 34])])
_c98("C9-8 Ex p.182(i)", "Verify that 2, 5, 8, 11, ... is an AP, write its nth term, and say what you see when the pairs (n, term) are plotted.",
     "AP with a = 2, d = 3; t_n = 3n - 1; the points (1, 2), (2, 5), (3, 8), (4, 11) lie on the straight line y = 3x - 1", (_AP,),
     ap_solve, terms=[2, 5, 8, 11], asks=[("nth",), ("points", 4)])
_c98("C9-8 Ex p.182(ii)", "Verify that -5, -1, 3, 7, ... is an AP, write its nth term, and say what you see when the pairs (n, term) are plotted.",
     "AP with a = -5, d = 4; t_n = 4n - 9; the points (1, -5), (2, -1), (3, 3), (4, 7) lie on the straight line y = 4x - 9", (_AP,),
     ap_solve, terms=[-5, -1, 3, 7], asks=[("nth",), ("points", 4)])
_c98("C9-8 Ex p.182(iii)", "Using t_n = a + (n - 1) x d, find the nth term of the AP 1/2, 5/2, 9/2, 13/2, ....",
     "t_n = 2n - 3/2", (_AP,), ap_solve, terms=[R(1, 2), R(5, 2), R(9, 2), R(13, 2)], asks=[("nth",)], frac=True)
_c98("C9-8 Ex p.182(iv)", "Using t_n = a + (n - 1) x d, find the nth term of the AP 1.5, 3.5, 5.5, 7.5, ....",
     "t_n = 2n - 0.5", (_AP,), ap_solve, terms=[1.5, 3.5, 5.5, 7.5], asks=[("nth",)])
_c98("C9-8 Ex p.183(i)", "Find the recursive rule for the AP 2, 5, 8, 11, ....",
     "t_1 = 2, t_n = t_(n-1) + 3 for n >= 2", (_AP, _REC), ap_solve, terms=[2, 5, 8, 11], asks=[("recursive",)])
_c98("C9-8 Ex p.183(ii)", "Find the recursive rule for the AP -5, -1, 3, 7, ....",
     "t_1 = -5, t_n = t_(n-1) + 4 for n >= 2", (_AP, _REC), ap_solve, terms=[-5, -1, 3, 7], asks=[("recursive",)])
_c98("C9-8 Ex p.183(iii)", "Find the recursive rule for the AP 1/2, 5/2, 9/2, 13/2, ....",
     "t_1 = 1/2, t_n = t_(n-1) + 2 for n >= 2", (_AP, _REC), ap_solve, terms=[R(1, 2), R(5, 2), R(9, 2), R(13, 2)], asks=[("recursive",)], frac=True)
_c98("C9-8 Ex p.183(iv)", "Find the recursive rule for the AP 1.5, 3.5, 5.5, 7.5, ....",
     "t_1 = 1.5, t_n = t_(n-1) + 2 for n >= 2", (_AP, _REC), ap_solve, terms=[1.5, 3.5, 5.5, 7.5], asks=[("recursive",)])
_c98("C9-8 Eg5", "Example 5: a taxi charges a booking fee of Rs 200 plus Rs 40 per km. Write the fares after 1, 2, 3 km, the nth term, and the fare for 10 km.",
     "fares 240, 280, 320, ...; nth term 40n + 200 (that is 200 + 40n); 10 km costs Rs 600", (_AP, _WP8), taxi_fare)

# ---- 8.5 Sum of the first n natural numbers ----
_c98("C9-8 S8.5", "Find the sum of the first ten natural numbers without adding them all (write the sum forwards and backwards and add).",
     "55", (_SUMS,), natural_sums, [("sum", 10, True)])
_c98("C9-8 TR8.5(a)", "Think and Reflect: can the same approach find 1 + 2 + 3 + ... + 100?",
     "5050", (_SUMS,), natural_sums, [("sum", 100, True)])
_c98("C9-8 TR8.5(b)", "Think and Reflect: use the formula to find S20, S50 and S1000.",
     "S20 = 210, S50 = 1275, S1000 = 500500", (_SUMS,), natural_sums, [("sum", 20), ("sum", 50), ("sum", 1000)])
_c98("C9-8 S8.5 (25..58)", "Find 25 + 26 + 27 + ... + 58.",
     "1411", (_SUMS,), natural_sums, [("range", 25, 58)])
_c98("C9-8 TR8.5(c)", "Think and Reflect: find the 10th, 17th and 80th triangular numbers.",
     "55, 153, 3240", (_SUMS,), natural_sums, [("tri", 10), ("tri", 17), ("tri", 80)])

# ---- Exercise Set 8.2 ----
_c98("C9-8 Ex8.2-Q1", "Find the 10th and 26th terms of the AP 3, 8, 13, 18, ....",
     "48 and 128", (_AP,), ap_solve, terms=[3, 8, 13, 18], asks=[("term", 10), ("term", 26)])
_c98("C9-8 Ex8.2-Q2", "Which term of the AP 21, 18, 15, ... is -81? Also, is 0 a term of this AP? Give reasons.",
     "-81 is the 35th term; yes, 0 is the 8th term (n = 8 is a natural number)", (_AP,),
     ap_solve, terms=[21, 18, 15], asks=[("position", -81), ("position", 0)])
_c98("C9-8 Ex8.2-Q3", "Find the nth term of the AP 11, 8, 5, 2, ... and write its recursive rule.",
     "t_n = -3n + 14 (that is 14 - 3n); t_1 = 11, t_n = t_(n-1) - 3 for n >= 2", (_AP, _REC),
     ap_solve, terms=[11, 8, 5, 2], asks=[("nth",), ("recursive",)])
_c98("C9-8 Ex8.2-Q4", "An AP has 50 terms; the 3rd term is 12 and the last term is 106. Find the 29th term.",
     "a = 8, d = 2; the 29th term is 64", (_AP,), ap_solve, known={3: 12, 50: 106}, asks=[("term", 29)])
_c98("C9-8 Ex8.2-Q5", "How many 2-digit numbers are divisible by 3? What is the sum of all these 2-digit numbers?",
     "30 numbers (12, 15, ..., 99); their sum is 1665", (_AP, _SUMS), multiples_between, 3, 10, 99, "among the two-digit numbers", want_sum=True)
_c98("C9-8 Ex8.2-Q6", "Harish started at an annual salary of Rs 5,00,000 with an increment of Rs 20,000 each year. After how many years did his income reach Rs 7,00,000?",
     "10 years (700000 is the salary of the 11th year, after 10 increments)", (_AP, _WP8), salary_years)
_c98("C9-8 Ex8.2-Q7", "A child arranges marbles in rows: 1 in the first row, 2 in the second, 3 in the third, and so on up to 25 rows. How many marbles are used?",
     "325", (_SUMS, _WP8), natural_sums, [("sum", 25, True)], context="row k has k marbles, 25 rows")

# ---- 8.6 Geometric progressions ----
_c98("C9-8 Fig8.6", "Growing pattern of green squares 3, 6, 12, 24 (Fig. 8.6; the number doubles). Predict Stages 5 and 6, Stages 10, 11 and 12, Stage 20 and any stage n.",
     "stages 5 and 6: 48, 96; stages 10, 11, 12: 1536, 3072, 6144; stage 20: 1572864; stage n: 3 x 2^(n-1)", (_GP,),
     gp_solve, terms=[3, 6, 12, 24], asks=[("term", 5), ("term", 6), ("term", 10), ("term", 11), ("term", 12), ("term", 20), ("nth",)])
_c98("C9-8 Eg6", "Example 6: is 1, 2, 4, 8, 16, ... a geometric progression? If so, what is the common ratio?",
     "yes, a GP with common ratio 2", (_GP,), gp_solve, terms=[1, 2, 4, 8, 16], asks=[("nth",)])
_c98("C9-8 Eg7", "Example 7: is 1, 3, 9, 27, 81, ... a geometric progression? If so, what is the common ratio?",
     "yes, a GP with common ratio 3", (_GP,), gp_solve, terms=[1, 3, 9, 27, 81], asks=[("nth",)])
_c98("C9-8 Eg8", "Example 8: is 1, -1, 1, -1, 1, ... a geometric progression? If so, what is the common ratio?",
     "yes, a GP with common ratio -1", (_GP,), gp_solve, terms=[1, -1, 1, -1, 1], asks=[("nth",)])
_c98("C9-8 Eg9", "Example 9: is 5, 15/4, 45/16, 135/64, ... a GP? Find its nth term.",
     "yes, a = 5 and r = 3/4; t_n = 5 x (3/4)^(n-1)", (_GP,),
     gp_solve, terms=[5, R(15, 4), R(45, 16), R(135, 64)], asks=[("nth",)], frac=True)
_c98("C9-8 Ex p.188(i)", "Is 2, 10, 50, 250, ... a GP? Find its nth term.",
     "yes, r = 5; t_n = 2 x 5^(n-1)", (_GP,), gp_solve, terms=[2, 10, 50, 250], asks=[("nth",)])
_c98("C9-8 Ex p.188(ii)", "Is 4, 8/3, 16/9, 32/27, ... a GP? Find its nth term.",
     "yes, r = 2/3; t_n = 4 x (2/3)^(n-1)", (_GP,), gp_solve, terms=[4, R(8, 3), R(16, 9), R(32, 27)], asks=[("nth",)], frac=True)
_c98("C9-8 Ex p.188(iii)", "Is 3, -3/2, 3/4, -3/8, ... a GP? Find its nth term.",
     "yes, r = -1/2; t_n = 3 x (-1/2)^(n-1)", (_GP,), gp_solve, terms=[3, R(-3, 2), R(3, 4), R(-3, 8)], asks=[("nth",)], frac=True)
_c98("C9-8 Ex p.188(iv)", "Find a recursive rule for the formula t_n = 3 x 10^(n-1), which gives the GP 3, 30, 300, 3000, ....",
     "t_1 = 3, t_n = 10 x t_(n-1) for n >= 2", (_GP, _REC), gp_solve, a=3, r=10, asks=[("first", 4), ("recursive",)])

# ---- 8.6.1 Fractals: the Sierpinski triangle ----
_c98("C9-8 TR8.6.1(a)", "Sierpinski triangle (Fig. 8.7): how many black triangles are there in Stages 0 to 3?",
     "1, 3, 9, 27", (_FRA, _GP), fractal, "triangle", "stages")
_c98("C9-8 TR8.6.1(b)", "Sierpinski triangle: predict the number of black triangles at Stages 4 and 5.",
     "81 and 243", (_FRA, _GP), fractal, "triangle", "predict")
_c98("C9-8 TR8.6.1(c)", "Sierpinski triangle: find a rule for the number of black triangles at the nth stage.",
     "t_n = 3^n; recursive t_0 = 1, t_n = 3 x t_(n-1) for n >= 1 (the book writes t_1 = 1; stages count from 0 here)", (_FRA, _GP), fractal, "triangle", "rule")
_c98("C9-8 TR8.6.1(d)", "Sierpinski triangle with area 1 square unit at Stage 0: find the black area at Stages 1 to 5, a rule for Stage n, and what happens as n grows.",
     "3/4, 9/16, 27/64, 81/256, 243/1024; s_n = (3/4)^n; s_0 = 1, s_n = 3/4 x s_(n-1); the area shrinks towards 0", (_FRA, _GP), fractal, "triangle", "area")

# ---- Example 10: bouncing ball ----
_BALL_NOTE = ("the book rounds the 5th height to 5.695 and carries that rounding on, so its 6th and 7th values (4.27125, 3.2034375) differ "
              "slightly from the exact ones; Fig. 8.11 also labels the 4th bounce 7.9 ft instead of 7.59375 ft")
_c98("C9-8 Eg10(a)", "Example 10: a ball is dropped from 24 feet and each time bounces to 3/4 of its previous height. Write the heights in five successive bounces.",
     "18, 13.5, 10.125, 7.59375 and 5.6953125 feet (a GP with a = 18, r = 3/4)", (_GP, _WP8),
     bouncing_ball, 24, R(3, 4), "feet", [("heights", 5)])
_c98("C9-8 Eg10(b)", "Example 10: how many bounces are needed for the ball to remain below 1/6 of the original height?",
     "7 bounces (the 6th bounce still gives more than 4 feet, the 7th is below)", (_GP, _WP8),
     bouncing_ball, 24, R(3, 4), "feet", [("below", R(1, 6))], note=_BALL_NOTE)
_c98("C9-8 Fig8.9", "Plot the points (n, term) of the GP 3, 6, 12, 24, 48 (Fig. 8.9). Do they lie on a straight line?",
     "no: the slopes between neighbouring points are 3, 6, 12, 24, which are not equal", (_GP,),
     gp_solve, terms=[3, 6, 12, 24, 48], asks=[("collinear", 5)])

# ---- Exercise Set 8.3 ----
_c98("C9-8 Ex8.3-Q1", "Find the 12th term of a GP with common ratio 2 whose 8th term is 192.",
     "a = 1.5; the 12th term is 3072", (_GP,), gp_solve, known={8: 192}, r=2, asks=[("term", 12)])
_c98("C9-8 Ex8.3-Q2", "Find the 10th and nth terms of the GP 5, 25, 125, ....",
     "t_10 = 9765625; t_n = 5 x 5^(n-1) = 5^n", (_GP,), gp_solve, terms=[5, 25, 125], asks=[("term", 10), ("nth",)])
_c98("C9-8 Ex8.3-Q3*", "A sequence is given by t1 = 2, t_(n+1) = 3t_n - 2 for n >= 1. Which term of the sequence is 730?",
     "the 7th term (2, 4, 10, 28, 82, 244, 730; closed form t_n = 3^(n-1) + 1)", (_REC,),
     recursive_terms, [2], "3*p1-2", 5, rule_text="t_1 = 2, t_(n+1) = 3 x t_n - 2 for n >= 1", find=730, closed="3^(n-1)+1", increasing=True)
_c98("C9-8 Ex8.3-Q4", "Which term of the GP 2, 6, 18, ... is 4374? Write the explicit and the recursive formula.",
     "the 8th term; t_n = 2 x 3^(n-1); t_1 = 2, t_n = 3 x t_(n-1) for n >= 2", (_GP, _REC),
     gp_solve, terms=[2, 6, 18], asks=[("position", 4374), ("nth",), ("recursive",)])
_c98("C9-8 Ex8.3-Q5(i)", "A ball is dropped from 80 m and bounces back to 60% of the height from which it fell each time. What height does it reach after the 5th bounce?",
     "6.2208 m", (_GP, _WP8), bouncing_ball, 80, R(3, 5), "m", [("height_after", 5)])
_c98("C9-8 Ex8.3-Q5(ii)", "Same ball (80 m, 60%): what is the total vertical distance travelled by the time it hits the ground for the 6th time?",
     "301.3376 m (the first fall counts as the 1st hit)", (_GP, _WP8), bouncing_ball, 80, R(3, 5), "m", [("distance", 6)])
_c98("C9-8 Ex8.3-Q6", "Which term of the sequence 2, 2 sqrt(2), 4, ... is 128?",
     "the 13th term (common ratio sqrt(2))", (_GP,), gp_solve, terms=[2, 2 * sp.sqrt(2), 4], asks=[("position", 128)])
_c98("C9-8 Ex8.3-Q7(i)", "Sierpinski square carpet (Fig. 8.12): how many red squares are there in Stages 0 to 3?",
     "1, 8, 64, 512", (_FRA, _GP), fractal, "carpet", "stages")
_c98("C9-8 Ex8.3-Q7(ii)", "Sierpinski square carpet: predict the number of red squares in Stages 4 and 5.",
     "4096 and 32768", (_FRA, _GP), fractal, "carpet", "predict")
_c98("C9-8 Ex8.3-Q7(iii)", "Sierpinski square carpet: find a rule for the number of red squares at the nth stage, explicit and recursive.",
     "t_n = 8^n; t_0 = 1, t_n = 8 x t_(n-1) for n >= 1", (_FRA, _GP), fractal, "carpet", "rule")
_c98("C9-8 Ex8.3-Q7(iv)", "Sierpinski square carpet with area 1 square unit at Stage 0: find the red area at Stages 1 to 5, the explicit and recursive formula, and what happens as n grows.",
     "8/9, 64/81, 512/729, 4096/6561, 32768/59049; s_n = (8/9)^n; s_0 = 1, s_n = 8/9 x s_(n-1); the area shrinks towards 0", (_FRA, _GP), fractal, "carpet", "area")

# ---- End-of-chapter exercises ----
_c98("C9-8 End-Q1", "Find the 31st term of an AP whose 11th term is 38 and 16th term is 73.",
     "a = -32, d = 7; the 31st term is 178", (_AP,), ap_solve, known={11: 38, 16: 73}, asks=[("term", 31)])
_c98("C9-8 End-Q2", "Determine the AP whose third term is 16 and whose 7th term exceeds the 5th term by 12.",
     "a = 4, d = 6: the AP is 4, 10, 16, 22, 28, ...", (_AP,),
     ap_solve, eqs=["a+2*d=16", "(a+6*d)-(a+4*d)=12"], asks=[("first", 5)])
_c98("C9-8 End-Q3*", "How many three-digit numbers are divisible by 7?",
     "128 (105, 112, ..., 994)", (_AP,), multiples_between, 7, 100, 999, "among the three-digit numbers")
_c98("C9-8 End-Q4*", "How many multiples of 4 lie between 10 and 250?",
     "60 (12, 16, ..., 248)", (_AP,), multiples_between, 4, 10, 250, "between 10 and 250")
_c98("C9-8 End-Q5*", "Find a GP for which the sum of the first two terms is -4 and the fifth term is 4 times the third term.",
     "r = 2: -4/3, -8/3, -16/3, ...; r = -2: 4, -8, 16, -32, ...", (_GP,), gp_two_sum_t5)
_c98("C9-8 End-Q6*", "Find all possible ways of expressing 100 as the sum of consecutive natural numbers.",
     "9 + 10 + 11 + 12 + 13 + 14 + 15 + 16 = 100 and 18 + 19 + 20 + 21 + 22 = 100 (the single number 100 is not counted)", (_SUMS,), consecutive_sums, 100)
_c98("C9-8 End-Q7*", "The number of bacteria in a culture doubles every hour; there were 30 originally. How many are present at the end of the 2nd hour, 4th hour and nth hour?",
     "120, 480 and 30 x 2^n", (_GP, _WP8), bacteria)
_c98("C9-8 End-Q8*", "The sum of the 4th and 8th terms of an AP is 24 and the sum of the 6th and 10th terms is 44. Find the first three terms.",
     "a = -13, d = 5: the first three terms are -13, -8, -3", (_AP,),
     ap_solve, eqs=["(a+3*d)+(a+7*d)=24", "(a+5*d)+(a+9*d)=44"], asks=[("first", 3)])
_c98("C9-8 End-Q9*", "Find the smallest value of n such that the sum of the first n natural numbers is greater than 1,000.",
     "45", (_SUMS,), smallest_n_sum_exceeds, 1000)
_c98("C9-8 End-Q10*", "Which term of the GP 2, 8, 32, ... is 131072? Write the explicit and the recursive formula.",
     "the 9th term; t_n = 2 x 4^(n-1); t_1 = 2, t_n = 4 x t_(n-1) for n >= 2", (_GP, _REC),
     gp_solve, terms=[2, 8, 32], asks=[("position", 131072), ("nth",), ("recursive",)])
_c98("C9-8 End-Q11*", "The sum of the first three terms of a GP is 13/12 and their product is -1. Find the common ratio and the terms.",
     "r = -3/4: the terms are 4/3, -1, 3/4; or r = -4/3: the terms are 3/4, -1, 4/3", (_GP,), gp_sum_product)
_c98("C9-8 End-Q12*", "If the 4th, 10th and 16th terms of a GP are x, y and z, prove that x, y, z are in GP.",
     "y/x = z/y = r^6, so x, y, z are in GP with common ratio r^6", (_GP,), gp_proof_4_10_16)
_c98("C9-8 End-Q13*", "The sum of the first three terms of a GP is 26 and the sum of their squares is 364. Find the terms.",
     "2, 6, 18 (r = 3) or 18, 6, 2 (r = 1/3)", (_GP,), gp_sum_and_squares)
_c98("C9-8 End-Q14*", "P1 = 1, P2 = 2 and for n > 2, P_n = P1 + P2 + ... + P_(n-1) + 1. Find P1 to P8. Is there a simpler recursive formula? An explicit formula?",
     "1, 2, 4, 8, 16, 32, 64, 128; P_n = 2 x P_(n-1) for n >= 3; P_n = 2^(n-1)", (_REC, _GP), P_sequence)
_c98("C9-8 End-Q15*", "W1 = 1, W2 = 2 and for n > 2, W_n = W1 + W2 + ... + W_(n-2) + 2. Find W1 to W8. Do you recognise this sequence?",
     "1, 2, 3, 5, 8, 13, 21, 34: the Virahanka-Fibonacci sequence", (_REC,), W_sequence)


# ========================================================================================
# Class 9, Part II, Chapter 13: Two Variables, One Line (Ganita Manjari)
# Solvers.  Equations are typed the way the book prints them: "7x - 15y = 2", "x/2 - 4 = 3y/2".
# Numbers: _fr prints fractions (1/2), _dn prints decimals when they are exact (0.5).
# ========================================================================================
def _ix(t):
    """'7x - 15y' -> '7*x - 15*y' so that the file's parser P can read it (digit before a letter or bracket)."""
    t = str(t).replace("^", "**").replace("−", "-")
    t = _re.sub(r"(\d+)\.(\d+)", lambda m: f"({int(m.group(1) + m.group(2))}/{10 ** len(m.group(2))})", t)
    t = _re.sub(r"(\d)\s*([A-Za-z(])", r"\1*\2", t)
    t = _re.sub(r"\)\s*([A-Za-z0-9(])", r")*\1", t)
    return t


def _pp(text):
    """Parse typed text; every identifier is a Symbol except sqrt."""
    text = _ix(text)
    names = set(_re.findall(r"[A-Za-z_]\w*", text)) - {"sqrt"}
    return parse_expr(text, local_dict={**{n: sp.Symbol(n) for n in names}, "sqrt": sp.sqrt}, transformations=_TR)


def _lt(items, fmt=None, show_zero=False):
    """[(3, 'x'), (-2, 'y'), (5, '')] -> '3x - 2y + 5'.  A variable '' means a plain number."""
    fmt = fmt or _fr
    out = ""
    for c, v in items:
        c = sp.nsimplify(c)
        if c == 0 and not show_zero:
            continue
        mag = abs(c)
        piece = fmt(mag) if v == "" else ("0" + v if c == 0 else _cv(mag, v, fmt))
        out += (("-" if c < 0 else "") + piece) if not out else ((" - " if c < 0 else " + ") + piece)
    return out or "0"


def _abc(lhs, rhs=None, xv="x", yv="y"):
    """(a, b, c) of a x + b y + c = 0 for 'lhs = rhs' (one string) or lhs and rhs (strings or sympy expressions)."""
    if rhs is None and isinstance(lhs, str) and "=" in lhs:
        lhs, rhs = lhs.split("=")
    pr = lambda v: _pp(v) if isinstance(v, str) else sp.sympify(v)
    x, y = sp.Symbol(xv), sp.Symbol(yv)
    e = sp.expand(pr(lhs) - pr(rhs))
    a, b, c = e.coeff(x, 1), e.coeff(y, 1), e.subs({x: 0, y: 0})
    assert sp.expand(e - (a * x + b * y + c)) == 0, "not a linear equation in two variables"
    assert not (a == 0 and b == 0), "a and b are both zero"
    return sp.nsimplify(a), sp.nsimplify(b), sp.nsimplify(c)


def _eqk(a, b, k, xv="x", yv="y", fmt=None):
    fmt = fmt or _fr
    return f"{_lt([(a, xv), (b, yv)], fmt)} = {fmt(k)}"


def _bkf(x, fmt):
    s = fmt(sp.nsimplify(x))
    return f"({s})" if (s.startswith("-") or "/" in s) else s


def _prod(c, val, fmt):
    """c times val as it is written: 3 x 40, 40, 3 x (-8)."""
    c = sp.nsimplify(c)
    if c == 1:
        return _bkf(val, fmt)
    return f"{_bkf(c, fmt)} x {_bkf(val, fmt)}"


def _solve_line(var, num, den, fmt):
    """'x = -16 / 2 = -8', 'd = 80/3', 'y = -19 / (-29) = 19/29'; no division by 1."""
    num, den = sp.nsimplify(num), sp.nsimplify(den)
    res = num / den
    if den == 1:
        return f"{var} = {fmt(num)}"
    if num.is_Integer and den.is_Integer and den > 0 and not res.is_Integer:
        return f"{var} = {fmt(res)}"
    top = fmt(num)
    top = f"({top})" if "/" in top else top
    return f"{var} = {top} / {_bkf(den, fmt)} = {fmt(res)}"


def _expr_k_minus(k, a, u, b, var, fmt):
    """y = (k - a x u) / b as written, with no double minus: y = (7 + 5 x 1) / 3."""
    top = fmt(k)
    if a != 0:
        top += (" - " if a > 0 else " + ") + _prod(abs(a), u, fmt)
    top = f"({top})"
    return f"{var} = {top}" + ("" if b == 1 else f" / {_bkf(b, fmt)}")


def _sub2(a, b, x0, y0, fmt=None):
    """a x + b y with the numbers put in:  3 x 1 + 2 x (9/2)  (the book writes 3 x 1 + 2 x 3)."""
    fmt = fmt or _fr
    return f"{_bkf(a, fmt)} x {_bkf(x0, fmt)} + {_bkf(b, fmt)} x {_bkf(y0, fmt)}"


def _pt(x, y, fmt=None):
    fmt = fmt or _fr
    return f"({fmt(sp.nsimplify(x))}, {fmt(sp.nsimplify(y))})"


def _quadrant(x, y):
    x, y = sp.nsimplify(x), sp.nsimplify(y)
    if x == 0 and y == 0:
        return "the origin"
    if x == 0:
        return "on the y-axis"
    if y == 0:
        return "on the x-axis"
    return {(1, 1): "Quadrant I", (-1, 1): "Quadrant II", (-1, -1): "Quadrant III", (1, -1): "Quadrant IV"}[(int(sp.sign(x)), int(sp.sign(y)))]


def _fill2(template, vals, fmt=None):
    """A rule with its names replaced by numbers: '(x + 6)*(y - 6)' -> '(24 + 6) x (30 - 6)'.
    Works with names x and y too (the multiplication sign is written ' x ')."""
    fmt = fmt or _fr
    t = _ix(template).replace(" ", "")
    names = sorted(vals, key=len, reverse=True)
    pat = "(" + "|".join(_re.escape(n) for n in names) + ")"
    parts = _re.split(rf"(?<![A-Za-z]){pat}(?![A-Za-z])", t)
    out = ""
    for i, part in enumerate(parts):
        if i % 2 == 1:
            v = sp.nsimplify(vals[part])
            s_ = fmt(v)
            prev = out.rstrip()[-1:] if out.strip() else ""
            nxt = parts[i + 1][:1] if i + 1 < len(parts) else ""
            need = (s_.startswith("-") and prev in ("+", "-", "x", "/")) or ("/" in s_ and (prev == "x" or nxt in ("*", "^")))
            out += f"({s_})" if need else s_
        else:
            for ch in part:
                if ch == "*":
                    out += " x "
                elif ch in "+-":
                    prev = out.rstrip()[-1:] if out.strip() else ""
                    out += f" {ch} " if (prev and (prev.isalnum() or prev == ")")) else ch
                else:
                    out += ch
    return out


def _lin_at(p, q, var, val, fmt):
    """q + p x val as it is written when the value is put in: 3 - 2 x (19/29)."""
    items = []
    if q != 0 or p == 0:
        items.append((q, fmt(abs(q))))
    if p != 0:
        items.append((p, _prod(abs(p), val, fmt) if abs(p) != 1 else _bkf(val, fmt)))
    out = ""
    for i, (c, t) in enumerate(items):
        out += (("-" if c < 0 else "") + t) if i == 0 else ((" - " if c < 0 else " + ") + t)
    return out


# ---- 13.1 standard form -------------------------------------------------------------------
def standard_form(equation, fmt=None, shown=None, rhs=None, xv="x", yv="y", note=True):
    """Write an equation as ax + by + c = 0 and read off a, b, c."""
    fmt = fmt or _dn
    a, b, c = _abc(equation, rhs, xv, yv)
    text = shown or (equation if isinstance(equation, str) else str(equation))
    full = f"{_lt([(a, xv), (b, yv), (c, '')], fmt, show_zero=True)} = 0"
    steps = [("Equation", text),
             ("Bring every term to the left side, so the right side is 0", f"(left side) - (right side) = 0"),
             ("In the form ax + by + c = 0 (a missing term has coefficient 0)", full),
             ("Read off the coefficients and the constant term", f"a = {fmt(a)}, b = {fmt(b)}, c = {fmt(c)}")]
    steps[1] = ("Bring every term to the left side, so the right side is 0",
                f"{_lt([(a, xv), (b, yv), (c, '')], fmt)} = 0")
    if a == 0:
        steps.append(("Note", f"there is no {xv} term, so a = 0"))
    if b == 0:
        steps.append(("Note", f"there is no {yv} term, so b = 0"))
    if note:
        steps.append(("Note (not in the book)", "multiplying all of a, b, c by one non-zero number gives the same line, so this form is not unique"))
    return steps


def equation_from_coeffs(a, b, c):
    """Ex13.1-Q1: write an equation with the given a, b, c."""
    a, b, c = sp.nsimplify(a), sp.nsimplify(b), sp.nsimplify(c)
    steps = [("Standard form", "ax + by + c = 0"),
             (f"Put a = {_fr(a)}, b = {_fr(b)}, c = {_fr(c)}", f"{_lt([(a, 'x'), (b, 'y'), (c, '')], _fr, show_zero=True)} = 0")]
    ls = sp.ilcm(*[sp.nsimplify(v).q for v in (a, b, c)])
    A, B, C = a * ls, b * ls, c * ls
    steps.append(("Drop the term with coefficient 0", f"{_lt([(a, 'x'), (c, '')], _fr)} = 0"))
    steps.append((f"Multiply by {ls} to clear the fraction (same line)", f"{_lt([(A, 'x'), (C, '')], _fr)} = 0"))
    x0 = -c / a
    assert A * x0 + C == 0
    steps.append(("It is a linear equation in two variables (a and b are not both zero); every solution has x = 1/15 and any y",
                  f"for example {_pt(x0, 0)} and {_pt(x0, 7)}"))
    for yy in (0, 7):
        assert a * x0 + b * yy + c == 0
    return steps


# ---- 13.1 Ex Q3: is a representation correct? --------------------------------------------
def check_models(story, models, trials, fmt=None):
    """models: [(who, 'p = 2t')]; trials: [(description, {'t': 20, 'p': 10})] taken from the story itself."""
    fmt = fmt or _fr
    steps = [("Situation", story)]
    ok = {w: True for w, _ in models}
    for desc, vals in trials:
        steps.append(("A case that fits the story", desc))
        for who, eq in models:
            l, r = eq.split("=")
            lv = _pp((l)).subs({sp.Symbol(k): sp.nsimplify(v) for k, v in vals.items()})
            rv = _pp((r)).subs({sp.Symbol(k): sp.nsimplify(v) for k, v in vals.items()})
            holds = lv == rv
            ok[who] &= bool(holds)
            steps.append((f"{who}: {eq}", f"{_fill2(l, vals, fmt)} = {fmt(lv)} and {_fill2(r, vals, fmt)} = {fmt(rv)}: {'true' if holds else 'false'}"))
    for who, eq in models:
        steps.append((f"{who}'s equation {eq}", "correct for every case" if ok[who] else "fails for a case that fits the story, so it is not correct"))
    return steps


# ---- 13.2 solutions ------------------------------------------------------------------------
def check_pairs(equation, pairs, more_x=(), fmt=None, xv="x", yv="y"):
    """Is each ordered pair a solution?  (Substitute and compare.)  more_x: x values for which a further solution is found."""
    fmt = fmt or _fr
    a, b, c = _abc(equation, None, xv, yv)
    k = -c
    steps = [("Equation", equation), ("Compare a x + b y with the right side", f"{_eqk(a, b, k, xv, yv, fmt)}")]
    for (x0, y0) in pairs:
        x0, y0 = sp.nsimplify(x0), sp.nsimplify(y0)
        v = a * x0 + b * y0
        res = "yes, it is a solution" if v == k else f"no, {fmt(v)} is not {fmt(k)}"
        steps.append((f"Is {_pt(x0, y0, fmt)} a solution?", f"{_sub2(a, b, x0, y0, fmt)} = {fmt(v)}: {res}"))
    for u in more_x:
        u = sp.nsimplify(u)
        v = (k - a * u) / b
        assert a * u + b * v == k
        steps.append((f"Another solution: take {xv} = {fmt(u)}", f"{_expr_k_minus(k, a, u, b, yv, fmt)} = {fmt(v)}, so {_pt(u, v, fmt)}"))
    return steps


def solutions_table(equation, picks, fmt=None, xv="x", yv="y", draw=False, extra_check=True):
    """Solutions found by choosing values: picks = [('x', 0), ('y', 0), ('x', 1)].  Every pair is checked in the equation."""
    fmt = fmt or _fr
    a, b, c = _abc(equation, None, xv, yv)
    k = -c
    steps = [("Equation", equation)]
    pts = []
    for var, val in picks:
        val = sp.nsimplify(val)
        if var == xv:
            assert b != 0
            rem = k - a * val
            other = rem / b
            steps.append((f"Put {xv} = {fmt(val)}", (f"{yv} = {fmt(other)}" if b == 1 else f"{_lt([(b, yv)], fmt)} = {fmt(rem)}, so {yv} = {fmt(other)}")))
            pts.append((val, other))
        else:
            assert a != 0
            rem = k - b * val
            other = rem / a
            steps.append((f"Put {yv} = {fmt(val)}", (f"{xv} = {fmt(other)}" if a == 1 else f"{_lt([(a, xv)], fmt)} = {fmt(rem)}, so {xv} = {fmt(other)}")))
            pts.append((other, val))
    steps.append(("Solutions as ordered pairs", ", ".join(_pt(p, q, fmt) for p, q in pts)))
    if extra_check:
        for (p, q) in pts:
            assert a * p + b * q == k
        steps.append(("Check each pair in the equation", "; ".join(f"{_sub2(a, b, p, q, fmt)} = {fmt(a * p + b * q)}" for p, q in pts)))
    if draw and b != 0:
        plot_lines([_ix(equation)], title=equation, xlim=(-8, 8), points=pts)
    return steps


def solutions_in_quadrants(equation, xs, fmt=None, xv="x", yv="y"):
    """Ex13.2-Q4: solutions that lie in different quadrants, with the quadrant named."""
    fmt = fmt or _fr
    a, b, c = _abc(equation, None, xv, yv)
    k = -c
    steps = [("Equation", equation)]
    quads = []
    for u in xs:
        u = sp.nsimplify(u)
        v = (k - a * u) / b
        assert a * u + b * v == k
        q = _quadrant(u, v)
        quads.append(q)
        steps.append((f"Put {xv} = {fmt(u)}", f"{_expr_k_minus(k, a, u, b, yv, fmt)} = {fmt(v)}, so {_pt(u, v, fmt)} lies in {q}"))
    assert len(set(quads)) == len(quads), "the chosen points must lie in different quadrants"
    seen = set()
    for i in range(-60, 61):
        u = sp.Rational(i, 2)
        v = (k - a * u) / b
        if u != 0 and v != 0:
            seen.add(_quadrant(u, v))
    steps.append(("The line passes through these quadrants (sampled by me, not in the book)", ", ".join(sorted(seen))))
    assert set(quads) <= seen
    steps.append(("Verify on graph paper", "plot_lines can draw it: the two points and the line through them"))
    return steps


def unknown_constants(equations, point, unknowns, fmt=None):
    """Example 4 / Ex13.2-Q3: equations with an unknown constant and a known solution (x0, y0).
    Write {x} and {y} where the variables are, e.g. '3a{x} + 4{y} = -2'; unknowns lists the unknown name for each equation."""
    fmt = fmt or _fr
    x0, y0 = sp.nsimplify(point[0]), sp.nsimplify(point[1])
    steps = [("Given", f"{_pt(x0, y0, fmt)} is a solution of both equations, so x = {fmt(x0)} and y = {fmt(y0)}")]
    found = {}

    def put(t):
        def rep(m):
            v = x0 if m.group(2) == "x" else y0
            pre = m.group(1)
            return pre + (f"({fmt(v)})" if pre and (pre[-1].isalnum() or pre[-1] == ")") else _bkf(v, fmt))
        return _re.sub(r"(.?)\{([xy])\}", rep, t)

    for text, u in zip(equations, unknowns):
        expr_t = _re.sub(r"(?<=[\w)])\{([xy])\}", r"*\1", text)
        expr_t = _re.sub(r"\{([xy])\}", r"\1", expr_t)
        lhs, rhs = expr_t.split("=")
        L = _pp((lhs))
        Rv = _pp((rhs))
        xs_, ys_, us = sp.Symbol("x"), sp.Symbol("y"), sp.Symbol(u)
        Ls = sp.expand(L.subs({xs_: x0, ys_: y0}))
        p, q = Ls.coeff(us, 1), Ls.subs(us, 0)
        assert sp.expand(Ls - (p * us + q)) == 0 and p != 0
        r = Rv.subs({xs_: x0, ys_: y0})
        shown = text.replace("=", " = ", 1) if " = " not in text else text
        steps.append((f"Put x = {fmt(x0)}, y = {fmt(y0)} in {_re.sub(r'[{}]', '', text)}", f"{put(shown)}"))
        steps.append(("Simplify", f"{_lt([(p, u), (q, '')], fmt)} = {fmt(r)}"))
        steps.append((f"Move the number across", f"{_lt([(p, u)], fmt)} = {fmt(r - q)}"))
        val = (r - q) / p
        steps.append((f"Divide by {fmt(p)}", f"{u} = {fmt(val)}"))
        found[u] = val
        assert (Ls - r).subs(us, val) == 0
    steps.append(("Check: the point satisfies both equations", "; ".join(
        f"{_re.sub(r'[{}]', '', t)} with " + ", ".join(f"{k} = {fmt(v)}" for k, v in found.items() if k in t) for t in equations)))
    return steps


def true_false(part):
    """Ex13.2-Q6: each statement is decided by a worked example or counter-example."""
    steps = []
    if part == "i":
        steps += [("Statement", "A linear equation in two variables has only one solution"),
                  ("Take 2x + 3y = 7 and two different pairs", f"(2, 1): {_sub2(2, 3, 2, 1)} = 7 and (-1, 3): {_sub2(2, 3, -1, 3)} = 7")]
        assert 2 * 2 + 3 * 1 == 7 and 2 * -1 + 3 * 3 == 7
        steps.append(("Two different solutions, so the statement is False", "indeed every choice of x gives a solution, so there are infinitely many"))
    elif part == "ii":
        steps += [("Statement", "The graph of a linear equation in two variables always passes through the origin"),
                  ("Take x + y = 1 and test (0, 0)", f"{_sub2(1, 1, 0, 0)} = 0, not 1, so (0, 0) is not on the line"),
                  ("So the statement is False", "the line passes through the origin only when c = 0 in ax + by + c = 0")]
    elif part == "iii":
        steps += [("Statement", "A linear equation in two variables can never have rational solutions"),
                  ("Take x + y = 1 and the pair (1/2, 1/2)", f"{_sub2(1, 1, R(1, 2), R(1, 2))} = 1, and 1/2 is a rational number"),
                  ("So the statement is False", "even whole-number pairs such as (0, 1) are rational; for rational x the value of y is rational as well")]
    elif part == "iv":
        steps += [("Statement", "x = 3 is a valid linear equation in two variables"),
                  ("Write it as ax + by + c = 0", "1x + 0y - 3 = 0: a = 1, b = 0, c = -3"),
                  ("a and b are not both zero", "so it is a linear equation in two variables"),
                  ("Its solutions are (3, y) for any y", f"{_pt(3, 0)}, {_pt(3, 5)}, {_pt(3, -2)}"),
                  ("So the statement is True", "its graph is the vertical line x = 3")]
    elif part == "v":
        steps += [("Statement", "2x + 3y = 7 has infinitely many solutions"),
                  ("For every x we can solve for y", "y = (7 - 2x) / 3")]
        rows = []
        for u in range(-3, 4):
            v = R(7 - 2 * u, 3)
            assert 2 * u + 3 * v == 7
            rows.append(_pt(u, v))
        steps.append(("Seven different solutions from x = -3, ..., 3", ", ".join(rows)))
        xs_ = sp.Symbol("x")
        assert sp.simplify(2 * xs_ + 3 * ((7 - 2 * xs_) / 3) - 7) == 0
        steps.append(("Symbolic check: for every x, 2x + 3(7 - 2x)/3 = 7", "yes, so the statement is True"))
    elif part == "vi":
        steps += [("Statement", "The point (1, 2) is a solution of 2x + 3y = 7"),
                  ("Substitute", f"{_sub2(2, 3, 1, 2)} = {2 * 1 + 3 * 2}"),
                  ("Compare with 7", "8 is not 7, so (1, 2) is not a solution: False")]
        assert 2 * 1 + 3 * 2 == 8
    return steps


def same_solutions(e1, e2, k_text=None):
    """Ex13.2-Q7: two equations, one a non-zero multiple of the other, have the same solutions."""
    x, y = sp.symbols("x y")
    a1, b1, c1 = _abc(e1)
    a2, b2, c2 = _abc(e2)
    k = a2 / a1
    steps = [("Equations", f"{e1} and {e2}"),
             ("Compare the coefficients and the constants", f"{_fr(a2)}/{_fr(a1)} = {_fr(b2)}/{_fr(b1)} = {_fr(-c2)}/{_fr(-c1)} = {_fr(k)}"),
             ("So the second equation is the first one multiplied by", _fr(k))]
    assert (a2, b2, c2) == (k * a1, k * b1, k * c1) and k != 0
    steps.append(("Every solution of the first is a solution of the second", f"multiply both sides by {_fr(k)}"))
    steps.append(("Every solution of the second is a solution of the first", f"divide both sides by {_fr(k)} (allowed since it is not 0)"))
    ys1 = sp.solve(sp.Eq(a1 * x + b1 * y + c1, 0), y)[0]
    ys2 = sp.solve(sp.Eq(a2 * x + b2 * y + c2, 0), y)[0]
    assert sp.simplify(ys1 - ys2) == 0
    steps.append(("Solving each for y gives the same rule (my check, not in the book)", f"y = {S(sp.simplify(ys1))} for both"))
    for u in (-2, 0, 1, 3):
        v = ys1.subs(x, u)
        assert a1 * u + b1 * v + c1 == 0 and a2 * u + b2 * v + c2 == 0
    steps.append(("Four sample solutions fit both", ", ".join(_pt(u, ys1.subs(x, u)) for u in (-2, 0, 1, 3))))
    return steps


def same_solutions_general():
    """Ex13.2-Q7(ii): ax + by = c and kax + kby = kc, k not 0."""
    a, b, c, k, x, y = sp.symbols("a b c k x y")
    steps = [("Equations", "ax + by = c   (1)   and   kax + kby = kc   (2),  k not 0"),
             ("(2) is (1) multiplied by k", "k(ax + by) = kc, which is kax + kby = kc"),
             ("A solution of (1) is a solution of (2)", "if ax + by = c then multiplying both sides by k keeps them equal"),
             ("A solution of (2) is a solution of (1)", "divide both sides of (2) by k (possible since k is not 0)")]
    d = sp.expand((k * a * x + k * b * y - k * c) - k * (a * x + b * y - c))
    assert d == 0
    steps.append(("Algebra check: (kax + kby - kc) - k(ax + by - c)", f"{S(d)}"))
    # numeric spot check
    for vals in _rand_assignments([a, b, c, k, x], 8):
        yy = (vals[c] - vals[a] * vals[x]) / vals[b]
        assert vals[k] * vals[a] * vals[x] + vals[k] * vals[b] * yy == vals[k] * vals[c]
    steps.append(("Numeric spot check (8 random exact values of a, b, c, k, x)", "every solution of (1) also satisfied (2)"))
    return steps


def point_vs_line(eq, point, ask):
    """Ex13.2-Q5: C(2, 3) and the line 3x - 7y = 21 drawn through A(7, 0) and B(0, -3)."""
    a, b, c = _abc(eq)
    k = -c
    x0, y0 = sp.nsimplify(point[0]), sp.nsimplify(point[1])
    A = (k / a, 0)
    B = (0, k / b)
    steps = [("Equation of the line", eq),
             ("The line meets the axes at", f"A {_pt(*A)} and B {_pt(*B)}")]
    assert a * A[0] == k and b * B[1] == k
    v = a * x0 + b * y0
    on_line = (v == k)
    if ask == "lie":
        slope = (B[1] - A[1]) / (B[0] - A[0])
        yline = A[1] + slope * (x0 - A[0])
        steps.append(("Height of the line at x = 2 (from A and B, slope rise/run)", f"slope = ({_fr(B[1])} - {_fr(A[1])}) / ({_fr(B[0])} - {_fr(A[0])}) = {_fr(slope)}; y = {_fr(slope)} x ({_fr(x0)} - {_fr(A[0])}) = {_fr(yline)}"))
        steps.append((f"Compare with the y-value of C", f"the line has y = {_fr(yline)} at x = {_fr(x0)}, but C has y = {_fr(y0)}"))
        steps.append(("Does C lie on the line?", "no" if not on_line else "yes"))
        assert (yline == y0) == on_line
    elif ask == "satisfy":
        steps.append(("Substitute C in the equation", f"{_sub2(a, b, x0, y0)} = {_fr(v)}"))
        steps.append(("Compare with the right side", f"{_fr(v)} is not {_fr(k)}, so C does not satisfy the equation" if not on_line else "equal, so it satisfies it"))
    elif ask == "off":
        steps.append(("Points that do not lie on the line, tested in the equation", ""))
        for (p, q) in [(x0, y0), (7, 1), (0, 0), (4, -1)]:
            vv = a * p + b * q
            on = vv == k
            assert not on
            steps.append((f"{_pt(p, q)}", f"{_sub2(a, b, p, q)} = {_fr(vv)}, not {_fr(k)}"))
        steps.append(("Why: for a given x, only y = (3x - 21)/7 works", "any other y gives 3x - 7y different from 21"))
        xs_, ys_ = sp.symbols("x y")
        d = sp.simplify((a * xs_ + b * ys_) - k - (-b) * (((k - a * xs_) / b) - ys_))
        assert d == 0
        steps.append(("Answer", "no: a point satisfies the equation exactly when it lies on the line"))
    return steps


def origin_rule():
    """13.2 Think and Reflect: if c = 0 the line passes through the origin."""
    steps = [("Claim", "if c = 0 then ax + by + c = 0 passes through the origin"),
             ("Put x = 0, y = 0 in ax + by", f"a x 0 + b x 0 = 0, which equals -c = 0, so (0, 0) is always on the line")]
    for (a, b, text) in [(2, 3, "2x + 3y = 0 (Farhan)"), (5, 0, "5x = 0, i.e. x = 0, the y-axis (Toshi)"), (0, 7, "7y = 0, i.e. y = 0, the x-axis (Meena)")]:
        assert a * 0 + b * 0 == 0
        steps.append((f"Test {text}", f"{_sub2(a, b, 0, 0)} = 0, so (0, 0) is on it"))
    steps.append(("Counter-check, c not 0 (my check, not in the book)", f"x + y = 1 at (0, 0) gives {_sub2(1, 1, 0, 0)} = 0, not 1, so the origin is not on it"))
    steps.append(("Do the four friends agree?", "yes: whenever c = 0 the line passes through the origin, whatever a and b are"))
    return steps


# ---- 13.3 slope ----------------------------------------------------------------------------
def slope_points(points, use, also=(), fmt=None, source=None):
    """Slope = rise / run from two named points; reversed order and every other pair give the same slope."""
    fmt = fmt or _fr
    P_ = {k: (sp.nsimplify(v[0]), sp.nsimplify(v[1])) for k, v in points.items()}
    steps = [("Points" + (f" ({source})" if source else ""), ", ".join(f"{k} {_pt(*v, fmt)}" for k, v in P_.items()))]
    p, q = use
    (x1, y1), (x2, y2) = P_[p], P_[q]
    run, rise = x2 - x1, y2 - y1
    steps.append((f"Rise from {p} to {q}", f"{fmt(y2)} - {_bkf(y1, fmt)} = {fmt(rise)}"))
    steps.append((f"Run from {p} to {q}", f"{fmt(x2)} - {_bkf(x1, fmt)} = {fmt(run)}"))
    if run == 0:
        steps.append(("Slope = rise / run", "the run is 0, so the slope is undefined (a vertical line)"))
        return steps
    m = rise / run
    steps.append(("Slope = rise / run", f"{fmt(rise)} / {fmt(run)} = {fmt(m)}"))
    rev = (y1 - y2) / (x1 - x2)
    assert rev == m
    steps.append((f"Reverse the order, {q} to {p}", f"({fmt(y1)} - {_bkf(y2, fmt)}) / ({fmt(x1)} - {_bkf(x2, fmt)}) = {fmt(y1 - y2)} / {fmt(x1 - x2)} = {fmt(rev)}, the same"))
    names = list(P_)
    ms = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            (a1, b1), (a2, b2) = P_[names[i]], P_[names[j]]
            if a2 != a1:
                ms.append(((names[i], names[j]), (b2 - b1) / (a2 - a1)))
    if len(names) > 2:
        assert all(s == m for _, s in ms)
        steps.append(("Every pair of points gives the same slope", "; ".join(f"{n1}{n2}: {fmt(s)}" for (n1, n2), s in ms)))
    return steps


def slope_of_equation(equation, points=None, fmt=None, xv="x", yv="y"):
    """Slope m and y-intercept d from y = mx + d (or from ax + by + c = 0 with b not 0); vertical lines have no slope."""
    fmt = fmt or _fr
    a, b, c = _abc(equation, None, xv, yv)
    steps = [("Equation", equation)]
    if b == 0:
        steps += [("Standard form", f"{_lt([(a, xv), (c, '')], fmt)} = 0, so {xv} = {fmt(-c / a)}: {xv} is constant"),
                  ("Slope", "the line is vertical, the run is 0 and the slope is undefined"),
                  ("Check with two points of the line (my check)", f"{_pt(-c / a, 0, fmt)} and {_pt(-c / a, 1, fmt)} have run 0")]
        return steps
    m, d = -a / b, -c / b
    steps.append(("Solve for y", f"{yv} = {_lin(m, d, xv, fmt=fmt)}"))
    steps.append(("Compare with y = mx + d", f"slope m = {fmt(m)}, y-intercept d = {fmt(d)}"))
    if m == 0:
        steps.append(("Meaning", f"y stays {fmt(d)} whatever x is, so the line is horizontal"))
    else:
        steps.append(("Meaning", f"for every 1 unit increase in {xv}, {yv} changes by {fmt(m)}"
                      + (" (it goes up)" if m > 0 else " (it goes down)")))
    steps.append(("The line crosses the y-axis at", _pt(0, d, fmt)))
    p0, p1 = (0, d), (1, m + d)
    chk = (p1[1] - p0[1]) / (p1[0] - p0[0])
    assert chk == m
    steps.append(("Check from two points on the line, x = 0 and x = 1", f"{_pt(*p0, fmt)} and {_pt(*p1, fmt)}: ({fmt(p1[1])} - {_bkf(p0[1], fmt)}) / (1 - 0) = {fmt(chk)}"))
    if points:
        pts = {k: (sp.nsimplify(v[0]), sp.nsimplify(v[1])) for k, v in points.items()}
        for k, (u, v) in pts.items():
            assert a * u + b * v + c == 0
        steps.append(("The table points lie on the line", ", ".join(f"{k} {_pt(u, v, fmt)}" for k, (u, v) in pts.items())))
        names = list(pts)
        res = []
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                (u1, v1), (u2, v2) = pts[names[i]], pts[names[j]]
                s = (v2 - v1) / (u2 - u1)
                assert s == m
                res.append(f"{names[i]}{names[j]}: ({fmt(v2)} - {_bkf(v1, fmt)}) / ({fmt(u2)} - {_bkf(u1, fmt)}) = {fmt(s)}")
        steps.append(("Slope from each pair of the points", "; ".join(res)))
    return steps


def point_on_line_through(p1, p2, ask, value, fmt=None):
    """13.3 Think and Reflect: the point on line AB with a given x (or y)."""
    fmt = fmt or _fr
    (x1, y1), (x2, y2) = [(sp.nsimplify(p[0]), sp.nsimplify(p[1])) for p in (p1, p2)]
    m = (y2 - y1) / (x2 - x1)
    value = sp.nsimplify(value)
    steps = [("Slope of AB", f"({fmt(y2)} - {fmt(y1)}) / ({fmt(x2)} - {fmt(x1)}) = {fmt(m)}"),
             ("Equation through A", f"y - {fmt(y1)} = {fmt(m)}(x - {fmt(x1)})")]
    if ask == "x":
        y = y1 + m * (value - x1)
        steps.append((f"Put x = {fmt(value)}", f"y = {fmt(y1)} + {fmt(m)} x ({fmt(value)} - {fmt(x1)}) = {fmt(y)}"))
        pt = (value, y)
    else:
        x = x1 + (value - y1) / m
        steps.append((f"Put y = {fmt(value)}", f"{fmt(value)} - {fmt(y1)} = {fmt(m)}(x - {fmt(x1)}), so x = {fmt(x1)} + {fmt(value - y1)} / {_bkf(m, fmt)} = {fmt(x)}"))
        pt = (x, value)
    assert (pt[1] - y1) * (x2 - x1) == (y2 - y1) * (pt[0] - x1)
    steps.append(("Ordered pair", _pt(*pt, fmt)))
    steps.append(("Check: the slope from B to this point is the same", f"({fmt(pt[1])} - {fmt(y2)}) / ({fmt(pt[0])} - {fmt(x2)}) = {fmt((pt[1] - y2) / (pt[0] - x2))}"))
    assert (pt[1] - y2) / (pt[0] - x2) == m
    return steps


def rank_steepness(hills, fmt=None):
    """Ex13.3-Q1: hills given as (name, rise, run); steeper means greater rise over run."""
    fmt = fmt or _fr
    steps = []
    sl = {}
    for n, rise, run in hills:
        s = sp.Rational(rise).limit_denominator(10 ** 6) / sp.Rational(run).limit_denominator(10 ** 6)
        sl[n] = s
        steps.append((f"Hill {n}: rise {fmt(sp.nsimplify(rise))}, run {fmt(sp.nsimplify(run))}", f"slope = {fmt(sp.nsimplify(rise))} / {fmt(sp.nsimplify(run))} = {fmt(s)} = {float(s):.4f}"))
    order = sorted(sl, key=lambda n: sl[n])
    steps.append(("Order from least to greatest slope", ", ".join(order)))
    assert [sl[n] for n in order] == sorted(sl.values())
    steps.append(("Check with common denominators (my check)", "; ".join(f"{n}: {float(sl[n]):.4f}" for n in order)))
    return steps


def ramp_length(rise_per_run, height, unit="cm"):
    """Ex13.3-Q4: slope 1:12, total height 18 cm, find the horizontal length."""
    r, run = sp.nsimplify(rise_per_run[0]), sp.nsimplify(rise_per_run[1])
    m = r / run
    h = sp.nsimplify(height)
    length = h / m
    steps = [("Guideline slope", f"rise / run = {_fr(r)} / {_fr(run)} = {_fr(m)}"),
             ("Total rise", f"{_fr(h)} {unit}"),
             ("Slope = rise / length, so length = rise / slope", f"{_fr(h)} / ({_fr(m)}) = {_fr(length)} {unit}")]
    assert h / length == m
    steps.append(("Check: the slope of the ramp", f"{_fr(h)} / {_fr(length)} = {_fr(h / length)}"))
    steps.append(("In metres", f"{_dn(length)} cm = {_dn(length / 100)} m"))
    return steps


def slope_note_cases():
    """13.3 the four kinds of slope, one line for each case."""
    return for_each(slope_of_equation, ["y = 2x + 1", "y = -3x + 4", "y = 5", "x = 2"])


# ---- 13.5 pairs of linear equations ----------------------------------------------------------
def _pair_eqs(e1, e2, xv, yv):
    return _abc(e1, None, xv, yv), _abc(e2, None, xv, yv)


def _eq_at(a, b, xv, yv, k, fix, fmt):
    """The equation with one variable replaced by its value: 2x + 3 x 40 = 600."""
    var, val = fix
    terms = []
    for c, v in ((a, xv), (b, yv)):
        if c == 0:
            continue
        if v == var:
            terms.append((c, "#"))
        else:
            terms.append((c, v))
    out = ""
    for i, (c, v) in enumerate(terms):
        if v == "#":
            if abs(c) != 1:
                piece = _prod(abs(c), val, fmt)
            else:
                piece = fmt(val) if (i == 0 and c > 0) else _bkf(val, fmt)
        else:
            piece = _cv(abs(c), v, fmt)
        out += (("-" if c < 0 else "") + piece) if i == 0 else ((" - " if c < 0 else " + ") + piece)
    return f"{out} = {fmt(k)}"


def _back_value(a, b, k, solve_for, other_val, xv, yv, fmt):
    """value of the variable solve_for from a x + b y = k when the other variable is known; returns (text, value)."""
    c, co = (a, b) if solve_for == xv else (b, a)
    num = k - co * other_val
    val = num / c
    if co == 0:
        top = fmt(k)
    else:
        top = fmt(k) + (" - " if co > 0 else " + ") + _prod(abs(co), other_val, fmt)
    if co == 0:
        return _solve_line(solve_for, k, c, fmt), val
    if c == 1:
        txt = f"{solve_for} = {top} = {fmt(val)}"
    else:
        txt = f"{solve_for} = ({top}) / {_bkf(c, fmt)} = {fmt(val)}"
    return txt, val


def _elim_plan(a1, b1, a2, b2, var_first):
    """Multipliers (m1, m2) that make the coefficients of the chosen variable equal in size."""
    def mult(c1, c2):
        den = sp.ilcm(sp.nsimplify(c1).q, sp.nsimplify(c2).q)
        n1, n2 = int(sp.nsimplify(c1) * den), int(sp.nsimplify(c2) * den)
        g = sp.igcd(abs(n1), abs(n2))
        return sp.Integer(abs(n2) // g), sp.Integer(abs(n1) // g)
    return mult(a1, a2) if var_first else mult(b1, b2)


def _solve_pair_steps(e1, e2, method="elimination", eliminate=None, isolate=None, xv="x", yv="y", fmt=None, labels=("(1)", "(2)")):
    fmt = fmt or _fr
    (a1, b1, c1), (a2, b2, c2) = _pair_eqs(e1, e2, xv, yv)
    k1, k2 = -c1, -c2
    det = a1 * b2 - a2 * b1
    assert det != 0, "this pair has no unique solution"
    l1, l2 = labels
    steps = [("The pair of equations", f"{l1} {_eqk(a1, b1, k1, xv, yv, fmt)};  {l2} {_eqk(a2, b2, k2, xv, yv, fmt)}")]
    eqs = [(a1, b1, k1), (a2, b2, k2)]
    if method == "substitution":
        def usable(i_, var_):
            cf = eqs[i_][0] if var_ == xv else eqs[i_][1]
            cj_ = eqs[1 - i_][0] if var_ == xv else eqs[1 - i_][1]
            return cf != 0 and cj_ != 0
        if isolate:
            i, var = isolate[0] - 1, isolate[1]
        else:
            best = None
            for i_ in (0, 1):
                for var_ in (xv, yv):
                    if not usable(i_, var_):
                        continue
                    cf = eqs[i_][0] if var_ == xv else eqs[i_][1]
                    score = (0 if abs(cf) == 1 else 1, abs(cf))
                    if best is None or score < best[0]:
                        best = (score, i_, var_)
            _, i, var = best
        j = 1 - i
        other = yv if var == xv else xv
        a, b, k = eqs[i]
        cv, co = (a, b) if var == xv else (b, a)
        p, q = -co / cv, k / cv
        lab = (l1, l2)
        expr = _lin(p, q, other, const_first=True, fmt=fmt)
        steps.append((f"From {lab[i]} write {var} in terms of {other}", f"{var} = {expr}"))
        a_, b_, k_ = eqs[j]
        cj, coj = (a_, b_) if var == xv else (b_, a_)
        multi = (p != 0 and q != 0)
        terms = []
        for c_, v_ in ((a_, xv), (b_, yv)):
            if c_ == 0:
                continue
            if v_ == var:
                if multi:
                    pre = "" if abs(c_) == 1 else (f"({fmt(abs(c_))})" if "/" in fmt(abs(c_)) else fmt(abs(c_)))
                    terms.append((c_, f"{pre}({expr})"))
                else:
                    full = c_ * p
                    cst = c_ * q
                    txt = _lt([(full, other), (cst, "")], fmt) if (full != 0 or cst != 0) else "0"
                    if abs(c_) != 1:
                        txt = f"{fmt(abs(c_))}({expr})"
                        terms.append((c_, txt))
                    else:
                        terms.append((c_, expr))
            else:
                terms.append((c_, _cv(abs(c_), v_, fmt)))
        sub_t = ""
        for n, (c_, t_) in enumerate(terms):
            sub_t += (("-" if c_ < 0 else "") + t_) if n == 0 else ((" - " if c_ < 0 else " + ") + t_)
        steps.append((f"Put this into {lab[j]}", f"{sub_t} = {fmt(k_)}"))
        coef = cj * p + coj
        rhs = k_ - cj * q
        assert coef != 0
        steps.append(("Collect the terms in " + other, f"{_lt([(coef, other)], fmt)} = {fmt(rhs)}"))
        oval = rhs / coef
        steps.append((f"Solve for {other}", _solve_line(other, rhs, coef, fmt)))
        vval = p * oval + q
        if p == 0:
            steps.append((f"{var} is already known from {lab[i]}", f"{var} = {fmt(vval)}"))
        else:
            steps.append((f"Put {other} = {fmt(oval)} back into {var} = {expr}", f"{var} = {_lin_at(p, q, other, oval, fmt)} = {fmt(vval)}"))
        sol = {var: vval, other: oval}
    else:
        a_, b_ = [e[0] for e in eqs], [e[1] for e in eqs]
        choose = eliminate
        if choose is None:
            m_x = _elim_plan(a1, b1, a2, b2, True)
            m_y = _elim_plan(a1, b1, a2, b2, False)
            cost_x = (m_x[0] + m_x[1]) if (a1 != 0 and a2 != 0) else 10 ** 6
            cost_y = (m_y[0] + m_y[1]) if (b1 != 0 and b2 != 0) else 10 ** 6
            choose = yv if cost_y <= cost_x else xv
        var = choose
        other = yv if var == xv else xv
        first = (var == xv)
        c_1, c_2 = (a1, a2) if first else (b1, b2)
        if c_1 == 0 or c_2 == 0:
            raise AssertionError("pick the variable that is present in both equations")
        m1, m2 = _elim_plan(a1, b1, a2, b2, first)
        e1s = (m1 * a1, m1 * b1, m1 * k1)
        e2s = (m2 * a2, m2 * b2, m2 * k2)
        if m1 == 1 and m2 == 1:
            steps.append((f"The coefficients of {var} are already equal in size", f"{l1}: {fmt(c_1)}, {l2}: {fmt(c_2)}"))
        else:
            what = []
            if m1 != 1:
                what.append(f"{l1} by {m1}")
            if m2 != 1:
                what.append(f"{l2} by {m2}")
            steps.append((f"To eliminate {var}, multiply " + " and ".join(what), f"{_eqk(*e1s, xv, yv, fmt)};  {_eqk(*e2s, xv, yv, fmt)}"))
        s1, s2 = (e1s[0] if first else e1s[1]), (e2s[0] if first else e2s[1])
        assert abs(s1) == abs(s2)
        if s1 == s2:
            op = "subtract"
            r_a, r_b, r_k = (e2s[0] - e1s[0], e2s[1] - e1s[1], e2s[2] - e1s[2])
            order = "second minus first" if True else ""
        else:
            op = "add"
            r_a, r_b, r_k = (e1s[0] + e2s[0], e1s[1] + e2s[1], e1s[2] + e2s[2])
            order = ""
        steps.append((f"{op.capitalize()} the equations" + (f" ({order})" if op == "subtract" else "") + f", which removes {var}", f"{_lt([(r_a, xv), (r_b, yv)], fmt)} = {fmt(r_k)}"))
        rc = r_b if first else r_a
        assert rc != 0
        oval = r_k / rc
        steps.append((f"Solve for {other}", _solve_line(other, r_k, rc, fmt)))
        a, b, k = eqs[0]
        steps.append((f"Put {other} = {fmt(oval)} into {l1}", _eq_at(a, b, xv, yv, k, (other, oval), fmt)))
        txt, vval = _back_value(a, b, k, var, oval, xv, yv, fmt)
        steps.append((f"Solve for {var}", txt))
        sol = {var: vval, other: oval}
    xs_, ys_ = sol[xv], sol[yv]
    steps.append(("Solution", f"{xv} = {fmt(xs_)}, {yv} = {fmt(ys_)}"))
    for (a, b, k), lab in zip(eqs, (l1, l2)):
        assert a * xs_ + b * ys_ == k
    steps.append(("Check in both equations", f"{l1}: {_sub2(a1, b1, xs_, ys_, fmt)} = {fmt(a1 * xs_ + b1 * ys_)};  {l2}: {_sub2(a2, b2, xs_, ys_, fmt)} = {fmt(a2 * xs_ + b2 * ys_)}"))
    X, Y = sp.symbols(f"{xv} {yv}")
    ref = sp.solve([sp.Eq(a1 * X + b1 * Y, k1), sp.Eq(a2 * X + b2 * Y, k2)], [X, Y], dict=True)
    assert len(ref) == 1 and ref[0][X] == xs_ and ref[0][Y] == ys_
    return steps, (xs_, ys_)


def solve_pair(e1, e2, method="elimination", eliminate=None, isolate=None, xv="x", yv="y", fmt=None, labels=("(1)", "(2)")):
    """A pair of linear equations by substitution or elimination, with the book's steps and a check."""
    return _solve_pair_steps(e1, e2, method, eliminate, isolate, xv, yv, fmt, labels)[0]


def solve_pair_both(e1, e2, xv="x", yv="y", fmt=None):
    """The same pair by elimination of each variable in turn and by substitution (13.5 Think and Reflect)."""
    steps = []
    sols = []
    for title, kw in [("Elimination, removing y", dict(method="elimination", eliminate=yv)),
                      ("Elimination, removing x", dict(method="elimination", eliminate=xv)),
                      ("Substitution", dict(method="substitution"))]:
        s, sol = _solve_pair_steps(e1, e2, xv=xv, yv=yv, fmt=fmt, **kw)
        steps.append((f">>> {title}", ""))
        steps += s
        sols.append(sol)
    assert sols[0] == sols[1] == sols[2]
    steps.append(("All three methods agree", f"{xv} = {_fr(sols[0][0])}, {yv} = {_fr(sols[0][1])}"))
    steps.append(("Pros and cons (my reading)", "elimination avoids fractions when the coefficients are whole numbers; substitution is quicker when one equation already has a variable with coefficient 1"))
    return steps


def classify_pair(e1, e2, xv="x", yv="y"):
    """The ratio test a1/a2, b1/b2, c1/c2 for a pair of lines, with an independent check."""
    (a1, b1, c1), (a2, b2, c2) = _pair_eqs(e1, e2, xv, yv)
    steps = [("The pair", f"{e1}  and  {e2}"),
             ("In the form ax + by + c = 0", f"{_lt([(a1, xv), (b1, yv), (c1, '')], _fr)} = 0  and  {_lt([(a2, xv), (b2, yv), (c2, '')], _fr)} = 0"),
             ("Coefficients", f"a1 = {_fr(a1)}, b1 = {_fr(b1)}, c1 = {_fr(c1)};  a2 = {_fr(a2)}, b2 = {_fr(b2)}, c2 = {_fr(c2)}")]
    det = a1 * b2 - a2 * b1
    X, Y = sp.symbols(f"{xv} {yv}")
    ref = sp.linsolve([a1 * X + b1 * Y + c1, a2 * X + b2 * Y + c2], X, Y)

    def ratio(u, v, name):
        if v == 0:
            return f"{name} = {_fr(u)}/0 (not defined)"
        r = sp.nsimplify(u) / sp.nsimplify(v)
        raw = f"{('(' + _fr(u) + ')') if '/' in _fr(u) else _fr(u)}/{_bkf(v, _fr)}"
        return f"{name} = {raw}" + (f" = {_fr(r)}" if _fr(r) != raw else "")

    if all(v != 0 for v in (a2, b2, c2)):
        steps.append(("Ratios", f"{ratio(a1, a2, 'a1/a2')};  {ratio(b1, b2, 'b1/b2')};  {ratio(c1, c2, 'c1/c2')}"))
        ra, rb, rc = a1 / a2, b1 / b2, c1 / c2
        if ra != rb:
            kind = "intersect"
            steps.append(("a1/a2 is not equal to b1/b2", "the lines intersect at a point: a unique solution"))
        elif rb == rc:
            kind = "coincident"
            steps.append(("a1/a2 = b1/b2 = c1/c2", f"all equal {_fr(ra)}: the lines coincide, infinitely many solutions"))
        else:
            kind = "parallel"
            steps.append(("a1/a2 = b1/b2 but not equal to c1/c2", f"{_fr(ra)} and {_fr(rc)}: the lines are parallel, no solution"))
    else:
        steps.append(("A coefficient of the second equation is 0, so use cross-multiplication", f"a1 x b2 - a2 x b1 = {_fr(a1)} x {_bkf(b2, _fr)} - {_bkf(a2, _fr)} x {_bkf(b1, _fr)} = {_fr(det)}"))
        kind = "intersect" if det != 0 else ("coincident" if (a1 * c2 == a2 * c1 and b1 * c2 == b2 * c1) else "parallel")
        steps.append(("Result", {"intersect": "the lines intersect at a point: a unique solution", "coincident": "the lines coincide, infinitely many solutions",
                                 "parallel": "the lines are parallel, no solution"}[kind]))
    # independent check by solving the system
    if kind == "intersect":
        assert det != 0 and len(ref) == 1
        pt = list(ref)[0]
        steps.append(("Check by solving (my check)", f"the meeting point is {_pt(pt[0], pt[1])}"))
    elif kind == "coincident":
        assert len(ref) == 1 and list(ref)[0][0].free_symbols or list(ref)[0][1].free_symbols
        steps.append(("Check by solving (my check)", "the system leaves one free variable: infinitely many solutions"))
    else:
        assert len(ref) == 0
        steps.append(("Check by solving (my check)", "the system is inconsistent: no solution"))
    if det == 0:
        # show how both variables disappear in elimination
        if a1 != 0 and a2 != 0:
            m1, m2 = _elim_plan(a1, b1, a2, b2, True)
            first = True
        else:
            m1, m2 = _elim_plan(a1, b1, a2, b2, False)
            first = False
        E1 = (m1 * a1, m1 * b1, -m1 * c1)
        E2 = (m2 * a2, m2 * b2, -m2 * c2)
        var = xv if first else yv
        steps.append((f"Elimination: multiply (1) by {m1} and (2) by {m2} to match the {var} coefficients", f"{_eqk(*E1, xv, yv, _fr)};  {_eqk(*E2, xv, yv, _fr)}"))
        sgn = 1 if (E1[0] if first else E1[1]) == (E2[0] if first else E2[1]) else -1
        rk = E1[2] - sgn * E2[2]
        steps.append(("Subtract" if sgn == 1 else "Add", f"both variables disappear and we get 0 = {_fr(rk)}" + (": always true" if rk == 0 else ": never true")))
        assert (rk == 0) == (kind == "coincident")
    steps.append(("Verdict", {"intersect": "intersect at a point", "coincident": "coincident", "parallel": "parallel"}[kind]))
    return steps


def graph_pair(e1, e2, xs, xv="x", yv="y", fmt=None, draw=False):
    """Solve a pair graphically: table of values for each line, the common point, and the ratio test."""
    fmt = fmt or _fr
    (a1, b1, c1), (a2, b2, c2) = _pair_eqs(e1, e2, xv, yv)
    steps = [("Equations", f"(1) {e1};  (2) {e2}")]
    tabs = []
    for n, (a, b, c, e) in enumerate(((a1, b1, c1, e1), (a2, b2, c2, e2)), 1):
        assert b != 0
        m, d = -a / b, -c / b
        ys = [m * sp.nsimplify(u) + d for u in xs]
        tabs.append(dict(zip([sp.nsimplify(u) for u in xs], ys)))
        steps.append((f"({n}) solve for {yv}", f"{yv} = {_lin(m, d, xv, fmt=fmt)}"))
        steps.append((f"({n}) table: {xv}, then {yv}", f"{xv}: {', '.join(fmt(sp.nsimplify(u)) for u in xs)};  {yv}: {', '.join(fmt(v) for v in ys)}"))
    common = [(u, tabs[0][u]) for u in tabs[0] if tabs[1][u] == tabs[0][u]]
    det = a1 * b2 - a2 * b1
    if len(common) == len(tabs[0]):
        steps.append(("The two tables are identical", "every point of one line is on the other: the lines coincide; some solutions: " + ", ".join(_pt(*p, fmt) for p in common)))
    elif common:
        steps.append(("Common point in the tables", ", ".join(_pt(*p, fmt) for p in common) + ": where the lines cross"))
    else:
        if det != 0:
            sol = sp.solve([a1 * sp.Symbol(xv) + b1 * sp.Symbol(yv) + c1, a2 * sp.Symbol(xv) + b2 * sp.Symbol(yv) + c2], [sp.Symbol(xv), sp.Symbol(yv)], dict=True)[0]
            steps.append(("No common point in the table", f"the lines still cross, between table values, at {_pt(sol[sp.Symbol(xv)], sol[sp.Symbol(yv)], fmt)}"))
        else:
            steps.append(("No common point in the tables", "the lines never meet: same slope, different y-intercepts"))
    steps += classify_pair(e1, e2, xv, yv)[3:]
    if det != 0:
        sol = sp.solve([a1 * sp.Symbol(xv) + b1 * sp.Symbol(yv) + c1, a2 * sp.Symbol(xv) + b2 * sp.Symbol(yv) + c2], [sp.Symbol(xv), sp.Symbol(yv)], dict=True)[0]
        px, py = sol[sp.Symbol(xv)], sol[sp.Symbol(yv)]
        for u in tabs[0]:
            if u == px:
                assert tabs[0][u] == py == tabs[1][u]
        steps.append(("Solution read from the graph", f"{xv} = {fmt(px)}, {yv} = {fmt(py)}"))
        assert a1 * px + b1 * py + c1 == 0 and a2 * px + b2 * py + c2 == 0
        steps.append(("Check in both equations", f"{_sub2(a1, b1, px, py, fmt)} = {fmt(-c1)};  {_sub2(a2, b2, px, py, fmt)} = {fmt(-c2)}"))
    if draw:
        plot_lines([_ix(e1), _ix(e2)], title="pair of lines", xlim=(-8, 8))
    return steps


def example_pairs(kind, pairs):
    """Think and Reflect: more pairs with infinitely many / no solution; the ratio test checks each one."""
    steps = []
    want = {"infinite": "coincident", "none": "parallel"}[kind]
    for e1, e2 in pairs:
        (a1, b1, c1), (a2, b2, c2) = _pair_eqs(e1, e2, "x", "y")
        got = "coincident" if (a1 * b2 == a2 * b1 and a1 * c2 == a2 * c1 and b1 * c2 == b2 * c1) else ("parallel" if a1 * b2 == a2 * b1 else "intersect")
        assert got == want
        r = (a1 / a2, b1 / b2, c1 / c2)
        steps.append((f"{e1}  and  {e2}", f"a1/a2 = {_fr(r[0])}, b1/b2 = {_fr(r[1])}, c1/c2 = {_fr(r[2])}"
                      + (": all equal, infinitely many solutions" if kind == "infinite" else ": first two equal, third different, no solution")))
        X, Y = sp.symbols("x y")
        ref = sp.linsolve([a1 * X + b1 * Y + c1, a2 * X + b2 * Y + c2], X, Y)
        assert (len(ref) == 0) == (kind == "none")
    steps.append(("Rule", "infinite: a1/a2 = b1/b2 = c1/c2;  none: a1/a2 = b1/b2 not equal to c1/c2"))
    return steps


def swapped_pair(e1, e2, xv="x", yv="y"):
    """Ex13.5-Q7/Q8: the x and y coefficients are interchanged, so add and subtract the equations."""
    (a1, b1, c1), (a2, b2, c2) = _pair_eqs(e1, e2, xv, yv)
    k1, k2 = -c1, -c2
    assert a1 == b2 and b1 == a2
    steps = [("The pair", f"(1) {_eqk(a1, b1, k1, xv, yv)};  (2) {_eqk(a2, b2, k2, xv, yv)}"),
             ("Special feature", f"the coefficients {_fr(a1)} and {_fr(b1)} are interchanged in the two equations")]
    s_a, s_k = a1 + a2, k1 + k2
    steps.append(("Add (1) and (2)", f"{_lt([(s_a, xv), (s_a, yv)])} = {_fr(s_k)}"))
    tot = s_k / s_a
    steps.append((f"Divide by {_fr(s_a)}", f"{xv} + {yv} = {_fr(tot)}"))
    d_a, d_k = a1 - a2, k1 - k2
    steps.append(("Subtract (2) from (1)", f"{_lt([(d_a, xv), (-d_a, yv)])} = {_fr(d_k)}"))
    df = d_k / d_a
    steps.append((f"Divide by {_fr(d_a)}", f"{xv} - {yv} = {_fr(df)}"))
    xs_, ys_ = (tot + df) / 2, (tot - df) / 2
    steps.append(("Add and subtract these two simpler equations", f"2{xv} = {_fr(tot)}" + (f" + {_fr(df)}" if df >= 0 else f" - {_fr(-df)}") + f" = {_fr(tot + df)}, so {xv} = {_fr(xs_)};  {yv} = {_fr(tot)} - {_bkf(xs_, _fr)} = {_fr(ys_)}"))
    assert a1 * xs_ + b1 * ys_ == k1 and a2 * xs_ + b2 * ys_ == k2
    steps.append(("Check in both equations", f"{_sub2(a1, b1, xs_, ys_)} = {_fr(k1)};  {_sub2(a2, b2, xs_, ys_)} = {_fr(k2)}"))
    X, Y = sp.symbols("x y")
    assert sp.solve([a1 * X + b1 * Y - k1, a2 * X + b2 * Y - k2], [X, Y]) == {X: xs_, Y: ys_}
    return steps


def story_pair(story, lets, eqs, method="elimination", eliminate=None, isolate=None, xv="x", yv="y", fmt=None,
               checks=(), ans="", graph_xs=None, extra=None, note=None):
    """A word problem: say what x and y are, write the equations, solve, and check against the story."""
    fmt = fmt or _fr
    steps = [("Situation", story)]
    for l in lets:
        steps.append(("Let", l))
    for why, eq in eqs:
        steps.append((why, eq))
    texts = [e for _, e in eqs]
    if graph_xs is not None:
        sub = graph_pair(texts[0], texts[1], graph_xs, xv, yv, fmt)
        steps += sub
        sol = sp.solve([_pp((t.split("=")[0])) - _pp((t.split("=")[1])) for t in texts], [sp.Symbol(xv), sp.Symbol(yv)], dict=True)[0]
        vals = {xv: sol[sp.Symbol(xv)], yv: sol[sp.Symbol(yv)]}
    else:
        sub, (u, v) = _solve_pair_steps(texts[0], texts[1], method, eliminate, isolate, xv, yv, fmt)
        steps += sub
        vals = {xv: u, yv: v}
    for desc, tmpl, want in checks:
        val = _pp((tmpl)).subs({sp.Symbol(k): vv for k, vv in vals.items()})
        assert val == sp.nsimplify(want), (desc, val, want)
        steps.append((f"Check with the story: {desc}", f"{_fill2(tmpl, vals, fmt)} = {fmt(val)}"))
    if extra:
        steps += extra(vals)
    if note:
        steps.append(("Note", note))
    if ans:
        steps.append(("Answer", ans))
    return steps


def frame_equation(story, lets, why, equation, sample=None, sample_note="from solving both equations together (my check, not in the book)"):
    """Ex13.4: write the equation for one situation (no solving asked); a sample solution is tested."""
    steps = [("Situation", story)] + [("Let", l) for l in lets]
    steps.append((why, equation))
    if sample:
        a, b, c = _abc(equation)
        s = {"x": sp.nsimplify(sample[0]), "y": sp.nsimplify(sample[1])}
        assert a * s["x"] + b * s["y"] + c == 0
        steps.append((f"Test it with x = {_fr(s['x'])}, y = {_fr(s['y'])}, {sample_note}", f"{_sub2(a, b, s['x'], s['y'])} = {_fr(-c)}"))
    return steps


def shape_puzzle():
    """13.5 Think and Reflect: the 4 x 4 puzzle (row sums 28, 30, 18, 20; column sums ?, 30, 23, 22)."""
    T, R_, H, C = sp.symbols("T R H C")
    rows = [(T, R_, R_, T), (H, R_, H, R_), (C, T, C, C), (C, R_, C, C)]
    row_tot = [28, 30, 18, 20]
    cols = [[r[j] for r in rows] for j in range(4)]
    col_tot = [None, 30, 23, 22]
    steps = [("Reading the picture (T triangle, R rectangle, H hexagon, C circle)", "rows: T R R T; H R H R; C T C C; C R C C"),
             ("Row 1", "2T + 2R = 28, so T + R = 14"),
             ("Last column: T, R, C, C", "T + R + 2C = 22"),
             ("Put T + R = 14", "14 + 2C = 22, so C = 4")]
    sol = {T: 0, R_: 0, C: 4}
    steps.append(("Row 3: C, T, C, C", f"3C + T = 18, so 3 x 4 + T = 18 and T = 6"))
    sol[T] = 6
    sol[R_] = 14 - 6
    steps.append(("Then R", f"R = 14 - 6 = 8"))
    steps.append(("Row 4 check", f"3C + R = 3 x 4 + 8 = 20"))
    steps.append(("Row 2: H, R, H, R", f"2H + 2R = 30, so 2H + 16 = 30 and H = 7"))
    sol[H] = 7
    steps.append(("Column 2: R, R, T, R", "3R + T = 3 x 8 + 6 = 30"))
    steps.append(("Column 3: R, H, C, C", "R + H + 2C = 8 + 7 + 2 x 4 = 23"))
    steps.append(("Column 1: T, H, C, C (the ? in the picture)", "T + H + 2C = 6 + 7 + 2 x 4 = 21"))
    eqs = [sum(r) - t for r, t in zip(rows, row_tot)] + [sum(c) - t for c, t in zip(cols, col_tot) if t is not None]
    ref = sp.solve(eqs, [T, R_, H, C], dict=True)
    assert len(ref) == 1 and ref[0] == {T: 6, R_: 8, H: 7, C: 4}
    assert all(e.subs(sol) == 0 for e in eqs)
    steps.append(("Independent check: all 7 given sums solved together by sympy (my check)", "triangle 6, rectangle 8, hexagon 7, circle 4"))
    steps.append(("Answer", "triangle = 6, rectangle = 8, hexagon = 7, circle = 4; the missing column sum is 21"))
    return steps


def _digit_brute(test):
    return [n for n in range(10, 100) if test(n // 10, n % 10)]


def ex10_digits():
    """Example 10: sum of a two-digit number and its reverse is 66; digits differ by 2.  How many such numbers?"""
    steps = [("Situation", "(number) + (reversed number) = 66 and the digits differ by 2"),
             ("Let", "tens digit x, units digit y; take x as the larger digit"),
             ("Number and its reverse", "10x + y and 10y + x"),
             ("Sum is 66", "(10x + y) + (10y + x) = 66, i.e. 11(x + y) = 66, so x + y = 6   (1)"),
             ("Digits differ by 2", "x - y = 2   (2)")]
    sub, (xx, yy) = _solve_pair_steps("x + y = 6", "x - y = 2", "elimination", None, None, "x", "y", _fr, ("(1)", "(2)"))
    steps += sub
    n1 = 10 * xx + yy
    steps.append(("The number", f"10 x {xx} + {yy} = {n1}"))
    steps.append(("But which digit is larger was our own assumption", f"if y is the larger digit instead, x - y = -2: with x + y = 6 this gives x = 2, y = 4 and the number {10 * 2 + 4}"))
    found = _digit_brute(lambda t, u: (10 * t + u) + (10 * u + t) == 66 and abs(t - u) == 2)
    assert found == [24, 42]
    steps.append(("Brute force over all two-digit numbers (my check)", f"the numbers are {found[0]} and {found[1]}: 24 + 42 = 66 and 42 + 24 = 66"))
    steps.append(("Answer", "two numbers, 42 and 24. The book calls 42 'the unique solution' because it assumed x is the larger digit; its reverse 24 also works"))
    return steps


def digits_story(story, eq_sum_text, eq2_text, why2, check_fn, answer, lets=("tens digit x, units digit y; the number is 10x + y and its reverse is 10y + x",), method="elimination", eliminate=None):
    """A two-digit-number problem solved as a pair, then checked by brute force over 10..99."""
    eqs = [("Digit condition", eq_sum_text), (why2, eq2_text)]
    steps = story_pair(story, list(lets), eqs, method, eliminate)
    xs, ys = [v for v in _solve_pair_steps(eq_sum_text, eq2_text, method, eliminate, None, "x", "y", _fr)[1]]
    n = int(10 * xs + ys)
    found = _digit_brute(check_fn)
    assert found == [n], (found, n)
    steps.append(("The number", f"10 x {xs} + {ys} = {n}"))
    steps.append(("Brute force over all two-digit numbers (my check)", f"only {found[0]} satisfies the conditions"))
    steps.append(("Answer", answer))
    return steps


def another_equation(base, kind):
    """Ex13.5-Q6: write a second equation so that the pair is intersecting, parallel or coincident."""
    a, b, c = _abc(base)
    opts = {"intersecting": (b, -a, 1), "parallel": (2 * a, 2 * b, 2 * c + 1), "coincident": (2 * a, 2 * b, 2 * c)}
    A, B, C = opts[kind]
    eq = f"{_lt([(A, 'x'), (B, 'y'), (C, '')], _fr)} = 0"
    det = a * B - A * b
    got = "intersecting" if det != 0 else ("coincident" if (a * C == A * c and b * C == B * c) else "parallel")
    assert got == kind
    X, Y = sp.symbols("x y")
    ref = sp.linsolve([a * X + b * Y + c, A * X + B * Y + C], X, Y)
    steps = [("Given", base), (f"One equation giving {kind} lines", eq)]
    if kind == "intersecting":
        assert len(ref) == 1
        pt = list(ref)[0]
        steps.append(("Ratios", f"a1/a2 = {_fr(a)}/{_fr(A)}, b1/b2 = {_fr(b)}/{_bkf(B, _fr)} = {_fr(sp.nsimplify(b) / B)}: not equal"))
        steps.append(("Check by solving (my check)", f"they meet at the single point {_pt(pt[0], pt[1])}"))
    elif kind == "parallel":
        assert len(ref) == 0
        steps.append(("Ratios", f"a1/a2 = b1/b2 = {_fr(sp.nsimplify(a) / A)} but c1/c2 = {_fr(sp.nsimplify(c) / C)}"))
        steps.append(("Check by solving (my check)", "no common point"))
    else:
        assert len(ref) == 1 and (list(ref)[0][0].free_symbols or list(ref)[0][1].free_symbols)
        steps.append(("Ratios", f"a1/a2 = b1/b2 = c1/c2 = {_fr(sp.nsimplify(a) / A)}"))
        steps.append(("Check by solving (my check)", "one free variable: the same line"))
    steps.append(("Note", "many other equations also work; the book asks for any one"))
    return steps


def unique_condition(e1, e2, par):
    """Ex13.5 end Q8: for what values of the parameter does the pair have a unique solution?"""
    p = sp.Symbol(par)
    x, y = sp.symbols("x y")
    pr = lambda t: sp.expand(_pp((t.split("=")[0])) - _pp((t.split("=")[1])))
    f1, f2 = pr(e1), pr(e2)
    a1, b1, c1 = f1.coeff(x, 1), f1.coeff(y, 1), f1.subs({x: 0, y: 0})
    a2, b2, c2 = f2.coeff(x, 1), f2.coeff(y, 1), f2.subs({x: 0, y: 0})
    ps = lambda e: S(e).replace("*", "")
    steps = [("The pair", f"{e1.replace('*', '')};  {e2.replace('*', '')}"),
             ("Coefficients", f"a1 = {ps(a1)}, b1 = {ps(b1)}, c1 = {ps(c1)};  a2 = {ps(a2)}, b2 = {ps(b2)}, c2 = {ps(c2)}"),
             ("Unique solution needs a1/a2 different from b1/b2", f"{ps(a1)}/{ps(a2)} different from {ps(b1)}/{ps(b2)}")]
    cond = sp.expand(a1 * b2 - a2 * b1)
    steps.append(("Cross-multiply: a1 x b2 - a2 x b1 must not be 0", f"{ps(a1)} x {ps(b2)} - {ps(a2)} x {ps(b1)} = {ps(cond)}, not 0"))
    bad = sp.solve(cond, p)
    steps.append(("It is 0 only when", f"{par} = {S(bad[0])}"))
    for t in (bad[0], bad[0] + 1, bad[0] - 3):
        A1, B1, C1, A2, B2, C2 = [v.subs(p, t) for v in (a1, b1, c1, a2, b2, c2)]
        sol = sp.linsolve([A1 * x + B1 * y + C1, A2 * x + B2 * y + C2], x, y)
        if t == bad[0]:
            assert len(sol) == 0 or (list(sol)[0][0].free_symbols or list(sol)[0][1].free_symbols)
            steps.append((f"Check {par} = {S(t)} (my check)", f"a1/a2 = b1/b2 = {S(A1 / A2)}, c1/c2 = {S(C1 / C2)}: " + ("lines are parallel, no solution" if len(sol) == 0 else "same line")))
        else:
            assert len(sol) == 1
            pt = list(sol)[0]
            steps.append((f"Check {par} = {S(t)} (my check)", f"unique solution {_pt(pt[0], pt[1])}"))
    steps.append(("Answer", f"a unique solution for every {par} except {par} = {S(bad[0])}"))
    return steps


def infinite_conditions():
    """End-of-chapter Q9: (a + b)x - 2by = 5a + 2b + 1 and 3x - y = 14 with infinitely many solutions."""
    a, b = sp.symbols("a b")
    steps = [("Standard form", "(a + b)x - 2b y - (5a + 2b + 1) = 0  and  3x - y - 14 = 0"),
             ("Infinitely many solutions need a1/a2 = b1/b2 = c1/c2", "(a + b)/3 = (-2b)/(-1) = (5a + 2b + 1)/14"),
             ("First = second", "(a + b)/3 = 2b, so a + b = 6b and a = 5b   (1)"),
             ("Second = third", "2b = (5a + 2b + 1)/14, so 28b = 5a + 2b + 1, i.e. 5a - 26b = -1   (2)"),
             ("Put a = 5b into (2)", "25b - 26b = -1, so -b = -1 and b = 1"),
             ("Then a", "a = 5 x 1 = 5")]
    sol = sp.solve([a + b - 6 * b, 28 * b - (5 * a + 2 * b + 1)], [a, b], dict=True)[0]
    assert sol == {a: 5, b: 1}
    x, y = sp.symbols("x y")
    f1 = (a + b) * x - 2 * b * y - (5 * a + 2 * b + 1)
    f1 = f1.subs({a: 5, b: 1})
    steps.append(("With a = 5, b = 1 the first equation is", f"6x - 2y - 28 = 0"))
    assert sp.expand(f1) == 6 * x - 2 * y - 28 and sp.expand(f1 - 2 * (3 * x - y - 14)) == 0
    steps.append(("It is 2 times the second equation, 3x - y - 14 = 0", "so the lines coincide and there are infinitely many solutions"))
    return steps


def coincident_k():
    """End-of-chapter Q10: x + 2y = 3 and (k - 1)x + (k + 1)y = k + 3 coincide."""
    k = sp.Symbol("k")
    steps = [("Standard form", "x + 2y - 3 = 0  and  (k - 1)x + (k + 1)y - (k + 3) = 0"),
             ("Coincident lines: a1/a2 = b1/b2 = c1/c2", "1/(k - 1) = 2/(k + 1) = 3/(k + 3)"),
             ("First = second", "k + 1 = 2(k - 1), so k + 1 = 2k - 2 and k = 3"),
             ("Second = third", "2(k + 3) = 3(k + 1), so 2k + 6 = 3k + 3 and k = 3"),
             ("Both give the same k", "k = 3")]
    sol = sp.solve(k + 1 - 2 * (k - 1), k)
    assert sol == [3] and sp.solve(2 * (k + 3) - 3 * (k + 1), k) == [3]
    steps.append(("Check with k = 3", "the second equation is 2x + 4y = 6, which is 2 x (x + 2y = 3)"))
    x, y = sp.symbols("x y")
    assert sp.expand(((k - 1) * x + (k + 1) * y - (k + 3)).subs(k, 3) - 2 * (x + 2 * y - 3)) == 0
    steps.append(("Check with another k (my check)", "k = 2 gives x + 3y = 5, which is not a multiple of x + 2y = 3, so only k = 3 works"))
    return steps


def lines_given_slope(m, point, ask):
    """End-of-chapter Q7: (i) how many lines have a given slope; (ii) how many also pass through a given point."""
    m, (px, py) = sp.nsimplify(m), (sp.nsimplify(point[0]), sp.nsimplify(point[1]))
    steps = [("Lines with slope m", f"y = mx + d; with m = {_fr(m)} every value of d gives a line")]
    if ask == "i":
        rows = [f"y = {_lin(m, d, 'x')}" for d in (-1, 0, 1, 4)]
        steps.append(("Different d, different lines, all with the same slope", "; ".join(rows)))
        steps.append(("Are they different lines?", "yes: they cross the y-axis at different points (0, -1), (0, 0), (0, 1), (0, 4)"))
        steps.append(("Answer", "infinitely many lines (one for each y-intercept d); they are all parallel"))
        return steps
    d = py - m * px
    steps.append((f"Through the point {_pt(px, py)}: put it in y = {_fr(m)}x + d", f"{_fr(py)} = {_fr(m)} x {_bkf(px, _fr)} + d, so d = {_fr(d)}"))
    steps.append(("Only one value of d works, so only one line", f"y = {_lin(m, d, 'x')}"))
    assert m * px + d == py
    steps.append(("Answer", "exactly one line"))
    steps.append(("Note (not in the book)", "this counts lines that have a slope; a vertical line has none"))
    return steps


def x_intercept_formula():
    """End-of-chapter Q5: the x-intercept of y = mx + c."""
    m, c, x = sp.symbols("m c x")
    sol = sp.solve(sp.Eq(m * x + c, 0), x)[0]
    assert sp.simplify(sol + c / m) == 0
    steps = [("The line crosses the x-axis where y = 0", "0 = mx + c"),
             ("Solve for x", "mx = -c, so x = -c/m (needs m not 0)"),
             ("sympy check", f"solving mx + c = 0 gives x = {S(sol)}")]
    for mm, cc in [(2, -6), (-3, 12), (R(1, 2), 5)]:
        xv = -R(cc) / R(mm)
        assert mm * xv + cc == 0
        steps.append((f"Example y = {_lin(mm, cc, 'x', fmt=_fr)}", f"x-intercept = -c/m = -{_bkf(cc, _fr)}/{_bkf(mm, _fr)} = {_fr(xv)}, and {_bkf(mm, _fr)} x {_bkf(xv, _fr)} + {_bkf(cc, _fr)} = 0"))
    steps.append(("If m = 0", "y = c is horizontal: no x-intercept unless c = 0 (then it is the x-axis itself)"))
    return steps


def mobile_plans():
    """End-of-chapter Q6: Plan A 50 + 0.20 per minute, Plan B 30 + 0.30 per minute."""
    m = sp.Symbol("m")
    A, B = 50 + R(1, 5) * m, 30 + R(3, 10) * m
    steps = [("Cost of m minutes", "Plan A = 50 + 0.2m;  Plan B = 30 + 0.3m"),
             ("Equal cost", "50 + 0.2m = 30 + 0.3m, so 20 = 0.1m and m = 200")]
    assert sp.solve(sp.Eq(A, B), m) == [200]
    steps.append(("Cost at 200 minutes", f"Plan A: 50 + 0.2 x 200 = {50 + 40}; Plan B: 30 + 0.3 x 200 = {30 + 60}"))
    assert A.subs(m, 200) == 90 == B.subs(m, 200)
    steps.append(("Plan A is cheaper when", "50 + 0.2m < 30 + 0.3m, i.e. 20 < 0.1m, i.e. m > 200"))
    steps.append(("Plan B is cheaper when", "m < 200"))
    for mm in (100, 300):
        a_, b_ = A.subs(m, mm), B.subs(m, mm)
        steps.append((f"Test {mm} minutes", f"Plan A = 50 + 0.2 x {mm} = {_dn(a_)}; Plan B = 30 + 0.3 x {mm} = {_dn(b_)}: " + ("A is cheaper" if a_ < b_ else "B is cheaper")))
    assert A.subs(m, 100) > B.subs(m, 100) and A.subs(m, 300) < B.subs(m, 300)
    steps.append(("Answer", "A is cheaper for more than 200 minutes, B is cheaper for fewer than 200 minutes, and both cost the same at 200 minutes"))
    return steps


def robots(r1, r2, name=""):
    """End-of-chapter Q11: two robots that repeat 'right then up (or down)'.  r = (start_x, start_y, right, vertical)."""
    (x1, y1, r_1, u1), (x2, y2, r_2, u2) = r1, r2
    m1, m2 = R(u1, r_1), R(u2, r_2)
    steps = [("Robot 1", f"starts at {_pt(x1, y1)}, repeats {r_1} right and {u1} {'up' if u1 > 0 else 'down'}: slope = {_fr(m1)}"),
             ("Robot 2", f"starts at {_pt(x2, y2)}, repeats {r_2} right and {abs(u2)} {'up' if u2 > 0 else 'down'}: slope = {_fr(m2)}")]
    d1 = y1 - m1 * x1
    d2 = y2 - m2 * x2
    steps.append(("Line of Robot 1: y = m(x - start x) + start y", f"y = {_lin(m1, d1, 'x', fmt=_fr)}"))
    steps.append(("Line of Robot 2", f"y = {_lin(m2, d2, 'x', fmt=_fr)}"))
    assert m1 != m2
    xm = (d2 - d1) / (m1 - m2)
    ym = m1 * xm + d1
    steps.append(("Equal y: set the two lines equal", f"{_lin(m1, d1, 'x', fmt=_fr)} = {_lin(m2, d2, 'x', fmt=_fr)}, so ({_fr(m1)} - {_bkf(m2, _fr)})x = {_fr(d2)}" + (f" - {_bkf(d1, _fr)}" if d1 != 0 else "") + f", i.e. {_cv(m1 - m2, 'x', _fr)} = {_fr(d2 - d1)}, x = {_fr(xm)}"))
    steps.append(("y at that x", f"y = {_lin_at(m1, d1, 'x', xm, _fr)} = {_fr(ym)}"))
    steps.append(("The lines meet at", _pt(xm, ym)))
    assert m2 * xm + d2 == ym

    steps.append(("Staircase paths", "the lines assume straight movement; the robots really move in steps, so the next line walks both of them"))
    A, B = _lattice(x1, y1, r_1, u1, 300), _lattice(x2, y2, r_2, u2, 300)
    common = sorted(A & B)
    comps = []
    for p in common:
        for c in comps:
            if any(abs(p[0] - q[0]) + abs(p[1] - q[1]) == 1 for q in c):
                c.append(p)
                break
        else:
            comps.append([p])
    def desc(c):
        c = sorted(c)
        return f"({c[0][0]}, {c[0][1]})" if len(c) == 1 else f"the stretch from ({c[0][0]}, {c[0][1]}) to ({c[-1][0]}, {c[-1][1]})"
    if comps:
        steps.append(("Walking both robots step by step (staircase paths, my check)", f"{len(comps)} place{'s' if len(comps) != 1 else ''} where the paths share points; the first is {desc(comps[0])}"))
        if len(comps) > 1:
            steps.append(("The next ones", "; ".join(desc(c) for c in comps[1:4]) + ("; and later ones" if len(comps) > 4 else "")))
    else:
        steps.append(("Walking both robots step by step (staircase paths, my check)", "they never share a point"))
    on_both = (sp.nsimplify(xm).is_Integer and sp.nsimplify(ym).is_Integer and (int(xm), int(ym)) in common)
    return steps, (xm, ym, comps, on_both)


def _lattice(x0, y0, r, u, ncyc):
    cur = (x0, y0)
    out = {cur}
    for _ in range(ncyc):
        for _ in range(abs(r)):
            cur = (cur[0] + (1 if r > 0 else -1), cur[1])
            out.add(cur)
        for _ in range(abs(u)):
            cur = (cur[0], cur[1] + (1 if u > 0 else -1))
            out.add(cur)
    return out


def robot_story(r1, r2):
    steps, (xm, ym, comps, on_both) = robots(r1, r2)
    (x1, y1, ra, ua), (x2, y2, rb, ub) = r1, r2
    ahead = xm >= x1 and xm >= x2
    steps.append(("Is the meeting point of the straight lines ahead of both robots?",
                  f"Robot 1 starts at x = {x1} and Robot 2 at x = {x2}; the point has x = {_fr(xm)}: "
                  + ("yes, both robots reach it" if ahead else "no, it lies behind a start point, so one robot never gets there")))
    steps.append(("Is that point also on both staircase paths?", "yes" if on_both else "no"))
    return steps


def temperature(part):
    """End-of-chapter Q2: F = 9C/5 + 32."""
    C = sp.Symbol("C")
    F = R(9, 5) * C + 32
    steps = [("Rule", "F = 9C/5 + 32")]
    if part == "table":
        cs = [-10, 0, 10, 20, 30, 40]
        fs = [F.subs(C, c) for c in cs]
        steps.append(("Celsius (x-axis)", ", ".join(str(c) for c in cs)))
        steps.append(("Fahrenheit (y-axis)", ", ".join(_fr(f) for f in fs)))
        steps.append(("Points to plot", ", ".join(_pt(c, f) for c, f in zip(cs, fs))))
        steps.append(("Shape", "the points are in a line: slope 9/5 and F-intercept 32"))
        assert all((fs[i + 1] - fs[i]) / (cs[i + 1] - cs[i]) == R(9, 5) for i in range(len(cs) - 1))
    elif part == "30C":
        v = F.subs(C, 30)
        steps.append(("Put C = 30", f"F = 9/5 x 30 + 32 = {_fr(R(9, 5) * 30)} + 32 = {_fr(v)}"))
        assert v == 86
    elif part == "95F":
        steps += solve_linear("9*C/5+32", "95", "C", frac=True)
        assert sp.solve(F - 95, C) == [35]
        steps.append(("Answer", "C = 35 (35 degrees Celsius)"))
    elif part == "0C":
        steps.append(("Put C = 0", f"F = 9/5 x 0 + 32 = {_fr(F.subs(C, 0))}"))
    elif part == "0F":
        steps += solve_linear("9*C/5+32", "0", "C", frac=True)
        v = sp.solve(F, C)[0]
        steps.append(("As a decimal", f"{_fr(v)} = {float(v):.2f}"))
        assert v == R(-160, 9)
    elif part == "same":
        steps.append(("Same number: F = C", "C = 9C/5 + 32"))
        steps += solve_linear("C", "9*C/5+32", "C", frac=True)
        assert sp.solve(sp.Eq(C, F), C) == [-40]
        steps.append(("Check", f"F = 9/5 x (-40) + 32 = {_fr(F.subs(C, -40))}, the same number"))
    return steps


def eval_line(equation_rhs, var, value, given="x", out="y", fmt=None):
    """Evaluate y = rule at a value, or find x for a given y, for a rule such as '3*x'."""
    fmt = fmt or _fr
    x = sp.Symbol(var)
    expr = _pp((equation_rhs))
    value = sp.nsimplify(value)
    if given == "x":
        res = expr.subs(x, value)
        return [("Rule", f"{out} = {equation_rhs}"), (f"Put {var} = {fmt(value)}", f"{out} = {_fill2(equation_rhs, {var: value}, fmt)} = {fmt(res)}")]
    sol = sp.solve(sp.Eq(expr, value), x)[0]
    assert expr.subs(x, sol) == value
    return [("Rule", f"{out} = {equation_rhs}"), (f"Put {out} = {fmt(value)}", f"{equation_rhs} = {fmt(value)}, so {var} = {fmt(sol)}"),
            ("Check", f"{_fill2(equation_rhs, {var: sol}, fmt)} = {fmt(expr.subs(x, sol))}")]


def y_intercept(equation, meaning):
    a, b, c = _abc(equation)
    d = -c / b
    steps = [("Equation", equation), ("The y-intercept is the y-value where x = 0", f"{_lt([(b, 'y')])} = {_fr(-c - a * 0)}, so y = {_fr(d)}"),
             ("Point where the line meets the y-axis", _pt(0, d)),
             ("Significance", meaning)]
    return steps


def intersect_lines(e1, e2, method="substitution"):
    return solve_pair(e1, e2, method)


def cover_page_note():
    return [("What is asked", "the intersection of the lines on the cover page"),
            ("What is missing", "the cover page picture is not part of the chapter PDF, so the lines' equations are not available to me"),
            ("What to do once the two lines are known", "write each as y = mx + d (or read two points of each), then solve the pair with solve_pair(e1, e2) or graph_pair(e1, e2, xs)"),
            ("Status", "not solved here, since the data is not in the chapter text")]


def rise_over_run(rise, run, unit="m", what="slope"):
    """Ex13.3-Q2: the slope of a ramp from its rise and run."""
    r, u = sp.nsimplify(rise), sp.nsimplify(run)
    m = r / u
    steps = [("Rise and run", f"rise = {_dn(r)} {unit}, run = {_dn(u)} {unit}"),
             ("Slope = rise / run", f"{_dn(r)} / {_dn(u)} = {_fr(m)}")]
    assert m * u == r
    steps.append(("As a decimal", f"{_fr(m)} = {_dn(m)}"))
    return steps


def slope_formula_proof():
    """13.3.2: why m in y = mx + d is the slope."""
    m, d, x1, x2 = sp.symbols("m d x1 x2")
    y1, y2 = m * x1 + d, m * x2 + d
    val = sp.simplify((y2 - y1) / (x2 - x1))
    assert val == m
    steps = [("Two points on y = mx + d", "A (x1, y1) and B (x2, y2) with y1 = mx1 + d and y2 = mx2 + d"),
             ("Slope of AB", "(y2 - y1)/(x2 - x1) = ((mx2 + d) - (mx1 + d))/(x2 - x1)"),
             ("Simplify", "= m(x2 - x1)/(x2 - x1) = m"),
             ("sympy check", f"simplify gives {S(val)}")]
    for (mm, dd, a1, a2) in [(2, 1, 0, 3), (-3, 4, -1, 2), (R(1, 2), -5, 4, 10)]:
        v = ((mm * a2 + dd) - (mm * a1 + dd)) / (a2 - a1)
        assert v == mm
        steps.append((f"Numbers: y = {_lin(mm, dd, 'x', fmt=_fr)} between x = {a1} and x = {a2}", f"slope = {_fr(v)}"))
    return steps


def point_on_rule(rule, point, fmt=None):
    """Is a point on the line y = rule(x)?  Compare its y with the y the line has at that x."""
    fmt = fmt or _fr
    x0, y0 = sp.nsimplify(point[0]), sp.nsimplify(point[1])
    expr = _pp(rule)
    yv = expr.subs(sp.Symbol("x"), x0)
    on = (yv == y0)
    steps = [("Line", f"y = {rule}"),
             (f"At x = {fmt(x0)} the line has", f"y = {_fill2(rule, {'x': x0}, fmt)} = {fmt(yv)}"),
             (f"The point has y = {fmt(y0)}", "equal, so it is on the line" if on else f"{fmt(yv)} is not {fmt(y0)}, so the point is not on the line")]
    return steps


def difference_and_triple(diff=26, mult=3):
    """Ex13.5-Q1(ii): the difference of two numbers is 26 and one is three times the other."""
    steps = [("Situation", f"the difference of two numbers is {diff} and one number is {mult} times the other")]
    s1 = story_pair("Case A: the larger number is 3 times the smaller (positive numbers)", ["smaller number x, larger number y"],
                    [("difference", f"y - x = {diff}"), ("three times", f"y - {mult}x = 0")],
                    checks=[("difference", "y - x", diff), ("three times", "3*x", sp.nsimplify(3) * sp.Rational(diff, 2))], ans="")
    steps += s1
    s2 = story_pair("Case B: negative numbers are allowed, x - y = 26 and y = 3x", ["the numbers are x and y"],
                    [("difference", f"x - y = {diff}"), ("three times", f"y - {mult}x = 0")],
                    checks=[("difference", "x - y", diff), ("three times", "3*x", -39)], ans="")
    steps += s2
    steps.append(("Answer", "13 and 39; if negative numbers are allowed, -13 and -39 also fit the words"))
    return steps

# ---------------------------------------------------------------------------------------
# Class 9, Part II, Chapter 13: registered questions.
# (the book has no answer key here; every answer below is computed and checked by the solver itself)
# ---------------------------------------------------------------------------------------
_T_C913 = "linear-equations-two-variables"
_STD, _SOL, _SLO, _PAIR, _GRP, _WP13, _CON = ("standard-form", "solutions", "slope", "pair-of-equations", "graphs",
                                              "word-problems", "consistency")


def _c913(qid, question, answer, tags, fn, *args, **kwargs):
    alg_register(9, _T_C913, f"[{qid}] {question}", answer, tags=tags, args=args, kwargs=kwargs)(fn)


# ---- 13.1 Linear equation in two variables ----
_c913("C9-13 Eg1(i)", "Example 1(i): write 5x + 2y = 2.7 in standard form and give a, b, c.",
      "5x + 2y - 2.7 = 0; a = 5, b = 2, c = -2.7", (_STD,), standard_form, "5x + 2y = 2.7")
_c913("C9-13 Eg1(ii)", "Example 1(ii): write x/2 - 4 = (3/2)y in standard form and give a, b, c.",
      "(1/2)x - (3/2)y - 4 = 0; a = 1/2, b = -3/2, c = -4", (_STD,), standard_form, "x/2 - 4 = 3y/2", fmt=_fr, shown="x/2 - 4 = (3/2)y")
_c913("C9-13 Eg1(iii)", "Example 1(iii): write 4 = 1.5x - 1.3y in standard form and give a, b, c.",
      "-1.5x + 1.3y + 4 = 0; a = -1.5, b = 1.3, c = 4", (_STD,), standard_form, "4 = 1.5x - 1.3y")
_c913("C9-13 Eg1(iv)", "Example 1(iv): write 3y = 5 in standard form and give a, b, c.",
      "0x + 3y - 5 = 0; a = 0, b = 3, c = -5", (_STD,), standard_form, "3y = 5")
_c913("C9-13 Ex13.1-Q1", "Write a linear equation in two variables in which a = 3, b = 0 and c = -1/5.",
      "3x + 0y - 1/5 = 0, i.e. 15x - 1 = 0", (_STD,), equation_from_coeffs, 3, 0, R(-1, 5))
_c913("C9-13 Ex13.1-Q2(i)", "Complete the table row for y - 15 = sqrt(2)x: standard form, coefficient of x, coefficient of y, constant term.",
      "-sqrt(2)x + y - 15 = 0; coefficient of x = -sqrt(2), of y = 1, constant term = -15", (_STD,),
      standard_form, "y - 15 = sqrt(2)x", fmt=_nv)
_c913("C9-13 Ex13.1-Q2(ii)", "Complete the table row for 3y - 2x = 0: standard form, coefficient of x, coefficient of y, constant term.",
      "-2x + 3y + 0 = 0; coefficient of x = -2, of y = 3, constant term = 0", (_STD,), standard_form, "3y - 2x = 0")
_c913("C9-13 Ex13.1-Q2(iii)", "Complete the table row for 5x = 3y: standard form, coefficient of x, coefficient of y, constant term.",
      "5x - 3y + 0 = 0; coefficient of x = 5, of y = -3, constant term = 0", (_STD,), standard_form, "5x = 3y")
_c913("C9-13 Ex13.1-Q2(iv)", "Complete the table row for x = 8: standard form, coefficient of x, coefficient of y, constant term.",
      "x + 0y - 8 = 0; coefficient of x = 1, of y = 0, constant term = -8", (_STD,), standard_form, "x = 8")
_c913("C9-13 Ex13.1-Q2(v)", "Complete the table row for 3y = 1: standard form, coefficient of x, coefficient of y, constant term.",
      "0x + 3y - 1 = 0; coefficient of x = 0, of y = 3, constant term = -1", (_STD,), standard_form, "3y = 1")
_c913("C9-13 Ex13.1-Q3(i)", "A notebook costs twice a pen. With notebook Rs t and pen Rs p, Charlie wrote t = 2p and Meera wrote p = 2t. Which is correct?",
      "Charlie's t = 2p is correct; Meera's p = 2t is not", (_STD, _WP13), check_models,
      "the cost of a notebook is twice the cost of a pen", [("Charlie", "t = 2p"), ("Meera", "p = 2t")],
      [("pen 10, notebook 20", {"t": 20, "p": 10}), ("pen 15, notebook 30", {"t": 30, "p": 15})])
_c913("C9-13 Ex13.1-Q3(ii)", "Two Indian batsmen together scored 176 runs. Manisha wrote x + y = 176, x and y being their runs. Is this correct?",
      "yes, x + y = 176 is correct", (_STD, _WP13), check_models,
      "two batsmen together scored 176 runs", [("Manisha", "x + y = 176")],
      [("100 and 76", {"x": 100, "y": 76}), ("88 and 88", {"x": 88, "y": 88}), ("150 and 26", {"x": 150, "y": 26})])

# ---- 13.2 Solutions ----
_c913("C9-13 TR13.2-a", "Think and Reflect: are (1, 9/2), (0, 6), (4, 1) and (1/2, 21/4) solutions of 3x + 2y = 12? Can you find other solutions? How many?",
      "(1, 9/2), (0, 6), (1/2, 21/4) are solutions; (4, 1) is not (3 x 4 + 2 x 1 = 14); other solutions include (2, 3), (3, 3/2), (5, -3/2), and there are infinitely many", (_SOL,),
      check_pairs, "3x + 2y = 12", [(1, R(9, 2)), (0, 6), (4, 1), (R(1, 2), R(21, 4))], more_x=(2, 3, 5))
_c913("C9-13 Eg2-a", "Example 2: find any two solutions of 2x + y = 7.",
      "(0, 7) and (7/2, 0)", (_SOL,), solutions_table, "2x + y = 7", [("x", 0), ("y", 0)])
_c913("C9-13 Eg2-b", "Example 2: draw the graph of 2x + y = 7 and use it to find 4 more solutions.",
      "(1, 5), (2, 3), (3, 1), (3/2, 4)", (_SOL, _GRP), solutions_table, "2x + y = 7", [("x", 1), ("x", 2), ("x", 3), ("x", R(3, 2))])
_c913("C9-13 Eg3(i)", "Example 3(i): find any two solutions of 4x + 3y = 12.",
      "(0, 4) and (3, 0)", (_SOL,), solutions_table, "4x + 3y = 12", [("x", 0), ("y", 0)])
_c913("C9-13 Eg3(ii)", "Example 3(ii): find any two solutions of 2x + 5y = 0.",
      "(0, 0), (1, -2/5), (5, -2)", (_SOL,), solutions_table, "2x + 5y = 0", [("x", 0), ("x", 1), ("x", 5)])
_c913("C9-13 Eg4", "Example 4: in 3ax + 4y = -2 and 2x + by = 14, (-3, 4) is a solution of both. Find a and b.",
      "a = 2, b = 5", (_SOL,), unknown_constants, ["3a{x} + 4{y} = -2", "2{x} + b{y} = 14"], (-3, 4), ["a", "b"])
_c913("C9-13 TR13.2-b", "Think and Reflect: Ranju says that if c = 0 the line ax + by + c = 0 passes through the origin (Farhan, Toshi, Meena test examples). Do you agree?",
      "yes: if c = 0 the point (0, 0) satisfies ax + by = 0, so the line passes through the origin", (_SOL,), origin_rule)
_c913("C9-13 Ex13.2-Q1", "Verify if the ordered pair (4, 3) is a solution of 5x - 6y = 2.",
      "yes: 5 x 4 + (-6) x 3 = 2", (_SOL,), check_pairs, "5x - 6y = 2", [(4, 3)])
_c913("C9-13 Ex13.2-Q2(i)", "Find any two solutions of 7x - 3y = 21.",
      "(0, -7) and (3, 0)", (_SOL,), solutions_table, "7x - 3y = 21", [("x", 0), ("y", 0)])
_c913("C9-13 Ex13.2-Q2(ii)", "Find any two solutions of 2x + 3y = 5.",
      "(1, 1) and (4, -1)", (_SOL,), solutions_table, "2x + 3y = 5", [("x", 1), ("x", 4)])
_c913("C9-13 Ex13.2-Q3", "In 2mx + 3y = 7 and 4x + ny = -10, (2, -1) is the solution of both. Find m and n.",
      "m = 5/2, n = 18", (_SOL,), unknown_constants, ["2m{x} + 3{y} = 7", "4{x} + n{y} = -10"], (2, -1), ["m", "n"])
_c913("C9-13 Ex13.2-Q4(i)", "Find two solutions of 5x + 3y = 7 that lie in different quadrants and name the quadrants.",
      "(-1, 4) in Quadrant II and (2, -1) in Quadrant IV", (_SOL,), solutions_in_quadrants, "5x + 3y = 7", [-1, 2])
_c913("C9-13 Ex13.2-Q4(ii)", "Find two solutions of 5x - 3y = 7 that lie in different quadrants and name the quadrants.",
      "(2, 1) in Quadrant I and (-1, -4) in Quadrant III", (_SOL,), solutions_in_quadrants, "5x - 3y = 7", [2, -1])
_c913("C9-13 Ex13.2-Q4(iii)", "Find two solutions of -5x + 3y = 7 that lie in different quadrants and name the quadrants.",
      "(1, 4) in Quadrant I and (-2, -1) in Quadrant III", (_SOL,), solutions_in_quadrants, "-5x + 3y = 7", [1, -2])
_c913("C9-13 Ex13.2-Q4(iv)", "Find two solutions of -5x - 3y = 7 that lie in different quadrants and name the quadrants.",
      "(-2, 1) in Quadrant II and (1, -4) in Quadrant IV", (_SOL,), solutions_in_quadrants, "-5x - 3y = 7", [-2, 1])
_c913("C9-13 Ex13.2-Q5(a)", "The line 3x - 7y = 21 passes through A (7, 0) and B (0, -3). Does the point C (2, 3) lie on the line?",
      "no: at x = 2 the line has y = -15/7, not 3", (_SOL, _GRP), point_vs_line, "3x - 7y = 21", (2, 3), "lie")
_c913("C9-13 Ex13.2-Q5(b)", "For the line 3x - 7y = 21: does the point C (2, 3) satisfy the equation?",
      "no: 3 x 2 + (-7) x 3 = -15, not 21", (_SOL,), point_vs_line, "3x - 7y = 21", (2, 3), "satisfy")
_c913("C9-13 Ex13.2-Q5(c)", "For the line 3x - 7y = 21: can points that do not lie on the line satisfy the equation?",
      "no: a point satisfies the equation exactly when it lies on the line", (_SOL,), point_vs_line, "3x - 7y = 21", (2, 3), "off")
_c913("C9-13 Ex13.2-Q6(i)", "True or false: a linear equation in two variables has only one solution.",
      "False: 2x + 3y = 7 has (2, 1) and (-1, 3), and infinitely many more", (_SOL,), true_false, "i")
_c913("C9-13 Ex13.2-Q6(ii)", "True or false: the graph of a linear equation in two variables always passes through the origin.",
      "False: x + y = 1 does not pass through (0, 0)", (_SOL,), true_false, "ii")
_c913("C9-13 Ex13.2-Q6(iii)", "True or false: a linear equation in two variables can never have rational solutions.",
      "False: x + y = 1 has the rational solution (1/2, 1/2)", (_SOL,), true_false, "iii")
_c913("C9-13 Ex13.2-Q6(iv)", "True or false: x = 3 is a valid linear equation in two variables.",
      "True: x = 3 is 1x + 0y - 3 = 0, with a = 1 and b = 0 not both zero", (_SOL,), true_false, "iv")
_c913("C9-13 Ex13.2-Q6(v)", "True or false: the equation 2x + 3y = 7 has infinitely many solutions.",
      "True: y = (7 - 2x)/3 gives a solution for every x", (_SOL,), true_false, "v")
_c913("C9-13 Ex13.2-Q6(vi)", "True or false: the point (1, 2) is a solution of the equation 2x + 3y = 7.",
      "False: 2 x 1 + 3 x 2 = 8, not 7", (_SOL,), true_false, "vi")
_c913("C9-13 Ex13.2-Q7(i)", "Compare the solutions of 3x + 4y = 7 and 6x + 8y = 14 and argue that they have the same set of solutions.",
      "the second equation is 2 times the first (6/3 = 8/4 = 14/7 = 2), so they have the same solutions", (_SOL, _CON), same_solutions, "3x + 4y = 7", "6x + 8y = 14")
_c913("C9-13 Ex13.2-Q7(ii)", "Show that ax + by = c and kax + kby = kc, with k not 0, have the same set of solutions.",
      "kax + kby = kc is the first equation times k, and k is not 0, so each equation can be turned into the other", (_SOL, _CON), same_solutions_general)

# ---- 13.3 Slope ----
_c913("C9-13 TR13.3-a", "Think and Reflect 1 (line AB through A (2, 0) and B (4, 3)): what is the y-coordinate of the point on AB whose x-coordinate is 8? Write it as an ordered pair.",
      "(8, 9)", (_SLO,), point_on_line_through, (2, 0), (4, 3), "x", 8)
_c913("C9-13 TR13.3-b", "Think and Reflect 2 (line AB through A (2, 0) and B (4, 3)): what is the x-coordinate of the point on AB whose y-coordinate is 6? Write it as an ordered pair.",
      "(6, 6)", (_SLO,), point_on_line_through, (2, 0), (4, 3), "y", 6)
_c913("C9-13 Eg5", "Example 5: the line passes through A (-1, 0), B (1, 2) and C (4, 5). Find the slope.",
      "slope = 3/3 = 1", (_SLO,), slope_points, {"A": (-1, 0), "B": (1, 2), "C": (4, 5)}, ("B", "C"))
_c913("C9-13 Eg6", "Example 6: the line passes through A (-4, 5) and B (-1, 2). Find the slope.",
      "slope = -3/3 = -1, the same in either order", (_SLO,), slope_points, {"A": (-4, 5), "B": (-1, 2)}, ("A", "B"))
_c913("C9-13 13.3.2", "Show that the slope of the line y = mx + d is m, using two points on the line.",
      "slope = ((mx2 + d) - (mx1 + d))/(x2 - x1) = m", (_SLO,), slope_formula_proof)
_c913("C9-13 13.3.2 Table", "Consider the line 5x + y = 3, i.e. y = -5x + 3, with the points A (0, 3), B (1, -2), C (-1, 8). Verify that the slope is -5.",
      "y = -5x + 3: slope -5, y-intercept 3; every pair of A, B, C gives slope -5", (_SLO,), slope_of_equation, "5x + y = 3",
      points={"A": (0, 3), "B": (1, -2), "C": (-1, 8)})
_c913("C9-13 13.3.2 Case 1", "Slope cases: positive slope, y = 2x + 1.",
      "slope m = 2 (the line goes up as x increases)", (_SLO,), slope_of_equation, "y = 2x + 1")
_c913("C9-13 13.3.2 Case 2", "Slope cases: negative slope, y = -3x + 4.",
      "slope m = -3 (the line goes down as x increases)", (_SLO,), slope_of_equation, "y = -3x + 4")
_c913("C9-13 13.3.2 Case 3", "Slope cases: zero slope, y = 5.",
      "slope m = 0 (horizontal line)", (_SLO,), slope_of_equation, "y = 5")
_c913("C9-13 13.3.2 Case 4", "Slope cases: undefined slope, x = 2.",
      "undefined slope (vertical line, the run is 0)", (_SLO,), slope_of_equation, "x = 2")
_c913("C9-13 Ex13.3-Q1", "Hills: A rises 60 m over a run of 70 m, B rises 60 m over 110 m, C rises 80 m over 100 m. Rank them from least to greatest steepness.",
      "slopes 6/7, 6/11, 4/5; order from least to greatest steepness: B, C, A", (_SLO,), rank_steepness, [("A", 60, 70), ("B", 60, 110), ("C", 80, 100)])
_c913("C9-13 Ex13.3-Q2", "The ramp at a loading dock rises 2.5 m over a run of 4 m. Find its slope.",
      "slope = 5/8", (_SLO,), rise_over_run, R(5, 2), 4)
_c913("C9-13 Ex13.3-Q3(i)", "Find the slope of the line l in diagram (i) (a horizontal line).",
      "slope 0", (_SLO,), slope_points, {"P": (-2, 1), "Q": (2, 1)}, ("P", "Q"), source="a horizontal line; two points read from the figure, my reading")
_c913("C9-13 Ex13.3-Q3(ii)", "Find the slope of the line l in diagram (ii) (through (-2, 2) and (2, -2)).",
      "slope -1", (_SLO,), slope_points, {"P": (-2, 2), "Q": (2, -2)}, ("P", "Q"), source="read from the figure, my reading")
_c913("C9-13 Ex13.3-Q3(iii)", "Find the slope of the line l in diagram (iii) (through (-2, -1) and (1, 1)).",
      "slope 2/3", (_SLO,), slope_points, {"P": (-2, -1), "Q": (1, 1)}, ("P", "Q"), source="read from the figure, my reading")
_c913("C9-13 Ex13.3-Q3(iv)", "Find the slope of the line l in diagram (iv) (a vertical line).",
      "undefined (the run is 0)", (_SLO,), slope_points, {"P": (1, -2), "Q": (1, 2)}, ("P", "Q"), source="a vertical line; two points read from the figure, my reading")
_c913("C9-13 Ex13.3-Q4", "A wheelchair ramp has slope 1 cm rise to 12 cm horizontal length. The stairs are 18 cm high. What should the horizontal length of the ramp be?",
      "216 cm (2.16 m)", (_SLO, _WP13), ramp_length, (1, 12), 18)

# ---- 13.4 Pair of linear equations ----
_c913("C9-13 TR13.4", "Think and Reflect: one paratha and 2 bowls of dahi cost Rs 90; 2 parathas and 7 bowls cost Rs 260. Find the cost of one paratha and one bowl of dahi.",
      "paratha = 110/3 (about 36.67), bowl of dahi = 80/3 (about 26.67); not whole rupees", (_PAIR, _WP13), story_pair,
      "1 paratha + 2 bowls of dahi = Rs 90 and 2 parathas + 7 bowls = Rs 260", ["paratha costs p, a bowl of dahi costs d"],
      [("one paratha and 2 bowls", "p + 2d = 90"), ("2 parathas and 7 bowls", "2p + 7d = 260")], xv="p", yv="d",
      checks=[("first bill", "p + 2*d", 90), ("second bill", "2*p + 7*d", 260)],
      extra=lambda v: [("As decimals", f"paratha = {float(v['p']):.2f}, bowl of dahi = {float(v['d']):.2f}")],
      ans="paratha = 110/3, bowl of dahi = 80/3", note="the figures are not whole rupees; the book's numbers just give this")
_c913("C9-13 Rakesh", "Rakesh's puzzle: two numbers have sum 25 and difference 11. Find them.",
      "18 and 7", (_PAIR, _WP13), story_pair, "the sum of two numbers is 25 and their difference is 11", ["the numbers are x and y"],
      [("sum", "x + y = 25"), ("difference", "x - y = 11")], checks=[("sum", "x + y", 25), ("difference", "x - y", 11)],
      extra=lambda v: [("The book's table rows, for comparison", "10 and 15: sum 25, difference -5; 20 and 5: sum 25, difference 15; 18 and 7: sum 25, difference 11")],
      ans="18 and 7")
_c913("C9-13 Exhibition", "Science exhibition: 2 adult and 3 child tickets cost Rs 600; 3 adult and 2 child tickets cost Rs 700. Find the cost of an adult ticket and a child ticket.",
      "adult ticket Rs 180, child ticket Rs 80", (_PAIR, _WP13), story_pair,
      "Group A: 2 adult and 3 child tickets for Rs 600; Group B: 3 adult and 2 child tickets for Rs 700", ["adult ticket x rupees, child ticket y rupees"],
      [("Group A", "2x + 3y = 600"), ("Group B", "3x + 2y = 700")], checks=[("Group A", "2*x + 3*y", 600), ("Group B", "3*x + 2*y", 700)],
      ans="adult Rs 180, child Rs 80")
_c913("C9-13 Ex13.4-Q1(i)", "On the first day the family buys 2 movie tickets and 3 snack boxes for Rs 850. Frame an equation in x (ticket) and y (snack box).",
      "2x + 3y = 850", (_PAIR, _WP13), frame_equation, "2 movie tickets and 3 snack boxes cost Rs 850", ["a movie ticket costs x rupees, a snack box costs y rupees"],
      "2 tickets cost 2x, 3 snack boxes cost 3y, together 850", "2x + 3y = 850", sample=(245, 120))
_c913("C9-13 Ex13.4-Q1(ii)", "On the second day the family buys 4 movie tickets and 1 snack box for Rs 1100. Frame an equation in x and y.",
      "4x + y = 1100", (_PAIR, _WP13), frame_equation, "4 movie tickets and 1 snack box cost Rs 1100", ["a movie ticket costs x rupees, a snack box costs y rupees"],
      "4 tickets cost 4x, 1 snack box costs y, together 1100", "4x + y = 1100", sample=(245, 120))
_c913("C9-13 Ex13.4-Q2(i)", "Sahil travelled 6 km and paid Rs 122 (fixed charge Rs x, Rs y per km). Frame an equation in x and y.",
      "x + 6y = 122", (_PAIR, _WP13), frame_equation, "Sahil travelled 6 km and paid Rs 122", ["fixed charge x rupees, additional charge y rupees per km"],
      "fixed charge x plus 6 km at y per km, total 122", "x + 6y = 122", sample=(8, 19))
_c913("C9-13 Ex13.4-Q2(ii)", "Meena travelled 8 km and paid Rs 160 (fixed charge Rs x, Rs y per km). Frame an equation in x and y.",
      "x + 8y = 160", (_PAIR, _WP13), frame_equation, "Meena travelled 8 km and paid Rs 160", ["fixed charge x rupees, additional charge y rupees per km"],
      "fixed charge x plus 8 km at y per km, total 160", "x + 8y = 160", sample=(8, 19))
_c913("C9-13 Ex13.4-Q3", "Sports meet: adult tickets cost Rs 150 and children's tickets Rs 100; 200 people attended and Rs 25000 was collected. With x adult and y children's tickets, frame a pair of equations.",
      "x + y = 200 and 150x + 100y = 25000 (solving them gives 100 adult and 100 children's tickets)", (_PAIR, _WP13), story_pair,
      "200 people attended; adult tickets Rs 150, children's Rs 100; total collection Rs 25000", ["x adult tickets, y children's tickets"],
      [("number of people", "x + y = 200"), ("money collected", "150x + 100y = 25000")],
      checks=[("people", "x + y", 200), ("money", "150*x + 100*y", 25000)], ans="x = 100 adult tickets and y = 100 children's tickets")

# ---- 13.5 Solving a pair ----
_c913("C9-13 13.5 Puzzle", "Think and Reflect: solve the shape puzzle (4 x 4 grid, row sums 28, 30, 18, 20; column sums ?, 30, 23, 22).",
      "triangle 6, rectangle 8, hexagon 7, circle 4; the missing column sum is 21", (_PAIR, _WP13), shape_puzzle)
_c913("C9-13 Eg7", "Example 7: solve 7x - 15y = 2, x + 2y = 3 by substitution.",
      "x = 49/29, y = 19/29", (_PAIR,), solve_pair, "7x - 15y = 2", "x + 2y = 3", "substitution", isolate=(2, "x"))
_c913("C9-13 TR Eg7", "Think and Reflect: in Example 7 write y in terms of x, y = (1/2)(3 - x). Do we still get the same solution?",
      "yes: the same solution x = 49/29, y = 19/29", (_PAIR,), solve_pair, "7x - 15y = 2", "x + 2y = 3", "substitution", isolate=(2, "y"))
_c913("C9-13 Eg8", "Example 8: two angles of a triangle are x and y with y = 4x, and the third is 50 degrees. Find the angles.",
      "x = 26 and y = 104 degrees (with 50 degrees)", (_PAIR, _WP13), story_pair,
      "the three angles are x, y and 50 degrees", ["the angles are x and y degrees"],
      [("angle sum of a triangle", "x + y + 50 = 180"), ("y is four times x", "y = 4x")], method="substitution", isolate=(2, "y"),
      checks=[("angle sum", "x + y + 50", 180), ("y is four times x", "4*x", 104)], ans="26, 104 and 50 degrees")
_c913("C9-13 Eg9", "Example 9: incomes are in ratio 9 : 7, expenditures in ratio 4 : 3, each saves Rs 2000. Find the incomes.",
      "x = 2000, y = 4000; incomes Rs 18000 and Rs 14000", (_PAIR, _WP13), story_pair,
      "incomes 9x and 7x, expenditures 4y and 3y, savings Rs 2000 each", ["one part of income is x, one part of expenditure is y"],
      [("saving of the first person", "9x - 4y = 2000"), ("saving of the second person", "7x - 3y = 2000")], eliminate="y",
      checks=[("first income", "9*x", 18000), ("second income", "7*x", 14000), ("first expenditure", "4*y", 16000),
              ("second expenditure", "3*y", 12000), ("first saves", "9*x - 4*y", 2000), ("second saves", "7*x - 3*y", 2000)],
      ans="incomes Rs 18000 and Rs 14000")
_c913("C9-13 TR Eg9", "Think and Reflect: solve the pair of Example 9 again by eliminating x instead of y, and also by substitution.",
      "all three methods give x = 2000, y = 4000", (_PAIR,), solve_pair_both, "9x - 4y = 2000", "7x - 3y = 2000")
_c913("C9-13 Eg10", "Example 10: the sum of a two-digit number and its reverse is 66, the digits differ by 2. Find the number. How many such numbers are there?",
      "42 and 24: two numbers (the book's 'unique' is under the assumption that x is the larger digit)", (_PAIR, _WP13), ex10_digits)
_c913("C9-13 TR 13.5-a", "Think and Reflect: x - y = 10 and 10x - 10y = 100. How many solutions?",
      "infinitely many solutions (the second is 10 times the first: 10 = 10 = 10)", (_CON,), classify_pair, "x - y = 10", "10x - 10y = 100")
_c913("C9-13 TR 13.5-b", "Think and Reflect: x - y = 10 and 10x - 10y = 101. How many solutions?",
      "no solution (a1/a2 = b1/b2 = 1/10 but c1/c2 = 10/101)", (_CON,), classify_pair, "x - y = 10", "10x - 10y = 101")
_c913("C9-13 TR 13.5-c", "Think and Reflect: how many solutions are there to 10x - 5y = 20 and 4x - 2y = 8?",
      "infinitely many solutions (5/2 = 5/2 = 5/2)", (_CON,), classify_pair, "10x - 5y = 20", "4x - 2y = 8")
_c913("C9-13 TR 13.5-d", "Think and Reflect: give 3 more examples of pairs of equations that have infinitely many solutions.",
      "for example x + y = 3 with 2x + 2y = 6; 2x - y = 4 with 6x - 3y = 12; 5x - 2y = 10 with 15x - 6y = 30", (_CON,), example_pairs, "infinite",
      [("x + y = 3", "2x + 2y = 6"), ("2x - y = 4", "6x - 3y = 12"), ("5x - 2y = 10", "15x - 6y = 30")])
_c913("C9-13 TR 13.5-e", "Think and Reflect: give 3 more examples of pairs of equations that have no solution.",
      "for example x + y = 3 with 2x + 2y = 7; 2x - y = 4 with 6x - 3y = 5; 3x + 4y = 12 with 6x + 8y = 25", (_CON,), example_pairs, "none",
      [("x + y = 3", "2x + 2y = 7"), ("2x - y = 4", "6x - 3y = 5"), ("3x + 4y = 12", "6x + 8y = 25")])

# ---- 13.6 Graphical method ----
_c913("C9-13 Pair 1", "Pair 1: 2x + y = 6 and x - y = 2. Tabulate, plot and say how many solutions.",
      "one solution, x = 8/3, y = 2/3 (the lines intersect)", (_PAIR, _GRP), graph_pair, "2x + y = 6", "x - y = 2", [0, 1, 2, 3, 4])
_c913("C9-13 Pair 2", "Pair 2: x + y = 4 and 2x + 2y = 8. Tabulate, plot and say how many solutions.",
      "infinitely many solutions (the lines coincide)", (_PAIR, _GRP), graph_pair, "x + y = 4", "2x + 2y = 8", [0, 1, 2, 3, 4])
_c913("C9-13 Pair 3", "Pair 3: 3x - 2y = 6 and 6x - 4y = 12. Tabulate, plot and say how many solutions.",
      "infinitely many solutions (the lines coincide)", (_PAIR, _GRP), graph_pair, "3x - 2y = 6", "6x - 4y = 12", [0, 2, 4])
_c913("C9-13 Pair 4", "Pair 4: x - 2y = 4 and 2x - 4y = 6. Tabulate, plot and say how many solutions.",
      "no solution (the lines are parallel)", (_PAIR, _GRP), graph_pair, "x - 2y = 4", "2x - 4y = 6", [0, 1, 2, 3, 4])
_c913("C9-13 Eg11", "Example 11: solve x + 3y = 6 and 2x - 3y = 12 graphically. Comment on the nature of the solution.",
      "x = 6, y = 0: the lines meet at (6, 0), a unique solution", (_PAIR, _GRP), graph_pair, "x + 3y = 6", "2x - 3y = 12", [0, 3, 6])
_c913("C9-13 Eg12", "Example 12: determine if the lines x + 2y - 4 = 0 and 2x + 4y - 12 = 0 are parallel.",
      "yes, they are parallel: a1/a2 = b1/b2 = 1/2 but c1/c2 = 1/3, so there is no solution", (_PAIR, _GRP), graph_pair, "x + 2y - 4 = 0", "2x + 4y - 12 = 0", [0, 2, 4])
_c913("C9-13 Eg13", "Example 13: 2 erasers and 3 A4 sheets cost Rs 9; 4 erasers and 6 sheets cost Rs 18. Represent this graphically.",
      "2x + 3y = 9 and 4x + 6y = 18: the lines coincide (1/2 = 1/2 = 1/2), infinitely many solutions", (_PAIR, _GRP, _WP13), graph_pair, "2x + 3y = 9", "4x + 6y = 18", [0, 3, R(9, 2)])

# ---- Exercise 13.5 ----
_c913("C9-13 Ex13.5-Q1(i)", "The sum of two integers is +5 and their difference is -21. Find the two numbers.",
      "-8 and 13", (_PAIR, _WP13), story_pair, "sum = +5 and difference = -21", ["the integers are x and y"],
      [("sum", "x + y = 5"), ("difference", "x - y = -21")], checks=[("sum", "x + y", 5), ("difference", "x - y", -21)], ans="-8 and 13")
_c913("C9-13 Ex13.5-Q1(ii)", "The difference between two numbers is 26 and one number is three times the other. Find the numbers.",
      "13 and 39 (if negative numbers are allowed, -13 and -39 also fit)", (_PAIR, _WP13), difference_and_triple)
_c913("C9-13 Ex13.5-Q1(iii)", "A coach buys 7 bats and 6 balls for Rs 8880, later 3 bats and 5 balls for Rs 4000. Find the cost of each bat and each ball.",
      "bat Rs 1200, ball Rs 80", (_PAIR, _WP13), story_pair, "7 bats + 6 balls = Rs 8880 and 3 bats + 5 balls = Rs 4000", ["a bat costs x rupees, a ball costs y rupees"],
      [("first purchase", "7x + 6y = 8880"), ("second purchase", "3x + 5y = 4000")],
      checks=[("first bill", "7*x + 6*y", 8880), ("second bill", "3*x + 5*y", 4000)], ans="bat Rs 1200, ball Rs 80")
_c913("C9-13 Ex13.5-Q1(iv)", "Taxi charge = fixed charge + charge per km: 10 km costs Rs 155 and 15 km costs Rs 220. Find the fixed charge, the charge per km, and the fare for 25 km.",
      "fixed charge Rs 25, Rs 13 per km, fare for 25 km Rs 350", (_PAIR, _WP13), story_pair, "10 km: Rs 155; 15 km: Rs 220", ["fixed charge x rupees, charge per km y rupees"],
      [("10 km", "x + 10y = 155"), ("15 km", "x + 15y = 220")], checks=[("10 km", "x + 10*y", 155), ("15 km", "x + 15*y", 220)],
      extra=lambda v: [("Fare for 25 km", f"{_fill2('x + 25*y', v, _fr)} = {_fr(v['x'] + 25 * v['y'])}")],
      ans="fixed charge Rs 25, Rs 13 per km, fare for 25 km Rs 350")
_c913("C9-13 Ex13.5-Q1(v)", "A fraction becomes 9/11 if 2 is added to numerator and denominator, and 5/6 if 3 is added to both. Find the fraction.",
      "7/9", (_PAIR, _WP13), story_pair, "(x + 2)/(y + 2) = 9/11 and (x + 3)/(y + 3) = 5/6", ["the fraction is x/y"],
      [("add 2 to both: 11(x + 2) = 9(y + 2)", "11x - 9y = -4"), ("add 3 to both: 6(x + 3) = 5(y + 3)", "6x - 5y = -3")],
      extra=lambda v: [("Check with the story", f"({v['x']} + 2)/({v['y']} + 2) = {_fr(R(v['x'] + 2, v['y'] + 2))} and ({v['x']} + 3)/({v['y']} + 3) = {_fr(R(v['x'] + 3, v['y'] + 3))}")],
      ans="the fraction is 7/9")
_c913("C9-13 Ex13.5-Q1(vi)", "Adding 1 to the numerator and subtracting 1 from the denominator makes a fraction 1; adding 1 to the denominator only makes it 1/2. Find the fraction.",
      "3/5", (_PAIR, _WP13), story_pair, "(x + 1)/(y - 1) = 1 and x/(y + 1) = 1/2", ["the fraction is x/y"],
      [("x + 1 = y - 1", "x - y = -2"), ("2x = y + 1", "2x - y = 1")],
      extra=lambda v: [("Check with the story", f"({v['x']} + 1)/({v['y']} - 1) = {_fr(R(v['x'] + 1, v['y'] - 1))} and {v['x']}/({v['y']} + 1) = {_fr(R(v['x'], v['y'] + 1))}")],
      ans="the fraction is 3/5")
_c913("C9-13 Ex13.5-Q1(vii)", "Five years ago Nuri was thrice as old as Sonu. Ten years later Nuri will be twice as old as Sonu. Find their ages.",
      "Nuri 50 years, Sonu 20 years", (_PAIR, _WP13), story_pair, "5 years ago Nuri was 3 times Sonu; in 10 years Nuri will be 2 times Sonu", ["Nuri is x years old, Sonu is y years old"],
      [("five years ago: x - 5 = 3(y - 5)", "x - 3y = -10"), ("ten years later: x + 10 = 2(y + 10)", "x - 2y = 10")],
      checks=[("Nuri five years ago", "x - 5", 45), ("Sonu five years ago, times 3", "3*(y - 5)", 45),
              ("Nuri in 10 years", "x + 10", 60), ("Sonu in 10 years, times 2", "2*(y + 10)", 60)], ans="Nuri 50 years, Sonu 20 years")
_c913("C9-13 Ex13.5-Q1(viii)", "The digits of a two-digit number add to 9; nine times the number is twice the number with digits reversed. Find the number.",
      "18", (_PAIR, _WP13), digits_story, "digit sum 9 and 9 x number = 2 x reversed number", "x + y = 9", "8x - y = 0",
      "9(10x + y) = 2(10y + x) gives 88x - 11y = 0, and dividing by 11 gives",
      lambda t, u: t + u == 9 and 9 * (10 * t + u) == 2 * (10 * u + t), "the number is 18 (9 x 18 = 162 = 2 x 81)")
_c913("C9-13 Ex13.5-Q1(ix)", "Meena withdrew Rs 2000 in Rs 50 and Rs 100 notes, 25 notes in all. How many notes of each?",
      "10 notes of Rs 50 and 15 notes of Rs 100", (_PAIR, _WP13), story_pair, "25 notes of Rs 50 and Rs 100 worth Rs 2000", ["x notes of Rs 50, y notes of Rs 100"],
      [("number of notes", "x + y = 25"), ("value of the notes", "50x + 100y = 2000")],
      checks=[("notes", "x + y", 25), ("value", "50*x + 100*y", 2000)], ans="10 notes of Rs 50 and 15 notes of Rs 100")
_c913("C9-13 Ex13.5-Q1(x)", "A library has a fixed charge for the first 3 days plus a charge per extra day. 7 days cost Rs 27 and 5 days cost Rs 21. Find the fixed charge and the charge per extra day.",
      "fixed charge Rs 15, Rs 3 for each extra day", (_PAIR, _WP13), story_pair, "7 days: Rs 27 (4 extra days); 5 days: Rs 21 (2 extra days)", ["fixed charge x rupees, extra charge y rupees per day"],
      [("7 days", "x + 4y = 27"), ("5 days", "x + 2y = 21")], checks=[("7 days", "x + 4*y", 27), ("5 days", "x + 2*y", 21)],
      ans="fixed charge Rs 15, Rs 3 for each extra day")
_c913("C9-13 Ex13.5-Q2", "10 students took a quiz; girls are 4 more than boys. Form a pair of equations and find the numbers of boys and girls graphically.",
      "3 boys and 7 girls (the lines meet at (3, 7))", (_PAIR, _GRP, _WP13), story_pair, "10 students, girls 4 more than boys", ["x boys, y girls"],
      [("total", "x + y = 10"), ("girls are 4 more", "y - x = 4")], graph_xs=[0, 1, 2, 3, 4, 5, 6],
      checks=[("total", "x + y", 10), ("girls minus boys", "y - x", 4)], ans="3 boys and 7 girls")
_c913("C9-13 Ex13.5-Q3(i)", "Use the ratios a1/a2, b1/b2, c1/c2: 5x - 4y + 8 = 0 and 7x + 6y - 9 = 0. Intersecting, parallel or coincident?",
      "a1/a2 = 5/7 and b1/b2 = -2/3 differ: the lines intersect at a point", (_CON,), classify_pair, "5x - 4y + 8 = 0", "7x + 6y - 9 = 0")
_c913("C9-13 Ex13.5-Q3(ii)", "Use the ratios: 9x + 3y + 12 = 0 and 18x + 6y + 24 = 0. Intersecting, parallel or coincident?",
      "a1/a2 = b1/b2 = c1/c2 = 1/2: the lines coincide", (_CON,), classify_pair, "9x + 3y + 12 = 0", "18x + 6y + 24 = 0")
_c913("C9-13 Ex13.5-Q3(iii)", "Use the ratios: 6x - 3y + 10 = 0 and 2x - y + 9 = 0. Intersecting, parallel or coincident?",
      "a1/a2 = b1/b2 = 3 but c1/c2 = 10/9: the lines are parallel", (_CON,), classify_pair, "6x - 3y + 10 = 0", "2x - y + 9 = 0")
_c913("C9-13 Ex13.5-Q4(i)", "Does x + y = 5, 2x + 2y = 10 have solutions? If so find them graphically.",
      "yes, infinitely many: the lines coincide, e.g. (0, 5), (2, 3), (5, 0)", (_PAIR, _GRP), graph_pair, "x + y = 5", "2x + 2y = 10", [0, 1, 2, 3, 4, 5])
_c913("C9-13 Ex13.5-Q4(ii)", "Does x - y = 8, 3x - 3y = 16 have solutions? If so find them graphically.",
      "no solution: the lines are parallel", (_PAIR, _GRP), graph_pair, "x - y = 8", "3x - 3y = 16", [0, 1, 2, 3, 4, 5])
_c913("C9-13 Ex13.5-Q4(iii)", "Does 2x + y - 6 = 0, 4x - 2y - 4 = 0 have solutions? If so find them graphically.",
      "yes, one solution x = 2, y = 2", (_PAIR, _GRP), graph_pair, "2x + y - 6 = 0", "4x - 2y - 4 = 0", [0, 1, 2, 3, 4])
_c913("C9-13 Ex13.5-Q4(iv)", "Does 2x - 2y - 2 = 0, 4x - 4y - 5 = 0 have solutions? If so find them graphically.",
      "no solution: the lines are parallel", (_PAIR, _GRP), graph_pair, "2x - 2y - 2 = 0", "4x - 4y - 5 = 0", [0, 1, 2, 3, 4, 5])
_c913("C9-13 Ex13.5-Q5", "Half the perimeter of a rectangular garden is 36 m and the length is 4 m more than the width. Find the dimensions.",
      "length 20 m, width 16 m", (_PAIR, _WP13), story_pair, "half perimeter 36 m, length = width + 4 m", ["length x metres, width y metres"],
      [("half the perimeter", "x + y = 36"), ("length is 4 m more", "x - y = 4")],
      checks=[("half perimeter", "x + y", 36), ("length minus width", "x - y", 4), ("perimeter", "2*(x + y)", 72)], ans="length 20 m, width 16 m")
_c913("C9-13 Ex13.5-Q6(i)", "Given 2x + 3y - 8 = 0, write another linear equation so that the pair represents intersecting lines.",
      "for example 3x - 2y + 1 = 0", (_CON,), another_equation, "2x + 3y - 8 = 0", "intersecting")
_c913("C9-13 Ex13.5-Q6(ii)", "Given 2x + 3y - 8 = 0, write another linear equation so that the pair represents parallel lines.",
      "for example 4x + 6y - 15 = 0", (_CON,), another_equation, "2x + 3y - 8 = 0", "parallel")
_c913("C9-13 Ex13.5-Q6(iii)", "Given 2x + 3y - 8 = 0, write another linear equation so that the pair represents coincident lines.",
      "for example 4x + 6y - 16 = 0", (_CON,), another_equation, "2x + 3y - 8 = 0", "coincident")
_c913("C9-13 Ex13.5-Q7", "Mahavira's problem: 9 citrons and 7 wood-apples cost 107; 7 citrons and 9 wood-apples cost 101. Find the price of each (hint: add and subtract).",
      "citron 8, wood-apple 5", (_PAIR, _WP13), swapped_pair, "9x + 7y = 107", "7x + 9y = 101")
_c913("C9-13 Ex13.5-Q8", "5 pencils and 7 pens cost Rs 50; 7 pencils and 5 pens cost Rs 46. Find the cost of each pencil and pen.",
      "pencil Rs 3, pen Rs 5", (_PAIR, _WP13), swapped_pair, "5x + 7y = 50", "7x + 5y = 46")
_c913("C9-13 Ex13.5-Q9", "Find the height of the stool (picture: cat and stool together 85 cm; the stool is 25 cm taller than the cat).",
      "stool 55 cm (the cat is 30 cm); this is my reading of the picture", (_PAIR, _WP13), story_pair,
      "cat + stool = 85 cm and stool = cat + 25 cm (my reading of the figure)", ["stool x cm, cat y cm"],
      [("cat and stool together", "x + y = 85"), ("stool is 25 cm taller", "x - y = 25")],
      checks=[("together", "x + y", 85), ("difference", "x - y", 25)], ans="the stool is 55 cm high, the cat 30 cm")

# ---- End-of-chapter exercises ----
_c913("C9-13 End-Q1(i)", "The line y = 3x passes through (0, 0) and (2, 6). Identify its slope from the two points.",
      "slope = 6/2 = 3", (_SLO,), slope_points, {"O": (0, 0), "A": (2, 6)}, ("O", "A"))
_c913("C9-13 End-Q1(ii)", "What is the y-intercept of y = 3x? Explain its significance.",
      "0: the line passes through the origin (0, 0); at time 0 the water level is 0", (_SLO,), y_intercept, "y = 3x",
      "the tank starts empty: at 0 minutes the water level is 0 cm, and the line passes through the origin")
_c913("C9-13 End-Q1(iii)a", "The water level y cm after x minutes follows y = 3x. How high is the water after 5 minutes?",
      "15 cm", (_SLO, _WP13), eval_line, "3x", "x", 5)
_c913("C9-13 End-Q1(iii)b", "The water level y cm after x minutes follows y = 3x. How many minutes to reach 21 cm?",
      "7 minutes", (_SLO, _WP13), eval_line, "3x", "x", 21, given="y")
_c913("C9-13 End-Q1(iv)", "Without drawing, does (4, 10) lie on y = 3x? Justify.",
      "no: at x = 4 the line has y = 12, not 10", (_SLO,), point_on_rule, "3x", (4, 10))
_c913("C9-13 End-Q1(v)", "Where does the line y = 3x meet the line x = 3? Explain how you found the coordinates.",
      "x = 3, y = 9: the point (3, 9)", (_SLO, _PAIR), solve_pair, "y = 3x", "x = 3", "substitution", isolate=(2, "x"))
_c913("C9-13 End-Q2(i)", "F = 9C/5 + 32: draw the graph with Celsius on the x-axis and Fahrenheit on the y-axis (a table of points).",
      "points (-10, 14), (0, 32), (10, 50), (20, 68), (30, 86), (40, 104) lie on a line of slope 9/5", (_SLO, _GRP), temperature, "table")
_c913("C9-13 End-Q2(ii)", "F = 9C/5 + 32: if the temperature is 30 degrees Celsius, what is it in Fahrenheit?",
      "86 degrees Fahrenheit", (_SLO, _WP13), temperature, "30C")
_c913("C9-13 End-Q2(iii)", "F = 9C/5 + 32: if the temperature is 95 degrees Fahrenheit, what is it in Celsius?",
      "35 degrees Celsius", (_SLO, _WP13), temperature, "95F")
_c913("C9-13 End-Q2(iv)a", "F = 9C/5 + 32: what is 0 degrees Celsius in Fahrenheit?",
      "32 degrees Fahrenheit", (_SLO, _WP13), temperature, "0C")
_c913("C9-13 End-Q2(iv)b", "F = 9C/5 + 32: what is 0 degrees Fahrenheit in Celsius?",
      "-160/9, about -17.78 degrees Celsius", (_SLO, _WP13), temperature, "0F")
_c913("C9-13 End-Q2(v)", "F = 9C/5 + 32: is there a temperature that is numerically the same in Fahrenheit and Celsius?",
      "yes, -40 (F = C = -40)", (_SLO, _WP13), temperature, "same")
_c913("C9-13 End-Q3", "Solve 2x + y = 6 and 2x - y - 2 = 0 graphically.",
      "x = 2, y = 2: the lines meet at (2, 2)", (_PAIR, _GRP), graph_pair, "2x + y = 6", "2x - y - 2 = 0", [0, 1, 2, 3, 4])
_c913("C9-13 End-Q4", "Find the point of intersection of the lines shown on the cover page.",
      "cannot be solved from the chapter text: the cover-page figure is not in the PDF", (_PAIR,), cover_page_note)
_c913("C9-13 End-Q5", "Give a formula to find the x-intercept of the line y = mx + c.",
      "x = -c/m (m not 0)", (_SLO,), x_intercept_formula)
_c913("C9-13 End-Q6", "Plan A: Rs 50 + Rs 0.20 per minute; Plan B: Rs 30 + Rs 0.30 per minute. For how many minutes is A cheaper, B cheaper, and equal?",
      "A is cheaper for more than 200 minutes, B for fewer than 200 minutes, equal at 200 minutes", (_PAIR, _WP13), mobile_plans)
_c913("C9-13 End-Q7(i)", "How many lines exist that have a given slope?",
      "infinitely many (one for each y-intercept)", (_SLO,), lines_given_slope, 2, (1, 3), "i")
_c913("C9-13 End-Q7(ii)", "How many lines exist that have a given slope and pass through a given point?",
      "exactly one", (_SLO,), lines_given_slope, 2, (1, 3), "ii")
_c913("C9-13 End-Q8", "For what values of p does 4x + py + 8 = 0, 2x + 2y + 2 = 0 have a unique solution?",
      "every p except p = 4", (_CON,), unique_condition, "4x + p*y + 8 = 0", "2x + 2y + 2 = 0", "p")
_c913("C9-13 End-Q9", "Find a and b for which (a + b)x - 2by = 5a + 2b + 1 and 3x - y = 14 have infinitely many solutions.",
      "a = 5, b = 1", (_CON,), infinite_conditions)
_c913("C9-13 End-Q10", "Find k for which x + 2y = 3 and (k - 1)x + (k + 1)y = k + 3 are coincident lines.",
      "k = 3", (_CON,), coincident_k)
_c913("C9-13 End-Q11(i)", "Robot 1 starts at the origin and repeats 3 right, 4 up; Robot 2 starts at (10, 0) and repeats 1 right, 2 up. Do the paths intersect, and where?",
      "the straight lines y = (4/3)x and y = 2x - 20 meet at (30, 40), ahead of both robots; the real staircase paths first touch at (24, 28) and keep touching near there up to about (31, 40)", (_PAIR, _GRP), robot_story, (0, 0, 3, 4), (10, 0, 1, 2))
_c913("C9-13 End-Q11(ii)", "Robot 1 starts at (3, 0) and repeats 5 right, 5 up; Robot 2 starts at (7, 0) and repeats 5 right, 3 down. Do the paths intersect, and where?",
      "the straight lines (y = x - 3 and slope -3/5 from (7, 0)) meet at (9/2, 3/2), which is behind Robot 2's start (x = 7), so the paths do not meet there; as staircases they only overlap along y = 0 from (7, 0) to (8, 0)", (_PAIR, _GRP), robot_story, (3, 0, 5, 5), (7, 0, 5, -3))
_c913("C9-13 End-Q12", "Jacob's watch reads a minutes after 2 o'clock; 15 minutes later it reads b minutes after 3 o'clock; a is six times b. What time was it the second time?",
      "a = 54, b = 9: the second time was 9 minutes after 3 o'clock (3:09); the first look was at 2:54", (_PAIR, _WP13), story_pair,
      "2:a plus 15 minutes is 3:b, and a = 6b", ["a minutes after 2 o'clock the first time, b minutes after 3 o'clock the second time"],
      [("2:a + 15 minutes = 3:b means a + 15 = 60 + b", "a - b = 45"), ("a is six times b", "a - 6b = 0")], xv="a", yv="b",
      checks=[("fifteen minutes later", "a + 15 - 60", 9), ("a is six times b", "6*b", 54)], ans="3:09 (the first look was at 2:54)")
_c913("C9-13 End-Q13", "The digits of a two-digit number add to 15; the number with the digits interchanged exceeds the given number by 9. Find the number.",
      "78", (_PAIR, _WP13), digits_story, "digit sum 15; reversed number = number + 9", "x + y = 15", "y - x = 1",
      "(10y + x) - (10x + y) = 9 gives 9y - 9x = 9, and dividing by 9 gives",
      lambda t, u: t + u == 15 and (10 * u + t) - (10 * t + u) == 9, "the number is 78 (87 - 78 = 9)")
_c913("C9-13 End-Q14", "Cyclic quadrilateral ABCD: A = (x + 7), B = (y + 8), C = (3y + 23), D = (4x + 12) degrees. Find all four angles.",
      "A = 37, B = 48, C = 143, D = 132 degrees (x = 30, y = 40)", (_PAIR, _WP13), story_pair,
      "opposite angles of a cyclic quadrilateral add to 180 degrees", ["angles A = x + 7, B = y + 8, C = 3y + 23, D = 4x + 12"],
      [("A + C = 180: (x + 7) + (3y + 23) = 180", "x + 3y = 150"), ("B + D = 180: (y + 8) + (4x + 12) = 180", "4x + y = 160")],
      checks=[("A + C", "x + 7 + 3*y + 23", 180), ("B + D", "y + 8 + 4*x + 12", 180), ("all four angles", "x + 7 + y + 8 + 3*y + 23 + 4*x + 12", 360)],
      extra=lambda v: [("The angles", f"A = {v['x'] + 7}, B = {v['y'] + 8}, C = {3 * v['y'] + 23}, D = {4 * v['x'] + 12} degrees")],
      ans="A = 37, B = 48, C = 143, D = 132 degrees")
_c913("C9-13 End-Q15", "A train takes 6 hours less if its speed is 6 km/h more, and 6 hours more if its speed is 4 km/h less. Find the distance and the speed.",
      "speed 24 km/h, usual time 30 hours, distance 720 km", (_PAIR, _WP13), story_pair,
      "(speed + 6) x (time - 6) = distance and (speed - 4) x (time + 6) = distance", ["usual speed x km/h, usual time y hours, distance = xy"],
      [("(x + 6)(y - 6) = xy gives -6x + 6y = 36", "-x + y = 6"), ("(x - 4)(y + 6) = xy gives 6x - 4y = 24", "3x - 2y = 12")],
      checks=[("usual distance", "x*y", 720), ("faster by 6 km/h", "(x + 6)*(y - 6)", 720), ("slower by 4 km/h", "(x - 4)*(y + 6)", 720)],
      ans="speed 24 km/h, distance 720 km")
_c913("C9-13 End-Q16", "A father's age equals the sum of his four children's ages; after 20 years the children's sum will be twice the father's age. Find the father's age.",
      "the father is 40 years old", (_PAIR, _WP13), story_pair,
      "father's age = sum of four children's ages; after 20 years children's sum = 2 x father's age", ["father x years old, children's ages add to y"],
      [("father's age equals the sum", "x - y = 0"), ("after 20 years: y + 4 x 20 = 2(x + 20)", "-2x + y = -40")],
      checks=[("father equals the sum", "x - y", 0), ("children's sum after 20 years", "y + 4*20", 120), ("twice the father's age then", "2*(x + 20)", 120)],
      ans="the father is 40 years old")


# ----------------------------------------------------------------------------------------
# Class 10, Chapter 2: Polynomials (zeroes, graphs, relation between zeroes and coefficients)
# ----------------------------------------------------------------------------------------
def _z(x):
    """A number as this chapter writes it: fractions p/q, roots sqrt(15), 3sqrt(2)."""
    x = sp.nsimplify(x)
    return _fr(x) if x.is_Rational else _re.sub(r"\*", "", S(x))


def _zb(x):
    """A number inside a sum or product: negatives (and fractions in products) in brackets."""
    s = _z(x)
    return f"({s})" if s.startswith("-") else s


def _zp(x):
    s = _z(x)
    return f"({s})" if (s.startswith("-") or "/" in s or "sqrt" in s) else s


def _pol(text, var):
    """Parse a polynomial typed as in the book ('4s^2 - 4s + 1', '6x^2 - 3 - 7x') in the one variable var."""
    v = sp.Symbol(var)
    e = sp.expand(_pp(text))
    assert e.free_symbols <= {v}, f"{text} is not a polynomial in {var} alone"
    return v, e


def _poly_text(expr, var):
    """2x^2 - 8x + 6, with fractions as (1/2)x and roots as 3sqrt(2)x."""
    v = sp.Symbol(var)
    poly = sp.Poly(sp.expand(expr), v)
    items = []
    for k in range(poly.degree(), -1, -1):
        items.append((poly.coeff_monomial(v ** k), "" if k == 0 else (var if k == 1 else f"{var}^{k}")))
    return _lt(items, _z)


def _sub_text(text, var, val):
    """The polynomial as typed with the variable replaced by a number: x^2 - 3x - 4 at -1 -> (-1)^2 - 3 x (-1) - 4."""
    t = _ix(text).replace("**", "^").replace(" ", "")
    s_ = _z(val)
    wrap = s_.startswith("-") or "/" in s_ or "sqrt" in s_
    parts = _re.split(rf"(?<![A-Za-z]){_re.escape(var)}(?![A-Za-z])", t)
    out = ""
    for i, part in enumerate(parts):
        out += part
        if i < len(parts) - 1:
            out += f"({s_})" if wrap else s_
    out = out.replace("*", " x ")
    return _re.sub(r"(?<=[\w)])([+-])(?=[\w(])", r" \1 ", out)


def _real_zeroes(expr, var):
    """Distinct real zeroes with multiplicity: [(zero, multiplicity)], increasing."""
    v = sp.Symbol(var)
    rts = sp.roots(sp.Poly(sp.expand(expr), v))
    out = [(r, m) for r, m in rts.items() if r.is_real]
    out.sort(key=lambda t: float(t[0]))
    return out


def _factor_text(expr, var):
    f = sp.factor(expr)
    base, ex = f.as_base_exp()
    if ex.is_Integer and ex > 1 and base == sp.Symbol(var):
        return "(" + var + ")" * 1 + ("(" + var + ")") * (int(ex) - 1)
    return _pretty(S(f))


def _zapprox(x):
    """Exact when rational, else a 4-decimal approximation."""
    x = sp.nsimplify(x)
    return _fr(x) if x.is_Rational else f"{float(sp.re(x)):.4f}"


# ---- 2.1 values and zeroes ----
def poly_values(text, var, xs, name="p"):
    """Value of a polynomial at given numbers; a value 0 makes that number a zero."""
    v, e = _pol(text, var)
    steps = [("Polynomial", f"{name}({var}) = {_poly_text(e, var)}")]
    zeroes = []
    for k in xs:
        k = sp.nsimplify(k)
        val = sp.expand(e.subs(v, k))
        steps.append((f"Replace {var} by {_z(k)}", f"{name}({_z(k)}) = {_sub_text(text, var, k)} = {_z(val)}"))
        if val == 0:
            zeroes.append(k)
            steps.append((f"{name}({_z(k)}) = 0", f"so {_z(k)} is a zero of the polynomial"))
    assert all(sp.expand(e.subs(v, z)) == 0 for z in zeroes)
    return steps


def zero_of_linear(text, var="x"):
    """Zero of a linear polynomial: put p(k) = 0 and solve for k."""
    v, e = _pol(text, var)
    poly = sp.Poly(e, v)
    assert poly.degree() == 1
    a, b = poly.coeff_monomial(v), poly.coeff_monomial(1)
    k = sp.Symbol("k")
    sol = sp.solve(a * k + b - 0, k)
    assert sol == [-b / a] and sp.expand(e.subs(v, -b / a)) == 0
    return [("Linear polynomial", f"p({var}) = {_poly_text(e, var)}, so a = {_z(a)} and b = {_z(b)}"),
            ("k is a zero when p(k) = 0", f"{_sub_text(text, var, sp.Symbol('k'))} = 0"),
            ("Solve for k", f"{_z(a)}k = {_z(-b)}, so k = {_z(-b / a)}"),
            ("Check by substituting", f"p({_z(-b / a)}) = {_sub_text(text, var, -b / a)} = 0")]


def zero_of_linear_general():
    """The zero of ax + b is -b/a, from a k + b = 0."""
    a, b, k = sp.symbols("a b k")
    sol = sp.solve(a * k + b, k)
    assert sol == [-b / a]
    assert sp.simplify((a * (-b / a) + b)) == 0
    return [("p(x) = ax + b with a not 0; k is a zero if p(k) = 0", "a k + b = 0"),
            ("Subtract b from both sides", "a k = -b"),
            ("Divide by a (a is not 0)", "k = -b/a"),
            ("In words", "zero = -(constant term) / (coefficient of x)")]


# ---- 2.2 graphs and zeroes ----
def linear_graph_zero(text, var, xs):
    """A straight-line graph meets the x-axis at one point; its x-coordinate is the zero."""
    v, e = _pol(text, var)
    poly = sp.Poly(e, v)
    assert poly.degree() == 1
    a, b = poly.coeff_monomial(v), poly.coeff_monomial(1)
    pts = [(sp.nsimplify(k), sp.expand(e.subs(v, k))) for k in xs]
    z = -b / a
    steps = [("The graph of y = " + _poly_text(e, var), "a straight line, so two points are enough"),
             ("Two points from a table", "; ".join(f"{var} = {_z(k)}, y = {_z(y)}" for k, y in pts))]
    lo, hi = sorted([float(k) for k, _ in pts])[:2]
    steps.append(("The line meets the x-axis where y = 0", f"{_poly_text(e, var)} = 0 gives {var} = {_z(z)}"))
    lo_i = int(sp.floor(z))
    y_lo, y_hi = sp.expand(e.subs(v, lo_i)), sp.expand(e.subs(v, lo_i + 1))
    assert y_lo * y_hi < 0
    steps.append(("Where does it cross?",
                  f"y changes sign: y = {_z(y_lo)} at {var} = {lo_i} and y = {_z(y_hi)} at {var} = {lo_i + 1}"
                  + (f", so it crosses exactly mid-way, at {_z(z)}" if z == sp.Rational(2 * lo_i + 1, 2) else f", so it crosses at {_z(z)}")))
    steps.append(("Point where the graph meets the x-axis", f"({_z(z)}, 0)"))
    steps.append(("Zero of the polynomial = x-coordinate of that point", f"zero of {_poly_text(e, var)} is {_z(z)}"))
    assert sp.expand(e.subs(v, z)) == 0 and all(sp.expand(e.subs(v, k)) == y for k, y in pts)
    return steps


def factor_zeroes(text, var, xs=None, name="p", note=None):
    """Zeroes of a polynomial from its factors (and, if given, a table of values): the zeroes are the x-coordinates
    where the graph meets the x-axis."""
    v, e = _pol(text, var)
    steps = [("Polynomial", f"y = {_poly_text(e, var)}")]
    if xs is not None:
        vals = [sp.expand(e.subs(v, sp.nsimplify(k))) for k in xs]
        steps.append((f"Table of values, {var}", ", ".join(_z(k) for k in xs)))
        steps.append(("y", ", ".join(_z(y) for y in vals)))
        tz = [sp.nsimplify(k) for k, y in zip(xs, vals) if y == 0]
        steps.append(("Where y = 0 (the graph is on the x-axis)", ", ".join(f"{var} = {_z(k)}" for k in tz)))
    fac = _factor_text(e, var)
    steps.append(("Factorise", f"{_poly_text(e, var)} = {fac}"))
    zs = _real_zeroes(e, var)
    steps.append(("A product is 0 when a factor is 0", " or ".join(f"{var} = {_z(z)}" for z, _ in zs)))
    names = ", ".join(_z(z) for z, _ in zs)
    steps.append(("Zeroes of the polynomial", names + (f" (the factor for {_z(zs[0][0])} is repeated, still one zero)"
                                                   if len(zs) == 1 and zs[0][1] > 1 else "")))
    for z, _ in zs:
        assert sp.expand(e.subs(v, z)) == 0
    if xs is not None:
        assert set(tz) <= {z for z, _ in zs}
        steps.append(("Are there other zeroes?", f"no: the factors give only {len(zs)} zeroes, so the table showed all of them"
                      if set(tz) == {z for z, _ in zs} else "yes, see the factors"))
    if note:
        steps.append(("Note", note))
    steps.append(("Number of zeroes against the degree", f"{len(zs)} distinct zero{'' if len(zs) == 1 else 'es'}; the degree is {sp.Poly(e, v).degree()}, "
                  "and a polynomial of degree n has at most n zeroes"))
    assert len(zs) <= sp.Poly(e, v).degree()
    return steps


def quadratic_zero_cases(polys, var="x"):
    """The three cases of the parabola y = ax^2 + bx + c (my sample polynomials, one for each case)."""
    steps = []
    kinds = []
    for text in polys:
        v, e = _pol(text, var)
        poly = sp.Poly(e, v)
        a, b, c = (poly.coeff_monomial(v ** 2), poly.coeff_monomial(v), poly.coeff_monomial(1))
        d = b * b - 4 * a * c
        zs = _real_zeroes(e, var)
        n = len(zs)
        shape = "opens upwards (a > 0)" if a > 0 else "opens downwards (a < 0)"
        if n == 2:
            case, txt = "Case (i)", "the graph cuts the x-axis at two distinct points A and A'"
        elif n == 1:
            case, txt = "Case (ii)", "the graph cuts the x-axis at two coincident points, so it just touches it at one point A"
        else:
            case, txt = "Case (iii)", "the graph is completely above or completely below the x-axis, so it never meets it"
        steps.append((f"{_poly_text(e, var)} (my example, not in the book)", f"{shape}; {txt}"))
        steps.append(("   zeroes (x-coordinates of the meeting points)", ", ".join(_z(z) for z, _ in zs) if zs else "none"))
        steps.append(("   my check: b^2 - 4ac", f"{_z(d)}, {'positive' if d > 0 else 'zero' if d == 0 else 'negative'}"))
        steps.append(("   Result", f"{case}: {'two zeroes' if n == 2 else 'one zero' if n == 1 else 'no zero'}"))
        kinds.append(n)
        assert (d > 0) == (n == 2) and (d == 0) == (n == 1) and (d < 0) == (n == 0)
    steps.append(("So a quadratic polynomial has", "two distinct zeroes, two equal zeroes (one zero), or no zero: at most 2 zeroes"))
    return steps


def graph_zero_count(events, source="my reading of the figure"):
    """Number of zeroes of p(x) from its graph: one per point where the graph meets the x-axis.
    events: short descriptions of each meeting point, read from the figure (empty list: the graph never meets the axis)."""
    n = len(events)
    steps = [("A zero of p(x) is the x-coordinate of a point where y = p(x) meets the x-axis", f"({source})")]
    if n == 0:
        steps.append(("Meeting points with the x-axis", "none: the graph stays on one side of the x-axis"))
    for i, ev in enumerate(events, 1):
        steps.append((f"Meeting point {i}", ev))
    steps.append(("Number of zeroes = number of meeting points", f"{n}" if n else "0"))
    return steps


# ---- 2.3 relation between zeroes and coefficients ----
def _split_pair(a, b, c):
    """Integers m, n with m + n = b and m n = a c (the middle term b x is split as m x + n x), larger |.| first."""
    ac = a * c
    cands = [(m, b - m) for m in range(-abs(ac) - abs(b) - 1, abs(ac) + abs(b) + 2) if m != 0 and (b - m) != 0 and m * (b - m) == ac]
    cands = [(m, n) for m, n in cands if abs(m) >= abs(n)]
    cands.sort(key=lambda t: (-abs(t[0]), -t[0]))
    return cands[0] if cands else None


def quad_zero_relation(text, var="x", shown=None):
    """Find the zeroes of a quadratic polynomial by factorising, then verify
    sum of zeroes = -b/a and product of zeroes = c/a."""
    v, e = _pol(text, var)
    poly = sp.Poly(e, v)
    assert poly.degree() == 2
    a, b, c = poly.coeff_monomial(v ** 2), poly.coeff_monomial(v), poly.coeff_monomial(1)
    steps = [("Quadratic polynomial", f"p({var}) = {shown or text}"),
             ("In standard form ax^2 + bx + c", f"{_poly_text(e, var)}, so a = {_z(a)}, b = {_z(b)}, c = {_z(c)}")]
    zs = []
    for z, m in _real_zeroes(e, var):
        zs += [z] * m
    assert len(zs) == 2, "this solver needs two real zeroes"
    if c == 0:
        fac = _factor_text(e, var)
        steps.append(("c = 0, so take out the common factor", f"{_poly_text(e, var)} = {fac}"))
    elif b == 0:
        r = sp.sqrt(-c / a) if -c / a > 0 else None
        assert r is not None
        steps.append(("b = 0: use a^2 - b^2 = (a - b)(a + b)",
                      f"{_poly_text(e, var)} = {var}^2 - ({_z(r)})^2 = ({var} - {_z(r)})({var} + {_z(r)})"
                      if a == 1 else f"{_poly_text(e, var)} = {_z(a)}({var} - {_z(r)})({var} + {_z(r)})"))
    else:
        mn = _split_pair(int(a), int(b), int(c))
        assert mn is not None and all(isinstance(t, int) for t in mn)
        m_, n_ = mn
        split = _lt([(a, f"{var}^2"), (m_, var), (n_, var), (c, "")], _z)
        steps.append(("Split the middle term (product ac, sum b)",
                      f"ac = {_z(a * c)}, b = {_z(b)}: the numbers are {m_} and {n_}"))
        steps.append(("Rewrite", f"{_poly_text(e, var)} = {split}"))
        steps.append(("Factorise", f"= {_factor_text(e, var)}"))
    steps.append((f"p({var}) = 0 when a factor is 0", " or ".join(f"{var} = {_z(z)}" for z in dict.fromkeys(zs))))
    if zs[0] == zs[1]:
        steps.append(("Both factors give the same value", f"so the two zeroes are equal: {_z(zs[0])} and {_z(zs[1])}"))
    steps.append(("Zeroes of the polynomial", f"{_z(zs[0])} and {_z(zs[1])}"))
    for z in zs:
        assert sp.expand(e.subs(v, z)) == 0
    s = sp.simplify(zs[0] + zs[1])
    pr = sp.simplify(zs[0] * zs[1])
    steps.append(("Sum of zeroes", f"{_z(zs[0])} + {_zb(zs[1])} = {_z(s)}"))
    steps.append(("   -b/a", f"-({_z(b)})/{_z(a)} = {_z(-b / a)}"))
    steps.append(("Product of zeroes", f"{_zp(zs[0])} x {_zp(zs[1])} = {_z(pr)}"))
    steps.append(("   c/a", f"{_z(c)}/{_z(a)} = {_z(c / a)}"))
    assert sp.simplify(s - (-b / a)) == 0 and sp.simplify(pr - c / a) == 0
    steps.append(("Relationship verified", "sum of zeroes = -b/a = -(coefficient of x)/(coefficient of x^2); "
                  "product of zeroes = c/a = (constant term)/(coefficient of x^2)"))
    return steps


def quad_from_sum_product(S_text, P_text, a=1, var="x"):
    """A quadratic polynomial with the given sum and product of zeroes: a x^2 + b x + c with -b/a = sum and c/a = product."""
    s_, p_ = _pp(S_text), _pp(P_text)
    s_, p_ = sp.nsimplify(s_), sp.nsimplify(p_)
    a = sp.nsimplify(a)
    b, c = sp.nsimplify(-a * s_), sp.nsimplify(a * p_)
    x = sp.Symbol(var)
    poly = a * x ** 2 + b * x + c
    steps = [("Given", f"sum of zeroes = {_z(s_)}, product of zeroes = {_z(p_)}"),
             ("For a x^2 + b x + c: sum = -b/a and product = c/a", f"-b/a = {_z(s_)} and c/a = {_z(p_)}"),
             ("Choose a", f"a = {_z(a)}" + ("" if a == 1 else " (to clear the fractions)")),
             ("Then b = -a(sum) and c = a(product)", f"b = {_z(b)}, c = {_z(c)}"),
             ("Quadratic polynomial", _poly_text(poly, var))]
    # independent check: the zeroes of the polynomial (real or not) really have this sum and product
    r1, r2 = sp.solve(poly, x)
    assert sp.simplify(r1 + r2 - s_) == 0 and sp.simplify(r1 * r2 - p_) == 0
    d = sp.nsimplify(b * b - 4 * a * c)
    k = sp.Symbol("k")
    steps.append(("Check: sum = -b/a and product = c/a", f"-({_z(b)})/{_z(a)} = {_z(-b / a)} and {_z(c)}/{_z(a)} = {_z(c / a)}"))
    steps.append(("Any other such polynomial", f"k({_poly_text(poly / a, var)}) with k a real number not 0"))
    if d < 0:
        steps.append(("My note, not in the book", f"b^2 - 4ac = {_z(d)} is negative: this polynomial has no real zero, "
                      "so its graph never meets the x-axis; the sum and product formulas still hold for its complex zeroes"))
    else:
        zr = " and ".join(_zapprox(z) for z in sorted([r1, r2], key=lambda t: float(sp.re(t))))
        steps.append(("My check: the zeroes" + ("" if all(sp.nsimplify(z).is_Rational for z in (r1, r2)) else " (approximately)"), zr))
    return steps


def cubic_zero_relation(text, zeroes, var="x"):
    """Verify that the given numbers are the zeroes of a cubic polynomial, then the three relations:
    sum = -b/a, sum of products in pairs = c/a, product = -d/a."""
    v, e = _pol(text, var)
    poly = sp.Poly(e, v)
    assert poly.degree() == 3
    a, b, c, d = (poly.coeff_monomial(v ** 3), poly.coeff_monomial(v ** 2), poly.coeff_monomial(v), poly.coeff_monomial(1))
    zs = [sp.nsimplify(_pp(z)) for z in zeroes]
    steps = [("Cubic polynomial", f"p({var}) = {text}"),
             ("Compare with ax^3 + bx^2 + cx + d", f"a = {_z(a)}, b = {_z(b)}, c = {_z(c)}, d = {_z(d)}")]
    for z in zs:
        val = sp.expand(e.subs(v, z))
        steps.append((f"p({_z(z)})", f"{_sub_text(text, var, z)} = {_z(val)}"))
        assert val == 0
    steps.append(("All three are zeroes", f"{_z(zs[0])}, {_z(zs[1])}, {_z(zs[2])} (a cubic has at most 3 zeroes, so these are all of them)"))
    assert len(set(zs)) == 3
    al, be, ga = zs
    s1, s2, s3 = al + be + ga, al * be + be * ga + ga * al, al * be * ga
    steps.append(("Take alpha, beta, gamma as", f"alpha = {_z(al)}, beta = {_z(be)}, gamma = {_z(ga)}"))
    steps.append(("alpha + beta + gamma", f"{_z(al)} + {_zb(be)} + {_zb(ga)} = {_z(s1)}"))
    steps.append(("   -b/a", f"-({_z(b)})/{_z(a)} = {_z(-b / a)}"))
    steps.append(("alpha beta + beta gamma + gamma alpha", f"{_zp(al)} x {_zp(be)} + {_zp(be)} x {_zp(ga)} + {_zp(ga)} x {_zp(al)} = {_z(s2)}"))
    steps.append(("   c/a", f"{_z(c)}/{_z(a)} = {_z(c / a)}"))
    steps.append(("alpha beta gamma", f"{_zp(al)} x {_zp(be)} x {_zp(ga)} = {_z(s3)}"))
    steps.append(("   -d/a", f"-({_z(d)})/{_z(a)} = {_z(-d / a)}"))
    assert s1 == -b / a and s2 == c / a and s3 == -d / a
    steps.append(("Relationships verified", "alpha + beta + gamma = -b/a, alpha beta + beta gamma + gamma alpha = c/a, alpha beta gamma = -d/a"))
    return steps


def vieta_quadratic_proof():
    """Why sum = -b/a and product = c/a: compare ax^2 + bx + c with k(x - alpha)(x - beta)."""
    x, a, b, c, k, al, be = sp.symbols("x a b c k alpha beta")
    rhs = sp.expand(k * (x - al) * (x - be))
    p = sp.Poly(rhs, x)
    assert sp.expand(p.coeff_monomial(x ** 2) - k) == 0
    assert sp.expand(p.coeff_monomial(x) + k * (al + be)) == 0
    assert sp.expand(p.coeff_monomial(1) - k * al * be) == 0
    # direct check of the final formulas: substitute a = k, b = -k(al+be), c = k al be
    assert sp.simplify(-(-k * (al + be)) / k - (al + be)) == 0
    assert sp.simplify((k * al * be) / k - al * be) == 0
    return [("x - alpha and x - beta are factors of p(x) = ax^2 + bx + c", "so ax^2 + bx + c = k(x - alpha)(x - beta), k a constant"),
            ("Expand the right side", "= k[x^2 - (alpha + beta)x + alpha beta] = kx^2 - k(alpha + beta)x + k alpha beta"),
            ("Compare coefficients of x^2, x and the constant term", "a = k, b = -k(alpha + beta), c = k alpha beta"),
            ("Sum of zeroes", "alpha + beta = -b/k = -b/a"),
            ("Product of zeroes", "alpha beta = c/k = c/a")]


def vieta_cubic_proof():
    """The three relations for a cubic ax^3 + bx^2 + cx + d (the book states them without proof):
    compare with a(x - alpha)(x - beta)(x - gamma)."""
    x, a, al, be, ga = sp.symbols("x a alpha beta gamma")
    p = sp.Poly(sp.expand(a * (x - al) * (x - be) * (x - ga)), x)
    b_, c_, d_ = p.coeff_monomial(x ** 2), p.coeff_monomial(x), p.coeff_monomial(1)
    assert sp.expand(b_ + a * (al + be + ga)) == 0
    assert sp.expand(c_ - a * (al * be + be * ga + ga * al)) == 0
    assert sp.expand(d_ + a * al * be * ga) == 0
    return [("If alpha, beta, gamma are the zeroes of ax^3 + bx^2 + cx + d", "ax^3 + bx^2 + cx + d = a(x - alpha)(x - beta)(x - gamma)"),
            ("Expand the right side (my symbolic check, the book states the result without proof)",
             "a[x^3 - (alpha + beta + gamma)x^2 + (alpha beta + beta gamma + gamma alpha)x - alpha beta gamma]"),
            ("Compare coefficients", "b = -a(alpha + beta + gamma), c = a(alpha beta + beta gamma + gamma alpha), d = -a alpha beta gamma"),
            ("So", "alpha + beta + gamma = -b/a, alpha beta + beta gamma + gamma alpha = c/a, alpha beta gamma = -d/a")]


# ---------------------------------------------------------------------------------------
# Class 10, Chapter 2: registered questions.
# (the book gives no answer key in this PDF; every answer below is computed and checked by the solver itself,
#  except the graph questions, which are my reading of the figures)
# ---------------------------------------------------------------------------------------
_T_C102 = "polynomials"
_VAL, _ZER, _GRF, _REL, _CST = "values-and-zeroes", "zeroes", "graphs", "zeroes-and-coefficients", "construct-polynomial"


def _c102(qid, question, answer, tags, fn, *args, **kwargs):
    alg_register(10, _T_C102, f"[{qid}] {question}", answer, tags=tags, args=args, kwargs=kwargs)(fn)


# ---- 2.1 Introduction ----
_c102("C10-2 2.1-a", "Text: for p(x) = x^2 - 3x - 4 find the value of p(x) at x = 2 and at x = 0.",
      "p(2) = -6 and p(0) = -4", (_VAL,), poly_values, "x^2 - 3x - 4", "x", [2, 0])
_c102("C10-2 2.1-b", "Text: for p(x) = x^2 - 3x - 4 find p(-1) and p(4). What are -1 and 4 called?",
      "p(-1) = 0 and p(4) = 0, so -1 and 4 are zeroes of p(x)", (_VAL, _ZER), poly_values, "x^2 - 3x - 4", "x", [-1, 4])
_c102("C10-2 2.1-c", "Text: if k is a zero of the linear polynomial 2x + 3, find k.",
      "k = -3/2", (_ZER,), zero_of_linear, "2x + 3")
_c102("C10-2 2.1-d", "Text: find the zero of the linear polynomial ax + b (a not 0) in terms of a and b.",
      "k = -b/a, that is -(constant term)/(coefficient of x)", (_ZER,), zero_of_linear_general)

# ---- 2.2 Geometrical meaning of the zeroes of a polynomial ----
_c102("C10-2 2.2-a", "Text: the graph of y = 2x + 3 passes through (-2, -1) and (2, 7). Where does it meet the x-axis, and how does that relate to the zero of 2x + 3?",
      "it meets the x-axis at (-3/2, 0); the zero of 2x + 3 is -3/2", (_GRF, _ZER), linear_graph_zero, "2x + 3", "x", [-2, 2])
_c102("C10-2 2.2-b", "Text, Table 2.1: complete the table of y = x^2 - 3x - 4 for x = -2, -1, 0, 1, 2, 3, 4, 5 and read off the zeroes.",
      "y = 6, 0, -4, -6, -6, -4, 0, 6; the zeroes are -1 and 4", (_GRF, _ZER), factor_zeroes, "x^2 - 3x - 4", "x", [-2, -1, 0, 1, 2, 3, 4, 5])
_c102("C10-2 2.2-c", "Text: the three cases of the graph of a quadratic polynomial (two zeroes, one zero, no zero), shown with sample polynomials of my own.",
      "x^2 - 3x - 4: two zeroes; x^2 - 2x + 1: one zero; x^2 + 1: no zero", (_GRF, _ZER), quadratic_zero_cases, ["x^2 - 3x - 4", "x^2 - 2x + 1", "x^2 + 1"])
_c102("C10-2 2.2-d", "Text, Table 2.2: complete the table of y = x^3 - 4x for x = -2, -1, 0, 1, 2 and find the zeroes.",
      "y = 0, 3, 0, -3, 0; the zeroes are -2, 0 and 2", (_GRF, _ZER), factor_zeroes, "x^3 - 4x", "x", [-2, -1, 0, 1, 2])
_c102("C10-2 2.2-e", "Text: find the zeroes of the cubic polynomial x^3 (Fig. 2.7).",
      "0 is the only zero", (_GRF, _ZER), factor_zeroes, "x^3", "x")
_c102("C10-2 2.2-f", "Text: find the zeroes of the cubic polynomial x^3 - x^2 (Fig. 2.8).",
      "the zeroes are 0 and 1", (_GRF, _ZER), factor_zeroes, "x^3 - x^2", "x")

# ---- Example 1: number of zeroes from a graph (Fig. 2.9) ----
_c102("C10-2 Eg1(i)", "Example 1(i): from the graph in Fig. 2.9(i), find the number of zeroes of p(x).",
      "1 zero", (_GRF,), graph_zero_count, ["the curve rises from the lower left and cuts the x-axis once, to the left of the origin, then stays above it"])
_c102("C10-2 Eg1(ii)", "Example 1(ii): from the graph in Fig. 2.9(ii), find the number of zeroes of p(x).",
      "2 zeroes", (_GRF,), graph_zero_count, ["the curve (opening downwards) cuts the x-axis going up, to the left of the y-axis", "it comes down and cuts the x-axis again, to the right of the y-axis"])
_c102("C10-2 Eg1(iii)", "Example 1(iii): from the graph in Fig. 2.9(iii), find the number of zeroes of p(x). (Why?)",
      "3 zeroes", (_GRF,), graph_zero_count, ["the curve cuts the x-axis going up, to the left", "it comes down and cuts the x-axis again, dipping below it", "it rises and cuts the x-axis a third time"])
_c102("C10-2 Eg1(iv)", "Example 1(iv): from the graph in Fig. 2.9(iv), find the number of zeroes of p(x). (Why?)",
      "1 zero", (_GRF,), graph_zero_count, ["the straight line cuts the x-axis once (a linear polynomial has exactly one zero)"])
_c102("C10-2 Eg1(v)", "Example 1(v): from the graph in Fig. 2.9(v), find the number of zeroes of p(x). (Why?)",
      "1 zero", (_GRF,), graph_zero_count, ["the curve opens upwards and only touches the x-axis at one point, without going below it (two coincident meeting points)"])
_c102("C10-2 Eg1(vi)", "Example 1(vi): from the graph in Fig. 2.9(vi), find the number of zeroes of p(x). (Why?)",
      "4 zeroes", (_GRF,), graph_zero_count, ["the curve cuts the x-axis going up, just left of the origin", "it comes down and cuts the x-axis, dipping below it", "it rises and cuts the x-axis again", "it comes down and cuts the x-axis a fourth time, on the right"])

# ---- Exercise 2.1 ----
_c102("C10-2 Ex2.1-Q1(i)", "Exercise 2.1 Q1(i): the graph of y = p(x) is Fig. 2.10(i). Find the number of zeroes of p(x).",
      "0 zeroes", (_GRF,), graph_zero_count, [])
_c102("C10-2 Ex2.1-Q1(ii)", "Exercise 2.1 Q1(ii): the graph of y = p(x) is Fig. 2.10(ii). Find the number of zeroes of p(x).",
      "1 zero", (_GRF,), graph_zero_count, ["the curve stays below the x-axis on the left, then rises and cuts the x-axis once on the right"])
_c102("C10-2 Ex2.1-Q1(iii)", "Exercise 2.1 Q1(iii): the graph of y = p(x) is Fig. 2.10(iii). Find the number of zeroes of p(x).",
      "3 zeroes", (_GRF,), graph_zero_count, ["the curve cuts the x-axis going up, on the left", "it comes down and cuts the x-axis, dipping below it", "it rises and cuts the x-axis a third time"])
_c102("C10-2 Ex2.1-Q1(iv)", "Exercise 2.1 Q1(iv): the graph of y = p(x) is Fig. 2.10(iv). Find the number of zeroes of p(x).",
      "2 zeroes", (_GRF,), graph_zero_count, ["the curve (opening upwards) cuts the x-axis coming down, to the left of the y-axis", "it cuts the x-axis again going up, still to the left of the y-axis"])
_c102("C10-2 Ex2.1-Q1(v)", "Exercise 2.1 Q1(v): the graph of y = p(x) is Fig. 2.10(v). Find the number of zeroes of p(x).",
      "4 zeroes", (_GRF,), graph_zero_count, ["the curve cuts the x-axis going up, on the left", "it comes down and cuts the x-axis, dipping below it near the y-axis", "it rises and cuts the x-axis again", "it comes down and cuts the x-axis a fourth time, on the right"])
_c102("C10-2 Ex2.1-Q1(vi)", "Exercise 2.1 Q1(vi): the graph of y = p(x) is Fig. 2.10(vi). Find the number of zeroes of p(x).",
      "3 zeroes", (_GRF,), graph_zero_count, ["the curve cuts the x-axis going up, on the left", "it comes down and touches the x-axis at one point without going below it", "it rises, falls and touches the x-axis again on the right, then rises"])

# ---- 2.3 Relationship between zeroes and coefficients ----
_c102("C10-2 2.3-a", "Text: find the zeroes of 2x^2 - 8x + 6 and compare their sum and product with the coefficients.",
      "zeroes 1 and 3; sum 4 = -(-8)/2 and product 3 = 6/2", (_REL,), quad_zero_relation, "2x^2 - 8x + 6")
_c102("C10-2 2.3-b", "Text: find the zeroes of 3x^2 + 5x - 2 and compare their sum and product with the coefficients.",
      "zeroes 1/3 and -2; sum -5/3 = -(5)/3 and product -2/3 = -2/3", (_REL,), quad_zero_relation, "3x^2 + 5x - 2")
_c102("C10-2 2.3-c", "Text: if alpha and beta are the zeroes of ax^2 + bx + c, show that alpha + beta = -b/a and alpha beta = c/a.",
      "alpha + beta = -b/a and alpha beta = c/a", (_REL,), vieta_quadratic_proof)
_c102("C10-2 Eg2", "Example 2: find the zeroes of x^2 + 7x + 10 and verify the relationship between the zeroes and the coefficients.",
      "zeroes -2 and -5; sum -7 = -(7)/1, product 10 = 10/1", (_REL,), quad_zero_relation, "x^2 + 7x + 10")
_c102("C10-2 Eg3", "Example 3: find the zeroes of x^2 - 3 and verify the relationship between the zeroes and the coefficients.",
      "zeroes sqrt(3) and -sqrt(3); sum 0 = -(0)/1, product -3 = -3/1", (_REL,), quad_zero_relation, "x^2 - 3")
_c102("C10-2 Eg4", "Example 4: find a quadratic polynomial the sum and product of whose zeroes are -3 and 2 respectively.",
      "x^2 + 3x + 2 (or any k(x^2 + 3x + 2))", (_CST,), quad_from_sum_product, "-3", "2", a=1)
_c102("C10-2 2.3-d", "Text: verify that 4, -2, 1/2 are the zeroes of 2x^3 - 5x^2 - 14x + 8 and check the three relations with the coefficients.",
      "sum 5/2 = -(-5)/2; sum of products in pairs -7 = -14/2; product -4 = -(8)/2", (_REL,), cubic_zero_relation, "2x^3 - 5x^2 - 14x + 8", ["4", "-2", "1/2"])
_c102("C10-2 2.3-e", "Text: if alpha, beta, gamma are the zeroes of ax^3 + bx^2 + cx + d, show the three relations (the book states them).",
      "alpha + beta + gamma = -b/a; alpha beta + beta gamma + gamma alpha = c/a; alpha beta gamma = -d/a", (_REL,), vieta_cubic_proof)
_c102("C10-2 Eg5", "Example 5: verify that 3, -1, -1/3 are the zeroes of 3x^3 - 5x^2 - 11x - 3, then verify the relationship between the zeroes and the coefficients.",
      "all three are zeroes; sum 5/3 = -(-5)/3; sum of products in pairs -11/3 = -11/3; product 1 = -(-3)/3", (_REL,), cubic_zero_relation, "3x^3 - 5x^2 - 11x - 3", ["3", "-1", "-1/3"])

# ---- Exercise 2.2 ----
_Q1 = [("i", "x^2 - 2x - 8", "x", "zeroes 4 and -2; sum 2 = -(-2)/1, product -8 = -8/1"),
       ("ii", "4s^2 - 4s + 1", "s", "zeroes 1/2 and 1/2; sum 1 = -(-4)/4, product 1/4 = 1/4"),
       ("iii", "6x^2 - 3 - 7x", "x", "zeroes 3/2 and -1/3; sum 7/6 = -(-7)/6, product -1/2 = -3/6"),
       ("iv", "4u^2 + 8u", "u", "zeroes 0 and -2; sum -2 = -(8)/4, product 0 = 0/4"),
       ("v", "t^2 - 15", "t", "zeroes sqrt(15) and -sqrt(15); sum 0 = -(0)/1, product -15 = -15/1"),
       ("vi", "3x^2 - x - 4", "x", "zeroes 4/3 and -1; sum 1/3 = -(-1)/3, product -4/3 = -4/3")]
for _q1i, _q1p, _q1v, _q1a in _Q1:
    _c102(f"C10-2 Ex2.2-Q1({_q1i})", f"Exercise 2.2 Q1({_q1i}): find the zeroes of {_q1p} and verify the relationship between the zeroes and the coefficients.",
          _q1a, (_REL,), quad_zero_relation, _q1p, _q1v)

_Q2 = [("i", "1/4", "-1", 4, "4x^2 - x - 4"),
       ("ii", "sqrt(2)", "1/3", 3, "3x^2 - 3sqrt(2)x + 1"),
       ("iii", "0", "sqrt(5)", 1, "x^2 + sqrt(5)"),
       ("iv", "1", "1", 1, "x^2 - x + 1"),
       ("v", "-1/4", "1/4", 4, "4x^2 + x + 1"),
       ("vi", "4", "1", 1, "x^2 - 4x + 1")]
for _q2i, _q2s, _q2p, _q2a, _q2ans in _Q2:
    _c102(f"C10-2 Ex2.2-Q2({_q2i})", f"Exercise 2.2 Q2({_q2i}): find a quadratic polynomial with sum of zeroes {_q2s} and product of zeroes {_q2p}.",
          _q2ans, (_CST,), quad_from_sum_product, _q2s, _q2p, a=_q2a)


# ---------------------------------------------------------------------------------------
# Class 10, Chapter 3 (Pair of Linear Equations in Two Variables): new solvers.
# (the Class 9 solvers solve_pair, solve_pair_both, classify_pair, graph_pair, story_pair, another_equation,
#  digits_story and ex10_digits are reused for most questions)
# ---------------------------------------------------------------------------------------
def pair_degenerate(e1, e2, method="substitution", isolate=None, eliminate=None, xv="x", yv="y", fmt=None, labels=("(1)", "(2)")):
    """Substitution or elimination on a pair with no unique solution: both variables vanish and we get a true
    statement (infinitely many solutions) or a false one (no solution)."""
    fmt = fmt or _fr
    (a1, b1, c1), (a2, b2, c2) = _pair_eqs(e1, e2, xv, yv)
    k1, k2 = -c1, -c2
    assert a1 * b2 - a2 * b1 == 0, "this pair has a unique solution; use solve_pair"
    l1, l2 = labels
    steps = [("The pair of equations", f"{l1} {_eqk(a1, b1, k1, xv, yv, fmt)};  {l2} {_eqk(a2, b2, k2, xv, yv, fmt)}")]
    eqs = [(a1, b1, k1), (a2, b2, k2)]
    lab = (l1, l2)
    if method == "substitution":
        if isolate:
            i, var = isolate[0] - 1, isolate[1]
        else:
            i, var = 0, (xv if (a1 != 0 and a2 != 0) else yv)
        j = 1 - i
        other = yv if var == xv else xv
        a, b, k = eqs[i]
        cv, co = (a, b) if var == xv else (b, a)
        p, q = -co / cv, k / cv
        expr = _lin(p, q, other, const_first=True, fmt=fmt)
        steps.append((f"From {lab[i]} write {var} in terms of {other}", f"{var} = {expr}"))
        a_, b_, k_ = eqs[j]
        cj, coj = (a_, b_) if var == xv else (b_, a_)
        assert cj != 0
        lead = ("-" if cj < 0 else "") + ("" if abs(cj) == 1 else fmt(abs(cj)))
        t1 = f"{lead}({expr})"
        t2 = "" if coj == 0 else ((" - " if coj < 0 else " + ") + _cv(abs(coj), other, fmt))
        steps.append((f"Put this into {lab[j]}", f"{t1}{t2} = {fmt(k_)}"))
        cst, cp = cj * q, cj * p
        assert cp + coj == 0
        items = [(cst, "")] + ([(cp, other)] if cp != 0 else []) + ([(coj, other)] if coj != 0 else [])
        steps.append(("Remove the brackets", f"{_lt(items, fmt, True)} = {fmt(k_)}"))
        steps.append((f"The terms in {other} cancel, leaving", f"{fmt(cst)} = {fmt(k_)}"))
        true = (cst == k_)
        if not true:
            steps.append(("The same thing in the form (left side) - (right side)", f"{fmt(cst)} - {_bkf(k_, fmt)} = {fmt(cst - k_)}, so {fmt(cst - k_)} = 0"))
    else:
        first = (eliminate == xv) if eliminate else (a1 != 0 and a2 != 0)
        var = xv if first else yv
        m1, m2 = _elim_plan(a1, b1, a2, b2, first)
        E1 = (m1 * a1, m1 * b1, m1 * k1)
        E2 = (m2 * a2, m2 * b2, m2 * k2)
        what = []
        if m1 != 1:
            what.append(f"{l1} by {m1}")
        if m2 != 1:
            what.append(f"{l2} by {m2}")
        if what:
            steps.append((f"To match the {var} coefficients, multiply " + " and ".join(what), f"{_eqk(*E1, xv, yv, fmt)};  {_eqk(*E2, xv, yv, fmt)}"))
        else:
            steps.append((f"The coefficients of {var} already match", f"{_eqk(*E1, xv, yv, fmt)};  {_eqk(*E2, xv, yv, fmt)}"))
        s1, s2 = (E1[0], E2[0]) if first else (E1[1], E2[1])
        sgn = 1 if s1 == s2 else -1
        assert abs(s1) == abs(s2)
        op = "-" if sgn == 1 else "+"
        diff = E1[2] - sgn * E2[2]
        px = f"({_lt([(E1[0], xv)], fmt, True)} {op} {_bkf_t(E2[0], xv, fmt)})" if True else ""
        py = f"({_lt([(E1[1], yv)], fmt, True)} {op} {_bkf_t(E2[1], yv, fmt)})"
        steps.append(("Subtract the second from the first" if sgn == 1 else "Add the two equations", f"{px} + {py} = {fmt(E1[2])} {op} {_bkf(E2[2], fmt)}"))
        steps.append(("Both variables disappear, leaving", f"0 = {fmt(diff)}"))
        true = (diff == 0)
    steps.append(("This statement is", "true for every value, so there are infinitely many solutions (the equations describe the same line)" if true
                  else "false, so the pair has no solution (inconsistent)"))
    X, Y = sp.symbols(f"{xv} {yv}")
    ref = sp.linsolve([a1 * X + b1 * Y - k1, a2 * X + b2 * Y - k2], X, Y)
    if true:
        assert len(ref) == 1 and (list(ref)[0][0].free_symbols or list(ref)[0][1].free_symbols)
    else:
        assert len(ref) == 0
    steps.append(("Check with the ratio test (my check)", _ratio_line(a1, b1, c1, a2, b2, c2)))
    return steps


def _bkf_t(c, var, fmt):
    """The term c*var for the right-hand part of a bracketed difference: 4x, 6y, or (-4x)."""
    t = _lt([(c, var)], fmt, True)
    return f"({t})" if t.startswith("-") else t


def _ratio_line(a1, b1, c1, a2, b2, c2):
    r = (sp.nsimplify(a1) / a2, sp.nsimplify(b1) / b2, sp.nsimplify(c1) / c2)
    if r[0] == r[1] == r[2]:
        return f"a1/a2 = b1/b2 = c1/c2 = {_fr(r[0])}: coincident lines"
    assert r[0] == r[1]
    return f"a1/a2 = b1/b2 = {_fr(r[0])} but c1/c2 = {_fr(r[2])}: parallel lines"


def surd_pair():
    """Ex3.2-Q1(v): sqrt(2)x + sqrt(3)y = 0 and sqrt(3)x - sqrt(8)y = 0 by substitution."""
    steps = [("Simplify the surd first", "sqrt(8) = 2*sqrt(2), so the second equation is sqrt(3)x - 2*sqrt(2)y = 0")]
    steps += solve_pair("sqrt(2)x + sqrt(3)y = 0", "sqrt(3)x - sqrt(8)y = 0", "substitution", isolate=(1, "x"), fmt=_nv)
    a1, b1, a2, b2 = sp.sqrt(2), sp.sqrt(3), sp.sqrt(3), -sp.sqrt(8)
    det = sp.simplify(a1 * b2 - a2 * b1)
    assert det == -7
    steps.append(("Why only (0, 0) (my check)", "a1 x b2 - a2 x b1 = sqrt(2) x (-2*sqrt(2)) - sqrt(3) x sqrt(3) = -4 - 3 = -7, not 0: the lines meet at one point, and both pass through the origin"))
    return steps


def akhila_trials():
    """3.1 Introduction: Akhila's rides and Hoopla games by trial, before using equations."""
    steps = [("Situation", "games = half the rides; a ride costs Rs 3, a game Rs 4; total Rs 20")]
    found = []
    for r in range(1, 9):
        g = sp.Rational(r, 2)
        cost = 3 * r + 4 * g
        ok_whole = g.is_Integer
        verdict = ("not possible: half of " + str(r) + " is not a whole number of games") if not ok_whole else (
            "total Rs 20: this works" if cost == 20 else "total is not Rs 20")
        steps.append((f"{r} ride(s)", f"games = {_fr(g)}; cost = 3 x {r} + 4 x {_bkf(g, _fr)} = {_fr(cost)}; {verdict}"))
        if ok_whole and cost == 20:
            found.append((r, int(g)))
    assert found == [(4, 2)]
    steps.append(("Trial finds it", "4 rides and 2 games cost 12 + 8 = 20"))
    steps.append(("Why trial is slow", "every new pair of numbers needs a new try; the equations y = x/2 and 3x + 4y = 20 find it at once"))
    return steps


def triangle_with_axis(e1, e2, draw=False, xv="x", yv="y"):
    """Ex3.1-Q7: the triangle formed by two lines and the x-axis: vertices, and its area as an extra check."""
    (a1, b1, c1), (a2, b2, c2) = _pair_eqs(e1, e2, xv, yv)
    assert b1 != 0 and b2 != 0
    steps = [("The two lines", f"(1) {e1};  (2) {e2}")]
    pts = {}
    for n, (a, b, c) in enumerate(((a1, b1, c1), (a2, b2, c2)), 1):
        m, d = -a / b, -c / b
        xs = [0, 1, 2]
        steps.append((f"({n}) solve for y", f"{yv} = {_lin(m, d, xv, fmt=_fr)}"))
        steps.append((f"({n}) table: x, then y", f"x: {', '.join(_fr(sp.Integer(u)) for u in xs)};  y: {', '.join(_fr(m * u + d) for u in xs)}"))
        # x-axis crossing: y = 0
        xi = -c / a
        steps.append((f"({n}) put y = 0 to meet the x-axis", (f"{_lt([(a, xv)], _fr)} = {_fr(-c)}, so " if a != 1 else "") + f"{xv} = {_fr(xi)}: the point {_pt(xi, 0)}"))
        pts[n] = xi
    X, Y = sp.symbols(f"{xv} {yv}")
    sol = sp.solve([a1 * X + b1 * Y + c1, a2 * X + b2 * Y + c2], [X, Y], dict=True)[0]
    P = (sol[X], sol[Y])
    steps.append(("The two lines meet at", f"{_pt(*P)} (by solving the pair, my check; in the book this is read off the graph)"))
    A, B = (pts[1], sp.Integer(0)), (pts[2], sp.Integer(0))
    steps.append(("Vertices of the triangle", f"A{_pt(*A)}, B{_pt(*B)}, C{_pt(*P)}"))
    base = abs(B[0] - A[0])
    height = abs(P[1])
    area = base * height / 2
    steps.append(("Area (my extra check, not asked in the book)", f"base AB = {_fr(base)}, height = {_fr(height)}, area = (1/2) x {_fr(base)} x {_fr(height)} = {_fr(area)}"))
    shoelace = sp.Rational(1, 2) * abs(A[0] * (B[1] - P[1]) + B[0] * (P[1] - A[1]) + P[0] * (A[1] - B[1]))
    assert shoelace == area
    steps.append(("Same area by the coordinate formula (my check)", f"{_fr(shoelace)}"))
    steps.append(("Shading", "the triangle ABC is the region between the two lines, above the x-axis" + ("; the figure shows it shaded" if draw else "")))
    if draw:
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(6, 5))
        for (a, b, c, e) in ((a1, b1, c1, e1), (a2, b2, c2, e2)):
            xs = [-3, 7]
            ax.plot(xs, [float(-(a * u + c) / b) for u in xs], label=e)
        ax.fill([float(A[0]), float(B[0]), float(P[0])], [0.0, 0.0, float(P[1])], alpha=0.3)
        for name, p in (("A", A), ("B", B), ("C", P)):
            ax.plot([float(p[0])], [float(p[1])], "ko")
            ax.annotate(f"{name}({_fr(p[0])}, {_fr(p[1])})", (float(p[0]), float(p[1])), textcoords="offset points", xytext=(5, 5))
        ax.axhline(0, color="gray", lw=0.8)
        ax.axvline(0, color="gray", lw=0.8)
        ax.set_xlim(-3, 7)
        ax.set_ylim(-2, 6)
        ax.set_aspect("equal", adjustable="box")
        ax.grid(True, alpha=0.3)
        ax.legend()
        plt.show()
    return steps


def consistency_pair(e1, e2, xv="x", yv="y"):
    """Ex3.1-Q3: the ratio test, then the words consistent / inconsistent."""
    steps = classify_pair(e1, e2, xv, yv)
    (a1, b1, c1), (a2, b2, c2) = _pair_eqs(e1, e2, xv, yv)
    det = a1 * b2 - a2 * b1
    if det != 0:
        word = "consistent: the lines intersect, so there is exactly one solution"
        kind = "consistent"
    elif a1 * c2 == a2 * c1 and b1 * c2 == b2 * c1:
        word = "consistent (and dependent): the lines coincide, so there are infinitely many solutions"
        kind = "consistent"
    else:
        word = "inconsistent: the lines are parallel, so there is no solution"
        kind = "inconsistent"
    X, Y = sp.symbols(f"{xv} {yv}")
    ref = sp.linsolve([a1 * X + b1 * Y + c1, a2 * X + b2 * Y + c2], X, Y)
    assert (len(ref) > 0) == (kind == "consistent")
    steps.append(("The pair is", word))
    return steps


def graph_consistency(e1, e2, xs, xv="x", yv="y", fmt=None):
    """Ex3.1-Q4: solve graphically, then say whether the pair is consistent or inconsistent."""
    steps = graph_pair(e1, e2, xs, xv, yv, fmt)
    (a1, b1, c1), (a2, b2, c2) = _pair_eqs(e1, e2, xv, yv)
    det = a1 * b2 - a2 * b1
    if det != 0:
        word = "consistent: the lines intersect, so there is exactly one solution"
    elif a1 * c2 == a2 * c1 and b1 * c2 == b2 * c1:
        word = "consistent (and dependent): the lines coincide, so there are infinitely many solutions"
    else:
        word = "inconsistent: the lines are parallel, so there is no solution"
    steps.append(("The pair is", word))
    return steps


# ---------------------------------------------------------------------------------------
# Class 10, Chapter 3: registered questions.
# (the book has no answer key here; every answer below is computed and checked by the solver itself)
# ---------------------------------------------------------------------------------------
_T_C103 = "pair-of-linear-equations"
_PR3, _GR3, _WP3, _CN3, _SB3, _EL3 = ("pair-of-equations", "graphs", "word-problems", "consistency", "substitution", "elimination")


def _c103(qid, question, answer, tags, fn, *args, **kwargs):
    alg_register(10, _T_C103, f"[{qid}] {question}", answer, tags=tags, args=args, kwargs=kwargs)(fn)


# ---- 3.1 Introduction ----
_c103("C10-3 Intro-a", "Akhila at the fair: rides cost Rs 3, a Hoopla game Rs 4, games = half the rides, total Rs 20. Try different numbers of rides.",
      "4 rides and 2 games (3 x 4 + 4 x 2 = 20)", (_PR3, _WP3), akhila_trials)
_c103("C10-3 Intro-b", "Akhila at the fair: x rides, y games, y = x/2 and 3x + 4y = 20. Find x and y.",
      "x = 4 rides, y = 2 games", (_PR3, _WP3, _SB3), story_pair, "rides cost Rs 3, games Rs 4, games are half the rides, total Rs 20",
      ["x = number of rides, y = number of times Hoopla was played"],
      [("games are half the rides", "y = x/2"), ("total spent", "3x + 4y = 20")], method="substitution", isolate=(1, "y"),
      checks=[("games are half the rides", "x/2", 2), ("money spent", "3*x + 4*y", 20)], ans="4 rides and 2 games")

# ---- 3.2 Graphical method ----
_c103("C10-3 Tbl3.1-1", "Table 3.1, row 1: x - 2y = 0 and 3x + 4y - 20 = 0. Compare a1/a2, b1/b2, c1/c2.",
      "a1/a2 = 1/3 and b1/b2 = -1/2 differ: the lines intersect, exactly one solution", (_CN3,), classify_pair, "x - 2y = 0", "3x + 4y - 20 = 0")
_c103("C10-3 Tbl3.1-2", "Table 3.1, row 2: 2x + 3y - 9 = 0 and 4x + 6y - 18 = 0. Compare a1/a2, b1/b2, c1/c2.",
      "a1/a2 = b1/b2 = c1/c2 = 1/2: the lines coincide, infinitely many solutions", (_CN3,), classify_pair, "2x + 3y - 9 = 0", "4x + 6y - 18 = 0")
_c103("C10-3 Tbl3.1-3", "Table 3.1, row 3: x + 2y - 4 = 0 and 2x + 4y - 12 = 0. Compare a1/a2, b1/b2, c1/c2.",
      "a1/a2 = b1/b2 = 1/2 but c1/c2 = 1/3: the lines are parallel, no solution", (_CN3,), classify_pair, "x + 2y - 4 = 0", "2x + 4y - 12 = 0")
_c103("C10-3 Tbl3.1-d", "Table 3.1 converse: verify with more examples that equal ratios a1/a2 = b1/b2 = c1/c2 mean coincident lines.",
      "for example x + y = 3 with 2x + 2y = 6; 2x - y = 4 with 6x - 3y = 12; 5x - 2y = 10 with 15x - 6y = 30", (_CN3,), example_pairs, "infinite",
      [("x + y = 3", "2x + 2y = 6"), ("2x - y = 4", "6x - 3y = 12"), ("5x - 2y = 10", "15x - 6y = 30")])
_c103("C10-3 Tbl3.1-e", "Table 3.1 converse: verify with more examples that a1/a2 = b1/b2 not equal to c1/c2 means parallel lines.",
      "for example x + y = 3 with 2x + 2y = 7; 2x - y = 4 with 6x - 3y = 5; 3x + 4y = 12 with 6x + 8y = 25", (_CN3,), example_pairs, "none",
      [("x + y = 3", "2x + 2y = 7"), ("2x - y = 4", "6x - 3y = 5"), ("3x + 4y = 12", "6x + 8y = 25")])
_c103("C10-3 Eg1", "Example 1: check graphically whether x + 3y = 6 and 2x - 3y = 12 is consistent; if so solve graphically.",
      "consistent: x = 6, y = 0, the lines meet at (6, 0)", (_PR3, _GR3), graph_pair, "x + 3y = 6", "2x - 3y = 12", [0, 3, 6])
_c103("C10-3 Eg2", "Example 2: 5x - 8y + 1 = 0 and 3x - (24/5)y + 3/5 = 0. No solution, unique solution or infinitely many?",
      "the lines coincide (multiply the second by 5/3 to get the first): infinitely many solutions", (_CN3,), classify_pair,
      "5x - 8y + 1 = 0", "3x - (24/5)y + 3/5 = 0")
_c103("C10-3 Eg2-b", "Example 2: plot a few points of 5x - 8y + 1 = 0 and 3x - (24/5)y + 3/5 = 0 and verify that the lines coincide.",
      "the two tables are identical: (-5, -3), (3, 2), (11, 7) lie on both lines", (_GR3,), graph_pair,
      "5x - 8y + 1 = 0", "3x - (24/5)y + 3/5 = 0", [-5, 3, 11])
_c103("C10-3 Eg3", "Example 3: Champa bought pants (x) and skirts (y); y = 2x - 2 and y = 4x - 4. Solve graphically and verify.",
      "x = 1 pant and y = 0 skirts, the lines meet at (1, 0)", (_PR3, _GR3, _WP3), story_pair,
      "skirts = 2 x pants - 2 and skirts = 4 x pants - 4", ["x = number of pants, y = number of skirts"],
      [("skirts are two less than twice the pants", "y = 2x - 2"), ("skirts are four less than four times the pants", "y = 4x - 4")],
      graph_xs=[0, 1, 2], checks=[("two less than twice the pants", "2*x - 2", 0), ("four less than four times the pants", "4*x - 4", 0)],
      ans="1 pant and no skirt", note="the book's numbers give zero skirts, which is a little odd for 'some pants and skirts', but it is what the equations say")

# ---- Exercise 3.1 ----
_c103("C10-3 Ex3.1-Q1(i)", "10 students of Class X took part in a quiz and girls are 4 more than boys. Form the pair of equations and solve graphically.",
      "3 boys and 7 girls (the lines meet at (3, 7))", (_PR3, _GR3, _WP3), story_pair, "10 students, girls are 4 more than boys", ["x boys, y girls"],
      [("total", "x + y = 10"), ("girls are 4 more", "y - x = 4")], graph_xs=[0, 1, 2, 3, 4, 5, 6],
      checks=[("total", "x + y", 10), ("girls minus boys", "y - x", 4)], ans="3 boys and 7 girls")
_c103("C10-3 Ex3.1-Q1(ii)", "5 pencils and 7 pens cost Rs 50, 7 pencils and 5 pens cost Rs 46. Form the pair of equations and solve graphically.",
      "pencil Rs 3, pen Rs 5 (the lines meet at (3, 5))", (_PR3, _GR3, _WP3), story_pair,
      "5 pencils + 7 pens = Rs 50 and 7 pencils + 5 pens = Rs 46", ["a pencil costs x rupees, a pen costs y rupees"],
      [("first purchase", "5x + 7y = 50"), ("second purchase", "7x + 5y = 46")], graph_xs=[-4, 3, 10],
      checks=[("first bill", "5*x + 7*y", 50), ("second bill", "7*x + 5*y", 46)], ans="pencil Rs 3, pen Rs 5")
_c103("C10-3 Ex3.1-Q2(i)", "Compare the ratios: 5x - 4y + 8 = 0 and 7x + 6y - 9 = 0. Intersecting, parallel or coincident?",
      "a1/a2 = 5/7 and b1/b2 = -2/3 differ: the lines intersect at a point", (_CN3,), classify_pair, "5x - 4y + 8 = 0", "7x + 6y - 9 = 0")
_c103("C10-3 Ex3.1-Q2(ii)", "Compare the ratios: 9x + 3y + 12 = 0 and 18x + 6y + 24 = 0. Intersecting, parallel or coincident?",
      "a1/a2 = b1/b2 = c1/c2 = 1/2: the lines coincide", (_CN3,), classify_pair, "9x + 3y + 12 = 0", "18x + 6y + 24 = 0")
_c103("C10-3 Ex3.1-Q2(iii)", "Compare the ratios: 6x - 3y + 10 = 0 and 2x - y + 9 = 0. Intersecting, parallel or coincident?",
      "a1/a2 = b1/b2 = 3 but c1/c2 = 10/9: the lines are parallel", (_CN3,), classify_pair, "6x - 3y + 10 = 0", "2x - y + 9 = 0")
_c103("C10-3 Ex3.1-Q3(i)", "Compare the ratios: 3x + 2y = 5 and 2x - 3y = 7. Consistent or inconsistent?",
      "a1/a2 = 3/2 and b1/b2 = -2/3 differ: consistent (one solution)", (_CN3,), consistency_pair, "3x + 2y = 5", "2x - 3y = 7")
_c103("C10-3 Ex3.1-Q3(ii)", "Compare the ratios: 2x - 3y = 8 and 4x - 6y = 9. Consistent or inconsistent?",
      "a1/a2 = b1/b2 = 1/2 but c1/c2 = 8/9: inconsistent (no solution)", (_CN3,), consistency_pair, "2x - 3y = 8", "4x - 6y = 9")
_c103("C10-3 Ex3.1-Q3(iii)", "Compare the ratios: (3/2)x + (5/3)y = 7 and 9x - 10y = 14. Consistent or inconsistent?",
      "a1/a2 = 1/6 and b1/b2 = -1/6 differ: consistent (one solution)", (_CN3,), consistency_pair, "(3/2)x + (5/3)y = 7", "9x - 10y = 14")
_c103("C10-3 Ex3.1-Q3(iv)", "Compare the ratios: 5x - 3y = 11 and -10x + 6y = -22. Consistent or inconsistent?",
      "a1/a2 = b1/b2 = c1/c2 = -1/2: consistent (dependent, infinitely many solutions)", (_CN3,), consistency_pair, "5x - 3y = 11", "-10x + 6y = -22")
_c103("C10-3 Ex3.1-Q3(v)", "Compare the ratios: (4/3)x + 2y = 8 and 2x + 3y = 12. Consistent or inconsistent?",
      "a1/a2 = b1/b2 = c1/c2 = 2/3: consistent (dependent, infinitely many solutions)", (_CN3,), consistency_pair, "(4/3)x + 2y = 8", "2x + 3y = 12")
_c103("C10-3 Ex3.1-Q4(i)", "x + y = 5 and 2x + 2y = 10: consistent or inconsistent? If consistent, solve graphically.",
      "consistent: the lines coincide, infinitely many solutions, e.g. (0, 5), (2, 3), (5, 0)", (_GR3, _CN3), graph_consistency, "x + y = 5", "2x + 2y = 10", [0, 1, 2, 3, 4, 5])
_c103("C10-3 Ex3.1-Q4(ii)", "x - y = 8 and 3x - 3y = 16: consistent or inconsistent? If consistent, solve graphically.",
      "inconsistent: the lines are parallel, no solution", (_GR3, _CN3), graph_consistency, "x - y = 8", "3x - 3y = 16", [0, 1, 2, 3, 4, 5])
_c103("C10-3 Ex3.1-Q4(iii)", "2x + y - 6 = 0 and 4x - 2y - 4 = 0: consistent or inconsistent? If consistent, solve graphically.",
      "consistent: one solution x = 2, y = 2", (_GR3, _CN3), graph_consistency, "2x + y - 6 = 0", "4x - 2y - 4 = 0", [0, 1, 2, 3, 4])
_c103("C10-3 Ex3.1-Q4(iv)", "2x - 2y - 2 = 0 and 4x - 4y - 5 = 0: consistent or inconsistent? If consistent, solve graphically.",
      "inconsistent: the lines are parallel, no solution", (_GR3, _CN3), graph_consistency, "2x - 2y - 2 = 0", "4x - 4y - 5 = 0", [0, 1, 2, 3, 4, 5])
_c103("C10-3 Ex3.1-Q5", "Half the perimeter of a rectangular garden is 36 m and the length is 4 m more than the width. Find the dimensions.",
      "length 20 m, width 16 m", (_PR3, _WP3), story_pair, "half perimeter 36 m, length = width + 4 m", ["length x metres, width y metres"],
      [("half the perimeter", "x + y = 36"), ("length is 4 m more", "x - y = 4")],
      checks=[("half perimeter", "x + y", 36), ("length minus width", "x - y", 4), ("perimeter", "2*(x + y)", 72)], ans="length 20 m, width 16 m")
_c103("C10-3 Ex3.1-Q6(i)", "Given 2x + 3y - 8 = 0, write another linear equation so that the pair represents intersecting lines.",
      "for example 3x - 2y + 1 = 0", (_CN3,), another_equation, "2x + 3y - 8 = 0", "intersecting")
_c103("C10-3 Ex3.1-Q6(ii)", "Given 2x + 3y - 8 = 0, write another linear equation so that the pair represents parallel lines.",
      "for example 4x + 6y - 15 = 0", (_CN3,), another_equation, "2x + 3y - 8 = 0", "parallel")
_c103("C10-3 Ex3.1-Q6(iii)", "Given 2x + 3y - 8 = 0, write another linear equation so that the pair represents coincident lines.",
      "for example 4x + 6y - 16 = 0", (_CN3,), another_equation, "2x + 3y - 8 = 0", "coincident")
_c103("C10-3 Ex3.1-Q7", "Draw x - y + 1 = 0 and 3x + 2y - 12 = 0, find the vertices of the triangle formed with the x-axis and shade it.",
      "vertices (-1, 0), (4, 0) and (2, 3); the figure shades the triangle", (_GR3,), triangle_with_axis, "x - y + 1 = 0", "3x + 2y - 12 = 0", draw=True)

# ---- 3.3.1 Substitution method ----
_c103("C10-3 Eg4", "Example 4: solve 7x - 15y = 2 and x + 2y = 3 by substitution.",
      "x = 49/29, y = 19/29", (_PR3, _SB3), solve_pair, "7x - 15y = 2", "x + 2y = 3", "substitution", isolate=(2, "x"))
_c103("C10-3 Eg5", "Example 5: Aftab says seven years ago he was 7 times as old as his daughter, and three years from now he will be 3 times as old. Find their ages by substitution.",
      "Aftab 42 years, daughter 12 years", (_PR3, _WP3, _SB3), story_pair,
      "7 years ago Aftab was 7 times as old as his daughter; in 3 years he will be 3 times as old", ["s = Aftab's age, t = his daughter's age (in years)"],
      [("seven years ago: s - 7 = 7(t - 7)", "s - 7t + 42 = 0"), ("three years from now: s + 3 = 3(t + 3)", "s - 3t = 6")],
      method="substitution", isolate=(2, "s"), xv="s", yv="t",
      checks=[("Aftab 7 years ago", "s - 7", 35), ("7 times his daughter then", "7*(t - 7)", 35), ("Aftab in 3 years", "s + 3", 45), ("3 times his daughter then", "3*(t + 3)", 45)],
      ans="Aftab is 42 and his daughter is 12")
_c103("C10-3 Eg5-b", "Example 5: represent the ages situation graphically (s - 7t + 42 = 0 and s - 3t = 6).",
      "the lines meet at t = 12, s = 42 (t on the horizontal axis, s on the vertical axis is my choice)", (_PR3, _GR3), graph_pair,
      "s - 7t + 42 = 0", "s - 3t = 6", [10, 12, 14], xv="t", yv="s")
_c103("C10-3 Eg6", "Example 6: 2 pencils and 3 erasers cost Rs 9; 4 pencils and 6 erasers cost Rs 18. Solve 2x + 3y = 9, 4x + 6y = 18 by substitution.",
      "18 = 18 is true for all y: infinitely many solutions, so a unique cost cannot be found", (_PR3, _SB3, _WP3), pair_degenerate,
      "2x + 3y = 9", "4x + 6y = 18", "substitution", isolate=(1, "x"))
_c103("C10-3 Eg7", "Example 7: two rails are x + 2y - 4 = 0 and 2x + 4y - 12 = 0. Will they cross?",
      "8 = 12, i.e. -4 = 0, is false: no common solution, the rails will not cross", (_PR3, _SB3), pair_degenerate,
      "x + 2y - 4 = 0", "2x + 4y - 12 = 0", "substitution", isolate=(1, "x"))
_c103("C10-3 Ex3.2-Q1(i)", "Solve by substitution: x + y = 14 and x - y = 4.",
      "x = 9, y = 5", (_PR3, _SB3), solve_pair, "x + y = 14", "x - y = 4", "substitution")
_c103("C10-3 Ex3.2-Q1(ii)", "Solve by substitution: s - t = 3 and s/3 + t/2 = 6.",
      "s = 9, t = 6", (_PR3, _SB3), solve_pair, "s - t = 3", "s/3 + t/2 = 6", "substitution", xv="s", yv="t")
_c103("C10-3 Ex3.2-Q1(iii)", "Solve by substitution: 3x - y = 3 and 9x - 3y = 9.",
      "9 = 9 is true for all x: infinitely many solutions", (_PR3, _SB3), pair_degenerate, "3x - y = 3", "9x - 3y = 9", "substitution", isolate=(1, "y"))
_c103("C10-3 Ex3.2-Q1(iv)", "Solve by substitution: 0.2x + 0.3y = 1.3 and 0.4x + 0.5y = 2.3.",
      "x = 2, y = 3", (_PR3, _SB3), solve_pair, "0.2x + 0.3y = 1.3", "0.4x + 0.5y = 2.3", "substitution", fmt=_dn)
_c103("C10-3 Ex3.2-Q1(v)", "Solve by substitution: sqrt(2)x + sqrt(3)y = 0 and sqrt(3)x - sqrt(8)y = 0.",
      "x = 0, y = 0", (_PR3, _SB3), surd_pair)
_c103("C10-3 Ex3.2-Q1(vi)", "Solve by substitution: 3x/2 - 5y/3 = -2 and x/3 + y/2 = 13/6.",
      "x = 2, y = 3", (_PR3, _SB3), solve_pair, "3x/2 - 5y/3 = -2", "x/3 + y/2 = 13/6", "substitution")
_c103("C10-3 Ex3.2-Q2", "Solve 2x + 3y = 11 and 2x - 4y = -24 and hence find m for which y = mx + 3.",
      "x = -2, y = 5 and m = -1", (_PR3,), story_pair, "2x + 3y = 11 and 2x - 4y = -24, then y = mx + 3 must hold at this solution", [],
      [("first equation", "2x + 3y = 11"), ("second equation", "2x - 4y = -24")],
      checks=[("first equation", "2*x + 3*y", 11), ("second equation", "2*x - 4*y", -24)],
      extra=lambda v: [("Put x = " + str(v["x"]) + ", y = " + str(v["y"]) + " into y = mx + 3", f"{v['y']} = m x ({v['x']}) + 3"),
                       ("Solve for m", f"{v['x']}m = {v['y']} - 3 = {v['y'] - 3}, so m = {_fr(R(v['y'] - 3, v['x']))}"),
                       ("Check", f"{_fr(R(v['y'] - 3, v['x']))} x ({v['x']}) + 3 = {_fr(R(v['y'] - 3, v['x']) * v['x'] + 3)}, which is y = {v['y']}")],
      ans="m = -1")
_c103("C10-3 Ex3.2-Q3(i)", "The difference between two numbers is 26 and one number is three times the other. Find them (substitution).",
      "39 and 13 (if negative numbers are allowed, -39 and -13 also fit the words)", (_PR3, _WP3, _SB3), story_pair,
      "difference 26, one number is three times the other", ["larger number x, smaller number y"],
      [("difference", "x - y = 26"), ("one is three times the other", "x = 3y")], method="substitution", isolate=(2, "x"),
      checks=[("difference", "x - y", 26), ("three times", "3*y", 39)],
      extra=lambda v: [("If negatives are allowed (my check)", "-39 and -13: -13 - (-39) = 26 and -39 = 3 x (-13)")],
      ans="39 and 13")
_c103("C10-3 Ex3.2-Q3(ii)", "The larger of two supplementary angles exceeds the smaller by 18 degrees. Find them (substitution).",
      "99 degrees and 81 degrees", (_PR3, _WP3, _SB3), story_pair, "supplementary angles add to 180 degrees; the larger is 18 more", ["larger angle x degrees, smaller angle y degrees"],
      [("supplementary", "x + y = 180"), ("larger exceeds smaller by 18", "x - y = 18")], method="substitution", isolate=(2, "x"),
      checks=[("sum", "x + y", 180), ("difference", "x - y", 18)], ans="99 degrees and 81 degrees")
_c103("C10-3 Ex3.2-Q3(iii)", "7 bats and 6 balls cost Rs 3800; 3 bats and 5 balls cost Rs 1750. Find the cost of each bat and each ball (substitution).",
      "bat Rs 500, ball Rs 50", (_PR3, _WP3, _SB3), story_pair, "7 bats + 6 balls = Rs 3800 and 3 bats + 5 balls = Rs 1750", ["a bat costs x rupees, a ball costs y rupees"],
      [("first purchase", "7x + 6y = 3800"), ("second purchase", "3x + 5y = 1750")], method="substitution",
      checks=[("first bill", "7*x + 6*y", 3800), ("second bill", "3*x + 5*y", 1750)], ans="bat Rs 500, ball Rs 50")
_c103("C10-3 Ex3.2-Q3(iv)", "Taxi fare = fixed charge + charge per km: 10 km costs Rs 105 and 15 km costs Rs 155. Find the fixed charge, the charge per km and the fare for 25 km (substitution).",
      "fixed charge Rs 5, Rs 10 per km, fare for 25 km Rs 255", (_PR3, _WP3, _SB3), story_pair, "10 km: Rs 105; 15 km: Rs 155", ["fixed charge x rupees, charge per km y rupees"],
      [("10 km", "x + 10y = 105"), ("15 km", "x + 15y = 155")], method="substitution", isolate=(1, "x"),
      checks=[("10 km", "x + 10*y", 105), ("15 km", "x + 15*y", 155)],
      extra=lambda v: [("Fare for 25 km", f"{_fill2('x + 25*y', v, _fr)} = {_fr(v['x'] + 25 * v['y'])}")],
      ans="fixed charge Rs 5, Rs 10 per km, fare for 25 km Rs 255")
_c103("C10-3 Ex3.2-Q3(v)", "A fraction becomes 9/11 if 2 is added to numerator and denominator, and 5/6 if 3 is added to both. Find the fraction (substitution).",
      "7/9", (_PR3, _WP3, _SB3), story_pair, "(x + 2)/(y + 2) = 9/11 and (x + 3)/(y + 3) = 5/6", ["the fraction is x/y"],
      [("add 2 to both: 11(x + 2) = 9(y + 2)", "11x - 9y = -4"), ("add 3 to both: 6(x + 3) = 5(y + 3)", "6x - 5y = -3")], method="substitution",
      extra=lambda v: [("Check with the story", f"({v['x']} + 2)/({v['y']} + 2) = {_fr(R(v['x'] + 2, v['y'] + 2))} and ({v['x']} + 3)/({v['y']} + 3) = {_fr(R(v['x'] + 3, v['y'] + 3))}")],
      ans="the fraction is 7/9")
_c103("C10-3 Ex3.2-Q3(vi)", "Five years hence Jacob's age will be three times his son's; five years ago it was seven times. Find their present ages (substitution).",
      "Jacob 40 years, his son 10 years", (_PR3, _WP3, _SB3), story_pair, "5 years hence Jacob = 3 x son; 5 years ago Jacob = 7 x son", ["Jacob is j years old, his son is s years old"],
      [("five years hence: j + 5 = 3(s + 5)", "j - 3s = 10"), ("five years ago: j - 5 = 7(s - 5)", "j - 7s = -30")], method="substitution", isolate=(1, "j"), xv="j", yv="s",
      checks=[("Jacob in 5 years", "j + 5", 45), ("3 times the son then", "3*(s + 5)", 45), ("Jacob 5 years ago", "j - 5", 35), ("7 times the son then", "7*(s - 5)", 35)],
      ans="Jacob is 40 and his son is 10")

# ---- 3.3.2 Elimination method ----
_c103("C10-3 Eg8", "Example 8: incomes are in ratio 9 : 7, expenditures in ratio 4 : 3, and each saves Rs 2000. Find the incomes.",
      "x = 2000, y = 4000; incomes Rs 18000 and Rs 14000", (_PR3, _WP3, _EL3), story_pair,
      "incomes 9x and 7x, expenditures 4y and 3y, savings Rs 2000 each", ["one part of income is x, one part of expenditure is y"],
      [("saving of the first person", "9x - 4y = 2000"), ("saving of the second person", "7x - 3y = 2000")], eliminate="y",
      checks=[("first income", "9*x", 18000), ("second income", "7*x", 14000), ("first expenditure", "4*y", 16000),
              ("second expenditure", "3*y", 12000), ("first saves", "9*x - 4*y", 2000), ("second saves", "7*x - 3*y", 2000)],
      ans="incomes Rs 18000 and Rs 14000")
_c103("C10-3 Eg8-b", "Example 8 Remarks: eliminate x instead of y, and also use substitution. Which method is more convenient?",
      "all three methods give x = 2000, y = 4000", (_PR3, _EL3, _SB3), solve_pair_both, "9x - 4y = 2000", "7x - 3y = 2000")
_c103("C10-3 Eg9", "Example 9: use elimination to find all solutions of 2x + 3y = 8 and 4x + 6y = 7.",
      "0 = 9 is false: no solution", (_PR3, _EL3), pair_degenerate, "2x + 3y = 8", "4x + 6y = 7", "elimination")
_c103("C10-3 Eg10", "Example 10: the sum of a two-digit number and its reverse is 66, the digits differ by 2. Find the number. How many such numbers are there?",
      "42 and 24: two numbers (the book's 'unique' is under the assumption that x is the larger digit)", (_PR3, _WP3, _EL3), ex10_digits)

# ---- Exercise 3.3 ----
_c103("C10-3 Ex3.3-Q1(i)", "Solve by elimination and by substitution: x + y = 5 and 2x - 3y = 4.",
      "x = 19/5, y = 6/5", (_PR3, _EL3, _SB3), solve_pair_both, "x + y = 5", "2x - 3y = 4")
_c103("C10-3 Ex3.3-Q1(ii)", "Solve by elimination and by substitution: 3x + 4y = 10 and 2x - 2y = 2.",
      "x = 2, y = 1", (_PR3, _EL3, _SB3), solve_pair_both, "3x + 4y = 10", "2x - 2y = 2")
_c103("C10-3 Ex3.3-Q1(iii)", "Solve by elimination and by substitution: 3x - 5y - 4 = 0 and 9x = 2y + 7.",
      "x = 9/13, y = -5/13", (_PR3, _EL3, _SB3), solve_pair_both, "3x - 5y - 4 = 0", "9x = 2y + 7")
_c103("C10-3 Ex3.3-Q1(iv)", "Solve by elimination and by substitution: x/2 + 2y/3 = -1 and x - y/3 = 3.",
      "x = 2, y = -3", (_PR3, _EL3, _SB3), solve_pair_both, "x/2 + 2y/3 = -1", "x - y/3 = 3")
_c103("C10-3 Ex3.3-Q2(i)", "Adding 1 to the numerator and subtracting 1 from the denominator makes a fraction 1; adding 1 to the denominator only makes it 1/2. Find the fraction (elimination).",
      "3/5", (_PR3, _WP3, _EL3), story_pair, "(x + 1)/(y - 1) = 1 and x/(y + 1) = 1/2", ["the fraction is x/y"],
      [("x + 1 = y - 1", "x - y = -2"), ("2x = y + 1", "2x - y = 1")],
      extra=lambda v: [("Check with the story", f"({v['x']} + 1)/({v['y']} - 1) = {_fr(R(v['x'] + 1, v['y'] - 1))} and {v['x']}/({v['y']} + 1) = {_fr(R(v['x'], v['y'] + 1))}")],
      ans="the fraction is 3/5")
_c103("C10-3 Ex3.3-Q2(ii)", "Five years ago Nuri was thrice as old as Sonu. Ten years later Nuri will be twice as old as Sonu. Find their ages (elimination).",
      "Nuri 50 years, Sonu 20 years", (_PR3, _WP3, _EL3), story_pair, "5 years ago Nuri was 3 times Sonu; in 10 years Nuri will be 2 times Sonu", ["Nuri is x years old, Sonu is y years old"],
      [("five years ago: x - 5 = 3(y - 5)", "x - 3y = -10"), ("ten years later: x + 10 = 2(y + 10)", "x - 2y = 10")],
      checks=[("Nuri five years ago", "x - 5", 45), ("Sonu five years ago, times 3", "3*(y - 5)", 45),
              ("Nuri in 10 years", "x + 10", 60), ("Sonu in 10 years, times 2", "2*(y + 10)", 60)], ans="Nuri 50 years, Sonu 20 years")
_c103("C10-3 Ex3.3-Q2(iii)", "The digits of a two-digit number add to 9; nine times the number is twice the number with digits reversed. Find the number (elimination).",
      "18", (_PR3, _WP3, _EL3), digits_story, "digit sum 9 and 9 x number = 2 x reversed number", "x + y = 9", "8x - y = 0",
      "9(10x + y) = 2(10y + x) gives 88x - 11y = 0, and dividing by 11 gives",
      lambda t, u: t + u == 9 and 9 * (10 * t + u) == 2 * (10 * u + t), "the number is 18 (9 x 18 = 162 = 2 x 81)")
_c103("C10-3 Ex3.3-Q2(iv)", "Meena withdrew Rs 2000 in Rs 50 and Rs 100 notes, 25 notes in all. How many notes of each (elimination)?",
      "10 notes of Rs 50 and 15 notes of Rs 100", (_PR3, _WP3, _EL3), story_pair, "25 notes of Rs 50 and Rs 100 worth Rs 2000", ["x notes of Rs 50, y notes of Rs 100"],
      [("number of notes", "x + y = 25"), ("value of the notes", "50x + 100y = 2000")],
      checks=[("notes", "x + y", 25), ("value", "50*x + 100*y", 2000)], ans="10 notes of Rs 50 and 15 notes of Rs 100")
_c103("C10-3 Ex3.3-Q2(v)", "A library has a fixed charge for the first 3 days plus a charge per extra day. 7 days cost Rs 27 and 5 days cost Rs 21. Find the fixed charge and the charge per extra day (elimination).",
      "fixed charge Rs 15, Rs 3 for each extra day", (_PR3, _WP3, _EL3), story_pair, "7 days: Rs 27 (4 extra days); 5 days: Rs 21 (2 extra days)", ["fixed charge x rupees, extra charge y rupees per day"],
      [("7 days", "x + 4y = 27"), ("5 days", "x + 2y = 21")], checks=[("7 days", "x + 4*y", 27), ("5 days", "x + 2*y", 21)],
      ans="fixed charge Rs 15, Rs 3 for each extra day")


# ---------------------------------------------------------------------------------------
# Class 10, Chapter 4 (Quadratic Equations): solvers.
# quad_check, root_check, quad_by_factors, discriminant_nature, equal_roots_k, frame_quadratic, quad_story
# ---------------------------------------------------------------------------------------
def _q4d(text):
    """Display a typed expression: x*(2*x + 1) -> x(2x + 1), x**2 -> x^2."""
    return str(text).replace("**", "^").replace("*", "")


def _q4side(text, var):
    return sp.sympify(_pp(str(text)), locals={var: sp.Symbol(var)})


def _q4abc(poly, var):
    v = sp.Symbol(var)
    P_ = sp.Poly(sp.expand(poly), v)
    assert P_.degree() == 2, "not a quadratic"
    return tuple(sp.nsimplify(sp.simplify(P_.coeff_monomial(v ** k))) for k in (2, 1, 0))


def _q4reduce(poly, var):
    """Standard form as the book writes it: whole-number coefficients with no common factor and a positive x^2 term."""
    v = sp.Symbol(var)
    poly = sp.expand(poly)
    a, b, c = _q4abc(poly, var)
    steps = []
    if all(t.is_Rational for t in (a, b, c)):
        dens = [sp.Rational(t).q for t in (a, b, c)]
        m = sp.ilcm(*dens)
        if m > 1:
            poly = sp.expand(poly * m)
            steps.append((f"Multiply by {m} to clear the fractions", f"{_poly_text(poly, var)} = 0"))
        cont, prim = sp.Poly(poly, v).primitive()
        if cont != 1:
            poly = sp.expand(prim.as_expr())
            if cont < 0:
                steps.append((f"Divide by {_z(cont)}" if cont != -1 else "Multiply by -1", f"{_poly_text(poly, var)} = 0"))
            else:
                steps.append((f"Divide by {_z(cont)}", f"{_poly_text(poly, var)} = 0"))
        if _q4abc(poly, var)[0] < 0:
            poly = sp.expand(-poly)
            steps.append((f"Multiply by -1 (make the {var}^2 term positive)", f"{_poly_text(poly, var)} = 0"))
    else:
        if a.is_real and a < 0:
            poly = sp.expand(-poly)
            steps.append(("Multiply by -1", f"{_poly_text(poly, var)} = 0"))
    return poly, steps


def _q4nreal(poly, var):
    """Number of real roots counted with multiplicity (independent of the discriminant)."""
    v = sp.Symbol(var)
    sols = sp.solve(sp.expand(poly), v)
    if len(sols) == 1:
        return 2 if sols[0].is_real else 0
    return sum(1 for r in sols if r.is_real)


def _q4disc(a, b, c):
    D = sp.nsimplify(sp.simplify(b * b - 4 * a * c))
    sign = "-" if (4 * a * c) >= 0 else "+"
    txt = f"b^2 - 4ac = {_zp(b)}^2 - (4 x {_zp(a)} x {_zp(c)}) = {_z(sp.simplify(b * b))} {sign} {_z(abs(4 * a * c))} = {_z(D)}"
    return D, txt


def _q4nature(D):
    if D > 0:
        return "b^2 - 4ac > 0: two distinct real roots"
    if D == 0:
        return "b^2 - 4ac = 0: two equal real roots"
    return "b^2 - 4ac < 0: no real roots"


def _q4rootstr(r):
    """A root as text: 5, -12, 3/2, (3 + sqrt(3))/2, 2sqrt(3)/3."""
    r = sp.nsimplify(sp.radsimp(sp.simplify(r)))
    if r.is_Rational:
        return _fr(r)
    terms = sp.Add.make_args(sp.expand(r))
    p = sum((t for t in terms if t.is_Rational), sp.Integer(0))
    irr = [t for t in terms if not t.is_Rational]
    if len(irr) != 1:
        return _z(r)
    q, rad = irr[0].as_coeff_Mul()
    if not (q.is_Rational and rad.is_Pow and rad.exp == sp.Rational(1, 2)):
        return _z(r)
    d = sp.ilcm(p.q, q.q)
    n1, n2 = int(p * d), int(q * d)
    g = sp.igcd(sp.igcd(abs(n1), abs(n2)), d) if n1 != 0 else sp.igcd(abs(n2), d)
    n1, n2, d = n1 // g, n2 // g, d // g
    rad_t = f"sqrt({rad.base})"
    k_ = "" if abs(n2) == 1 else str(abs(n2))
    if n1 == 0:
        top = ("-" if n2 < 0 else "") + k_ + rad_t
        return top if d == 1 else f"{top}/{d}"
    top = f"{n1} {'+' if n2 > 0 else '-'} {k_}{rad_t}"
    return top if d == 1 else f"({top})/{d}"


def _q4sub(txt, var, rstr):
    """The polynomial text with var replaced by the root text, bracketed when needed."""
    t = txt.replace(" ", "")
    wrap = rstr.startswith("-") or any(ch in rstr[1:] for ch in "+-/") or "sqrt" in rstr
    parts = _re.split(rf"(?<![A-Za-z]){_re.escape(var)}(?![A-Za-z])", t)
    out = ""
    for i, part in enumerate(parts):
        out += part
        if i < len(parts) - 1:
            if wrap:
                out += f"({rstr})"
            else:
                out += (" x " if out and (out[-1].isdigit() or out[-1] == ")") else "") + rstr
    out = _re.sub(r"(?<=[\w)])([+-])(?=[\w(])", r" \1 ", out)
    out = _re.sub(r"(?<=[\w)])(?=\()", " x ", out) if False else out
    return out


def _q4formula(a, b, c, var):
    """Quadratic formula with the book's layout; returns (steps, roots)."""
    D = sp.nsimplify(sp.simplify(b * b - 4 * a * c))
    assert D >= 0
    steps = [("Quadratic formula", f"{var} = (-b +- sqrt(b^2 - 4ac)) / 2a".replace("+-", "±"))]
    num_b = _z(-b)
    steps.append(("Put in a, b and the discriminant", f"{var} = ({num_b} ± sqrt({_z(D)})) / (2 x {_zb(a)})"))
    sq = sp.sqrt(D)
    roots = []
    if D == 0:
        r = sp.nsimplify(sp.radsimp(-b / (2 * a)))
        steps.append(("The discriminant is 0, so both roots are -b/2a", f"{var} = {_z(-b)}/(2 x {_zb(a)}) = {_z(r)}"))
        roots = [r, r]
    elif sq.is_Rational:
        r1, r2 = (-b + sq) / (2 * a), (-b - sq) / (2 * a)
        steps.append((f"sqrt({_z(D)}) = {_z(sq)}", f"{var} = ({num_b} ± {_z(sq)}) / {_z(2 * a)}"))
        r1, r2 = sorted([sp.nsimplify(r1), sp.nsimplify(r2)], key=lambda t: -float(t))
        steps.append(("The two roots", f"{var} = {_q4rootstr(r1)} or {var} = {_q4rootstr(r2)}"))
        roots = [r1, r2]
    else:
        r1, r2 = (-b + sq) / (2 * a), (-b - sq) / (2 * a)
        r1, r2 = sorted([sp.nsimplify(sp.radsimp(sp.simplify(r1))), sp.nsimplify(sp.radsimp(sp.simplify(r2)))], key=lambda t: -float(t))
        k, s_ = sq.as_coeff_Mul()
        steps.append((f"sqrt({_z(D)}) = {_z(sq)}", f"{var} = ({num_b} ± {_z(sq)}) / {_z(2 * a)}"))
        if all(t.is_Rational for t in (a, b)) and k.is_Rational:
            g = sp.igcd(sp.igcd(abs(int(-b * sp.ilcm(b.q, a.q, k.q))), abs(int(k * sp.ilcm(b.q, a.q, k.q)))), abs(int(2 * a * sp.ilcm(b.q, a.q, k.q))))
            L_ = sp.ilcm(b.q, a.q, k.q)
            top_a, top_k, den = (-b * L_) / g, (k * L_) / g, (2 * a * L_) / g
            if g > 1 and den > 0:
                kk = "" if top_k == 1 else _z(top_k)
                steps.append(("Divide the numerator and denominator by " + str(g),
                              f"{var} = ({_z(top_a)} ± {kk}{_z(s_)}) / {_z(den)}" if den != 1 else f"{var} = {_z(top_a)} ± {kk}{_z(s_)}"))
        steps.append(("The two roots", f"{var} = {_q4rootstr(r1)} or {var} = {_q4rootstr(r2)}"))
        roots = [r1, r2]
    for r in roots:
        assert sp.simplify(a * r ** 2 + b * r + c) == 0
    return steps, roots


def _q4factor(poly, var, split=None, group=None):
    """Factorise by splitting the middle term and read off the roots; returns (steps, roots)."""
    v = sp.Symbol(var)
    poly = sp.expand(poly)
    a, b, c = _q4abc(poly, var)
    steps = []
    if all(t.is_Rational for t in (a, b, c)):
        m = sp.ilcm(*[sp.Rational(t).q for t in (a, b, c)])
        if m > 1:
            poly = sp.expand(poly * m)
            a, b, c = _q4abc(poly, var)
            steps.append((f"Multiply by {m} to clear the fraction", f"{_poly_text(poly, var)} = 0"))
    ac = sp.nsimplify(sp.simplify(a * c))
    steps.append(("Split the middle term: sum b, product ac", f"b = {_z(b)}, ac = {_z(ac)}"))
    if split is None:
        t = sp.Symbol("t")
        sols = sp.solve(t ** 2 - b * t + ac, t)
        if len(sols) == 1:
            sols = [sols[0], sols[0]]
        assert len(sols) == 2 and all(s.is_real for s in sols), "this quadratic does not split over the reals"
        sols = [sp.nsimplify(sp.radsimp(sp.simplify(s_))) for s_ in sols]
        sols.sort(key=lambda s_: (-abs(float(s_)), -float(s_)))
        m_, n_ = sols
    else:
        m_, n_ = [sp.nsimplify(s_) for s_ in split]
    assert sp.simplify(m_ + n_ - b) == 0 and sp.simplify(m_ * n_ - ac) == 0
    steps.append(("The numbers are", f"{_z(m_)} and {_z(n_)}: {_z(m_)} + {_zb(n_)} = {_z(b)} and {_z(m_)} x {_zb(n_)} = {_z(ac)}"))
    steps.append((f"Split the {var} term", f"{_lt([(a, var + '^2'), (m_, var), (n_, var), (c, '')], _z)} = 0"))
    f1 = f2 = None
    if group is not None:
        gtxt, ft1, ft2 = group
        assert sp.expand(_q4side(gtxt, var) - poly) == 0, "the grouping does not rebuild the polynomial"
        steps.append(("Group in pairs and take out the common factors", f"{_q4d(gtxt)} = 0"))
        f1, f2 = sp.expand(_q4side(ft2, var)), sp.expand(_q4side(ft1, var))
    for p_, q_ in (((m_, n_), (n_, m_)) if group is None else ()):
        g1 = sp.factor_terms(a * v ** 2 + p_ * v)
        g2 = sp.factor_terms(q_ * v + c)
        b1 = [f for f in sp.Mul.make_args(g1) if f.is_Add]
        b2 = [f for f in sp.Mul.make_args(g2) if f.is_Add]
        if len(b1) == 1 and len(b2) == 1:
            br1, br2 = b1[0], b2[0]
            rest1 = sp.simplify(g1 / br1)
            rest2 = sp.simplify(g2 / br2)
            ratio = sp.simplify(br2 / br1)
            if ratio in (1, -1):
                k = sp.simplify(rest2 * ratio)
                if k.is_number and sp.expand((rest1 + k) * br1 - poly) == 0:
                    first = _poly_text(rest1, var)
                    first = first if (first == var or "+" not in first and "-" not in first[1:]) else f"({first})"
                    kk = _z(abs(k)) if abs(k) != 1 else ""
                    if kk and ("/" in kk or "sqrt" in kk):
                        kk = f"({kk})" if "+" in kk or "-" in kk or "/" in kk else kk
                    steps.append(("Group in pairs and take out the common factors",
                                  f"{first}({_poly_text(br1, var)}) {'+' if k > 0 else '-'} {kk}({_poly_text(br1, var)}) = 0"))
                    f1, f2 = br1, sp.expand(rest1 + k)
                    break
    if f1 is None:
        rr = sp.solve(poly, v)
        r1_ = rr[0]
        r2_ = rr[1] if len(rr) > 1 else rr[0]
        f1, f2 = sp.expand(v - r1_), sp.expand(a * (v - r2_))
    assert sp.expand(f1 * f2 - poly) == 0
    steps.append(("Take out the common bracket", f"({_poly_text(f2, var)})({_poly_text(f1, var)}) = 0"))
    steps.append(("A product is 0 only when a factor is 0", f"{_poly_text(f2, var)} = 0  or  {_poly_text(f1, var)} = 0"))
    roots = []
    texts = []
    for f in (f2, f1):
        al, be = sp.Poly(f, v).coeff_monomial(v), sp.Poly(f, v).coeff_monomial(1)
        r = sp.nsimplify(sp.radsimp(sp.simplify(-be / al)))
        _al = _z(al)
        _al = f"({_al})" if ("+" in _al or "/" in _al or _al[1:].count("-")) else _al
        raw = _z(-be) if al == 1 else f"{_z(-be)}/{_al}"
        s_r = _z(r)
        texts.append(f"{var} = {raw}" + (f" = {s_r}" if raw.replace(' ', '') != s_r.replace(' ', '') else ""))
        roots.append(r)
    if roots[0] == roots[1]:
        steps.append(("Both factors give the same root", f"{texts[0]}: the root is repeated twice"))
    else:
        steps.append(("The roots", " or ".join(texts)))
    for r in roots:
        assert sp.simplify(poly.subs(v, r)) == 0
    return steps, roots


def _q4check(poly, var, roots):
    txt = _poly_text(poly, var)
    parts = []
    for r in dict.fromkeys(roots):
        val = sp.simplify(sp.expand(poly.subs(sp.Symbol(var), r)))
        assert val == 0
        parts.append(f"at {var} = {_q4rootstr(r)}: {_q4sub(txt, var, _q4rootstr(r))} = 0")
    return ";  ".join(parts)


# ---- 4.2 Quadratic equations ----
def quad_check(equation, var="x", shown=None):
    """Is it a quadratic equation?  Simplify both sides, bring everything to one side, look at the highest power."""
    L, Rr = equation.split("=")
    v = sp.Symbol(var)
    lhs, rhs = _q4side(L, var), _q4side(Rr, var)
    el, er = sp.expand(lhs), sp.expand(rhs)
    steps = [("The equation", shown or _q4d(equation.replace("=", " =").replace("  ", " ")))]
    steps.append(("Left side, multiplied out", _poly_text(el, var)))
    steps.append(("Right side, multiplied out", _poly_text(er, var)))
    diff = sp.expand(el - er)
    steps.append(("Bring everything to the left", f"{_poly_text(diff, var)} = 0" if diff != 0 else "0 = 0"))
    deg = sp.Poly(diff, v).degree() if diff != 0 else 0
    top = sp.Poly(diff, v).LC() if diff != 0 else 0
    cands = [d for d in (3, 2, 1) if el.has(v ** d) or er.has(v ** d)]
    if cands and cands[0] > deg:
        steps.append((f"The x^{cands[0]} terms cancel", (f"the highest power left is x^{deg}" if deg > 1 else ("the highest power left is x" if deg == 1 else "no x is left"))))
    else:
        steps.append(("Highest power of x", str(deg)))
    quad = (deg == 2)
    if quad:
        a, b, c = _q4abc(diff, var)
        red, rs = _q4reduce(diff, var)
        steps.append(("It is of the form ax^2 + bx + c = 0 with a not 0", f"a = {_z(a)}, b = {_z(b)}, c = {_z(c)}"))
        steps += rs
        steps.append(("Verdict", "a quadratic equation"))
    else:
        steps.append(("It is not of the form ax^2 + bx + c = 0 with a not 0", f"the x^2 term is gone, leaving degree {deg}"))
        steps.append(("Verdict", "not a quadratic equation"))
    # independent check: compare the polynomial degree with random numeric evaluation of both sides
    import random
    rnd = random.Random(4)
    for _ in range(6):
        t = sp.Rational(rnd.randint(-9, 9), rnd.randint(1, 4))
        assert sp.simplify(lhs.subs(v, t) - rhs.subs(v, t) - diff.subs(v, t)) == 0
    assert (sp.degree(diff, v) == 2) == quad
    return steps


def root_check(equation, cands, var="x", shown=None):
    """Substitute numbers into a quadratic equation to see which are roots."""
    L, Rr = equation.split("=")
    poly = sp.expand(_q4side(L, var) - _q4side(Rr, var))
    steps = [("The equation", shown or _q4d(equation))]
    good = []
    txt = _poly_text(poly, var)
    for r in cands:
        r = sp.nsimplify(r)
        val = sp.simplify(poly.subs(sp.Symbol(var), r))
        steps.append((f"Put {var} = {_z(r)}", f"{_sub_text(txt, var, r)} = {_z(val)}" + (": a root" if val == 0 else ": not a root")))
        if val == 0:
            good.append(r)
    zs = _real_zeroes(poly, var)
    assert sorted(good, key=float) == [z for z, _ in zs if z in [sp.nsimplify(c_) for c_ in cands]]
    steps.append(("Roots of the equation = zeroes of the polynomial", f"{txt}: a quadratic has at most two roots"))
    return steps


# ---- 4.3 Factorisation ----
def quad_by_factors(equation, var="x", split=None, shown=None, group=None):
    """Roots of a quadratic equation by splitting the middle term."""
    L, Rr = equation.split("=")
    poly0 = sp.expand(_q4side(L, var) - _q4side(Rr, var))
    steps = [("The equation", shown or _q4d(equation))]
    a0, b0, c0 = _q4abc(poly0, var)
    if all(t.is_Integer for t in (a0, b0, c0)):
        poly, rs = _q4reduce(poly0, var)
    else:
        poly, rs = poly0, []
    if _poly_text(poly0, var).replace(" ", "") + "=0" != _q4d(equation).replace(" ", ""):
        steps.append(("Standard form", f"{_poly_text(poly0, var)} = 0"))
    steps += rs
    a, b, c = _q4abc(poly, var)
    steps.append(("Compare with ax^2 + bx + c = 0", f"a = {_z(a)}, b = {_z(b)}, c = {_z(c)}"))
    fs, roots = _q4factor(poly, var, split, group)
    steps += fs
    steps.append(("Check the roots in the equation", _q4check(poly0 if all(t.is_Rational for t in (a, b, c)) else poly, var, roots)))
    steps.append(("Roots", " and ".join(_q4rootstr(r) for r in roots)))
    X = sp.Symbol(var)
    assert sorted([sp.simplify(r) for r in roots], key=float) == sorted(sp.solve(poly, X), key=float) or roots[0] == roots[1]
    return steps


# ---- 4.4 Nature of roots ----
def discriminant_nature(equation, var="x", shown=None, find_roots=True, note=None):
    """Discriminant, nature of the roots, and the roots by the quadratic formula when they are real."""
    L, Rr = equation.split("=")
    poly0 = sp.expand(_q4side(L, var) - _q4side(Rr, var))
    steps = [("The equation", shown or _q4d(equation))]
    poly, rs = _q4reduce(poly0, var) if all(t.is_Rational for t in _q4abc(poly0, var)) else (poly0, [])
    a, b, c = _q4abc(poly0, var)
    steps.append(("Compare with ax^2 + bx + c = 0", f"a = {_z(a)}, b = {_z(b)}, c = {_z(c)}"))
    D, txt = _q4disc(a, b, c)
    steps.append(("Discriminant", txt))
    steps.append(("Nature of the roots", _q4nature(D)))
    v = sp.Symbol(var)
    if D >= 0 and find_roots:
        fs, roots = _q4formula(a, b, c, var)
        steps += fs
        approx = ", ".join(f"{float(r):.4f}" for r in roots)
        if D > 0 and not all(r.is_Rational for r in roots):
            steps.append(("As decimals (my check)", approx))
        steps.append(("Check the roots in the equation", _q4check(poly0, var, roots)))
        assert _q4nreal(poly0, var) == 2
    else:
        if D < 0:
            assert _q4nreal(poly0, var) == 0
            if a > 0 and a.is_real:
                steps.append(("My check, not in the book", f"the smallest value of the polynomial is c - b^2/4a = {_z(c - b * b / (4 * a))}, which is above 0, so its graph never meets the x-axis"))
    if note:
        steps.append(("Note", note))
    return steps


def _q4kpoly(coefs, var):
    """a x^2 + b x + c where the coefficients may contain a parameter: 2x^2 + kx + 3, kx^2 - 2kx + 6."""
    out = ""
    for coef, tail in zip(coefs, (var + "^2", var, "")):
        coef = sp.simplify(coef)
        if coef == 0:
            continue
        t = _q4d(coef)
        neg = t.startswith("-")
        body = t[1:] if neg else t
        if sp.Add.make_args(sp.expand(coef)).__len__() > 1 and not neg:
            body = f"({body})"
        elif sp.Add.make_args(sp.expand(coef)).__len__() > 1:
            body = f"({body})"
        if tail and body == "1":
            body = ""
        piece = body + tail
        out += ("-" if neg else "") + piece if out == "" else (" - " if neg else " + ") + piece
    return out or "0"


def equal_roots_k(equation, param="k", var="x", shown=None):
    """Find the values of k for which a quadratic equation has two equal roots (discriminant = 0)."""
    L, Rr = equation.split("=")
    k = sp.Symbol(param)
    poly = sp.expand(_q4side(L, var) - _q4side(Rr, var))
    v = sp.Symbol(var)
    P_ = sp.Poly(poly, v)
    a, b, c = [sp.simplify(P_.coeff_monomial(v ** j)) for j in (2, 1, 0)]
    show = lambda e: _re.sub(r"\*", "", str(sp.factor(e)) if False else str(e))
    shown_eq = shown or _q4d(equation)
    steps = [("The equation", shown_eq)]
    expanded = f"{_q4kpoly((a, b, c), var)} = 0"
    if expanded.replace(" ", "") != shown_eq.replace(" ", ""):
        steps.append(("Multiply out", expanded))
    steps.append(("Compare with ax^2 + bx + c = 0", f"a = {_q4d(a)}, b = {_q4d(b)}, c = {_q4d(c)}"))
    D = sp.expand(b * b - 4 * a * c)
    def _br(t):
        t = _q4d(t)
        return t if t.lstrip("-").isalnum() and not t.startswith("-") else f"({t})"
    steps.append(("Equal roots need b^2 - 4ac = 0", f"{_br(b)}^2 - 4 x {_br(a)} x {_br(c)} = {_q4d(D)} = 0"))
    fac = sp.factor(D)
    if sp.expand(fac - D) == 0 and fac != D:
        steps.append(("Factorise", f"{_q4d(fac)} = 0"))
    sols = sp.solve(D, k)
    sols = sorted([sp.nsimplify(s_) for s_ in sols], key=lambda t: float(t))
    steps.append((f"Solve for {param}", " or ".join(f"{param} = {_z(s_)}" for s_ in sols)))
    keep = []
    for s_ in sols:
        a_v = sp.simplify(a.subs(k, s_))
        if a_v == 0:
            steps.append((f"Reject {param} = {_z(s_)}", f"then a = {_z(a_v)} and the equation is not quadratic"))
            continue
        keep.append(s_)
        pk = sp.expand(poly.subs(k, s_))
        rts = sp.solve(pk, v)
        assert len(rts) == 1 or sp.simplify(rts[0] - rts[1]) == 0
        steps.append((f"Check {param} = {_z(s_)} (my check)", f"{_poly_text(pk, var)} = 0 has the single root {var} = {_z(sp.nsimplify(rts[0]))}, repeated twice"))
        assert sp.simplify((b * b - 4 * a * c).subs(k, s_)) == 0
    steps.append(("Answer", " or ".join(f"{param} = {_z(s_)}" for s_ in keep)))
    return steps


# ---- representation and word problems ----
def quad_story(story, lets, setup, lhs, rhs, var="x", clear=None, solve="factor", split=None, group=None, disc_first=False,
               valid=None, why_reject="", readout=None, impossible=None, ans="", note=None):
    """A word problem leading to a quadratic equation: form it, bring it to standard form, solve it (solve = 'factor',
    'formula', or 'check' for the roots found only as my check), keep the roots that make sense, and read the answer."""
    v = sp.Symbol(var)
    L, Rr = _q4side(lhs, var), _q4side(rhs, var)
    steps = [("Situation", story)] + [("Let", t) for t in lets] + [(d, t) for d, t in setup]
    steps.append(("Equation from the condition", f"{_q4d(lhs)} = {_q4d(rhs)}"))
    if clear is not None:
        den = _q4side(clear, var)
        Lc, Rc = sp.expand(sp.cancel(L * den)), sp.expand(sp.cancel(Rr * den))
        steps.append((f"Multiply both sides by {_q4d(clear)}", f"{_poly_text(Lc, var)} = {_poly_text(Rc, var)}"))
        poly0 = sp.expand(Lc - Rc)
    else:
        el, er = sp.expand(L), sp.expand(Rr)
        if _q4d(lhs).replace(" ", "") != _poly_text(el, var).replace(" ", "") or _q4d(rhs).replace(" ", "") != _poly_text(er, var).replace(" ", ""):
            steps.append(("Multiply out", f"{_poly_text(el, var)} = {_poly_text(er, var)}"))
        poly0 = sp.expand(el - er)
    steps.append(("Bring all terms to one side", f"{_poly_text(poly0, var)} = 0"))
    poly, rs = _q4reduce(poly0, var)
    steps += rs
    a, b, c = _q4abc(poly, var)
    steps.append(("Compare with ax^2 + bx + c = 0", f"a = {_z(a)}, b = {_z(b)}, c = {_z(c)}"))
    D, txt = _q4disc(a, b, c)
    if disc_first or solve == "formula":
        steps.append(("Discriminant", txt))
        steps.append(("Nature of the roots", _q4nature(D)))
    if D < 0:
        assert _q4nreal(poly, var) == 0
        steps.append(("No real root", "so the situation is not possible"))
        if impossible:
            steps += impossible()
        steps.append(("Answer", ans))
        return steps
    if disc_first or solve == "formula":
        steps.append(("Real roots exist", "so the situation is possible"))
    if solve == "factor":
        fs, roots = _q4factor(poly, var, split, group)
        steps += fs
        steps.append(("Check the roots in the equation", _q4check(poly, var, roots)))
    elif solve == "formula":
        fs, roots = _q4formula(a, b, c, var)
        steps += fs
    else:
        roots = sorted(sp.solve(poly, v), key=lambda t: -float(t))
        roots = [sp.nsimplify(r) for r in roots]
        steps.append(("My check, not asked: the roots of this equation", " and ".join(f"{var} = {_z(r)}" for r in roots)))
    X = sp.Symbol(var)
    ref = sp.solve(poly, X)
    assert sorted(set(float(r) for r in ref)) == sorted(set(float(r) for r in roots))
    keep = roots
    if valid is not None:
        keep = [r for r in dict.fromkeys(roots) if valid(r)]
        bad = [r for r in dict.fromkeys(roots) if not valid(r)]
        for r in bad:
            steps.append((f"Reject {var} = {_z(r)}", why_reject))
        steps.append(("Accepted", " and ".join(f"{var} = {_z(r)}" for r in keep)))
    for r in dict.fromkeys(keep):
        if readout:
            steps += readout(r)
    if note:
        steps.append(("Note", note))
    if ans:
        steps.append(("Answer", ans))
    return steps


def frame_quadratic(story, lets, setup, lhs, rhs, var="x", clear=None, valid=None, why_reject="", readout=None, ans="", note=None):
    """Represent a situation as a quadratic equation (nothing to solve); the roots are shown only as my check."""
    return quad_story(story, lets, setup, lhs, rhs, var=var, clear=clear, solve="check", valid=valid, why_reject=why_reject,
                      readout=readout, ans=ans, note=note)


# ---------------------------------------------------------------------------------------
# Class 10, Chapter 4: registered questions.
# (the book has no answer key here; every answer below is computed and checked by the solver itself)
# ---------------------------------------------------------------------------------------
_T_C104 = "quadratic-equations"
_QE, _QF, _QD, _QW, _QR = ("quadratic-equations", "factorisation", "discriminant", "word-problems", "representation")


def _c104(qid, question, answer, tags, fn, *args, **kwargs):
    alg_register(10, _T_C104, f"[{qid}] {question}", answer, tags=tags, args=args, kwargs=kwargs)(fn)


def _q4ok(cond, steps):
    assert cond, "the story check failed"
    return steps


def _q4pos(r):
    return r > 0


def _q4gt7(r):
    return r > 7


def _q4ro_hall(r):
    L = 2 * r + 1
    return _q4ok(r * L == 300, [("Breadth and length of the hall", f"breadth = {_fr(r)} m, length = 2 x {_fr(r)} + 1 = {_fr(L)} m"),
                                ("Check the area", f"{_fr(r)} x {_fr(L)} = {_fr(r * L)} square metres")])


def _q4ro_marbles(r):
    j = 45 - r
    return _q4ok((r - 5) * (j - 5) == 124, [("Marbles at the start", f"John {_fr(r)}, Jivanti 45 - {_fr(r)} = {_fr(j)}"),
                                           ("Check the product after losing 5 each", f"({_fr(r)} - 5)({_fr(j)} - 5) = {_fr(r - 5)} x {_fr(j - 5)} = {_fr((r - 5) * (j - 5))}")])


def _q4ro_toys(r):
    return _q4ok(r * (55 - r) == 750, [("Toys, and the cost of each", f"{_fr(r)} toys, each costing 55 - {_fr(r)} = Rs {_fr(55 - r)}"),
                                      ("Check the total cost", f"{_fr(r)} x {_fr(55 - r)} = {_fr(r * (55 - r))}")])


def _q4ro_plot(r):
    L = 2 * r + 1
    return _q4ok(r * L == 528, [("Breadth and length of the plot", f"breadth = {_fr(r)} m, length = 2 x {_fr(r)} + 1 = {_fr(L)} m"),
                                ("Check the area", f"{_fr(r)} x {_fr(L)} = {_fr(r * L)} square metres")])


def _q4ro_consec(r):
    return _q4ok(r * (r + 1) == 306, [("The integers", f"{_fr(r)} and {_fr(r + 1)}"), ("Check the product", f"{_fr(r)} x {_fr(r + 1)} = {_fr(r * (r + 1))}")])


def _q4ro_rohan(r):
    return _q4ok((r + 3) * (r + 29) == 360, [("Ages now", f"Rohan {_fr(r)}, his mother {_fr(r)} + 26 = {_fr(r + 26)}"),
                                            ("Check three years from now", f"({_fr(r)} + 3) x ({_fr(r + 26)} + 3) = {_fr(r + 3)} x {_fr(r + 29)} = {_fr((r + 3) * (r + 29))}")])


def _q4ro_train(r):
    t1, t2 = sp.Rational(480) / r, sp.Rational(480) / (r - 8)
    return _q4ok(t2 - t1 == 3, [("Speed of the train", f"{_fr(r)} km/h"),
                                ("Check the times", f"480/{_fr(r)} = {_fr(t1)} hours; at {_fr(r - 8)} km/h, 480/{_fr(r - 8)} = {_fr(t2)} hours; {_fr(t2)} - {_fr(t1)} = {_fr(t2 - t1)} hours more")])


def _q4ro_sum27(r):
    return _q4ok(r * (27 - r) == 182, [("The numbers", f"{_fr(r)} and 27 - {_fr(r)} = {_fr(27 - r)}"), ("Check", f"{_fr(r)} + {_fr(27 - r)} = 27 and {_fr(r)} x {_fr(27 - r)} = {_fr(r * (27 - r))}")])


def _q4ro_sq365(r):
    return _q4ok(r ** 2 + (r + 1) ** 2 == 365, [("The integers", f"{_fr(r)} and {_fr(r + 1)}"), ("Check", f"{_fr(r)}^2 + {_fr(r + 1)}^2 = {_fr(r ** 2)} + {_fr((r + 1) ** 2)} = {_fr(r ** 2 + (r + 1) ** 2)}")])


def _q4ro_tri(r):
    return _q4ok(r ** 2 + (r - 7) ** 2 == 169, [("Base and altitude", f"base = {_fr(r)} cm, altitude = {_fr(r)} - 7 = {_fr(r - 7)} cm"),
                                               ("Check with Pythagoras", f"{_fr(r)}^2 + {_fr(r - 7)}^2 = {_fr(r ** 2)} + {_fr((r - 7) ** 2)} = {_fr(r ** 2 + (r - 7) ** 2)} = 13^2")])


def _q4ro_pottery(r):
    return _q4ok(r * (2 * r + 3) == 90, [("Articles and cost of each", f"{_fr(r)} articles, each costing 2 x {_fr(r)} + 3 = Rs {_fr(2 * r + 3)}"),
                                        ("Check the total cost", f"{_fr(r)} x {_fr(2 * r + 3)} = {_fr(r * (2 * r + 3))}")])


def _q4ro_pole(r):
    return _q4ok((r + 7) ** 2 + r ** 2 == 169, [("Distances of the pole", f"BP = {_fr(r)} m from gate B and AP = {_fr(r)} + 7 = {_fr(r + 7)} m from gate A"),
                                               ("Check", f"{_fr(r + 7)} - {_fr(r)} = 7 and {_fr(r)}^2 + {_fr(r + 7)}^2 = {_fr(r ** 2)} + {_fr((r + 7) ** 2)} = {_fr(r ** 2 + (r + 7) ** 2)} = 13^2")])


def _q4ro_grove(r):
    return _q4ok(r * 2 * r == 800, [("Breadth and length of the grove", f"breadth = {_fr(r)} m, length = 2 x {_fr(r)} = {_fr(2 * r)} m"),
                                   ("Check the area", f"{_fr(r)} x {_fr(2 * r)} = {_fr(r * 2 * r)} square metres")])


def _q4ro_park(r):
    return _q4ok(r * (40 - r) == 400, [("Length and breadth of the park", f"length = {_fr(r)} m, breadth = 40 - {_fr(r)} = {_fr(40 - r)} m (a square)"),
                                      ("Check", f"perimeter = 2 x ({_fr(r)} + {_fr(40 - r)}) = {_fr(2 * (r + 40 - r))} m, area = {_fr(r)} x {_fr(40 - r)} = {_fr(r * (40 - r))} square metres")])


def _q4im_ages():
    best = max((x - 4) * (16 - x) for x in range(4, 17))
    assert best == 36 < 48
    return [("My check, not in the book", "four years ago the two ages added up to 12, so their product is at most 6 x 6 = 36, which is less than 48")]


# ---- 4.1 Introduction ----
_c104("C10-4 Intro-hall", "Section 4.1: a prayer hall has carpet area 300 square metres and its length is one metre more than twice its breadth. Form the equation for the breadth x.",
      "2x^2 + x - 300 = 0", (_QR, _QW), frame_quadratic, "carpet area 300 square metres, length = 2 x breadth + 1",
      ["breadth x metres, so length (2x + 1) metres"], [("Area of the hall", "length x breadth = (2x + 1) x square metres")],
      "(2*x + 1)*x", "300", valid=_q4pos, why_reject="a breadth cannot be negative", readout=_q4ro_hall)

# ---- 4.2 Quadratic equations ----
_c104("C10-4 Eg1(i)", "Example 1(i): John and Jivanti have 45 marbles together. Each loses 5 and the product of what they now have is 124. Represent this as a quadratic equation.",
      "x^2 - 45x + 324 = 0", (_QR, _QW), frame_quadratic, "45 marbles together; each loses 5; the product of the numbers left is 124",
      ["John had x marbles"],
      [("Jivanti had (Why? together they have 45)", "45 - x"), ("John after losing 5", "x - 5"), ("Jivanti after losing 5", "45 - x - 5 = 40 - x")],
      "(x - 5)*(40 - x)", "124", valid=_q4pos, readout=_q4ro_marbles)
_c104("C10-4 Eg1(ii)", "Example 1(ii): the cost of making each toy is Rs 55 minus the number of toys made in a day, and the total cost one day was Rs 750. Represent this as a quadratic equation.",
      "x^2 - 55x + 750 = 0", (_QR, _QW), frame_quadratic, "cost of each toy = 55 - (number of toys); total cost Rs 750",
      ["x toys were produced that day"], [("Cost of each toy", "55 - x rupees"), ("Total cost", "x(55 - x) rupees")],
      "x*(55 - x)", "750", valid=_q4pos, readout=_q4ro_toys)
_c104("C10-4 Eg2(i)", "Example 2(i): is (x - 2)^2 + 1 = 2x - 3 a quadratic equation?",
      "yes: x^2 - 6x + 8 = 0", (_QE,), quad_check, "(x - 2)^2 + 1 = 2x - 3")
_c104("C10-4 Eg2(ii)", "Example 2(ii): is x(x + 1) + 8 = (x + 2)(x - 2) a quadratic equation?",
      "no: it simplifies to x + 12 = 0", (_QE,), quad_check, "x*(x + 1) + 8 = (x + 2)*(x - 2)")
_c104("C10-4 Eg2(iii)", "Example 2(iii): is x(2x + 3) = x^2 + 1 a quadratic equation?",
      "yes: x^2 + 3x - 1 = 0", (_QE,), quad_check, "x*(2*x + 3) = x^2 + 1")
_c104("C10-4 Eg2(iv)", "Example 2(iv): is (x + 2)^3 = x^3 - 4 a quadratic equation?",
      "yes: 6x^2 + 12x + 12 = 0, i.e. x^2 + 2x + 2 = 0", (_QE,), quad_check, "(x + 2)^3 = x^3 - 4")
_c104("C10-4 Ex4.1-Q1(i)", "Is (x + 1)^2 = 2(x - 3) a quadratic equation?",
      "yes: x^2 + 7 = 0", (_QE,), quad_check, "(x + 1)^2 = 2*(x - 3)")
_c104("C10-4 Ex4.1-Q1(ii)", "Is x^2 - 2x = (-2)(3 - x) a quadratic equation?",
      "yes: x^2 - 4x + 6 = 0", (_QE,), quad_check, "x^2 - 2x = (-2)*(3 - x)")
_c104("C10-4 Ex4.1-Q1(iii)", "Is (x - 2)(x + 1) = (x - 1)(x + 3) a quadratic equation?",
      "no: it simplifies to -3x + 1 = 0", (_QE,), quad_check, "(x - 2)*(x + 1) = (x - 1)*(x + 3)")
_c104("C10-4 Ex4.1-Q1(iv)", "Is (x - 3)(2x + 1) = x(x + 5) a quadratic equation?",
      "yes: x^2 - 10x - 3 = 0", (_QE,), quad_check, "(x - 3)*(2*x + 1) = x*(x + 5)")
_c104("C10-4 Ex4.1-Q1(v)", "Is (2x - 1)(x - 3) = (x + 5)(x - 1) a quadratic equation?",
      "yes: x^2 - 11x + 8 = 0", (_QE,), quad_check, "(2*x - 1)*(x - 3) = (x + 5)*(x - 1)")
_c104("C10-4 Ex4.1-Q1(vi)", "Is x^2 + 3x + 1 = (x - 2)^2 a quadratic equation?",
      "no: it simplifies to 7x - 3 = 0", (_QE,), quad_check, "x^2 + 3x + 1 = (x - 2)^2")
_c104("C10-4 Ex4.1-Q1(vii)", "Is (x + 2)^3 = 2x(x^2 - 1) a quadratic equation?",
      "no: it simplifies to -x^3 + 6x^2 + 14x + 8 = 0, which is cubic", (_QE,), quad_check, "(x + 2)^3 = 2*x*(x^2 - 1)")
_c104("C10-4 Ex4.1-Q1(viii)", "Is x^3 - 4x^2 - x + 1 = (x - 2)^3 a quadratic equation?",
      "yes: 2x^2 - 13x + 9 = 0", (_QE,), quad_check, "x^3 - 4x^2 - x + 1 = (x - 2)^3")
_c104("C10-4 Ex4.1-Q2(i)", "A rectangular plot has area 528 square metres and its length is one more than twice its breadth. Represent this as a quadratic equation.",
      "2x^2 + x - 528 = 0", (_QR, _QW), frame_quadratic, "area 528 square metres, length = 2 x breadth + 1",
      ["breadth x metres, so length (2x + 1) metres"], [("Area", "length x breadth = (2x + 1) x square metres")],
      "(2*x + 1)*x", "528", valid=_q4pos, why_reject="a breadth cannot be negative", readout=_q4ro_plot)
_c104("C10-4 Ex4.1-Q2(ii)", "The product of two consecutive positive integers is 306. Represent this as a quadratic equation.",
      "x^2 + x - 306 = 0", (_QR, _QW), frame_quadratic, "two consecutive positive integers have product 306",
      ["the smaller integer is x, so the next is x + 1"], [("Product", "x(x + 1)")],
      "x*(x + 1)", "306", valid=_q4pos, why_reject="the integers are positive", readout=_q4ro_consec)
_c104("C10-4 Ex4.1-Q2(iii)", "Rohan's mother is 26 years older than him. The product of their ages 3 years from now will be 360. Represent this as a quadratic equation in Rohan's present age.",
      "x^2 + 32x - 273 = 0", (_QR, _QW), frame_quadratic, "mother is 26 years older; the product of their ages 3 years from now is 360",
      ["Rohan is x years old now, so his mother is x + 26"], [("Rohan in 3 years", "x + 3"), ("His mother in 3 years", "x + 26 + 3 = x + 29")],
      "(x + 3)*(x + 29)", "360", valid=_q4pos, why_reject="an age cannot be negative", readout=_q4ro_rohan)
_c104("C10-4 Ex4.1-Q2(iv)", "A train travels 480 km at a uniform speed. At a speed 8 km/h less it would take 3 hours more. Represent this as a quadratic equation in the speed.",
      "x^2 - 8x - 1280 = 0", (_QR, _QW), frame_quadratic, "480 km at speed x; at 8 km/h less the journey takes 3 hours more",
      ["the speed of the train is x km/h"], [("Time at speed x", "480/x hours"), ("Time at speed x - 8", "480/(x - 8) hours")],
      "480/(x - 8)", "480/x + 3", clear="x*(x - 8)", valid=_q4pos, why_reject="a speed cannot be negative", readout=_q4ro_train)

# ---- 4.3 Solution by factorisation ----
_c104("C10-4 4.3-a", "Section 4.3: show that 1 is a root of 2x^2 - 3x + 1 = 0 (and try 1/2 and 2).",
      "x = 1 is a root (the value is 0); my extra: 1/2 is also a root and 2 is not", (_QF,), root_check, "2x^2 - 3x + 1 = 0", [1, R(1, 2), 2])
_c104("C10-4 Eg3", "Example 3: find the roots of 2x^2 - 5x + 3 = 0 by factorisation.",
      "x = 3/2 and x = 1", (_QF,), quad_by_factors, "2x^2 - 5x + 3 = 0", split=(-2, -3))
_c104("C10-4 Eg4", "Example 4: find the roots of 6x^2 - x - 2 = 0.",
      "x = 2/3 and x = -1/2", (_QF,), quad_by_factors, "6x^2 - x - 2 = 0", split=(3, -4))
_c104("C10-4 Eg5", "Example 5: find the roots of 3x^2 - 2sqrt(6)x + 2 = 0.",
      "x = sqrt(6)/3, i.e. sqrt(2/3), repeated twice", (_QF,), quad_by_factors, "3x^2 - 2sqrt(6)x + 2 = 0",
      split=(-sp.sqrt(6), -sp.sqrt(6)), group=("sqrt(3)x*(sqrt(3)x - sqrt(2)) - sqrt(2)*(sqrt(3)x - sqrt(2))", "sqrt(3)x - sqrt(2)", "sqrt(3)x - sqrt(2)"))
_c104("C10-4 Eg6", "Example 6: find the dimensions of the prayer hall, 2x^2 + x - 300 = 0, by factorisation.",
      "breadth 12 m, length 25 m (the root -25/2 is rejected)", (_QF, _QW), quad_story,
      "carpet area 300 square metres, length = 2 x breadth + 1", ["breadth x metres, so length (2x + 1) metres"], [],
      "(2*x + 1)*x", "300", split=(-24, 25), valid=_q4pos, why_reject="the breadth cannot be negative", readout=_q4ro_hall,
      ans="breadth 12 m, length 25 m")
_c104("C10-4 Ex4.2-Q1(i)", "Find the roots of x^2 - 3x - 10 = 0 by factorisation.",
      "x = 5 and x = -2", (_QF,), quad_by_factors, "x^2 - 3x - 10 = 0")
_c104("C10-4 Ex4.2-Q1(ii)", "Find the roots of 2x^2 + x - 6 = 0 by factorisation.",
      "x = 3/2 and x = -2", (_QF,), quad_by_factors, "2x^2 + x - 6 = 0")
_c104("C10-4 Ex4.2-Q1(iii)", "Find the roots of sqrt(2)x^2 + 7x + 5sqrt(2) = 0 by factorisation.",
      "x = -sqrt(2) and x = -5sqrt(2)/2", (_QF,), quad_by_factors, "sqrt(2)x^2 + 7x + 5sqrt(2) = 0",
      group=("x*(sqrt(2)x + 5) + sqrt(2)*(sqrt(2)x + 5)", "x + sqrt(2)", "sqrt(2)x + 5"))
_c104("C10-4 Ex4.2-Q1(iv)", "Find the roots of 2x^2 - x + 1/8 = 0 by factorisation.",
      "x = 1/4 twice", (_QF,), quad_by_factors, "2x^2 - x + 1/8 = 0")
_c104("C10-4 Ex4.2-Q1(v)", "Find the roots of 100x^2 - 20x + 1 = 0 by factorisation.",
      "x = 1/10 twice", (_QF,), quad_by_factors, "100x^2 - 20x + 1 = 0")
_c104("C10-4 Ex4.2-Q2(i)", "Solve the problem of Example 1(i): John and Jivanti have 45 marbles; each loses 5; the product left is 124. How many marbles did each have?",
      "John 36 and Jivanti 9, or John 9 and Jivanti 36", (_QF, _QW), quad_story,
      "45 marbles together; each loses 5; the product of the numbers left is 124", ["John had x marbles"],
      [("Jivanti had", "45 - x"), ("John after losing 5", "x - 5"), ("Jivanti after losing 5", "45 - x - 5 = 40 - x")],
      "(x - 5)*(40 - x)", "124", valid=_q4pos, readout=_q4ro_marbles, ans="John 36 and Jivanti 9, or John 9 and Jivanti 36")
_c104("C10-4 Ex4.2-Q2(ii)", "Solve the problem of Example 1(ii): the cost of each toy is Rs 55 minus the number of toys made, and the total cost is Rs 750. How many toys were made?",
      "25 toys (each costing Rs 30) or 30 toys (each costing Rs 25)", (_QF, _QW), quad_story,
      "cost of each toy = 55 - (number of toys); total cost Rs 750", ["x toys were produced that day"],
      [("Cost of each toy", "55 - x rupees"), ("Total cost", "x(55 - x) rupees")],
      "x*(55 - x)", "750", valid=_q4pos, readout=_q4ro_toys, ans="25 toys or 30 toys; both fit the story")
_c104("C10-4 Ex4.2-Q3", "Find two numbers whose sum is 27 and product is 182.",
      "13 and 14", (_QF, _QW), quad_story, "sum 27, product 182", ["one number is x, so the other is 27 - x"], [],
      "x*(27 - x)", "182", valid=_q4pos, readout=_q4ro_sum27, ans="13 and 14")
_c104("C10-4 Ex4.2-Q4", "Find two consecutive positive integers, the sum of whose squares is 365.",
      "13 and 14", (_QF, _QW), quad_story, "the sum of the squares of two consecutive positive integers is 365",
      ["the smaller integer is x, so the next is x + 1"], [],
      "x**2 + (x + 1)**2", "365", valid=_q4pos, why_reject="the integers are positive", readout=_q4ro_sq365, ans="13 and 14")
_c104("C10-4 Ex4.2-Q5", "The altitude of a right triangle is 7 cm less than its base and the hypotenuse is 13 cm. Find the other two sides.",
      "base 12 cm, altitude 5 cm", (_QF, _QW), quad_story, "right triangle: altitude = base - 7, hypotenuse 13 cm",
      ["base x cm, so altitude (x - 7) cm"], [("Pythagoras theorem", "base^2 + altitude^2 = hypotenuse^2")],
      "x**2 + (x - 7)**2", "13**2", valid=_q4gt7, why_reject="a side must be positive and the altitude x - 7 must be positive too",
      readout=_q4ro_tri, ans="base 12 cm, altitude 5 cm")
_c104("C10-4 Ex4.2-Q6", "The cost of making each article is Rs 3 more than twice the number of articles made in a day, and the total cost that day was Rs 90. Find the number of articles and the cost of each.",
      "6 articles, each costing Rs 15", (_QF, _QW), quad_story, "cost of each article = 2 x (number made) + 3; total cost Rs 90",
      ["n articles were made that day"], [("Cost of each article", "2n + 3 rupees"), ("Total cost", "n(2n + 3) rupees")],
      "n*(2*n + 3)", "90", var="n", valid=_q4pos, why_reject="the number of articles cannot be negative", readout=_q4ro_pottery,
      ans="6 articles, each costing Rs 15")

# ---- 4.4 Nature of roots ----
_c104("C10-4 Eg7", "Example 7: find the discriminant of 2x^2 - 4x + 3 = 0 and the nature of its roots.",
      "b^2 - 4ac = -8, which is less than 0: no real roots", (_QD,), discriminant_nature, "2x^2 - 4x + 3 = 0")
_c104("C10-4 Eg8", "Example 8: a pole is to be erected on the boundary of a circular park of diameter 13 m so that its distances from two diametrically opposite gates A and B differ by 7 m. Is it possible? If so, find the distances.",
      "possible: 289 > 0; the pole is 5 m from gate B and 12 m from gate A (the root -12 is rejected)", (_QD, _QW), quad_story,
      "pole P on a circle of diameter AB = 13 m, with AP - BP = 7 m", ["BP = x metres, so AP = (x + 7) metres"],
      [("Why angle APB = 90 degrees", "AB is a diameter, and an angle in a semicircle is a right angle"), ("Pythagoras theorem in triangle APB", "AP^2 + BP^2 = AB^2")],
      "(x + 7)**2 + x**2", "13**2", solve="formula", disc_first=True, valid=_q4pos, why_reject="a distance cannot be negative",
      readout=_q4ro_pole, ans="possible: 5 m from gate B and 12 m from gate A")
_c104("C10-4 Eg9", "Example 9: find the discriminant of 3x^2 - 2x + 1/3 = 0, the nature of its roots, and the roots.",
      "b^2 - 4ac = 0: two equal real roots, x = 1/3 and x = 1/3", (_QD,), discriminant_nature, "3x^2 - 2x + 1/3 = 0")
_c104("C10-4 Ex4.3-Q1(i)", "Find the nature of the roots of 2x^2 - 3x + 5 = 0; find them if real.",
      "b^2 - 4ac = -31, which is less than 0: no real roots", (_QD,), discriminant_nature, "2x^2 - 3x + 5 = 0")
_c104("C10-4 Ex4.3-Q1(ii)", "Find the nature of the roots of 3x^2 - 4sqrt(3)x + 4 = 0; find them if real.",
      "b^2 - 4ac = 0: two equal real roots, x = 2sqrt(3)/3 twice", (_QD,), discriminant_nature, "3x^2 - 4sqrt(3)x + 4 = 0")
_c104("C10-4 Ex4.3-Q1(iii)", "Find the nature of the roots of 2x^2 - 6x + 3 = 0; find them if real.",
      "b^2 - 4ac = 12 > 0: x = (3 + sqrt(3))/2 and x = (3 - sqrt(3))/2", (_QD,), discriminant_nature, "2x^2 - 6x + 3 = 0")
_c104("C10-4 Ex4.3-Q2(i)", "Find the values of k for which 2x^2 + kx + 3 = 0 has two equal roots.",
      "k = 2sqrt(6) or k = -2sqrt(6)", (_QD,), equal_roots_k, "2x^2 + k*x + 3 = 0", shown="2x^2 + kx + 3 = 0")
_c104("C10-4 Ex4.3-Q2(ii)", "Find the values of k for which kx(x - 2) + 6 = 0 has two equal roots.",
      "k = 6 (k = 0 is rejected because the equation would not be quadratic)", (_QD,), equal_roots_k, "k*x*(x - 2) + 6 = 0", shown="kx(x - 2) + 6 = 0")
_c104("C10-4 Ex4.3-Q3", "Is it possible to design a rectangular mango grove whose length is twice its breadth and whose area is 800 square metres? If so, find its length and breadth.",
      "possible: breadth 20 m, length 40 m", (_QD, _QW), quad_story, "rectangular grove, length = 2 x breadth, area 800 square metres",
      ["breadth x metres, so length 2x metres"], [("Area", "length x breadth = (2x) x x")],
      "x*(2*x)", "800", solve="formula", disc_first=True, valid=_q4pos, why_reject="a breadth cannot be negative",
      readout=_q4ro_grove, ans="possible: breadth 20 m, length 40 m")
_c104("C10-4 Ex4.3-Q4", "The sum of the ages of two friends is 20 years and four years ago the product of their ages was 48. Is this possible? If so, find their present ages.",
      "not possible: b^2 - 4ac = -48, which is less than 0", (_QD, _QW), quad_story,
      "ages add up to 20; four years ago the product of the ages was 48", ["one friend is x years old, so the other is 20 - x"],
      [("Four years ago", "x - 4 and (20 - x) - 4 = 16 - x")],
      "(x - 4)*(16 - x)", "48", solve="formula", disc_first=True, impossible=_q4im_ages, ans="not possible")
_c104("C10-4 Ex4.3-Q5", "Is it possible to design a rectangular park of perimeter 80 m and area 400 square metres? If so, find its length and breadth.",
      "possible: b^2 - 4ac = 0; length 20 m and breadth 20 m (a square)", (_QD, _QW), quad_story,
      "rectangular park, perimeter 80 m, area 400 square metres", ["length x metres; half the perimeter is 40 m, so breadth (40 - x) metres"], [],
      "x*(40 - x)", "400", solve="formula", disc_first=True, valid=_q4pos, readout=_q4ro_park, ans="possible: length 20 m and breadth 20 m, a square")


# ---------------------------------------------------------------------------------------
# Class 10, Chapter 5 (Arithmetic Progressions): solvers.
# aprog_check, aprog_ad, aprog_terms, aprog_nth, aprog_position, aprog_count, aprog_conds, aprog_sum, aprog_chain, ...
# ---------------------------------------------------------------------------------------
def _a5f(dec):
    return _dn if dec else _fr


def _a5s(x):
    """Tidy a number or expression without turning sums of roots into nested roots."""
    x = sp.sympify(x)
    if x.is_Float:
        return sp.nsimplify(x)
    if x.free_symbols:
        return sp.expand(x)
    if x.is_Rational:
        return x
    return sp.radsimp(sp.expand(x))


def _a5n(x, dec=False):
    """A number, or a symbolic expression, as text: 5/2 (or 2.5 when dec), 3 + 2sqrt(2), a^2 - a."""
    x = _a5s(x)
    if x.free_symbols:
        return _re.sub(r"\*", "", str(x).replace("**", "^"))
    if x.is_Rational:
        return _dn(x) if dec else _fr(x)
    args = list(sp.Add.make_args(x))
    consts = [t for t in args if t.is_Rational]
    others = sorted([t for t in args if not t.is_Rational], key=lambda t: -float(t))
    out = ""
    for t in consts + others:
        txt = _dn(t) if (t.is_Rational and dec) else (_fr(t) if t.is_Rational else _re.sub(r"\*", "", str(t)))
        neg = txt.startswith("-")
        body = txt[1:] if neg else txt
        out = out + (" - " if neg else " + ") + body if out else ("-" if neg else "") + body
    return out


def _a5b(x, dec=False):
    """For subtraction and addition: negatives and sums go in brackets."""
    s = _a5n(x, dec)
    return f"({s})" if (s.startswith("-") or " + " in s or " - " in s) else s


def _a5p(x, dec=False):
    """For multiplication: negatives, fractions and sums go in brackets."""
    s = _a5n(x, dec)
    return f"({s})" if (s.startswith("-") or "/" in s or " + " in s or " - " in s) else s


def _a5ord(n):
    n = int(n)
    suf = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suf}"


def _a5same(x, y):
    d = _a5s(x) - _a5s(y)
    if d.free_symbols:
        return sp.simplify(d) == 0
    return abs(sp.N(d, 40)) < sp.Float("1e-30")


def _a5list(T, dec, more=True):
    return ", ".join(_a5n(t, dec) for t in T) + (", ..." if more else "")


def _a5tn(a, d, n):
    return _a5s(a + (n - 1) * d)


def _a5diffs(T, dec):
    D = [_a5s(sp.sympify(T[i + 1]) - sp.sympify(T[i])) for i in range(len(T) - 1)]
    parts = []
    for i, x in enumerate(D):
        first, second = _a5n(T[i + 1], dec), _a5b(T[i], dec)
        calc = f"{first} - {second}"
        parts.append(f"a{i + 2} - a{i + 1} = {calc}" + ("" if calc == _a5n(x, dec) else f" = {_a5n(x, dec)}"))
    return D, ";  ".join(parts)


def aprog_check(terms, more=3, dec=False, shown=None, finite=False, last=None, why=None, special=False, note=None):
    """Is a list of numbers an AP?  Differences of consecutive terms; if all are equal give d and the next terms."""
    T = [_a5s(t) for t in terms]
    steps = []
    if why:
        steps.append(("Situation", why))
    steps.append(("The list", shown or _a5list(T, dec, more=not finite and last is None)))
    if shown:
        simp = _a5list(T, dec, more=False)
        import re as _re5
        core = _re5.sub(r",\s*\.\.\.(,.*)?$", "", shown)
        if simp.replace(" ", "") != core.replace(" ", ""):
            steps.append(("Simplify the terms", simp))
    D, txt = _a5diffs(T, dec)
    steps.append(("Differences of consecutive terms", txt))
    allsame = all(_a5same(x, D[0]) for x in D)
    if allsame:
        d = D[0]
        steps.append(("Every difference is the same", f"d = {_a5n(d, dec)}"))
        steps.append(("Verdict", f"an AP with common difference d = {_a5n(d, dec)}" if sp.sympify(d).free_symbols else f"an AP with first term a = {_a5n(T[0], dec)} and common difference d = {_a5n(d, dec)}"))
        if last is not None:
            m = sp.nsimplify((sp.sympify(last) - T[0]) / d) + 1
            assert m.is_Integer and m >= len(T), "the last term does not fit the AP"
            steps.append(("Last term fits (my check)", f"{_a5n(last, dec)} = {_a5n(T[0], dec)} + (n - 1) x {_a5p(d, dec)} gives n = {m}, a whole number, so the list has {m} terms"))
        if more:
            prev, out, nxt = T[-1], [], []
            for k in range(more):
                new = _a5tn(T[0], d, len(T) + k + 1)
                out.append(f"{_a5n(prev, dec)} + {_a5b(d, dec)} = {_a5n(new, dec)}")
                nxt.append(new)
                prev = new
            steps.append((f"The next {more} terms", ";  ".join(out)))
            steps.append((f"So the AP continues", ", ".join(_a5n(t, dec) for t in T + nxt) + ", ..."))
    else:
        k = next(i for i, x in enumerate(D) if not _a5same(x, D[0]))
        steps.append(("The differences are not all equal", f"a2 - a1 = {_a5n(D[0], dec)}, but a{k + 2} - a{k + 1} = {_a5n(D[k], dec)}"))
        steps.append(("Verdict", "not an AP"))
        if not sp.sympify(D[0]).free_symbols and not (sp.sympify(D[0]).is_Rational and sp.sympify(D[k]).is_Rational):
            steps.append(("As decimals (my check)", f"{float(D[0]):.3f} and {float(D[k]):.3f}"))
        if special:
            syms = sorted(set().union(*[sp.sympify(t).free_symbols for t in T]), key=str)
            sols = sp.solve([sp.expand(D[i] - D[0]) for i in range(1, len(D))], syms, dict=True)
            vals = sorted({sp.nsimplify(s_[syms[0]]) for s_ in sols})
            steps.append(("My check: when are the differences equal?", f"only for {syms[0]} = " + " or ".join(_a5n(v_) for v_ in vals) + ", when every term is the same"))
    if note:
        steps.append(("Note", note))
    return steps


def aprog_ad(terms, dec=False, shown=None, finite=False):
    """First term a and common difference d of a given AP."""
    T = [_a5s(t) for t in terms]
    D = [T[i + 1] - T[i] for i in range(len(T) - 1)]
    assert all(_a5same(x, D[0]) for x in D), "not an AP"
    steps = [("The AP", shown or _a5list(T, dec, more=not finite))]
    if shown and _a5list(T, dec, more=False).replace(" ", "") != shown.replace(" ", "").replace(",...", ""):
        steps.append(("Simplify the terms", _a5list(T, dec, more=False)))
    steps.append(("First term", f"a = {_a5n(T[0], dec)}"))
    steps.append(("Common difference, any two consecutive terms", f"d = a2 - a1 = {_a5n(T[1], dec)} - {_a5b(T[0], dec)} = {_a5n(D[0], dec)}"))
    if len(T) > 2:
        steps.append(("Another difference (my check)", f"a3 - a2 = {_a5n(T[2], dec)} - {_a5b(T[1], dec)} = {_a5n(D[1], dec)}, the same"))
    return steps


def aprog_terms(a, d, count=4, dec=False):
    """The first few terms of the AP with first term a and common difference d."""
    a, d = sp.nsimplify(a), sp.nsimplify(d)
    steps = [("Given", f"a = {_a5n(a, dec)}, d = {_a5n(d, dec)}"), ("First term", f"a1 = a = {_a5n(a, dec)}")]
    cur, out = a, [a]
    for k in range(2, count + 1):
        new = cur + d
        steps.append((f"a{k} = a{k - 1} + d", f"{_a5n(cur, dec)} + {_a5b(d, dec)} = {_a5n(new, dec)}"))
        assert new == a + (k - 1) * d
        cur = new
        out.append(new)
    steps.append((f"The first {count} terms", ", ".join(_a5n(t, dec) for t in out) + ", ..."))
    return steps


def aprog_nth(a=None, d=None, n=None, terms=None, dec=False, shown=None, setup=None, finite=False):
    """The nth term an = a + (n - 1)d."""
    steps = list(setup or [])
    if terms is not None:
        T = [_a5s(t) for t in terms]
        a, d = T[0], T[1] - T[0]
        assert all(_a5same(T[i + 1] - T[i], d) for i in range(len(T) - 1))
        steps.append(("The AP", shown or _a5list(T, dec, more=not finite)))
        steps.append(("Here", f"a = {_a5n(a, dec)}, d = {_a5n(T[1], dec)} - {_a5b(T[0], dec)} = {_a5n(d, dec)} and n = {n}"))
    else:
        a, d = sp.nsimplify(a), sp.nsimplify(d)
        steps.append(("Given", f"a = {_a5n(a, dec)}, d = {_a5n(d, dec)}, n = {n}"))
    steps.append(("The nth term of an AP", "an = a + (n - 1)d"))
    dd = (n - 1) * d
    val = a + dd
    steps.append((f"The {_a5ord(n)} term, a{n}", f"{_a5n(a, dec)} + ({n} - 1) x {_a5p(d, dec)} = {_a5n(a, dec)} + {_a5b(dd, dec)} = {_a5n(val, dec)}"))
    assert val == a + (n - 1) * d
    return steps


def aprog_position(a=None, d=None, values=(), terms=None, dec=False, shown=None, setup=None, finite=False, why_pos=True):
    """Which term of the AP is the given value (and is a given value a term at all)?"""
    steps = list(setup or [])
    if terms is not None:
        T = [_a5s(t) for t in terms]
        a, d = T[0], T[1] - T[0]
        assert all(_a5same(T[i + 1] - T[i], d) for i in range(len(T) - 1))
        steps.append(("The AP", shown or _a5list(T, dec, more=not finite)))
        steps.append(("Here", f"a = {_a5n(a, dec)}, d = {_a5n(T[1], dec)} - {_a5b(T[0], dec)} = {_a5n(d, dec)}"))
    else:
        a, d = sp.nsimplify(a), sp.nsimplify(d)
        steps.append(("Given", f"a = {_a5n(a, dec)}, d = {_a5n(d, dec)}"))
    f = _a5f(dec)
    out = {}
    for v in values:
        v = sp.nsimplify(v)
        steps.append((f"Let the nth term be {_a5n(v, dec)}", f"an = a + (n - 1)d, so {_a5n(v, dec)} = {_a5n(a, dec)} + (n - 1) x {_a5p(d, dec)}"))
        c0 = a - d
        steps.append(("Multiply out the bracket", f"{_a5n(v, dec)} = {_lt([(c0, ''), (d, 'n')], f)}"))
        steps.append(("Collect the numbers on one side", f"{_a5n(v - c0, dec)} = {_lt([(d, 'n')], f)}"))
        n = sp.nsimplify((v - c0) / d)
        steps.append(("Divide by the coefficient of n", f"n = {_a5n(v - c0, dec)}/{_a5p(d, dec)} = {_a5n(n, dec)}"))
        ok = n.is_Integer and n >= 1
        if ok:
            steps.append(("n is a positive integer", f"so {_a5n(v, dec)} is the {_a5ord(n)} term"))
        else:
            steps.append(("n is not a positive integer", f"so {_a5n(v, dec)} is not a term of this AP"))
        assert (a + (n - 1) * d == v)
        out[v] = n if ok else None
    return steps


def aprog_count(a=None, d=None, last=None, terms=None, dec=False, shown=None, setup=None, finite=True, from_last=None, alt=False, expect_list=None):
    """The number of terms of a finite AP from l = a + (n - 1)d; optionally the m-th term from the last."""
    steps = list(setup or [])
    if terms is not None:
        T = [_a5s(t) for t in terms]
        a, d = T[0], T[1] - T[0]
        assert all(_a5same(T[i + 1] - T[i], d) for i in range(len(T) - 1))
        steps.append(("The AP", shown or (_a5list(T, dec, more=False) + ", ..., " + _a5n(last, dec))))
        steps.append(("Here", f"a = {_a5n(a, dec)}, d = {_a5n(T[1], dec)} - {_a5b(T[0], dec)} = {_a5n(d, dec)}, last term l = {_a5n(last, dec)}"))
    else:
        a, d, last = sp.nsimplify(a), sp.nsimplify(d), sp.nsimplify(last)
        steps.append(("Given", f"a = {_a5n(a, dec)}, d = {_a5n(d, dec)}, last term l = {_a5n(last, dec)}"))
    steps.append(("The last term is an", "l = a + (n - 1)d"))
    steps.append(("Put in the values", f"{_a5n(last, dec)} = {_a5n(a, dec)} + (n - 1) x {_a5p(d, dec)}"))
    steps.append(("Move a to the other side", f"{_a5n(last - a, dec)} = (n - 1) x {_a5p(d, dec)}"))
    q = sp.nsimplify((last - a) / d)
    steps.append(("Divide by d", f"n - 1 = {_a5n(last - a, dec)}/{_a5p(d, dec)} = {_a5n(q, dec)}"))
    n = q + 1
    assert n.is_Integer and n >= 1, "the last term does not fit the AP"
    steps.append(("Number of terms", f"n = {_a5n(q, dec)} + 1 = {n}"))
    if from_last:
        m = int(from_last)
        k = n - m + 1
        val = a + (k - 1) * d
        steps.append((f"The {_a5ord(m)} term from the last is the {_a5ord(k)} term", f"n - {m} + 1 = {n} - {m} + 1 = {k}  (not {n - m}: the last term itself is the 1st from the last)"))
        steps.append((f"The {_a5ord(k)} term, a{k}", f"{_a5n(a, dec)} + ({k} - 1) x {_a5p(d, dec)} = {_a5n(a, dec)} + {_a5b((k - 1) * d, dec)} = {_a5n(val, dec)}"))
        if alt:
            ra, rd = last, -d
            alt_val = ra + (m - 1) * rd
            assert alt_val == val
            steps.append(("Alternative: write the AP in reverse order", f"a = {_a5n(ra, dec)} and d = {_a5n(rd, dec)} (the signs change)"))
            steps.append((f"Now the {_a5ord(m)} term of the reversed AP", f"{_a5n(ra, dec)} + ({m} - 1) x {_a5p(rd, dec)} = {_a5n(ra, dec)} + {_a5b((m - 1) * rd, dec)} = {_a5n(alt_val, dec)}"))
    return steps


# ---- sums, conditions on a and d, and the general "find the unknown" chain ----
def _a5head(a, d, n, terms, dec, shown, finite, setup, l=None):
    steps = list(setup or [])
    if terms is not None:
        T = [_a5s(t) for t in terms]
        a, d = T[0], T[1] - T[0]
        assert all(_a5same(T[i + 1] - T[i], d) for i in range(len(T) - 1))
        steps.append(("The AP", shown or (_a5list(T, dec, more=not finite) if l is None else _a5list(T, dec, more=False) + ", ..., " + _a5n(l, dec))))
        steps.append(("Here", f"a = {_a5n(a, dec)}, d = {_a5n(T[1], dec)} - {_a5b(T[0], dec)} = {_a5n(d, dec)} and n = {n}"))
    else:
        a = _a5s(a)
        d = _a5s(d) if d is not None else None
        txt = f"a = {_a5n(a, dec)}" + (f", d = {_a5n(d, dec)}" if d is not None else "") + f", n = {n}" + (f", l = {_a5n(l, dec)}" if l is not None else "")
        steps.append(("Given", txt))
    return steps, a, d


def aprog_sum(a=None, d=None, n=None, terms=None, l=None, dec=False, setup=None, shown=None, finite=False):
    """The sum of the first n terms: S = (n/2)[2a + (n - 1)d], or S = (n/2)(a + l) when the last term is given."""
    steps, a, d = _a5head(a, d, n, terms, dec, shown, finite, setup, l if terms is not None else None)
    if l is None:
        steps.append(("Sum of the first n terms", "S = (n/2)[2a + (n - 1)d]"))
        dd = (n - 1) * d
        inner = 2 * a + dd
        S_ = sp.Rational(n, 2) * inner
        half = f"{n}/2"
        steps.append((f"S{n}", f"{half} x [2 x {_a5p(a, dec)} + ({n} - 1) x {_a5p(d, dec)}] = {half} x [{_a5n(2 * a, dec)} + {_a5b(dd, dec)}] = {_a5n(sp.Rational(n, 2), dec)} x {_a5p(inner, dec)} = {_a5n(S_, dec)}"))
        assert S_ == sum(a + k * d for k in range(n))
    else:
        l = _a5s(l)
        steps.append(("Sum when the last term is known", "S = (n/2)(a + l)"))
        S_ = sp.Rational(n, 2) * (a + l)
        steps.append((f"S{n}", f"{n}/2 x ({_a5n(a, dec)} + {_a5b(l, dec)}) = {_a5n(sp.Rational(n, 2), dec)} x {_a5p(a + l, dec)} = {_a5n(S_, dec)}"))
    return steps


def _a5lin_text(c0, ca, cd, f):
    return _lt([(c0, ""), (ca, "a"), (cd, "d")], f)


def _a5conds(conds, given=None, find=(), dec=False, setup=None, need=("a", "d")):
    """Conditions on terms or sums, e.g. 'a3 = 5', 'a7 - a5 = 12', 'a4 + a8 = 24', 'S14 = 1050', are turned into
    linear equations in a and d, which are solved; find items: ('ap', m), ('term', k), ('sum', k), ('which', v), ('sn',)."""
    f = _a5f(dec)
    a_, d_ = sp.symbols("a d")
    giv = {k: sp.nsimplify(v) for k, v in (given or {}).items()}
    steps = list(setup or [])
    if giv:
        steps.append(("Given", ", ".join(f"{k} = {_a5n(v, dec)}" for k, v in giv.items())))
    uses_term = any(_re.search(r"\ba\d", c) for c in conds)
    uses_sum = any(_re.search(r"\bS\d", c) for c in conds)
    if uses_term:
        steps.append(("The kth term of an AP", "ak = a + (k - 1)d"))
    if uses_sum:
        steps.append(("Sum of the first k terms", "Sk = (k/2)[2a + (k - 1)d]"))

    def tok_expr(kind, k):
        k = int(k)
        return a_ + (k - 1) * d_ if kind == "a" else sp.Rational(k, 2) * (2 * a_ + (k - 1) * d_)

    def sub_given(e):
        return sp.expand(e.subs({sp.Symbol(k): v for k, v in giv.items()}))

    eqs = []
    for i, c in enumerate(conds, 1):
        lhs, rhs = c.split("=")
        lhs, rhs = lhs.strip(), sp.nsimplify(sp.sympify(rhs.strip()))
        toks = _re.findall(r"\b([aS])(\d+)\b", lhs)
        e = sp.sympify(_re.sub(r"\b([aS])(\d+)\b", lambda m: f"({sp.sstr(tok_expr(m.group(1), m.group(2)))})", lhs), locals={"a": a_, "d": d_})
        e = sub_given(e)
        ca, cd, c0 = e.coeff(a_, 1), e.coeff(d_, 1), e.subs({a_: 0, d_: 0})
        simp = _a5lin_text(c0, ca, cd, f)
        if len(toks) == 1 and lhs == f"{toks[0][0]}{toks[0][1]}":
            kind, k = toks[0][0], int(toks[0][1])
            A = _a5n(giv["a"], dec) if "a" in giv else "a"
            dtxt = f" x {_a5p(giv['d'], dec)}" if "d" in giv else "d"
            if kind == "a":
                raw = f"{A} + ({k} - 1){dtxt}"
            else:
                twoa = f"2 x {_a5p(giv['a'], dec)}" if "a" in giv else "2a"
                raw = f"({k}/2) x [{twoa} + ({k} - 1){dtxt}]"
        else:
            def one(m):
                ex = sub_given(tok_expr(m.group(1), m.group(2)))
                return f"({_a5lin_text(ex.subs({a_: 0, d_: 0}), ex.coeff(a_, 1), ex.coeff(d_, 1), f)})"
            raw = _re.sub(r"\b([aS])(\d+)\b", one, lhs)
        txt = f"{raw} = {simp} = {_a5n(rhs, dec)}" if raw != simp else f"{simp} = {_a5n(rhs, dec)}"
        steps.append((f"({i}) {c}", txt))
        k_ = rhs - c0
        if c0 != 0:
            steps.append((f"({i}) numbers to the right", f"{_a5lin_text(0, ca, cd, f)} = {_a5n(k_, dec)}"))
        g = sp.igcd(*[int(t) for t in (ca, cd, k_) if t != 0]) if all(sp.nsimplify(t).is_Integer for t in (ca, cd, k_)) else 1
        if g > 1 and ca != 0 and cd != 0:
            ca, cd, k_ = ca / g, cd / g, k_ / g
            steps.append((f"({i}) divide by {g}", f"{_a5lin_text(0, ca, cd, f)} = {_a5n(k_, dec)}"))
        eqs.append((sp.nsimplify(ca), sp.nsimplify(cd), sp.nsimplify(k_), i))
    unknown = [s_ for s_ in ("a", "d") if s_ not in giv]
    sol = dict(giv)
    coef = {"a": 0, "d": 1}
    # equations with a single unknown first
    pending = list(eqs)
    while not all(k in sol for k in need):
        single = [e for e in pending if (e[0] != 0) != (e[1] != 0)]
        if single:
            ca, cd, k_, i = single[0]
            nm, c = ("a", ca) if ca != 0 else ("d", cd)
            val = sp.nsimplify(k_ / c)
            steps.append((f"From ({i}) solve for {nm}", f"{nm} = {_a5n(k_, dec)}/{_a5p(c, dec)} = {_a5n(val, dec)}" if c != 1 else f"{nm} = {_a5n(val, dec)}"))
            sol[nm] = val
            pending = [e for e in pending if e[3] != i]
            # put it into the other equations
            for ca2, cd2, k2, i2 in list(pending):
                other = "d" if nm == "a" else "a"
                co, cn = (cd2, ca2) if nm == "a" else (ca2, cd2)
                if co != 0 and other not in sol:
                    steps.append((f"Put {nm} = {_a5n(val, dec)} into ({i2})", f"{_lt([(co, other)], f)} + {_a5p(cn, dec)} x {_a5p(val, dec)} = {_a5n(k2, dec)}"))
                    rest = k2 - cn * val
                    v2 = sp.nsimplify(rest / co)
                    steps.append((f"Solve for {other}", f"{_a5n(rest, dec)}/{_a5p(co, dec)} = {_a5n(v2, dec)}" if co != 1 else f"{other} = {_a5n(v2, dec)}"))
                    if co != 1:
                        steps[-1] = (steps[-1][0], f"{other} = " + steps[-1][1])
                    sol[other] = v2
                    pending = [e for e in pending if e[3] != i2]
            continue
        assert len(pending) >= 2, "the conditions do not fix a and d"
        (a1, b1, k1, i1), (a2, b2, k2, i2) = pending[0], pending[1]
        e1 = f"{sp.sstr(a1)}*a + {sp.sstr(b1)}*d = {sp.sstr(k1)}"
        e2 = f"{sp.sstr(a2)}*a + {sp.sstr(b2)}*d = {sp.sstr(k2)}"
        st, (av, dv) = _solve_pair_steps(e1, e2, "elimination", None, None, "a", "d", f, (f"({i1})", f"({i2})"))
        steps += st
        sol["a"], sol["d"] = sp.nsimplify(av), sp.nsimplify(dv)
    a, d = sol.get("a"), sol.get("d")
    for ca, cd, k_, i in eqs:
        assert (ca * (a if a is not None else 0) + cd * (d if d is not None else 0) == k_) or a is None or d is None
    if a is not None and d is not None:
        steps.append(("So", f"a = {_a5n(a, dec)} and d = {_a5n(d, dec)}"))
    for it in find:
        kind = it[0]
        if kind == "ap":
            m = it[1]
            steps.append(("The AP", ", ".join(_a5n(a + j * d, dec) for j in range(m)) + ", ..."))
        elif kind == "term":
            k = it[1]
            steps.append((f"The {_a5ord(k)} term, a{k}", f"{_a5n(a, dec)} + ({k} - 1) x {_a5p(d, dec)} = {_a5n(a, dec)} + {_a5b((k - 1) * d, dec)} = {_a5n(a + (k - 1) * d, dec)}"))
        elif kind == "sum":
            k = it[1]
            inner = 2 * a + (k - 1) * d
            S_ = sp.Rational(k, 2) * inner
            steps.append((f"The sum of the first {k} terms, S{k}", f"{k}/2 x [2 x {_a5p(a, dec)} + ({k} - 1) x {_a5p(d, dec)}] = {_a5n(sp.Rational(k, 2), dec)} x {_a5p(inner, dec)} = {_a5n(S_, dec)}"))
        elif kind == "which":
            steps += aprog_position(a, d, [it[1]], dec=dec)[1:]
        elif kind == "sn":
            n_ = sp.Symbol("n")
            ex = sp.expand(n_ / 2 * (2 * a + (n_ - 1) * d))
            br = _lt([(2 * a - d, ""), (d, "n")], f)
            steps.append(("The sum of the first n terms", f"Sn = (n/2)[2 x {_a5p(a, dec)} + (n - 1) x {_a5p(d, dec)}] = (n/2) x ({br}) = {_poly_text(ex, 'n')}"))
    return steps, (a, d)


_A5_FORMULA = {"F1": "an = a + (n - 1)d", "F2": "Sn = (n/2)[2a + (n - 1)d]", "F3": "Sn = (n/2)(a + an)"}


def _a5names(known):
    n = known.get("n")
    return {"a": "a", "d": "d", "n": "n", "l": f"a{n}" if n is not None else "an", "S": f"S{n}" if n is not None else "Sn"}


def _a5subtxt(form, v, dec):
    """The formula with the known numbers put in (the unknown stays as its letter)."""
    nm = _a5names(v)
    T = lambda k: _a5n(v[k], dec) if v.get(k) is not None else nm[k]
    P_ = lambda k: _a5p(v[k], dec) if v.get(k) is not None else nm[k]
    B_ = lambda k: _a5b(v[k], dec) if v.get(k) is not None else nm[k]
    N = T("n")
    half = f"{N}/2"
    dm = f" x {P_('d')}" if v.get("d") is not None else "d"
    if form == "F1":
        return f"{T('l')} = {T('a')} + ({N} - 1){dm}"
    if form == "F2":
        two_a = f"2 x {P_('a')}" if v.get("a") is not None else "2a"
        return f"{T('S')} = {half} x [{two_a} + ({N} - 1){dm}]"
    return f"{T('S')} = {half} x ({T('a')} + {B_('l')})"


def _a5rhs(form, v, u):
    g = lambda k: u if v.get(k) is None else sp.nsimplify(v[k])
    a, d, n, l = g("a"), g("d"), g("n"), g("l")
    if form == "F1":
        return a + (n - 1) * d
    if form == "F2":
        return n * (2 * a + (n - 1) * d) / 2
    return n * (a + l) / 2


def _a5lhs(form, v):
    return sp.nsimplify(v["l"]) if form == "F1" else sp.nsimplify(v["S"])


def _a5chain(known, plan, dec, valid=None):
    """Run the plan on the known values; returns (steps, [known-dicts at the end])."""
    if not plan:
        return [], [known]
    f = _a5f(dec)
    target, form = plan[0]
    v = dict(known)
    lhs_key = "l" if form == "F1" else "S"
    need = {"F1": ["a", "d", "n", "l"], "F2": ["a", "d", "n", "S"], "F3": ["a", "n", "l", "S"]}[form]
    assert target in need and all(k in known for k in need if k != target), (target, form, known)
    nm = _a5names(known if target != "n" else {k: x for k, x in known.items()})
    nm_target = nm[target]
    steps = [(f"Use the formula for {'a term' if form == 'F1' else 'the sum'}", _A5_FORMULA[form])]
    sub_v = {k: x for k, x in known.items() if k != target}
    sub_v[target] = None
    u = sp.Symbol("u")
    if target == lhs_key:
        a, d, n = [known.get(k) for k in ("a", "d", "n")]
        val = sp.nsimplify(_a5rhs(form, {**known, target: None}, u).subs(u, 0)) if False else None
        known2 = dict(known)
        rhs_val = _a5rhs(form, {**known, target: None}, u)
        rhs_val = sp.nsimplify(rhs_val)
        left = _a5subtxt(form, sub_v, dec)
        left = left.split(" = ", 1)[1] if " = " in left else left
        if form == "F1":
            dd = (known["n"] - 1) * known["d"]
            cont = f"{_a5n(known['a'], dec)} + ({known['n']} - 1) x {_a5p(known['d'], dec)} = {_a5n(known['a'], dec)} + {_a5b(dd, dec)} = {_a5n(rhs_val, dec)}"
        elif form == "F2":
            dd = (known["n"] - 1) * known["d"]
            inner = 2 * known["a"] + dd
            cont = f"{known['n']}/2 x [2 x {_a5p(known['a'], dec)} + ({known['n']} - 1) x {_a5p(known['d'], dec)}] = {known['n']}/2 x [{_a5n(2 * known['a'], dec)} + {_a5b(dd, dec)}] = {_a5n(sp.Rational(known['n'], 2), dec)} x {_a5p(inner, dec)} = {_a5n(rhs_val, dec)}"
        else:
            cont = f"{known['n']}/2 x ({_a5n(known['a'], dec)} + {_a5b(known['l'], dec)}) = {_a5n(sp.Rational(known['n'], 2), dec)} x {_a5p(known['a'] + known['l'], dec)} = {_a5n(rhs_val, dec)}"
        steps.append((nm_target, cont))
        known2[target] = rhs_val
        st, ends = _a5chain(known2, plan[1:], dec, valid)
        return steps + st, ends
    # the unknown is on the right-hand side of the formula
    L = _a5lhs(form, known)
    steps.append(("Put in the values", _a5subtxt(form, sub_v, dec)))
    rhs = sp.expand(_a5rhs(form, {**known, target: None}, u))
    poly = sp.Poly(rhs, u)
    deg = poly.degree()
    if deg == 1:
        c, c0 = poly.coeff_monomial(u), poly.coeff_monomial(1)
        c, c0 = sp.nsimplify(c), sp.nsimplify(c0)
        steps.append(("Simplify", f"{_a5n(L, dec)} = {_lt([(c0, ''), (c, nm_target)], f)}"))
        if c0 != 0:
            steps.append(("Collect the numbers on one side", f"{_a5n(L - c0, dec)} = {_lt([(c, nm_target)], f)}"))
        val = sp.nsimplify((L - c0) / c)
        quo = f"{_a5n(L - c0, dec)}/{_a5p(c, dec)}"
        steps.append((f"Solve for {nm_target}", f"{nm_target} = {quo}" + ("" if quo == _a5n(val, dec) else f" = {_a5n(val, dec)}") if c != 1 else f"{nm_target} = {_a5n(val, dec)}"))
        if target == "n":
            assert val.is_Integer and val >= 1, "n must be a positive integer"
        known2 = dict(known)
        known2[target] = val
        assert sp.nsimplify(_a5rhs(form, known2, u)) == L
        st, ends = _a5chain(known2, plan[1:], dec, valid)
        return steps + st, ends
    # quadratic in n (sum formula with n unknown)
    assert deg == 2 and target == "n" and form == "F2"
    a, d = known["a"], known["d"]
    steps.append(("Simplify the bracket", f"{_a5n(L, dec)} = n/2 x ({_lt([(2 * a - d, ''), (d, 'n')], f)})"))
    quad = sp.expand(2 * rhs - 2 * L)
    q0 = _poly_text(quad, "u").replace("u", "n")
    steps.append(("Multiply by 2 and bring all terms to one side", f"{q0} = 0"))
    qpoly = sp.expand(quad.subs(u, sp.Symbol("n")))
    poly2, rs = _q4reduce(qpoly, "n")
    steps += rs
    fs, roots = _q4factor(poly2, "n")
    steps += fs
    roots = [sp.nsimplify(r) for r in roots]
    good = []
    rejected = False
    for r in dict.fromkeys(roots):
        ok = r.is_Integer and r >= 1
        if ok:
            good.append(r)
        else:
            rejected = True
            steps.append((f"Reject n = {_a5n(r, dec)}", "the number of terms must be a positive integer"))
    if len(good) == 1 and rejected:
        steps.append(("Accept", f"n = {_a5n(good[0], dec)}"))
    if len(good) > 1:
        steps.append(("Both values are positive whole numbers", " and ".join(f"n = {_a5n(r, dec)}" for r in good)))
    ends_all, steps_all = [], list(steps)
    for r in good:
        known2 = dict(known)
        known2["n"] = r
        assert sp.nsimplify(_a5rhs("F2", known2, u)) == L
        st, ends = _a5chain(known2, plan[1:], dec, valid)
        if st and len(good) > 1:
            steps_all.append((f"For n = {_a5n(r, dec)}", ""))
        steps_all += st
        ends_all += ends
    return steps_all, ends_all


def aprog_chain(given, plan, dec=False, setup=None, terms=None, shown=None, finite=False, ans=None):
    """Find the unknown quantities of an AP one after the other: given is a dict of a, d, n, l (the nth term), S;
    plan is a list of (target, formula) with formula 'F1' (an = a + (n - 1)d), 'F2' (sum with 2a) or 'F3' (sum with a + an)."""
    steps = list(setup or [])
    g = {k: sp.nsimplify(v) for k, v in given.items()}
    if terms is not None:
        T = [_a5s(t) for t in terms]
        g["a"], g["d"] = T[0], T[1] - T[0]
        steps.append(("The AP", shown or _a5list(T, dec, more=not finite)))
    nm = _a5names(g)
    txt = ", ".join(f"{nm[k]} = {_a5n(g[k], dec)}" for k in ("a", "d", "n", "l", "S") if k in g)
    steps.append(("Given", txt))
    st, ends = _a5chain(g, plan, dec)
    steps += st
    if ans:
        steps.append(("Answer", ans))
    return steps


# ---- missing terms, multiple choice, and formulas for an or Sn ----
def aprog_missing(known, total, dec=False, shown=None):
    """Fill the boxes of an AP: known = {position: value, ...} (two or more), total = number of terms."""
    f = _a5f(dec)
    kn = {int(p): _a5s(v) for p, v in known.items()}
    ps = sorted(kn)
    p, q = ps[0], ps[-1]
    steps = [("The AP", shown or ", ".join(_a5n(kn[i], dec) if i in kn else "[ ]" for i in range(1, total + 1))),
             ("Known terms", f"a{p} = {_a5n(kn[p], dec)} and a{q} = {_a5n(kn[q], dec)}")]
    gap = q - p
    d = _a5s((kn[q] - kn[p]) / gap)
    steps.append((f"a{q} = a{p} + ({q} - {p})d", f"{_a5n(kn[q], dec)} = {_a5n(kn[p], dec)} + {gap}d"))
    steps.append(("Solve for d", f"{gap}d = {_a5n(kn[q] - kn[p], dec)}, so d = {_a5n(d, dec)}"))
    a = _a5s(kn[p] - (p - 1) * d)
    if p != 1:
        steps.append(("First term", f"a = a{p} - {str(p - 1) if p - 1 != 1 else ''}d = {_a5n(kn[p], dec)} - {_a5p((p - 1) * d, dec)} = {_a5n(a, dec)}"))
    full = [_a5s(a + i * d) for i in range(total)]
    for i in range(1, total + 1):
        assert i not in kn or kn[i] == full[i - 1]
    miss = []
    for i in range(1, total + 1):
        if i not in kn:
            prev = full[i - 2] if i > 1 else None
            miss.append(f"a{i} = " + (f"{_a5n(prev, dec)} + {_a5p(d, dec)} = " if prev is not None else "") + _a5n(full[i - 1], dec))
    steps.append(("The missing terms", ";  ".join(miss)))
    steps.append(("The complete AP", ", ".join(_a5n(t, dec) for t in full)))
    return steps


def aprog_mcq(steps, value, options, dec=False):
    """Compare a computed value with the options (A) ... (D)."""
    hit = [k for k, v in options.items() if _a5same(_a5s(v), _a5s(value))]
    assert len(hit) == 1, hit
    steps = list(steps)
    steps.append(("Compare with the options", ", ".join(f"({k}) {_a5n(v, dec)}" for k, v in options.items())))
    steps.append(("Choice", f"({hit[0]}) {_a5n(value, dec)}"))
    return steps


def _a5rule_sub(rule, k):
    t = _re.sub(r"(\d)n", rf"\1 x {k}", rule)
    return _re.sub(r"\bn\b", str(k), t)


def aprog_from_formula(rule, n_sum=None, first=3, dec=False):
    """A list given by its nth term (an = 3 + 2n): show it is an AP and (optionally) add up the first n_sum terms."""
    n = sp.Symbol("n")
    ex = sp.sympify(_re.sub(r"(\d)n", r"\1*n", rule), locals={"n": n})
    steps = [("The nth term", f"an = {rule}")]
    vals = [ex.subs(n, k) for k in range(1, first + 1)]
    for k, v in enumerate(vals, 1):
        steps.append((f"a{k}", f"{_rule_text(rule, k)} = {_a5n(v, dec)}"))
    D = [vals[i + 1] - vals[i] for i in range(first - 1)]
    steps.append(("Differences of consecutive terms", ";  ".join(f"{_a5n(vals[i + 1], dec)} - {_a5b(vals[i], dec)} = {_a5n(D[i], dec)}" for i in range(first - 1))))
    d = sp.simplify(ex.subs(n, n + 1) - ex)
    assert d.is_number and all(x == d for x in D)
    nxt = _re.sub(r"(\d)n", r"\1(n + 1)", rule)
    steps.append(("For every n (my check)", f"a(n+1) - an = [{nxt}] - [{rule}] = {_a5n(d, dec)}, a constant"))
    a = vals[0]
    steps.append(("So it is an AP", f"a = {_a5n(a, dec)}, d = {_a5n(d, dec)}"))
    if n_sum:
        steps += aprog_sum(a=a, d=d, n=n_sum, dec=dec)[1:]
    return steps


def _rule_text(rule, k):
    return f"a{k} = " + _a5rule_sub(rule, k)


def _a5fromSn(rule):
    """The sum of the first n terms is given (Sn = 4n - n^2): find the terms from an = Sn - S(n-1)."""
    n = sp.Symbol("n")
    ex = sp.sympify(_re.sub(r"(\d)n", r"\1*n", rule.replace("^", "**")), locals={"n": n})
    S_ = lambda k: ex.subs(n, k)
    sub = lambda k: _re.sub(r"\bn\b", str(k), _re.sub(r"(\d)n", rf"\1 x {k}", rule))
    steps = [("Sn", f"Sn = {rule}")]
    steps.append(("First term a1 = S1", f"S1 = {sub(1)} = {S_(1)}, so a1 = {S_(1)}"))
    steps.append(("Sum of two terms S2", f"S2 = {sub(2)} = {S_(2)}"))
    steps.append(("Second term a2 = S2 - S1", f"a2 = {S_(2)} - {_a5b(S_(1))} = {S_(2) - S_(1)}"))
    steps.append(("Third term a3 = S3 - S2", f"S3 = {sub(3)} = {S_(3)}, so a3 = {S_(3)} - {_a5b(S_(2))} = {S_(3) - S_(2)}"))
    steps.append(("Tenth term a10 = S10 - S9", f"S10 = {sub(10)} = {S_(10)} and S9 = {sub(9)} = {S_(9)}, so a10 = {S_(10)} - {_a5b(S_(9))} = {S_(10) - S_(9)}"))
    an = sp.expand(ex - ex.subs(n, n - 1))
    steps.append(("The nth term an = Sn - S(n-1)", f"an = {rule} - [{_re.sub(r'(?<!\\d)n', '(n - 1)', _re.sub(r'(\\d)n', r'\\1(n - 1)', rule))}] = {_lt([(an.subs(n, 0), ''), (an.coeff(n, 1), 'n')])}"))
    assert [an.subs(n, k) for k in (1, 2, 3, 10)] == [S_(1), S_(2) - S_(1), S_(3) - S_(2), S_(10) - S_(9)]
    return steps, an


# ---- word problems and special cases ----
def _a5join(*parts):
    out = []
    for p_ in parts:
        out += list(p_)
    return out


def reena_salary():
    """Section 5.3: Reena's monthly salary in the 5th, 6th, 15th and 25th year."""
    a, d = 8000, 500
    steps = [("Situation", "starting monthly salary Rs 8000, annual increment Rs 500"), ("The salaries", "8000, 8500, 9000, 9500, 10000, ..."),
             ("It is an AP", "each year's salary is the previous one plus the same Rs 500"), ("Given", f"a = {a}, d = {d}"),
             ("The nth term of an AP", "an = a + (n - 1)d")]
    for n in (5, 6, 15, 25):
        steps.append((f"Salary for the {_a5ord(n)} year, a{n}", f"{a} + ({n} - 1) x {d} = {a} + {(n - 1) * d} = {a + (n - 1) * d}"))
    return steps


def aprog_story_interest():
    """Example 9: simple interest on Rs 1000 at 8% per year."""
    steps = [("Simple interest", "SI = P x R x T / 100")]
    for t in (1, 2, 3):
        steps.append((f"Interest at the end of year {t}", f"1000 x 8 x {t} / 100 = Rs {1000 * 8 * t // 100}"))
    steps += aprog_check([80, 160, 240], more=0, shown="80, 160, 240, ...")
    steps += aprog_nth(80, 80, 30)
    steps.append(("Answer", "yes, an AP; the interest at the end of 30 years is Rs 2400"))
    return steps


def aprog_story_gauss():
    """Section 5.4: Gauss's sum 1 + 2 + ... + 100."""
    steps = [("Write the sum", "S = 1 + 2 + 3 + ... + 99 + 100"), ("Write it in reverse order", "S = 100 + 99 + ... + 3 + 2 + 1"),
             ("Add term by term", "2S = (1 + 100) + (2 + 99) + ... + (100 + 1) = 101 + 101 + ... + 101 (100 times)"), ("So", "2S = 100 x 101 = 10100")]
    steps.append(("Divide by 2", "S = 10100/2 = 5050"))
    steps += aprog_sum(a=1, n=100, l=100)
    assert sum(range(1, 101)) == 5050
    return steps


def aprog_story_naturals():
    """Example 14(ii): 1 + 2 + ... + n."""
    n = sp.Symbol("n")
    ex = sp.expand(n * (1 + n) / 2)
    assert sp.simplify(ex - n * (n + 1) / 2) == 0
    return [("The sum", "Sn = 1 + 2 + 3 + ... + n"), ("It is an AP", "a = 1, d = 1, and the last term is l = n"),
            ("Sum when the last term is known", "S = (n/2)(a + l)"), ("Put in a = 1 and l = n", "Sn = n(1 + n)/2"),
            ("Written another way", "Sn = n(n + 1)/2"), ("Check with n = 1000 (my check)", f"1000 x 1001/2 = {1000 * 1001 // 2}")]


def aprog_story_two_aps():
    """Ex 5.2 Q12: two APs with the same common difference."""
    steps = [("Let the APs be", "first AP: a, d;  second AP: b, d (the same d)"),
             ("100th terms", "a100 = a + 99d and b100 = b + 99d"), ("Their difference", "a100 - b100 = (a + 99d) - (b + 99d) = a - b = 100"),
             ("1000th terms", "a1000 = a + 999d and b1000 = b + 999d"), ("Their difference", "a1000 - b1000 = (a + 999d) - (b + 999d) = a - b = 100"),
             ("Why (my check)", "the d terms cancel, so the difference of the nth terms is a - b for every n"),
             ("Answer", "100")]
    for a_, b_, d_ in ((7, -93, 4), (0, -100, -3)):
        assert (a_ + 99 * d_) - (b_ + 99 * d_) == 100 and (a_ + 999 * d_) - (b_ + 999 * d_) == 100
    return steps


def aprog_story_equal_nth():
    """Ex 5.2 Q15: for which n are the nth terms of 63, 65, 67, ... and 3, 10, 17, ... equal?"""
    n = sp.Symbol("n")
    steps = [("First AP", "63, 65, 67, ...: a = 63, d = 65 - 63 = 2"), ("Second AP", "3, 10, 17, ...: a = 3, d = 10 - 3 = 7"),
             ("nth term of the first", "63 + (n - 1) x 2 = 61 + 2n"), ("nth term of the second", "3 + (n - 1) x 7 = 7n - 4"),
             ("Equal nth terms", "61 + 2n = 7n - 4"), ("Collect the terms", "65 = 5n"), ("Divide by 5", "n = 13"),
             ("Check (my check)", f"first: 63 + 12 x 2 = {63 + 24}; second: 3 + 12 x 7 = {3 + 84}"),
             ("Answer", "n = 13")]
    assert sp.solve(sp.Eq(61 + 2 * n, 7 * n - 4), n) == [13]
    return steps


def aprog_story_next_more(a, d, k, more, setup=None):
    """Ex 5.2 Q11: which term of the AP will be `more` more than its kth term?"""
    steps = list(setup or [])
    steps += aprog_nth(a=a, d=d, n=k)
    ak = a + (k - 1) * d
    target = ak + more
    steps.append((f"The value we need", f"{ak} + {more} = {target}"))
    steps += aprog_position(a=a, d=d, values=[target])[1:]
    steps.append(("Quick check (my check)", f"{more}/{d} = {sp.Rational(more, d)} terms further on, and {k} + {sp.Rational(more, d)} = {k + sp.Rational(more, d)}"))
    return steps


def _a5year(a, d, target, start, setup):
    """Ex 5.2 Q19: the year in which an income reaches a target."""
    steps = list(setup)
    steps += aprog_position(a=a, d=d, values=[target])[1:]
    n = sp.nsimplify((target - a) / d + 1)
    steps.append(("The year", f"the 1st year is {start}, so the {_a5ord(n)} year is {start} + ({n} - 1) = {start + n - 1}"))
    return steps, start + n - 1


def _a5quad_n(a, d, S, setup, n_ok, bad_msg, last_label):
    """Sum of an AP with an unknown number of terms; keep only the values of n that fit the story."""
    steps = list(setup)
    st, ends = _a5chain({"a": sp.nsimplify(a), "d": sp.nsimplify(d), "S": sp.nsimplify(S)}, [("n", "F2")], False)
    steps += [("Given", f"a = {a}, d = {d}, Sn = {S}")] + st
    out = []
    for e in ends:
        n = e["n"]
        l = a + (n - 1) * d
        steps.append((f"For n = {n}", f"{last_label} = a{n} = {a} + ({n} - 1) x {_a5p(d)} = {a} + {_a5b((n - 1) * d)} = {l}"))
        if n_ok(n, l):
            out.append((n, l))
        else:
            steps.append((f"Reject n = {n}", bad_msg(n, l)))
    return steps, out


def aprog_story_q3viii():
    """Ex 5.3 Q3(viii): given an = 4, d = 2 and Sn = -14, find n and a."""
    an, d, S_ = 4, 2, -14
    steps = [("Given", f"an = {an}, d = {d}, Sn = {S_}"), ("Use", "an = a + (n - 1)d  and  Sn = (n/2)(a + an)"),
             ("From the first", f"{an} = a + (n - 1) x {d} = a + {d}n - {d}, so a = 6 - 2n"),
             ("Put this a into the sum formula", f"{S_} = n/2 x [(6 - 2n) + {an}] = n/2 x (10 - 2n) = n(5 - n)"),
             ("Bring all terms to one side", "n^2 - 5n - 14 = 0")]
    fs, roots = _q4factor(sp.Symbol("n") ** 2 - 5 * sp.Symbol("n") - 14, "n")
    steps += fs
    for r in roots:
        if r < 1:
            steps.append((f"Reject n = {r}", "the number of terms must be a positive integer"))
    n = [r for r in roots if r >= 1][0]
    a = an - (n - 1) * d
    steps.append(("Accept", f"n = {n}"))
    steps.append(("First term", f"a = 6 - 2 x {n} = {a}"))
    assert sum(a + k * d for k in range(n)) == S_ and a + (n - 1) * d == an
    return steps


def aprog_story_ex54_q2():
    """Ex 5.4 Q2: a3 + a7 = 6 and a3 x a7 = 8; find the sum of the first sixteen terms."""
    t = sp.Symbol("t")
    steps = [("Given", "a3 + a7 = 6 and a3 x a7 = 8"), ("a3 and a7 are the two roots of", "t^2 - (sum) t + (product) = 0, that is, t^2 - 6t + 8 = 0")]
    fs, roots = _q4factor(t ** 2 - 6 * t + 8, "t")
    steps += fs
    steps.append(("So the two terms are", "2 and 4"))
    out = []
    for a3, a7 in ((2, 4), (4, 2)):
        d = sp.Rational(a7 - a3, 4)
        a = a3 - 2 * d
        S16 = sp.Rational(16, 2) * (2 * a + 15 * d)
        steps.append((f"Case a3 = {a3}, a7 = {a7}", f"a7 - a3 = 4d, so d = {_a5n(sp.Rational(a7 - a3, 4))}; a = a3 - 2d = {a3} - {_a5p(2 * d)} = {_a5n(a)}"))
        steps.append(("Sum of the first 16 terms", f"S16 = 16/2 x [2 x {_a5p(a)} + 15 x {_a5p(d)}] = 8 x {_a5p(2 * a + 15 * d)} = {_a5n(S16)}"))
        assert a + 2 * d == a3 and a + 6 * d == a7 and (a + 2 * d) * (a + 6 * d) == 8
        out.append(S16)
    steps.append(("Answer", f"S16 = {_a5n(out[0])} or S16 = {_a5n(out[1])} (two different APs fit the conditions)"))
    return steps


def aprog_story_ex54_q1():
    """Ex 5.4 Q1: the first negative term of 121, 117, 113, ..."""
    steps = aprog_ad([121, 117, 113])
    n = sp.Symbol("n")
    steps += [("We need an < 0", "121 + (n - 1) x (-4) < 0"), ("Multiply out", "125 - 4n < 0"), ("So", "4n > 125, n > 31.25"),
              ("n is a whole number", "the smallest whole number above 31.25 is 32"),
              ("The 32nd term", "a32 = 121 + (32 - 1) x (-4) = 121 + (-124) = -3"), ("The 31st term (my check)", "a31 = 121 + 30 x (-4) = 1, which is still positive")]
    assert 121 - 4 * 31 == -3 and 121 - 4 * 30 == 1
    return steps


def aprog_story_ex54_q3():
    """Ex 5.4 Q3: the ladder with 25 cm between rungs."""
    steps = [("Situation", "rungs 25 cm apart; lengths fall uniformly from 45 cm (bottom) to 25 cm (top); top and bottom rungs 2 1/2 m = 250 cm apart"),
             ("Number of rungs", "250/25 + 1 = 10 + 1 = 11"), ("The lengths form an AP", "a = 45, l = 25, n = 11"),
             ("Common difference (my check)", "d = (25 - 45)/(11 - 1) = -2")]
    steps += aprog_sum(a=45, n=11, l=25)[1:]
    steps.append(("Answer", "385 cm of wood is needed for the rungs"))
    return steps


def aprog_story_ex54_q4():
    """Ex 5.4 Q4: the house with equal sums before and after."""
    x = sp.Symbol("x")
    steps = [("Houses numbered", "1, 2, ..., 49"), ("Condition", "S(x - 1) = S49 - Sx"),
             ("Use S = (n/2)(a + l) for each sum", "S(x-1) = (x - 1)/2 x (1 + x - 1) = x(x - 1)/2, S49 = 49/2 x 50 = 1225, Sx = x(x + 1)/2"),
             ("Put these in", "x(x - 1)/2 = 1225 - x(x + 1)/2"), ("Multiply by 2", "x(x - 1) = 2450 - x(x + 1)"),
             ("Multiply out", "x^2 - x = 2450 - x^2 - x"), ("Collect", "2x^2 = 2450"), ("Divide by 2", "x^2 = 1225"),
             ("Take the positive root", "x = 35 (x = -35 is not a house number)"),
             ("Check (my check)", f"before: 1 + ... + 34 = {34 * 35 // 2}; after: 36 + ... + 49 = {sum(range(36, 50))}")]
    assert sum(range(1, 35)) == sum(range(36, 50)) == 595
    return steps


def aprog_story_ex54_q5():
    """Ex 5.4 Q5: the concrete terrace of 15 steps."""
    steps = [("Situation", "15 steps, each 50 m long, each with a rise of 1/4 m and a tread of 1/2 m"),
             ("My reading of Fig. 5.8", "the terrace is a staircase of blocks: block k has width 1/2 m and height k/4 m (it rises 1/4 m more than the block before)"),
             ("Volume of step 1", "1/4 x 1/2 x 50 = 25/4 m^3"), ("Volume of step 2", "2/4 x 1/2 x 50 = 25/2 m^3 = 50/4 m^3"),
             ("Volume of step 3", "3/4 x 1/2 x 50 = 75/4 m^3"), ("The volumes form an AP", "25/4, 50/4, 75/4, ... with a = 25/4 and d = 25/4")]
    steps += aprog_sum(a=sp.Rational(25, 4), d=sp.Rational(25, 4), n=15)[1:]
    steps.append(("Answer", "750 cubic metres of concrete"))
    return steps


def aprog_conds(*args, **kw):
    return _a5conds(*args, **kw)[0]


def aprog_from_Sn(rule):
    return _a5fromSn(rule)[0]


def aprog_story_year(a, d, target, start, setup):
    return _a5year(a, d, target, start, setup)[0]


def aprog_is_term(terms, value, dec=False, shown=None, setup=None):
    """Is the number a term of the list?  First check that the list is an AP, then solve an = value."""
    return list(setup or []) + aprog_check(terms, more=0, dec=dec, shown=shown) + aprog_position(terms=terms, values=[value], dec=dec, shown=shown)[2:]


def aprog_list_count(terms, last, setup=None, dec=False, shown=None, from_last=None, alt=False):
    """A finite AP written with its last term: check it is an AP, then count the terms."""
    steps = list(setup or [])
    steps += aprog_check(terms, more=0, dec=dec, shown=shown, finite=True)
    steps += aprog_count(terms=terms, last=last, dec=dec, shown=shown, from_last=from_last, alt=alt)[2:]
    return steps


def aprog_list_count_sum(terms, last, dec=False, shown=None):
    """Find the number of terms of a finite AP and then its sum."""
    return aprog_chain({"l": last}, [("n", "F1"), ("S", "F3")], dec=dec, terms=terms, shown=shown)


def aprog_nth_mcq(terms, n, options, dec=False, shown=None):
    T = [_a5s(t) for t in terms]
    d = T[1] - T[0]
    return aprog_mcq(aprog_nth(terms=terms, n=n, dec=dec, shown=shown), T[0] + (n - 1) * d, options, dec=dec)


def aprog_story_eg13():
    """Example 13: how many terms of 24, 21, 18, ... must be taken so that the sum is 78?"""
    steps = aprog_chain({"a": 24, "d": -3, "S": 78}, [("n", "F2")])
    s4, s13 = sum(24 - 3 * k for k in range(4)), sum(24 - 3 * k for k in range(13))
    assert s4 == s13 == 78
    steps.append(("Check both values (my check)", f"S4 = 4/2 x [48 + 3 x (-3)] = 2 x 39 = {s4};  S13 = 13/2 x [48 + 12 x (-3)] = 13/2 x 12 = {s13}"))
    assert sum(24 - 3 * k for k in range(4, 13)) == 0
    steps.append(("Why two answers", "the 5th to 13th terms are 12, 9, 6, 3, 0, -3, -6, -9, -12 and their sum is 0: a is positive and d is negative, so the terms cancel"))
    return steps


def aprog_story_prizes():
    """Ex 5.3 Q16: seven prizes, each Rs 20 less than the one before, total Rs 700."""
    steps = [("Situation", "7 prizes add up to Rs 700; each prize is Rs 20 less than the one before, so they form an AP with d = -20")]
    steps += aprog_chain({"d": -20, "n": 7, "S": 700}, [("a", "F2")])
    a = sp.Rational(700 * 2, 7 * 1) / 2 - 3 * (-20)
    prizes = [a + k * (-20) for k in range(7)]
    assert sum(prizes) == 700 and a == 160
    steps.append(("The seven prizes (Rs)", ", ".join(str(p_) for p_ in prizes)))
    steps.append(("Check (my check)", f"{' + '.join(str(p_) for p_ in prizes)} = {sum(prizes)}"))
    return steps


def aprog_story_spiral():
    """Ex 5.3 Q18: a spiral of 13 semicircles with radii 0.5, 1.0, 1.5, ... cm."""
    steps = [("Situation", "13 semicircles of radii 0.5, 1.0, 1.5, ..., cm; take pi = 22/7"),
             ("Length of a semicircle of radius r", "pi x r (half of 2 pi r)"),
             ("So the lengths are", "pi x 0.5, pi x 1.0, pi x 1.5, ...: an AP with a = pi/2 and d = pi/2 (my reading of the hint)"),
             ("Total length", "pi x (0.5 + 1.0 + 1.5 + ... + 6.5), so first add up the radii")]
    steps += aprog_chain({"a": sp.Rational(1, 2), "d": sp.Rational(1, 2), "n": 13}, [("l", "F1"), ("S", "F3")], dec=True)
    total = sp.Rational(22, 7) * sp.Rational(91, 2)
    steps.append(("Total length of the spiral", f"22/7 x 45.5 = {total} cm"))
    assert total == 143
    return steps


def aprog_story_logs():
    """Ex 5.3 Q19: 200 logs stacked 20, 19, 18, ... in rows."""
    steps, ok = _a5quad_n(20, -1, 200, [("Situation", "20 logs in the bottom row, 19 in the next, 18 in the next, ...: an AP with a = 20, d = -1; the 200 logs are all used")],
                          lambda n, l: l > 0, lambda n, l: f"the top row would have {l} logs, which is impossible", "top row")
    assert ok == [(16, 5)]
    steps.append(("Answer", "16 rows, with 5 logs in the top row"))
    return steps


def aprog_story_potato():
    """Ex 5.3 Q20: the potato race."""
    steps = [("Situation", "bucket 5 m from the 1st potato; potatoes 3 m apart; 10 potatoes"),
             ("Distance to a potato and back", "2 x (distance of the potato from the bucket)"),
             ("Hint", "1st and 2nd potato: 2 x 5 + 2 x (5 + 3) m"),
             ("Distances of the potatoes from the bucket", "5, 8, 11, ..., an AP with a = 5, d = 3 and 10 terms"),
             ("Total distance", "2 x (5 + 8 + 11 + ... to 10 terms) = 2 x S10")]
    steps += aprog_sum(a=5, d=3, n=10)[1:]
    steps.append(("Total distance run", "2 x 185 = 370 m"))
    assert 2 * sum(5 + 3 * k for k in range(10)) == 370
    return steps


# ---------------------------------------------------------------------------------------
# Class 10, Chapter 5: registered questions.
# (the book has no answer key here; every answer below is computed and checked by the solver itself)
# ---------------------------------------------------------------------------------------
_T_C105 = "arithmetic-progressions"
_PC, _PA, _PN, _PS, _PW = ("ap-check", "first-term-and-difference", "nth-term", "sum", "word-problems")


def _c105(qid, question, answer, tags, fn, *args, **kwargs):
    alg_register(10, _T_C105, f"[{qid}] {question}", answer, tags=tags, args=args, kwargs=kwargs)(fn)


# ---- 5.1 Introduction: patterns in daily life ----
_c105("C10-5 Sec5.1-i", "Section 5.1 (i): Reena's monthly salary (Rs) in the 1st, 2nd, 3rd, ... years is 8000, 8500, 9000, ... Is this list an AP?",
      "yes: a = 8000, d = 500", (_PC,), aprog_check, [8000, 8500, 9000], more=2, shown="8000, 8500, 9000, ...")
_c105("C10-5 Sec5.1-ii", "Section 5.1 (ii): the lengths (cm) of the 8 rungs of a ladder from the bottom to the top are 45, 43, 41, 39, 37, 35, 33, 31. Is this list an AP?",
      "yes: a = 45, d = -2", (_PC,), aprog_check, [45, 43, 41, 39, 37, 35, 33, 31], more=0, finite=True)
_c105("C10-5 Sec5.1-iii", "Section 5.1 (iii): in a savings scheme the amount becomes 5/4 times itself every 3 years, so Rs 8000 grows to 10000, 12500, 15625, 19531.25 after 3, 6, 9, 12 years. Is this list an AP?",
      "no: the differences are 2500, 3125 and 3906.25 (each amount is 5/4 of the one before)", (_PC,), aprog_check,
      [10000, 12500, 15625, sp.Rational("19531.25")], more=0, dec=True, shown="10000, 12500, 15625, 19531.25, ...",
      note="each term is 5/4 times the one before: 10000 x 5/4 = 12500, 12500 x 5/4 = 15625, 15625 x 5/4 = 19531.25 (my check)")
_c105("C10-5 Sec5.1-iv", "Section 5.1 (iv): the numbers of unit squares in squares of side 1, 2, 3, ... are 1^2, 2^2, 3^2, ... Is this list an AP?",
      "no: 1, 4, 9, 16 have differences 3, 5, 7", (_PC,), aprog_check, [1, 4, 9, 16], more=0, shown="1^2, 2^2, 3^2, 4^2, ...")
_c105("C10-5 Sec5.1-v", "Section 5.1 (v): Shakila puts Rs 100 in the money box on her daughter's 1st birthday and increases the amount by Rs 50 every year: 100, 150, 200, 250, ... Is this list an AP?",
      "yes: a = 100, d = 50", (_PC,), aprog_check, [100, 150, 200, 250], more=2, shown="100, 150, 200, 250, ...")
_c105("C10-5 Sec5.1-vi", "Section 5.1 (vi): the numbers of pairs of rabbits at the start of the 1st, 2nd, ..., 6th month are 1, 1, 2, 3, 5, 8. Is this list an AP?",
      "no: the differences 0, 1, 1, 2, 3 are not all equal", (_PC,), aprog_check, [1, 1, 2, 3, 5, 8], more=0, finite=True)

# ---- 5.2 Arithmetic progressions ----
_c105("C10-5 Sec5.2-i", "Section 5.2, list (i): 1, 2, 3, 4, ... Is it an AP? What is the rule?", "yes: each term is 1 more than the one before, d = 1", (_PC,), aprog_check, [1, 2, 3, 4], more=2)
_c105("C10-5 Sec5.2-ii", "Section 5.2, list (ii): 100, 70, 40, 10, ... Is it an AP? What is the rule?", "yes: d = -30 (each term is smaller than the one before)", (_PC,), aprog_check, [100, 70, 40, 10], more=2)
_c105("C10-5 Sec5.2-iii", "Section 5.2, list (iii): -3, -2, -1, 0, ... Is it an AP? What is the rule?", "yes: add 1 to the term before, d = 1", (_PC,), aprog_check, [-3, -2, -1, 0], more=2)
_c105("C10-5 Sec5.2-iv", "Section 5.2, list (iv): 3, 3, 3, 3, ... Is it an AP? What is the rule?", "yes: add 0 to the term before, d = 0", (_PC,), aprog_check, [3, 3, 3, 3], more=2)
_c105("C10-5 Sec5.2-v", "Section 5.2, list (v): -1.0, -1.5, -2.0, -2.5, ... Is it an AP? What is the rule?", "yes: add -0.5 to the term before, d = -0.5", (_PC,), aprog_check,
      [-1, sp.Rational("-1.5"), -2, sp.Rational("-2.5")], more=2, dec=True, shown="-1.0, -1.5, -2.0, -2.5, ...")
_c105("C10-5 Sec5.2-ea", "Section 5.2 example (a): the heights (cm) of students in a queue are 147, 148, 149, ..., 157. Explain why this is an AP.", "yes: d = 1, with 11 terms", (_PC,),
      aprog_check, [147, 148, 149, 150], more=0, finite=True, last=157, shown="147, 148, 149, ..., 157", why="heights increase by 1 cm from one student to the next (my reading)")
_c105("C10-5 Sec5.2-eb", "Section 5.2 example (b): the minimum temperatures (degrees C) for a week are -3.1, -3.0, -2.9, -2.8, -2.7, -2.6, -2.5. Explain why this is an AP.", "yes: d = 0.1", (_PC,),
      aprog_check, [sp.Rational("-3.1"), -3, sp.Rational("-2.9"), sp.Rational("-2.8"), sp.Rational("-2.7"), sp.Rational("-2.6"), sp.Rational("-2.5")], more=0, dec=True, finite=True,
      why="each day is 0.1 degree warmer than the day before (my reading)")
_c105("C10-5 Sec5.2-ec", "Section 5.2 example (c): the balance (Rs) after paying 5% of a Rs 1000 loan every month is 950, 900, 850, 800, ..., 50. Explain why this is an AP.", "yes: d = -50, with 19 terms", (_PC,),
      aprog_check, [950, 900, 850, 800], more=0, finite=True, last=50, shown="950, 900, 850, 800, ..., 50", why="5% of 1000 is Rs 50, so the balance falls by Rs 50 each month (my reading)")
_c105("C10-5 Sec5.2-ed", "Section 5.2 example (d): the cash prizes (Rs) for the toppers of Classes I to XII are 200, 250, 300, 350, ..., 750. Explain why this is an AP.", "yes: d = 50, with 12 terms (Classes I to XII)", (_PC,),
      aprog_check, [200, 250, 300, 350], more=0, finite=True, last=750, shown="200, 250, 300, 350, ..., 750", why="the prize rises by Rs 50 from one class to the next (my reading)")
_c105("C10-5 Sec5.2-ee", "Section 5.2 example (e): the total savings (Rs) after each of 10 months when Rs 50 is saved every month are 50, 100, 150, ..., 500. Explain why this is an AP.", "yes: d = 50, with 10 terms", (_PC,),
      aprog_check, [50, 100, 150, 200, 250, 300, 350, 400, 450, 500], more=0, finite=True, why="Rs 50 more is added every month (my reading)")
_c105("C10-5 Sec5.2-ad1", "Section 5.2: write the AP with first term a = 6 and common difference d = 3.", "6, 9, 12, 15, ...", (_PA,), aprog_terms, 6, 3)
_c105("C10-5 Sec5.2-ad2", "Section 5.2: write the AP with first term a = 6 and common difference d = -3.", "6, 3, 0, -3, ...", (_PA,), aprog_terms, 6, -3)
_c105("C10-5 Sec5.2-ad3", "Section 5.2: write the AP with first term a = -7 and common difference d = -2.", "-7, -9, -11, -13, ...", (_PA,), aprog_terms, -7, -2)
_c105("C10-5 Sec5.2-ad4", "Section 5.2: write the AP with first term a = 1.0 and common difference d = 0.1.", "1.0, 1.1, 1.2, 1.3, ...", (_PA,), aprog_terms, 1, sp.Rational("0.1"), dec=True)
_c105("C10-5 Sec5.2-ad5", "Section 5.2: write the AP with first term a = 0 and common difference d = 1 1/2.", "0, 1.5, 3, 4.5, 6, ...", (_PA,), aprog_terms, 0, sp.Rational(3, 2), count=5, dec=True)
_c105("C10-5 Sec5.2-ad6", "Section 5.2: write the AP with first term a = 2 and common difference d = 0.", "2, 2, 2, 2, ...", (_PA,), aprog_terms, 2, 0)
_c105("C10-5 Sec5.2-ck1", "Section 5.2: is 6, 9, 12, 15, ... an AP? If so, find a and d.", "yes: a = 6, d = 3", (_PC,), aprog_check, [6, 9, 12, 15], more=0)
_c105("C10-5 Sec5.2-ck2", "Section 5.2: is 6, 3, 0, -3, ... an AP? If so, find a and d.", "yes: a = 6, d = -3", (_PC,), aprog_check, [6, 3, 0, -3], more=0,
      note="subtract the kth term from the (k + 1)th term even when the (k + 1)th term is smaller")

# ---- Examples 1 and 2 ----
_c105("C10-5 Eg1", "Example 1: for the AP 3/2, 1/2, -1/2, -3/2, ... write the first term a and the common difference d.", "a = 3/2, d = -1", (_PA,), aprog_ad,
      [sp.Rational(3, 2), sp.Rational(1, 2), sp.Rational(-1, 2), sp.Rational(-3, 2)])
_c105("C10-5 Eg2-i", "Example 2 (i): does 4, 10, 16, 22, ... form an AP? If so, write the next two terms.", "yes: d = 6; next terms 28, 34", (_PC,), aprog_check, [4, 10, 16, 22], more=2)
_c105("C10-5 Eg2-ii", "Example 2 (ii): does 1, -1, -3, -5, ... form an AP? If so, write the next two terms.", "yes: d = -2; next terms -7, -9", (_PC,), aprog_check, [1, -1, -3, -5], more=2)
_c105("C10-5 Eg2-iii", "Example 2 (iii): does -2, 2, -2, 2, -2, ... form an AP? If so, write the next two terms.", "no: a2 - a1 = 4 but a3 - a2 = -4", (_PC,), aprog_check, [-2, 2, -2, 2, -2], more=2)
_c105("C10-5 Eg2-iv", "Example 2 (iv): does 1, 1, 1, 2, 2, 2, 3, 3, 3, ... form an AP? If so, write the next two terms.", "no: a2 - a1 = 0 = a3 - a2 but a4 - a3 = 1", (_PC,), aprog_check, [1, 1, 1, 2, 2, 2, 3, 3, 3], more=2)

# ---- Exercise 5.1 ----
_c105("C10-5 Ex5.1-Q1i", "Ex 5.1 Q1 (i): the taxi fare after each km when the fare is Rs 15 for the first km and Rs 8 for each additional km. Does the list of fares make an AP?", "yes: d = 8", (_PC,),
      aprog_check, [15, 23, 31, 39], more=2, shown="15, 23, 31, 39, ...", why="fare after 1 km = 15; after 2 km = 15 + 8 = 23; after 3 km = 23 + 8 = 31; ...")
_c105("C10-5 Ex5.1-Q1ii", "Ex 5.1 Q1 (ii): the amount of air in a cylinder when a vacuum pump removes 1/4 of the air remaining in the cylinder at a time. Does the list of amounts make an AP?",
      "no: the differences -V/4 and -3V/16 are not equal (each amount is 3/4 of the one before)", (_PC,), aprog_check,
      [sp.Symbol("V"), 3 * sp.Symbol("V") / 4, 9 * sp.Symbol("V") / 16, 27 * sp.Symbol("V") / 64], more=0,
      why="start with V; the pump removes 1/4 of what is left, so V, (3/4)V, (3/4)(3/4)V = 9V/16, ... (my reading)")
_c105("C10-5 Ex5.1-Q1iii", "Ex 5.1 Q1 (iii): the cost of digging a well after every metre of digging, when it costs Rs 150 for the first metre and rises by Rs 50 for each subsequent metre. Does the list of costs make an AP?",
      "yes: d = 50", (_PC,), aprog_check, [150, 200, 250, 300], more=2, shown="150, 200, 250, 300, ...", why="cost after 1 m = 150; after 2 m = 150 + 50 = 200; after 3 m = 250; ...")
_c105("C10-5 Ex5.1-Q1iv", "Ex 5.1 Q1 (iv): the amount in the account every year when Rs 10000 is deposited at compound interest at 8% per annum. Does the list of amounts make an AP?",
      "no: the differences 800, 864 and 933.12 are not equal (each amount is 1.08 times the one before)", (_PC,), aprog_check,
      [10000, 10800, 11664, sp.Rational("12597.12")], more=0, dec=True, shown="10000, 10800, 11664, 12597.12, ...",
      why="amounts after 1, 2, 3, 4 years: 10000 x 1.08 = 10800, 10800 x 1.08 = 11664, 11664 x 1.08 = 12597.12 (my reading)")
_c105("C10-5 Ex5.1-Q2i", "Ex 5.1 Q2 (i): write the first four terms of the AP with a = 10 and d = 10.", "10, 20, 30, 40", (_PA,), aprog_terms, 10, 10)
_c105("C10-5 Ex5.1-Q2ii", "Ex 5.1 Q2 (ii): write the first four terms of the AP with a = -2 and d = 0.", "-2, -2, -2, -2", (_PA,), aprog_terms, -2, 0)
_c105("C10-5 Ex5.1-Q2iii", "Ex 5.1 Q2 (iii): write the first four terms of the AP with a = 4 and d = -3.", "4, 1, -2, -5", (_PA,), aprog_terms, 4, -3)
_c105("C10-5 Ex5.1-Q2iv", "Ex 5.1 Q2 (iv): write the first four terms of the AP with a = -1 and d = 1/2.", "-1, -1/2, 0, 1/2", (_PA,), aprog_terms, -1, sp.Rational(1, 2))
_c105("C10-5 Ex5.1-Q2v", "Ex 5.1 Q2 (v): write the first four terms of the AP with a = -1.25 and d = -0.25.", "-1.25, -1.5, -1.75, -2", (_PA,), aprog_terms, sp.Rational("-1.25"), sp.Rational("-0.25"), dec=True)
_c105("C10-5 Ex5.1-Q3i", "Ex 5.1 Q3 (i): for the AP 3, 1, -1, -3, ... write the first term and the common difference.", "a = 3, d = -2", (_PA,), aprog_ad, [3, 1, -1, -3])
_c105("C10-5 Ex5.1-Q3ii", "Ex 5.1 Q3 (ii): for the AP -5, -1, 3, 7, ... write the first term and the common difference.", "a = -5, d = 4", (_PA,), aprog_ad, [-5, -1, 3, 7])
_c105("C10-5 Ex5.1-Q3iii", "Ex 5.1 Q3 (iii): for the AP 1/3, 5/3, 9/3, 13/3, ... write the first term and the common difference.", "a = 1/3, d = 4/3", (_PA,), aprog_ad,
      [sp.Rational(1, 3), sp.Rational(5, 3), sp.Rational(9, 3), sp.Rational(13, 3)], shown="1/3, 5/3, 9/3, 13/3, ...")
_c105("C10-5 Ex5.1-Q3iv", "Ex 5.1 Q3 (iv): for the AP 0.6, 1.7, 2.8, 3.9, ... write the first term and the common difference.", "a = 0.6, d = 1.1", (_PA,), aprog_ad,
      [sp.Rational("0.6"), sp.Rational("1.7"), sp.Rational("2.8"), sp.Rational("3.9")], dec=True)
_c105("C10-5 Ex5.1-Q4i", "Ex 5.1 Q4 (i): is 2, 4, 8, 16, ... an AP? If so, find d and write three more terms.", "no: the differences 2, 4, 8 are not equal", (_PC,), aprog_check, [2, 4, 8, 16])
_c105("C10-5 Ex5.1-Q4ii", "Ex 5.1 Q4 (ii): is 2, 5/2, 3, 7/2, ... an AP? If so, find d and write three more terms.", "yes: d = 1/2; next terms 4, 9/2, 5", (_PC,), aprog_check, [2, sp.Rational(5, 2), 3, sp.Rational(7, 2)])
_c105("C10-5 Ex5.1-Q4iii", "Ex 5.1 Q4 (iii): is -1.2, -3.2, -5.2, -7.2, ... an AP? If so, find d and write three more terms.", "yes: d = -2; next terms -9.2, -11.2, -13.2", (_PC,), aprog_check,
      [sp.Rational("-1.2"), sp.Rational("-3.2"), sp.Rational("-5.2"), sp.Rational("-7.2")], dec=True)
_c105("C10-5 Ex5.1-Q4iv", "Ex 5.1 Q4 (iv): is -10, -6, -2, 2, ... an AP? If so, find d and write three more terms.", "yes: d = 4; next terms 6, 10, 14", (_PC,), aprog_check, [-10, -6, -2, 2])
_c105("C10-5 Ex5.1-Q4v", "Ex 5.1 Q4 (v): is 3, 3 + sqrt(2), 3 + 2sqrt(2), 3 + 3sqrt(2), ... an AP? If so, find d and write three more terms.",
      "yes: d = sqrt(2); next terms 3 + 4sqrt(2), 3 + 5sqrt(2), 3 + 6sqrt(2)", (_PC,), aprog_check,
      [3, 3 + sp.sqrt(2), 3 + 2 * sp.sqrt(2), 3 + 3 * sp.sqrt(2)], shown="3, 3 + sqrt(2), 3 + 2sqrt(2), 3 + 3sqrt(2), ...")
_c105("C10-5 Ex5.1-Q4vi", "Ex 5.1 Q4 (vi): is 0.2, 0.22, 0.222, 0.2222, ... an AP? If so, find d and write three more terms.", "no: the differences 0.02, 0.002, 0.0002 are not equal", (_PC,), aprog_check,
      [sp.Rational("0.2"), sp.Rational("0.22"), sp.Rational("0.222"), sp.Rational("0.2222")], dec=True)
_c105("C10-5 Ex5.1-Q4vii", "Ex 5.1 Q4 (vii): is 0, -4, -8, -12, ... an AP? If so, find d and write three more terms.", "yes: d = -4; next terms -16, -20, -24", (_PC,), aprog_check, [0, -4, -8, -12])
_c105("C10-5 Ex5.1-Q4viii", "Ex 5.1 Q4 (viii): is -1/2, -1/2, -1/2, -1/2, ... an AP? If so, find d and write three more terms.", "yes: d = 0; next terms -1/2, -1/2, -1/2", (_PC,), aprog_check,
      [sp.Rational(-1, 2)] * 4)
_c105("C10-5 Ex5.1-Q4ix", "Ex 5.1 Q4 (ix): is 1, 3, 9, 27, ... an AP? If so, find d and write three more terms.", "no: the differences 2, 6, 18 are not equal", (_PC,), aprog_check, [1, 3, 9, 27])
_c105("C10-5 Ex5.1-Q4x", "Ex 5.1 Q4 (x): is a, 2a, 3a, 4a, ... an AP? If so, find d and write three more terms.", "yes: d = a; next terms 5a, 6a, 7a", (_PC,), aprog_check,
      [sp.Symbol("a"), 2 * sp.Symbol("a"), 3 * sp.Symbol("a"), 4 * sp.Symbol("a")])
_c105("C10-5 Ex5.1-Q4xi", "Ex 5.1 Q4 (xi): is a, a^2, a^3, a^4, ... an AP? If so, find d and write three more terms.",
      "no (for general a): a^2 - a and a^3 - a^2 are equal only for a = 0 or a = 1", (_PC,), aprog_check,
      [sp.Symbol("a"), sp.Symbol("a") ** 2, sp.Symbol("a") ** 3, sp.Symbol("a") ** 4], special=True)
_c105("C10-5 Ex5.1-Q4xii", "Ex 5.1 Q4 (xii): is sqrt(2), sqrt(8), sqrt(18), sqrt(32), ... an AP? If so, find d and write three more terms.",
      "yes: d = sqrt(2); next terms 5sqrt(2), 6sqrt(2), 7sqrt(2)", (_PC,), aprog_check,
      [sp.sqrt(2), sp.sqrt(8), sp.sqrt(18), sp.sqrt(32)], shown="sqrt(2), sqrt(8), sqrt(18), sqrt(32), ...",
      note="5sqrt(2) = sqrt(50), 6sqrt(2) = sqrt(72), 7sqrt(2) = sqrt(98)")
_c105("C10-5 Ex5.1-Q4xiii", "Ex 5.1 Q4 (xiii): is sqrt(3), sqrt(6), sqrt(9), sqrt(12), ... an AP? If so, find d and write three more terms.",
      "no: sqrt(6) - sqrt(3) is about 0.717 but 3 - sqrt(6) is about 0.551", (_PC,), aprog_check,
      [sp.sqrt(3), sp.sqrt(6), sp.sqrt(9), sp.sqrt(12)], shown="sqrt(3), sqrt(6), sqrt(9), sqrt(12), ...")
_c105("C10-5 Ex5.1-Q4xiv", "Ex 5.1 Q4 (xiv): is 1^2, 3^2, 5^2, 7^2, ... an AP? If so, find d and write three more terms.", "no: 1, 9, 25, 49 have differences 8, 16, 24", (_PC,), aprog_check,
      [1, 9, 25, 49], shown="1^2, 3^2, 5^2, 7^2, ...")
_c105("C10-5 Ex5.1-Q4xv", "Ex 5.1 Q4 (xv): is 1^2, 5^2, 7^2, 73, ... an AP? If so, find d and write three more terms.", "yes: 1, 25, 49, 73 have d = 24; next terms 97, 121, 145", (_PC,), aprog_check,
      [1, 25, 49, 73], shown="1^2, 5^2, 7^2, 73, ...")

# ---- 5.3 nth term, Examples 3 to 10 ----
_c105("C10-5 Sec5.3-a", "Section 5.3: Reena starts at Rs 8000 a month with an annual increment of Rs 500. Find her monthly salary for the 5th, 6th, 15th and 25th years.",
      "5th year Rs 10000; 6th year Rs 10500; 15th year Rs 15000; 25th year Rs 20000", (_PN, _PW), reena_salary)
_c105("C10-5 Eg3", "Example 3: find the 10th term of the AP 2, 7, 12, ...", "47", (_PN,), aprog_nth, terms=[2, 7, 12], n=10)
_c105("C10-5 Eg4", "Example 4: which term of the AP 21, 18, 15, ... is -81? Is any term 0?", "-81 is the 35th term; the 8th term is 0", (_PN,), aprog_position, terms=[21, 18, 15], values=[-81, 0])
_c105("C10-5 Eg5", "Example 5: determine the AP whose 3rd term is 5 and 7th term is 9.", "a = 3, d = 1: the AP is 3, 4, 5, 6, 7, ...", (_PN,), aprog_conds, ["a3 = 5", "a7 = 9"], find=[("ap", 5)])
_c105("C10-5 Eg6", "Example 6: check whether 301 is a term of the list of numbers 5, 11, 17, 23, ...", "no: n = 151/3 is not a whole number", (_PN,), aprog_is_term, [5, 11, 17, 23], 301)
_c105("C10-5 Eg7", "Example 7: how many two-digit numbers are divisible by 3?", "30", (_PN,), aprog_list_count, [12, 15, 18], 99,
      setup=[("Situation", "the two-digit numbers divisible by 3 are 12, 15, 18, ..., 99")], shown="12, 15, 18, ..., 99")
_c105("C10-5 Eg8", "Example 8: find the 11th term from the last term (towards the first term) of the AP 10, 7, 4, ..., -62.", "-32 (the 15th term of the 25 terms)", (_PN,), aprog_count,
      terms=[10, 7, 4], last=-62, from_last=11, alt=True, shown="10, 7, 4, ..., -62")
_c105("C10-5 Eg9", "Example 9: Rs 1000 is invested at 8% simple interest per year. Calculate the interest at the end of each year. Do these interests form an AP? If so, find the interest at the end of 30 years.",
      "yes: 80, 160, 240, ... with d = 80; the interest after 30 years is Rs 2400", (_PN, _PW), aprog_story_interest)
_c105("C10-5 Eg10", "Example 10: a flower bed has 23 rose plants in the first row, 21 in the second, 19 in the third, and so on, and 5 in the last row. How many rows are there?", "10 rows", (_PN, _PW),
      aprog_list_count, [23, 21, 19], 5, setup=[("Situation", "23 rose plants in row 1, 21 in row 2, 19 in row 3, ..., 5 in the last row; the numbers fall by 2 each row")], shown="23, 21, 19, ..., 5")

# ---- Exercise 5.2 ----
_c105("C10-5 Ex5.2-Q1i", "Ex 5.2 Q1 (i): a = 7, d = 3, n = 8; find an.", "an = 28", (_PN,), aprog_chain, {"a": 7, "d": 3, "n": 8}, [("l", "F1")])
_c105("C10-5 Ex5.2-Q1ii", "Ex 5.2 Q1 (ii): a = -18, n = 10, an = 0; find d.", "d = 2", (_PN,), aprog_chain, {"a": -18, "n": 10, "l": 0}, [("d", "F1")])
_c105("C10-5 Ex5.2-Q1iii", "Ex 5.2 Q1 (iii): d = -3, n = 18, an = -5; find a.", "a = 46", (_PN,), aprog_chain, {"d": -3, "n": 18, "l": -5}, [("a", "F1")])
_c105("C10-5 Ex5.2-Q1iv", "Ex 5.2 Q1 (iv): a = -18.9, d = 2.5, an = 3.6; find n.", "n = 10", (_PN,), aprog_chain, {"a": sp.Rational("-18.9"), "d": sp.Rational("2.5"), "l": sp.Rational("3.6")}, [("n", "F1")], dec=True)
_c105("C10-5 Ex5.2-Q1v", "Ex 5.2 Q1 (v): a = 3.5, d = 0, n = 105; find an.", "an = 3.5", (_PN,), aprog_chain, {"a": sp.Rational("3.5"), "d": 0, "n": 105}, [("l", "F1")], dec=True)
_c105("C10-5 Ex5.2-Q2i", "Ex 5.2 Q2 (i): the 30th term of the AP 10, 7, 4, ... is (A) 97 (B) 77 (C) -77 (D) -87. Choose and justify.", "(C) -77", (_PN,), aprog_nth_mcq,
      [10, 7, 4], 30, {"A": 97, "B": 77, "C": -77, "D": -87})
_c105("C10-5 Ex5.2-Q2ii", "Ex 5.2 Q2 (ii): the 11th term of the AP -3, -1/2, 2, ... is (A) 28 (B) 22 (C) -38 (D) -48 1/2. Choose and justify.", "(B) 22", (_PN,), aprog_nth_mcq,
      [-3, sp.Rational(-1, 2), 2], 11, {"A": 28, "B": 22, "C": -38, "D": sp.Rational(-97, 2)}, shown="-3, -1/2, 2, ...")
_c105("C10-5 Ex5.2-Q3i", "Ex 5.2 Q3 (i): find the missing term in the AP 2, [ ], 26.", "14", (_PN,), aprog_missing, {1: 2, 3: 26}, 3)
_c105("C10-5 Ex5.2-Q3ii", "Ex 5.2 Q3 (ii): find the missing terms in the AP [ ], 13, [ ], 3.", "18 and 8", (_PN,), aprog_missing, {2: 13, 4: 3}, 4)
_c105("C10-5 Ex5.2-Q3iii", "Ex 5.2 Q3 (iii): find the missing terms in the AP 5, [ ], [ ], 9 1/2.", "6.5 and 8", (_PN,), aprog_missing, {1: 5, 4: sp.Rational(19, 2)}, 4, dec=True)
_c105("C10-5 Ex5.2-Q3iv", "Ex 5.2 Q3 (iv): find the missing terms in the AP -4, [ ], [ ], [ ], [ ], 6.", "-2, 0, 2, 4", (_PN,), aprog_missing, {1: -4, 6: 6}, 6)
_c105("C10-5 Ex5.2-Q3v", "Ex 5.2 Q3 (v): find the missing terms in the AP [ ], 38, [ ], [ ], [ ], -22.", "53, 23, 8, -7", (_PN,), aprog_missing, {2: 38, 6: -22}, 6)
_c105("C10-5 Ex5.2-Q4", "Ex 5.2 Q4: which term of the AP 3, 8, 13, 18, ... is 78?", "the 16th term", (_PN,), aprog_position, terms=[3, 8, 13, 18], values=[78])
_c105("C10-5 Ex5.2-Q5i", "Ex 5.2 Q5 (i): find the number of terms in the AP 7, 13, 19, ..., 205.", "34", (_PN,), aprog_count, terms=[7, 13, 19], last=205, shown="7, 13, 19, ..., 205")
_c105("C10-5 Ex5.2-Q5ii", "Ex 5.2 Q5 (ii): find the number of terms in the AP 18, 15 1/2, 13, ..., -47.", "27", (_PN,), aprog_count,
      terms=[18, sp.Rational(31, 2), 13], last=-47, dec=True, shown="18, 15.5, 13, ..., -47")
_c105("C10-5 Ex5.2-Q6", "Ex 5.2 Q6: check whether -150 is a term of the AP 11, 8, 5, 2, ...", "no: n = 164/3 is not a whole number", (_PN,), aprog_is_term, [11, 8, 5, 2], -150)
_c105("C10-5 Ex5.2-Q7", "Ex 5.2 Q7: find the 31st term of an AP whose 11th term is 38 and 16th term is 73.", "178", (_PN,), aprog_conds, ["a11 = 38", "a16 = 73"], find=[("term", 31)])
_c105("C10-5 Ex5.2-Q8", "Ex 5.2 Q8: an AP has 50 terms; its 3rd term is 12 and its last term is 106. Find the 29th term.", "64", (_PN,), aprog_conds, ["a3 = 12", "a50 = 106"], find=[("term", 29)],
      setup=[("Situation", "50 terms, so the last term is the 50th term, a50 = 106")])
_c105("C10-5 Ex5.2-Q9", "Ex 5.2 Q9: the 3rd and 9th terms of an AP are 4 and -8. Which term of this AP is zero?", "the 5th term", (_PN,), aprog_conds, ["a3 = 4", "a9 = -8"], find=[("which", 0)])
_c105("C10-5 Ex5.2-Q10", "Ex 5.2 Q10: the 17th term of an AP exceeds its 10th term by 7. Find the common difference.", "d = 1", (_PN,), aprog_conds, ["a17 - a10 = 7"], need=("d",))
_c105("C10-5 Ex5.2-Q11", "Ex 5.2 Q11: which term of the AP 3, 15, 27, 39, ... will be 132 more than its 54th term?", "the 65th term", (_PN,), aprog_story_next_more, 3, 12, 54, 132,
      setup=[("The AP", "3, 15, 27, 39, ...: a = 3, d = 12")])
_c105("C10-5 Ex5.2-Q12", "Ex 5.2 Q12: two APs have the same common difference. The difference between their 100th terms is 100. What is the difference between their 1000th terms?", "100", (_PN,), aprog_story_two_aps)
_c105("C10-5 Ex5.2-Q13", "Ex 5.2 Q13: how many three-digit numbers are divisible by 7?", "128", (_PN,), aprog_list_count, [105, 112, 119], 994,
      setup=[("Situation", "the smallest three-digit multiple of 7 is 105 (7 x 15) and the largest is 994 (7 x 142; 7 x 143 = 1001 has four digits)")], shown="105, 112, 119, ..., 994")
_c105("C10-5 Ex5.2-Q14", "Ex 5.2 Q14: how many multiples of 4 lie between 10 and 250?", "60", (_PN,), aprog_list_count, [12, 16, 20], 248,
      setup=[("Situation", "the first multiple of 4 above 10 is 12 (4 x 3) and the last below 250 is 248 (4 x 62)")], shown="12, 16, 20, ..., 248")
_c105("C10-5 Ex5.2-Q15", "Ex 5.2 Q15: for what value of n are the nth terms of the APs 63, 65, 67, ... and 3, 10, 17, ... equal?", "n = 13", (_PN,), aprog_story_equal_nth)
_c105("C10-5 Ex5.2-Q16", "Ex 5.2 Q16: determine the AP whose third term is 16 and whose 7th term exceeds the 5th term by 12.", "a = 4, d = 6: the AP is 4, 10, 16, 22, ...", (_PN,), aprog_conds, ["a3 = 16", "a7 - a5 = 12"], find=[("ap", 4)])
_c105("C10-5 Ex5.2-Q17", "Ex 5.2 Q17: find the 20th term from the last term of the AP 3, 8, 13, ..., 253.", "158 (the 32nd term of the 51 terms)", (_PN,), aprog_count,
      terms=[3, 8, 13], last=253, from_last=20, alt=True, shown="3, 8, 13, ..., 253")
_c105("C10-5 Ex5.2-Q18", "Ex 5.2 Q18: the sum of the 4th and 8th terms of an AP is 24 and the sum of the 6th and 10th terms is 44. Find the first three terms of the AP.", "-13, -8, -3", (_PN,), aprog_conds,
      ["a4 + a8 = 24", "a6 + a10 = 44"], find=[("ap", 3)])
_c105("C10-5 Ex5.2-Q19", "Ex 5.2 Q19: Subba Rao started work in 1995 at an annual salary of Rs 5000 and received an increment of Rs 200 each year. In which year did his income reach Rs 7000?", "2005 (the 11th year)",
      (_PN, _PW), aprog_story_year, 5000, 200, 7000, 1995, [("Situation", "salary Rs 5000 in 1995, then Rs 200 more each year: 5000, 5200, 5400, ... an AP with a = 5000, d = 200")])
_c105("C10-5 Ex5.2-Q20", "Ex 5.2 Q20: Ramkali saved Rs 5 in the first week of a year and then increased her weekly savings by Rs 1.75. If in the nth week her weekly savings become Rs 20.75, find n.", "n = 10", (_PN, _PW),
      aprog_position, a=5, d=sp.Rational("1.75"), values=[sp.Rational("20.75")], dec=True,
      setup=[("Situation", "weekly savings 5, 6.75, 8.5, ...: an AP with a = 5, d = 1.75")])

# ---- 5.4 Sum of the first n terms ----
_c105("C10-5 Sec5.4-a", "Section 5.4: Shakila puts Rs 100 in the money box on her daughter's 1st birthday, Rs 150 on the 2nd, Rs 200 on the 3rd, and so on. How much is collected by the 21st birthday?", "Rs 12600", (_PS, _PW),
      aprog_sum, a=100, d=50, n=21, setup=[("Situation", "the yearly amounts 100, 150, 200, ... form an AP; we need the sum of the first 21 terms")])
_c105("C10-5 Sec5.4-b", "Section 5.4: Gauss's problem: find the sum of the positive integers from 1 to 100.", "5050", (_PS,), aprog_story_gauss)
_c105("C10-5 Eg11", "Example 11: find the sum of the first 22 terms of the AP 8, 3, -2, ...", "-979", (_PS,), aprog_sum, terms=[8, 3, -2], n=22)
_c105("C10-5 Eg12", "Example 12: the sum of the first 14 terms of an AP is 1050 and its first term is 10. Find the 20th term.", "d = 10; the 20th term is 200", (_PS,), aprog_conds,
      ["S14 = 1050"], given={"a": 10}, find=[("term", 20)])
_c105("C10-5 Eg13", "Example 13: how many terms of the AP 24, 21, 18, ... must be taken so that their sum is 78?", "n = 4 or n = 13", (_PS,), aprog_story_eg13)
_c105("C10-5 Eg14-i", "Example 14 (i): find the sum of the first 1000 positive integers.", "500500", (_PS,), aprog_sum, a=1, n=1000, l=1000, setup=[("The sum", "S = 1 + 2 + 3 + ... + 1000")])
_c105("C10-5 Eg14-ii", "Example 14 (ii): find the sum of the first n positive integers.", "Sn = n(n + 1)/2", (_PS,), aprog_story_naturals)
_c105("C10-5 Eg15", "Example 15: find the sum of the first 24 terms of the list of numbers whose nth term is an = 3 + 2n.", "672", (_PS,), aprog_from_formula, "3 + 2n", n_sum=24)
_c105("C10-5 Eg16-i", "Example 16 (i): a manufacturer produced 600 TV sets in the third year and 700 in the seventh year, the production rising by a fixed number each year. Find the production in the 1st year.", "550", (_PS, _PW),
      aprog_conds, ["a3 = 600", "a7 = 700"], find=[("term", 1)], setup=[("Situation", "production rises uniformly, so the yearly numbers form an AP with a3 = 600 and a7 = 700")])
_c105("C10-5 Eg16-ii", "Example 16 (ii): with the same production figures, find the production in the 10th year.", "775", (_PS, _PW),
      aprog_conds, ["a3 = 600", "a7 = 700"], find=[("term", 10)], setup=[("Situation", "production rises uniformly, so the yearly numbers form an AP with a3 = 600 and a7 = 700")])
_c105("C10-5 Eg16-iii", "Example 16 (iii): with the same production figures, find the total production in the first 7 years.", "4375", (_PS, _PW),
      aprog_conds, ["a3 = 600", "a7 = 700"], find=[("sum", 7)], setup=[("Situation", "production rises uniformly, so the yearly numbers form an AP with a3 = 600 and a7 = 700")])

# ---- Exercise 5.3 ----
_c105("C10-5 Ex5.3-Q1i", "Ex 5.3 Q1 (i): find the sum of the AP 2, 7, 12, ..., to 10 terms.", "245", (_PS,), aprog_sum, terms=[2, 7, 12], n=10)
_c105("C10-5 Ex5.3-Q1ii", "Ex 5.3 Q1 (ii): find the sum of the AP -37, -33, -29, ..., to 12 terms.", "-180", (_PS,), aprog_sum, terms=[-37, -33, -29], n=12)
_c105("C10-5 Ex5.3-Q1iii", "Ex 5.3 Q1 (iii): find the sum of the AP 0.6, 1.7, 2.8, ..., to 100 terms.", "5505", (_PS,), aprog_sum,
      terms=[sp.Rational("0.6"), sp.Rational("1.7"), sp.Rational("2.8")], n=100, dec=True)
_c105("C10-5 Ex5.3-Q1iv", "Ex 5.3 Q1 (iv): find the sum of the AP 1/15, 1/12, 1/10, ..., to 11 terms.", "33/20", (_PS,), aprog_sum,
      terms=[sp.Rational(1, 15), sp.Rational(1, 12), sp.Rational(1, 10)], n=11)
_c105("C10-5 Ex5.3-Q2i", "Ex 5.3 Q2 (i): find the sum 7 + 10 1/2 + 14 + ... + 84.", "1046.5", (_PS,), aprog_list_count_sum,
      [7, sp.Rational(21, 2), 14], 84, dec=True, shown="7, 10.5, 14, ..., 84")
_c105("C10-5 Ex5.3-Q2ii", "Ex 5.3 Q2 (ii): find the sum 34 + 32 + 30 + ... + 10.", "286", (_PS,), aprog_list_count_sum, [34, 32, 30], 10, shown="34, 32, 30, ..., 10")
_c105("C10-5 Ex5.3-Q2iii", "Ex 5.3 Q2 (iii): find the sum -5 + (-8) + (-11) + ... + (-230).", "-8930", (_PS,), aprog_list_count_sum, [-5, -8, -11], -230, shown="-5, -8, -11, ..., -230")
_c105("C10-5 Ex5.3-Q3i", "Ex 5.3 Q3 (i): in an AP, a = 5, d = 3 and an = 50; find n and Sn.", "n = 16, S16 = 440", (_PS,), aprog_chain, {"a": 5, "d": 3, "l": 50}, [("n", "F1"), ("S", "F3")])
_c105("C10-5 Ex5.3-Q3ii", "Ex 5.3 Q3 (ii): in an AP, a = 7 and a13 = 35; find d and S13.", "d = 7/3, S13 = 273", (_PS,), aprog_chain, {"a": 7, "n": 13, "l": 35}, [("d", "F1"), ("S", "F3")])
_c105("C10-5 Ex5.3-Q3iii", "Ex 5.3 Q3 (iii): in an AP, a12 = 37 and d = 3; find a and S12.", "a = 4, S12 = 246", (_PS,), aprog_chain, {"d": 3, "n": 12, "l": 37}, [("a", "F1"), ("S", "F3")])
_c105("C10-5 Ex5.3-Q3iv", "Ex 5.3 Q3 (iv): in an AP, a3 = 15 and S10 = 125; find d and a10.", "d = -1, a10 = 8", (_PS,), aprog_conds, ["a3 = 15", "S10 = 125"], find=[("term", 10)])
_c105("C10-5 Ex5.3-Q3v", "Ex 5.3 Q3 (v): in an AP, d = 5 and S9 = 75; find a and a9.", "a = -35/3, a9 = 85/3", (_PS,), aprog_chain, {"d": 5, "n": 9, "S": 75}, [("a", "F2"), ("l", "F1")])
_c105("C10-5 Ex5.3-Q3vi", "Ex 5.3 Q3 (vi): in an AP, a = 2, d = 8 and Sn = 90; find n and an.", "n = 5, a5 = 34", (_PS,), aprog_chain, {"a": 2, "d": 8, "S": 90}, [("n", "F2"), ("l", "F1")])
_c105("C10-5 Ex5.3-Q3vii", "Ex 5.3 Q3 (vii): in an AP, a = 8, an = 62 and Sn = 210; find n and d.", "n = 6, d = 54/5", (_PS,), aprog_chain, {"a": 8, "l": 62, "S": 210}, [("n", "F3"), ("d", "F1")])
_c105("C10-5 Ex5.3-Q3viii", "Ex 5.3 Q3 (viii): in an AP, an = 4, d = 2 and Sn = -14; find n and a.", "n = 7, a = -8", (_PS,), aprog_story_q3viii)
_c105("C10-5 Ex5.3-Q3ix", "Ex 5.3 Q3 (ix): in an AP, a = 3, n = 8 and S = 192; find d.", "d = 6", (_PS,), aprog_chain, {"a": 3, "n": 8, "S": 192}, [("d", "F2")])
_c105("C10-5 Ex5.3-Q3x", "Ex 5.3 Q3 (x): in an AP, l = 28, S = 144 and there are 9 terms; find a.", "a = 4", (_PS,), aprog_chain, {"l": 28, "S": 144, "n": 9}, [("a", "F3")])
_c105("C10-5 Ex5.3-Q4", "Ex 5.3 Q4: how many terms of the AP 9, 17, 25, ... must be taken to give a sum of 636?", "12 terms", (_PS,), aprog_chain, {"a": 9, "d": 8, "S": 636}, [("n", "F2")], terms=None)
_c105("C10-5 Ex5.3-Q5", "Ex 5.3 Q5: the first term of an AP is 5, the last term is 45 and the sum is 400. Find the number of terms and the common difference.", "n = 16, d = 8/3", (_PS,), aprog_chain,
      {"a": 5, "l": 45, "S": 400}, [("n", "F3"), ("d", "F1")])
_c105("C10-5 Ex5.3-Q6", "Ex 5.3 Q6: the first and last terms of an AP are 17 and 350 and the common difference is 9. How many terms are there and what is their sum?", "38 terms; sum 6973", (_PS,), aprog_chain,
      {"a": 17, "d": 9, "l": 350}, [("n", "F1"), ("S", "F3")])
_c105("C10-5 Ex5.3-Q7", "Ex 5.3 Q7: find the sum of the first 22 terms of an AP in which d = 7 and the 22nd term is 149.", "1661", (_PS,), aprog_chain, {"d": 7, "n": 22, "l": 149}, [("a", "F1"), ("S", "F3")])
_c105("C10-5 Ex5.3-Q8", "Ex 5.3 Q8: find the sum of the first 51 terms of an AP whose second and third terms are 14 and 18.", "5610", (_PS,), aprog_conds, ["a2 = 14", "a3 = 18"], find=[("sum", 51)])
_c105("C10-5 Ex5.3-Q9", "Ex 5.3 Q9: if the sum of the first 7 terms of an AP is 49 and that of 17 terms is 289, find the sum of the first n terms.", "Sn = n^2 (a = 1, d = 2)", (_PS,), aprog_conds, ["S7 = 49", "S17 = 289"], find=[("sn",)])
_c105("C10-5 Ex5.3-Q10i", "Ex 5.3 Q10 (i): show that a1, a2, ..., an, ... form an AP where an = 3 + 4n. Also find the sum of the first 15 terms.", "yes: a = 7, d = 4; S15 = 525", (_PS,), aprog_from_formula, "3 + 4n", n_sum=15)
_c105("C10-5 Ex5.3-Q10ii", "Ex 5.3 Q10 (ii): show that a1, a2, ..., an, ... form an AP where an = 9 - 5n. Also find the sum of the first 15 terms.", "yes: a = 4, d = -5; S15 = -465", (_PS,), aprog_from_formula, "9 - 5n", n_sum=15)
_c105("C10-5 Ex5.3-Q11", "Ex 5.3 Q11: the sum of the first n terms of an AP is 4n - n^2. What is the first term, the sum of the first two terms, the second term, the 3rd, the 10th and the nth terms?",
      "a1 = 3, S2 = 4, a2 = 1, a3 = -1, a10 = -15, an = 5 - 2n", (_PS,), aprog_from_Sn, "4n - n^2")
_c105("C10-5 Ex5.3-Q12", "Ex 5.3 Q12: find the sum of the first 40 positive integers divisible by 6.", "4920", (_PS,), aprog_chain, {"a": 6, "d": 6, "n": 40}, [("S", "F2")],
      setup=[("The numbers", "6, 12, 18, ...: an AP with a = 6, d = 6; the first 40 of them")])
_c105("C10-5 Ex5.3-Q13", "Ex 5.3 Q13: find the sum of the first 15 multiples of 8.", "960", (_PS,), aprog_chain, {"a": 8, "d": 8, "n": 15}, [("S", "F2")],
      setup=[("The numbers", "8, 16, 24, ...: an AP with a = 8, d = 8; the first 15 of them")])
_c105("C10-5 Ex5.3-Q14", "Ex 5.3 Q14: find the sum of the odd numbers between 0 and 50.", "625", (_PS,), aprog_chain, {"a": 1, "d": 2, "l": 49}, [("n", "F1"), ("S", "F3")],
      setup=[("The numbers", "1, 3, 5, ..., 49: an AP with a = 1, d = 2, last term 49")])
_c105("C10-5 Ex5.3-Q15", "Ex 5.3 Q15: a contract fixes a penalty of Rs 200 for the first day of delay, Rs 250 for the second, Rs 300 for the third, and so on (Rs 50 more each day). How much must the contractor pay if the work is delayed by 30 days?",
      "Rs 27750", (_PS, _PW), aprog_chain, {"a": 200, "d": 50, "n": 30}, [("S", "F2")], setup=[("Situation", "penalties 200, 250, 300, ... form an AP with a = 200, d = 50; add the first 30 terms")])
_c105("C10-5 Ex5.3-Q16", "Ex 5.3 Q16: Rs 700 is used to give seven cash prizes, each Rs 20 less than the one before. Find the value of each prize.", "Rs 160, 140, 120, 100, 80, 60, 40", (_PS, _PW), aprog_story_prizes)
_c105("C10-5 Ex5.3-Q17", "Ex 5.3 Q17: each section of Class I plants 1 tree, each section of Class II plants 2 trees, and so on up to Class XII. There are three sections of each class. How many trees will be planted?", "234", (_PS, _PW), aprog_chain,
      {"a": 3, "d": 3, "n": 12, "l": 36}, [("S", "F3")],
      setup=[("Situation", "Class k has 3 sections, each planting k trees, so 3k trees; the numbers 3, 6, 9, ..., 36 (Class I to XII) form an AP")])
_c105("C10-5 Ex5.3-Q18", "Ex 5.3 Q18: a spiral is made of 13 successive semicircles with radii 0.5 cm, 1.0 cm, 1.5 cm, 2.0 cm, ... Find its total length (take pi = 22/7).", "143 cm", (_PS, _PW), aprog_story_spiral)
_c105("C10-5 Ex5.3-Q19", "Ex 5.3 Q19: 200 logs are stacked with 20 logs in the bottom row, 19 in the next row, 18 in the next, and so on. In how many rows are the logs placed and how many logs are in the top row?",
      "16 rows, with 5 logs in the top row", (_PS, _PW), aprog_story_logs)
_c105("C10-5 Ex5.3-Q20", "Ex 5.3 Q20: in a potato race a bucket is 5 m from the first potato and the other potatoes are 3 m apart in a line; there are ten potatoes. What is the total distance the competitor runs?", "370 m", (_PS, _PW), aprog_story_potato)

# ---- Exercise 5.4 (optional) ----
_c105("C10-5 Ex5.4-Q1", "Ex 5.4 Q1: which term of the AP 121, 117, 113, ... is its first negative term?", "the 32nd term, which is -3", (_PN,), aprog_story_ex54_q1)
_c105("C10-5 Ex5.4-Q2", "Ex 5.4 Q2: the sum of the third and seventh terms of an AP is 6 and their product is 8. Find the sum of the first sixteen terms.", "S16 = 76 or S16 = 20", (_PS,), aprog_story_ex54_q2)
_c105("C10-5 Ex5.4-Q3", "Ex 5.4 Q3: a ladder has rungs 25 cm apart, decreasing uniformly from 45 cm at the bottom to 25 cm at the top, and the top and bottom rungs are 2 1/2 m apart. What length of wood is needed for the rungs?",
      "385 cm", (_PS, _PW), aprog_story_ex54_q3)
_c105("C10-5 Ex5.4-Q4", "Ex 5.4 Q4: houses in a row are numbered 1 to 49. Show that there is a value x such that the sum of the numbers of the houses before house x equals the sum of those after it. Find x.", "x = 35", (_PS, _PW), aprog_story_ex54_q4)
_c105("C10-5 Ex5.4-Q5", "Ex 5.4 Q5: a terrace has 15 steps, each 50 m long, each with a rise of 1/4 m and a tread of 1/2 m. Find the total volume of concrete required.", "750 cubic metres", (_PS, _PW), aprog_story_ex54_q5)


if __name__ == "__main__":
    print(f"{len(ALG_REGISTRY)} registered questions\n")
    alg_run_all()
    bad = alg_audit_answers()
    assert not bad, "some registered answers do not match what their solvers print"
    print("ALL ASSERTS PASSED - no errors")
