"""Plan phase ("Describe your plan"): navigator/plan_matcher.py + navigator + tutor wiring.

Qwen is faked here (no network in tests); the real reader is OpenRouter (`openrouter_plan_reader`).
"""

from __future__ import annotations

from app.navigator import Navigator, get_dag
from app.navigator.plan_matcher import PlanState, check_plan, quote_ok
from app.tutor import handle_turn, new_session

Q6 = "g10-jemh112-ex-12-2-q6"
PLAN = "find the volume of each cylinder, add the two volumes, then multiply by 8 g"


def _at_plan(reader=None) -> Navigator:
    nav = Navigator(get_dag(Q6), start_at_root=True, emit_conclusion_status=True, plan_reader=reader)
    assert nav.process_input("220 cm, 24 cm, 60 cm, 8 cm and 8 g").status == "ADVANCED"
    assert nav.process_input("the mass of the pole").status == "ADVANCED"
    assert nav.plan_pending
    assert nav.next_node["id"] == "method_choice"
    return nav


def test_plan_accepted_by_keywords_moves_to_first_step():
    nav = _at_plan()
    r = nav.process_input(PLAN)
    assert r.status == "PLAN_ACCEPTED"
    assert r.method_id == "m1_add_volumes"
    assert r.next_node["id"] == "m1_s1"
    assert not nav.plan_pending
    assert nav.process_input("3.14 × 12² × 220 = 99475.2").status == "ADVANCED"


def test_path_signals_pick_second_method():
    nav = _at_plan()
    r = nav.process_input("use πr²h for the volume, take π out and add r²h of both cylinders, then × 8")
    assert r.status == "PLAN_ACCEPTED"
    assert r.method_id == "m2_factor_pi"
    assert r.next_node["id"] == "m2_s1"


def test_partial_plan_keeps_found_ideas_and_hints_from_graph():
    nav = _at_plan()
    r1 = nav.process_input("find the volume of each cylinder")
    assert r1.status == "PLAN_PARTIAL"
    assert r1.plan["found"] == ["C2"]
    assert r1.message == "Good, finding the volumes is right."
    node = get_dag(Q6)["node_map"]["method_choice"]
    c1 = next(c for c in node["concepts_required"] if c["id"] == "C1")
    assert r1.hint == c1["hints"][0]
    # Volumes are remembered: adding + × 8 is now enough
    r2 = nav.process_input("add them and multiply by 8 g")
    assert r2.status == "PLAN_ACCEPTED"


def test_misconception_gets_graph_response():
    nav = _at_plan()
    r = nav.process_input("find both volumes and subtract the small one, times 8 g")
    assert r.status == "PLAN_WRONG"
    assert r.message.startswith("The small cylinder sits on top")
    assert nav.plan_pending


def test_dont_know_gets_k_question():
    nav = _at_plan()
    r = nav.process_input("I don't know")
    assert r.status == "PLAN_WRONG"
    assert r.hint == "Picture the pole described in the question. What shapes is it made of?"


def test_reveal_after_max_tries_then_steps():
    nav = _at_plan()
    for _ in range(3):
        assert nav.process_input("no idea at all, pizza").status == "PLAN_WRONG"
    r = nav.process_input("still nothing, pizza")
    assert r.status == "PLAN_REVEALED"
    assert r.message.startswith("Here is the plan")
    assert r.next_node["id"] == "m1_s1"


def test_qwen_quote_accepts_own_words():
    calls = []

    def reader(payload):
        calls.append(payload)
        return {"quotes": {"C1": "join the two spaces"}, "method": "", "method_quote": ""}

    nav = _at_plan(reader)
    r = nav.process_input("work out the volume of each cylinder, join the two spaces, times 8 g")
    assert r.status == "PLAN_ACCEPTED"
    assert r.plan["checked_by"] == "qwen"
    assert [i["id"] for i in calls[0]["ideas"]] == ["C1"]  # only the idea the keywords missed


def test_qwen_invented_quote_is_ignored():
    nav = _at_plan(lambda payload: {"quotes": {"C1": "add the two volumes"}})
    r = nav.process_input("work out the volume of each cylinder, then times 8 g")
    assert r.status == "PLAN_PARTIAL"
    assert "C1" in r.plan["missing"]


def test_reader_not_called_when_keywords_suffice():
    def reader(payload):  # pragma: no cover - must not run
        raise AssertionError("Qwen called")

    assert _at_plan(reader).process_input(PLAN).status == "PLAN_ACCEPTED"


def test_quote_ok_rules():
    plan = "find the volume of each cylinder and put them together then times eight"
    assert quote_ok("put them together", plan)
    assert not quote_ok("add the volumes", plan)
    assert not quote_ok(plan, plan)
    assert not quote_ok("", plan)


def test_pure_maths_during_plan_still_checked():
    nav = _at_plan()
    assert nav.process_input("12 * 100 = 100000").status == "WRONG_CLAIM"
    assert nav.process_input("V = 111532.8 cm^3").status == "STEP_JUMP"
    # A correct first step in maths counts as the plan shown through working
    assert nav.process_input("3.14 × 12² × 220 = 99475.2").status == "ADVANCED"
    assert not nav.plan_pending


def test_tutor_three_wrong_claims_reveal_the_plan():
    sess = new_session(Q6)
    handle_turn("220 cm, 24 cm, 60 cm, 8 cm and 8 g", sess)
    handle_turn("the mass of the pole", sess)
    handle_turn("12 * 100 = 100000", sess)
    handle_turn("12 * 100 = 100000", sess)
    turn = handle_turn("12 * 100 = 100000", sess)
    assert turn["verdict"] == "STEP_REVEALED"
    assert turn["result"].status == "PLAN_REVEALED"
    assert turn["next_prompt"] == "What is the volume of the big cylinder?"
    assert sess.trail[-1]["nodeId"] == "method_choice" and sess.trail[-1]["revealed"] is True


def test_tutor_plan_turns_and_verdicts():
    sess = new_session(Q6)
    handle_turn("220 cm, 24 cm, 60 cm, 8 cm and 8 g", sess)
    goal = handle_turn("the mass of the pole", sess)
    assert goal["next_prompt"].startswith("Describe your plan")
    part = handle_turn("find the volume of each cylinder", sess)
    assert part["verdict"] == "WORKING"
    assert part["hint"] and part["feedback_msg"].startswith("Good,")
    ok = handle_turn("add them and multiply by 8 g", sess)
    assert ok["verdict"] == "ACCEPT"
    assert ok["next_prompt"] == "What is the volume of the big cylinder?"
    assert sess.fail_streak == 0
    assert sess.trail[-1] == {"input": "add them and multiply by 8 g", "nodeId": "method_choice",
                              "methodId": "m1_add_volumes"}


def test_graph_without_plan_data_unchanged():
    dag = get_dag(Q6)
    node = dag["node_map"]["method_choice"]
    state = PlanState()
    stripped = {**node, "concepts_required": []}
    nav = Navigator({**dag, "nodes": [stripped if n["id"] == "method_choice" else n for n in dag["nodes"]],
                     "node_map": {**dag["node_map"], "method_choice": stripped}},
                    start_at_root=True, emit_conclusion_status=True)
    nav.process_input("220 cm, 24 cm, 60 cm, 8 cm and 8 g")
    nav.process_input("the mass of the pole")
    assert not nav.plan_pending
    assert nav.next_node["id"] == "m1_s1"
    assert check_plan(PLAN, node, dag, state).status == "PLAN_ACCEPTED"


def test_typed_formula_counts_as_volume_idea():
    nav = _at_plan()
    r = nav.process_input("v=pir^2h for each, add them, times 8 g")
    assert r.status == "PLAN_ACCEPTED"


# ---------------------------------------------------------------------------
# Plans written as formulas (plan_formula: SymPy decides)
# ---------------------------------------------------------------------------


def test_formula_plan_with_numbers_accepted_by_sympy_alone():
    for plan in ("mass = 8 × (π·12²·220 + π·8²·60)", "8 × (3.14 × 12² × 220 + 3.14 × 8² × 60)"):
        r = _at_plan().process_input(plan)
        assert r.status == "PLAN_ACCEPTED", plan
        assert r.plan["checked_by"] == "sympy"
        assert r.next_node["type"] == "step"


def test_formula_plan_with_names_needs_qwen_rewrite_checked_by_sympy():
    def nav_with(expr):
        nav = Navigator(get_dag(Q6), start_at_root=True, emit_conclusion_status=True, plan_reader=None,
                        formula_reader=lambda payload: {"expression": expr})
        nav.process_input("220 cm, 24 cm, 60 cm, 8 cm and 8 g")
        nav.process_input("the mass of the pole")
        return nav

    ok = nav_with("8*(pi*r1**2*h1 + pi*r2**2*h2)").process_input("M = 8(V1 + V2)")
    assert ok.status == "PLAN_ACCEPTED" and ok.plan["checked_by"] == "qwen+sympy"
    # Qwen rewrites a wrong plan faithfully -> SymPy says no -> a plan try with a hint
    bad = nav_with("8*(pi*r1**2*h1 - pi*r2**2*h2)").process_input("M = 8(V1 - V2)")
    assert bad.status in ("PLAN_WRONG", "PLAN_PARTIAL")
    assert bad.hint
    # Qwen inventing other symbols is ignored
    assert nav_with("8*(V1 + V2)").process_input("M = 8(V1 + V2)").status != "PLAN_ACCEPTED"


def test_answer_or_part_of_formula_is_not_a_plan():
    nav = _at_plan()
    assert nav.process_input("892262.4 g").status == "STEP_JUMP"          # the answer, not the plan
    assert nav.process_input("8 × 3.14 × 12² × 220").status != "PLAN_ACCEPTED"   # only one cylinder


def test_wrong_claim_beats_formula_plan():
    r = _at_plan().process_input("8 × (3.14 × 12² × 220 + 3.14 × 8² × 60) = 5")
    assert r.status == "WRONG_CLAIM"


def test_formula_plan_method_from_its_shape():
    assert _at_plan().process_input("mass = 8 × (π·12²·220 + π·8²·60)").method_id == "m1_add_volumes"
    nav = Navigator(get_dag(Q6), start_at_root=True, emit_conclusion_status=True, plan_reader=None,
                    formula_reader=lambda payload: {"expression": "8*pi*(r1**2*h1 + r2**2*h2)"})
    nav.process_input("220 cm, 24 cm, 60 cm, 8 cm and 8 g")
    nav.process_input("the mass of the pole")
    assert nav.process_input("M = 8π(r1²h1 + r2²h2)").method_id == "m2_factor_pi"   # 'π(r' signal


def test_words_plus_calculation_during_plan_is_a_step():
    nav = _at_plan()
    r = nav.process_input("volume of big cylinder = 3.14 × 12² × 220 = 99475.2")
    assert r.status == "ADVANCED"
    assert r.matched_node["id"] == "m1_s1"
    assert not nav.plan_pending


def test_plan_sentences_with_numbers_still_go_to_plan_check():
    # '8 g' is a number but not a calculation
    assert _at_plan().process_input(PLAN).status == "PLAN_ACCEPTED"
    assert _at_plan().process_input("v=pir^2h for each, add them, times 8 g").status == "PLAN_ACCEPTED"
    # a whole-plan formula with words is still the plan
    assert _at_plan().process_input("mass = 8 × (π·12²·220 + π·8²·60)").status == "PLAN_ACCEPTED"


# ---------------------------------------------------------------------------
# A step's general formula first, then the calculation (navigator/step_formula.py)
# ---------------------------------------------------------------------------


def _at_big_cylinder() -> Navigator:
    nav = _at_plan()
    assert nav.process_input(PLAN).status == "PLAN_ACCEPTED"
    return nav


def test_formula_then_calculation_completes_step():
    nav = _at_big_cylinder()
    r = nav.process_input("volume of big cyliner = pir^2h")
    assert r.status == "WORKING" and r.match_type == "FORMULA_WORKING"
    assert nav.next_node["id"] == "m1_s1"
    r2 = nav.process_input("3.14 × 12² × 220 = 99475.2")
    assert r2.status == "ADVANCED" and r2.matched_node["id"] == "m1_s1"


def test_direct_calculation_still_accepted():
    assert _at_big_cylinder().process_input("V1 = 3.14 × 12² × 220 = 99475.2 cm³").status == "ADVANCED"


def test_wrong_formula_not_accepted():
    nav = _at_big_cylinder()
    assert nav.process_input("v = 2πrh").status != "WORKING"
    assert nav.next_node["id"] == "m1_s1"


def test_formulas_for_later_steps_from_graph():
    nav = _at_big_cylinder()
    nav.process_input("3.14 × 12² × 220 = 99475.2")
    nav.process_input("3.14 × 8² × 60 = 12057.6")
    assert nav.process_input("V = V1 + V2").match_type == "FORMULA_WORKING"          # total volume
    nav.process_input("99475.2 + 12057.6 = 111532.8")
    assert nav.process_input("mass = total volume × 8").match_type == "FORMULA_WORKING"
    assert nav.process_input("mass = V/8").match_type != "FORMULA_WORKING"


def test_tutor_formula_reply_is_fixed_text():
    sess = new_session(Q6)
    for t in ("220 cm, 24 cm, 60 cm, 8 cm and 8 g", "the mass of the pole", PLAN):
        handle_turn(t, sess)
    turn = handle_turn("V = πr²h", sess)
    assert turn["verdict"] == "ACCEPT"            # WORKING maps to ACCEPT for the UI
    assert turn["feedback_msg"] == "Right formula. Now use it to find the value."
    assert turn["next_prompt"] == "What is the volume of the big cylinder?"
    assert handle_turn("3.14 × 12² × 220 = 99475.2", sess)["next_prompt"] == "What is the volume of the small cylinder?"


def test_accepted_formula_answers_still_advance():
    # 'cos θ = AP/OA' is an accepted answer of its own step: it must advance, not stop at WORKING
    from app.navigator.step_formula import step_formulas
    dag = get_dag("g10-quad-ex001")
    assert step_formulas(dag["node_map"]["m2_s1"], dag) == []       # 'a = 1, b = -5, c = 6' is no formula


def test_unit_with_power_is_not_read_as_cubed():
    from app.navigator.sympy import sympy_generic as g
    dag = get_dag(Q6)
    assert g.check_input_truth("99475.2 + 12057.6 = 111532.8 cm³", dag)["status"] == "valid"
    assert g.check_input_truth("99475.2 + 12057.6 = 111000 cm³", dag)["status"] == "wrong_claim"
    assert g.check_input_truth("2³ = 8", dag)["status"] == "valid"
