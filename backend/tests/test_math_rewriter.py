"""Qwen second reading of a wordy line marked WRONG_CLAIM (`navigator/math_rewriter.py`).

The reader is a stand-in (no network): Qwen only translates, SymPy decides.
"""

from __future__ import annotations

from app.navigator import Navigator, get_dag
from app.navigator import math_rewriter

POLE = "g10-jemh112-ex-12-2-q6"
PLAN = "find the volume of each cylinder, add the two volumes, then multiply by 8 g"
# Wordy and self-corrected: SymPy reads '= 99000' and marks it wrong
WORDY = "the big cylinder is 3.14 × 12² × 220 = 99000, no sorry, it comes to 99475.2"


def _nav(reader):
    nav = Navigator(get_dag(POLE), start_at_root=True, emit_conclusion_status=True, math_reader=reader)
    for line in ("220 cm, 24 cm, 60 cm, 8 cm and 8 g", "the mass of the pole", PLAN):
        nav.process_input(line)
    return nav


def test_without_reader_wordy_line_stays_wrong():
    assert _nav(None).process_input(WORDY).status == "WRONG_CLAIM"


def test_rewrite_may_not_drop_the_students_numbers():
    # Dropping '= 99000' would "fix" the student's line; Qwen only translates, so the wrong claim stays
    nav = _nav(lambda payload: {"maths": "3.14 * 12**2 * 220 = 99475.2"})
    assert nav.process_input(WORDY).status == "WRONG_CLAIM"


def test_correct_rewrite_is_accepted_by_sympy():
    # Words around correct maths that SymPy cannot place: the rewrite keeps every number and is accepted
    nav = _nav(lambda payload: {"maths": "3.14 * 12**2 * 220 = 99475.2"})
    r = nav.process_input("big one: 3.14 times 12 squared times 220 = 99475.2 cubic centimetres i reckon")
    assert r.status in ("ADVANCED", "FIRST_MATCH")
    assert nav.current_node["id"] == "m1_s1"


def test_wrong_rewrite_keeps_the_wrong_claim():
    nav = _nav(lambda payload: {"maths": "3.14 * 12**2 * 220 = 99000"})
    assert nav.process_input(WORDY).status == "WRONG_CLAIM"


def test_rewrite_with_new_numbers_is_ignored():
    # Qwen "fixing" the answer (a number the student never wrote) must not be used
    nav = _nav(lambda payload: {"maths": "3.14 * 144 * 220 = 99475.2"})
    assert nav.process_input("the big cylinder is 3.14 × 12² × 220 = 99000 I think").status == "WRONG_CLAIM"


def test_pure_maths_is_never_sent_to_the_reader():
    calls = []
    nav = _nav(lambda payload: calls.append(payload) or {})
    assert nav.process_input("3.14 × 12² × 220 = 99000").status == "WRONG_CLAIM"
    assert calls == []


def test_safe_checks_numbers_and_letters():
    letters = {"nuri": "x", "sonu": "y"}
    raw = "Nuri is 50 and Sonu is 20, since x-5 = 3(y-5)"
    assert math_rewriter.safe("x = 50 ; y = 20 ; x - 5 = 3*(y - 5)", raw, letters)
    assert not math_rewriter.safe("x = 51", raw, letters)          # new number
    assert not math_rewriter.safe("z = 50", raw, letters)          # new letter
    assert not math_rewriter.safe("", raw, letters)
