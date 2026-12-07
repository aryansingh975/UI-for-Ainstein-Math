"""End-to-end verification tests for the simplified 3-module Tutor architecture.

Covers:
1. `navigator/`: Syntax/SymPy truth (`WRONG_CLAIM`, `UNIT_ISSUE`, `IRRELEVANT_TRUE`),
   text/SymPy node matching, and DAG state transitions (`ADVANCED`, `STEP_JUMP`,
   `INVALID_PATH`, `ALREADY_AT_CURRENT_NODE`, `CONCLUSION_REACHED`, `NO_MATCH`).
2. `tutor/`: Reactive `TutorSession`, `handle_turn()`, `fail_streak` hints & 3-strike
   step reveal (`STEP_REVEALED`), fallback replies, mocked OpenRouter LLM phrasing,
   and anti-leak guard.
3. `web/`: `/api/v1/problems` & `/api/v1/sessions` flows (no `/jev`, no `/method`),
   `completed` 400 guard, `/reset`, and retirement of legacy modules.
"""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.navigator import Navigator, NavigatorResult, get_dag
from app.tutor import openrouter_client
from app.tutor.responder import generate_reply
from app.tutor.tutor import TutorSession, handle_turn, new_session
from app.web.main import app


client = TestClient(app)


# ============================================================================
# 1. Navigator Unified Pipeline (`start_at_root=True`, `emit_conclusion_status=True`)
# ============================================================================


def test_navigator_q1_sympy_and_full_trajectory():
    """Verify SymPy validation, NO_MATCH handling, and conclusion on Ratio Q1 without guardrails."""
    dag = get_dag("g08-hegp107-ex001")
    assert dag is not None
    nav = Navigator(dag, start_at_root=True, emit_conclusion_status=True)

    # Off-topic chatter & help phrases return NO_MATCH so responder LLM handles them
    assert nav.process_input("Hello, I love India").status == "NO_MATCH"
    assert nav.process_input("I don't know").status == "NO_MATCH"
    assert nav.process_input("4:3").status == "NO_MATCH"

    # True math unrelated to active step vs false claim vs syntax bug
    assert nav.process_input("72/8 = 9").status == "IRRELEVANT_TRUE"
    assert nav.process_input("72/8 = 8").status == "WRONG_CLAIM"
    assert nav.process_input("3x + 5 = * 34").status == "WRONG_CLAIM"

    # Full valid trajectory through HCF method to conclusion
    r1 = nav.process_input("24")
    assert r1.status == "ADVANCED"
    assert r1.matched_node and r1.matched_node["id"] == "m1_s1"

    # Repeating current completed step does not re-advance
    assert nav.process_input("24").status == "ALREADY_AT_CURRENT_NODE"

    r2 = nav.process_input("72/24 = 3 and 96/24 = 4")
    assert r2.status == "ADVANCED"
    assert r2.matched_node and r2.matched_node["id"] == "m1_s2"

    r3 = nav.process_input("3:4")
    assert r3.status == "ADVANCED"
    assert r3.matched_node and r3.matched_node["id"] == "m1_s3"

    r4 = nav.process_input("yes")
    assert r4.status == "ADVANCED"
    assert r4.matched_node and r4.matched_node["id"] == "shared_ratio_comparison"

    # Negating a true proportion conclusion must not match positive conclusion
    assert nav.process_input("No, they are not proportional").status == "NO_MATCH"

    r5 = nav.process_input("yes they are proportional")
    assert r5.status == "CONCLUSION_REACHED"
    assert r5.matched_node and r5.matched_node["id"] == "conclusion"


def test_navigator_q6_iron_pole_unit_stepjump_and_invalid_path():
    """Verify extraction, STEP_JUMP, INVALID_PATH, UNIT_ISSUE, and CONCLUSION_REACHED on Q6."""
    dag = get_dag("g10-jemh112-ex-12-2-q6")
    assert dag is not None
    nav = Navigator(dag, start_at_root=True, emit_conclusion_status=True)

    r_given = nav.process_input("220 cm, 24 cm, 60 cm, 8 cm and 8 g")
    assert r_given.status == "ADVANCED"
    assert r_given.matched_node and r_given.matched_node["id"] == "given_extraction"

    r_goal = nav.process_input("the mass of the pole")
    assert r_goal.status == "ADVANCED"
    assert r_goal.matched_node and r_goal.matched_node["id"] == "goal_extraction"

    # Jumping straight to total volume before V1 and V2 triggers STEP_JUMP
    r_jump = nav.process_input("V = 111532.8 cm^3")
    assert r_jump.status == "STEP_JUMP"
    assert any(n["id"] == "m1_s1" for n in r_jump.skipped_nodes)

    # First volume step (Method 1)
    r_v1 = nav.process_input("V1 = 3.14 * 12^2 * 220 = 99475.2")
    assert r_v1.status == "ADVANCED"
    assert r_v1.matched_node and r_v1.matched_node["id"] == "m1_s1"

    # Step from Method 2 (`35520`) cannot be reached once on Method 1 (`INVALID_PATH`)
    r_cross = nav.process_input("35520")
    assert r_cross.status == "INVALID_PATH"

    # Continue Method 1 -> V2 -> total V -> wrong unit on Mass -> correct g -> conclusion kg
    assert nav.process_input("V2 = 3.14 * 8^2 * 60 = 12057.6").status == "ADVANCED"
    assert nav.process_input("111532.8").status == "ADVANCED"

    r_unit = nav.process_input("M = 111532.8 * 8 = 892262.4 cm^3")
    assert r_unit.status == "UNIT_ISSUE"

    r_mass = nav.process_input("892262.4 g")
    assert r_mass.status == "ADVANCED"
    assert r_mass.matched_node and r_mass.matched_node["id"] == "m1_s4"

    r_concl = nav.process_input("892.26 kg")
    assert r_concl.status == "CONCLUSION_REACHED"
    assert r_concl.matched_node and r_concl.matched_node["id"] == "conclusion"


# ============================================================================
# 2. Tutor Coordinator & LLM Responder (Fallback + Mocked LLM + Anti-Leak Guard)
# ============================================================================


def test_tutor_orchestrator_reactive_loop_and_fail_streak():
    """Verify `TutorSession` fail_streak progression, hint rotation, and trail tracking."""
    sess = new_session("g08-hegp107-ex001")
    assert isinstance(sess, TutorSession)
    assert sess.fail_streak == 0
    assert sess.completed is False

    t1 = handle_turn("72/8 = 8", sess)
    assert t1["verdict"] == "WRONG_CLAIM"
    assert sess.fail_streak == 1
    assert t1["hint"] is not None
    assert sess.trail == []

    t2 = handle_turn("the hcf value is 50", sess)
    assert t2["verdict"] == "UNPARSED"
    assert sess.fail_streak == 2
    assert t2["hint"] is not None

    t3 = handle_turn("24", sess)
    assert t3["verdict"] == "ACCEPT"
    assert sess.fail_streak == 0
    assert len(sess.trail) == 1
    assert sess.trail[0]["nodeId"] == "m1_s1"


def test_responder_openrouter_mock_and_anti_leak_guard(monkeypatch):
    """Verify mocked LLM wording is used when safe and rejected when it leaks unsolved numbers."""
    dag = get_dag("g10-jemh112-ex-12-2-q6")
    assert dag is not None
    nav = Navigator(dag, start_at_root=True, emit_conclusion_status=True)
    assert nav.process_input("220 cm, 24 cm, 60 cm, 8 cm and 8 g").status == "ADVANCED"
    assert nav.process_input("the mass of the pole").status == "ADVANCED"
    assert nav.process_input("find the volume of each cylinder, add the two volumes, then multiply by 8 g").status == "PLAN_ACCEPTED"

    # Wrong calculation on `m1_s1` whose uncompleted target is `99475.2` (not in hint[0], input, or problem_text)
    res: NavigatorResult = nav.process_input("12 * 100 = 100000")
    assert res.status == "WRONG_CLAIM"
    problem_text = dag["graph_meta"]["problem_text"]

    monkeypatch.setattr(openrouter_client, "should_call_remote_llm", lambda: True)

    # WRONG_CLAIM keeps the checker's exact words: the LLM is not asked (it once restated a student's
    # wrong line as a different, correct one: "20×4 plus 35×2 doesn't equal 150")
    monkeypatch.setattr(
        openrouter_client,
        "post_openrouter",
        lambda payload: {"feedback_message": "Recheck 12 times 100 — remember the cylinder volume formula uses pi, radius squared, and height!"},
    )
    safe_reply = generate_reply(
        result=res,
        verdict="WRONG_CLAIM",
        problem_text=problem_text,
        student_input="12 * 100 = 100000",
        fail_streak=1,
        history=[],
        concl_node=dag["node_map"]["conclusion"],
    )
    assert "cylinder volume formula" not in safe_reply["feedback_message"]
    assert safe_reply["feedback_message"].startswith("🔴")
    assert "12 × 100" in safe_reply["feedback_message"]

    # Leaked answer (`99475.2` comes from uncompleted `m1_s1`) -> rejected back to deterministic fallback
    monkeypatch.setattr(
        openrouter_client,
        "post_openrouter",
        lambda payload: {"feedback_message": "Close, the big cylinder volume is 99475.2 cm^3."},
    )
    guarded_reply = generate_reply(
        result=res,
        verdict="WRONG_CLAIM",
        problem_text=problem_text,
        student_input="12 * 100 = 100000",
        fail_streak=1,
        history=[],
        concl_node=dag["node_map"]["conclusion"],
    )
    assert "99475.2" not in guarded_reply["feedback_message"]
    assert guarded_reply["feedback_message"].startswith("🔴")


# ============================================================================
# 3. Clean Web HTTP Contract & Retired Route/Module Verification
# ============================================================================


def test_web_api_v1_clean_endpoints_and_retired_routes():
    """Verify `/api/v1/sessions/*` works end-to-end without JEV or /method lock routes."""
    start = client.post("/api/v1/sessions/start", json={"problem_id": "g08-hegp107-ex001"})
    assert start.status_code == 200
    sdata = start.json()
    sid = sdata["session_id"]
    assert sdata["use_jev"] is False
    assert sdata["guided"] is False
    assert sdata["completed"] is False

    # Retired endpoints are no longer mounted
    assert client.post("/api/v1/jev/classify", json={"problem_id": "g08-hegp107-ex001", "lines": ["24"]}).status_code in (404, 405)
    assert client.post(f"/api/v1/sessions/{sid}/method", json={"method_id": "m1_hcf"}).status_code in (404, 405)

    # Solve Q1 through HTTP API
    for step_text in ["24", "72/24 = 3 and 96/24 = 4", "3:4", "yes"]:
        resp = client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": step_text})
        assert resp.status_code == 200
        body = resp.json()
        assert body["verdict"] == "ACCEPT"
        assert body["jev"] is None
        assert body["choice"] is None
        assert body["method_id"] is None

    done = client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": "yes they are proportional"})
    assert done.status_code == 200
    done_body = done.json()
    assert done_body["verdict"] == "CONCLUSION_RIGHT"
    assert done_body["completed"] is True

    # Stepping again on a completed session returns 400
    after_done = client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": "yes"})
    assert after_done.status_code == 400

    # Reset clears history and trail
    reset = client.post(f"/api/v1/sessions/{sid}/reset")
    assert reset.status_code == 200
    rdata = reset.json()
    assert rdata["completed"] is False
    assert rdata["trail"] == []
    assert rdata["history"] == []


def test_tutor_package_has_zero_legacy_imports():
    """Confirm retired guided/JEV/math modules are gone and `tutor/` stays decoupled from SymPy."""
    retired = [
        "app.navigator.guardrails",
        "app.web.api.v1.jev",
        "app.tutor.concept_choice",
        "app.tutor.guardrails",
        "app.tutor.llm.plan_slm",
        "app.tutor.llm.qwen_verifier",
        "app.tutor.math",
    ]
    for mod in retired:
        with pytest.raises(ModuleNotFoundError):
            importlib.import_module(mod)

    tutor_path = Path(__file__).resolve().parents[1] / "app" / "tutor" / "tutor.py"
    tutor_src = tutor_path.read_text(encoding="utf-8")
    assert "sympy" not in tutor_src
    assert (openrouter_client.PROJECT_ROOT / "backend").is_dir()


def test_navigator_polynomial_plugin_match():
    """Verify wired Ch. 2 polynomial plugin (`given_polys` / `zeroes_of`) matches via SymPy."""
    dag = get_dag("g10-jemh102-ex-2-2-q1")
    assert dag is not None
    nav = Navigator(dag, start_at_root=True, emit_conclusion_status=True)

    # Even with rephrased polynomial roots (`zeroes are -2 and 4`), zeroes_of plugin identifies p1_zeroes
    r_jump = nav.process_input("zeroes are -2 and 4")
    assert r_jump.status == "STEP_JUMP"
    assert r_jump.matched_node and r_jump.matched_node["id"] == "p1_zeroes"


def test_fail_streak_three_reveals_intermediate_and_conclusion_nodes():
    """Verify 3 consecutive failures reveal & advance past next_node (including conclusion), while IRRELEVANT_TRUE does not."""
    sess = new_session("g08-hegp107-ex001")

    # Off-goal true arithmetic (`IRRELEVANT_TRUE`) does not increment fail_streak or auto-reveal
    for _ in range(3):
        g = handle_turn("72/8 = 9", sess)
        assert g["verdict"] == "IRRELEVANT_TRUE"
        assert sess.fail_streak == 0

    # New-format graph: given, goal and plan come first (Start -> Given -> Goal -> Plan -> methods)
    for line in ("3:4 and 72:96", "whether the ratios are proportional", "simplify 72 : 96 using the HCF and compare it with 3 : 4"):
        assert handle_turn(line, sess)["verdict"] == "ACCEPT"
    sess.fail_streak = 0

    # Three consecutive real failures -> reveal m1_s1 ("24"), reset streak, advance to m1_s2
    f1 = handle_turn("72/8 = 8", sess)
    assert f1["verdict"] == "WRONG_CLAIM" and sess.fail_streak == 1
    f2 = handle_turn("the hcf value is 50", sess)
    assert f2["verdict"] == "UNPARSED" and sess.fail_streak == 2
    f3 = handle_turn("4:3", sess)
    assert f3["verdict"] == "STEP_REVEALED"
    assert sess.fail_streak == 0
    assert sess.completed is False
    assert sess.nav.current_node and sess.nav.current_node["id"] == "m1_s1"
    assert f3["active_id"] == "m1_s2"
    assert f3["hint"] is None
    assert "24" in f3["feedback_msg"]
    assert sess.trail[-1] == {"input": "24", "nodeId": "m1_s1", "methodId": None, "revealed": True}

    # Continue normally until shared_ratio_comparison, then fail 3 times on final conclusion
    assert handle_turn("72/24 = 3 and 96/24 = 4", sess)["verdict"] == "ACCEPT"
    assert handle_turn("3:4", sess)["verdict"] == "ACCEPT"
    assert handle_turn("yes", sess)["verdict"] == "ACCEPT"

    for _ in range(2):
        assert handle_turn("no they are not equal", sess)["verdict"] == "UNPARSED"
    concl_rev = handle_turn("maybe 5 = 6", sess)
    assert concl_rev["verdict"] == "STEP_REVEALED"
    assert sess.completed is True
    assert sess.fail_streak == 0
    assert concl_rev["next_is_conclusion"] is True


def test_fail_streak_reveal_via_http_and_anti_leak_allows_revealed_number(monkeypatch):
    """Verify `/step` handles STEP_REVEALED cleanly and anti-leak allows revealed answer while protecting next step."""
    # 1. End-to-end HTTP test of 3-failure reveal and seamless continuation
    start = client.post("/api/v1/sessions/start", json={"problem_id": "g08-hegp107-ex001"})
    sid = start.json()["session_id"]
    for line in ("3:4 and 72:96", "whether the ratios are proportional", "simplify 72 : 96 using the HCF and compare it with 3 : 4"):
        assert client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": line}).json()["verdict"] == "ACCEPT"

    assert client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": "72/8 = 8"}).json()["fail_streak"] == 1
    assert client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": "the hcf value is 50"}).json()["fail_streak"] == 2
    rev = client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": "4:3"}).json()
    assert rev["verdict"] == "STEP_REVEALED"
    assert rev["fail_streak"] == 0
    assert rev["completed"] is False
    assert rev["active_node_id"] == "m1_s2"
    assert rev["trail"][-1] == {"nodeId": "m1_s1", "input": "24", "revealed": True}

    nxt = client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": "72/24 = 3 and 96/24 = 4"}).json()
    assert nxt["verdict"] == "ACCEPT"
    assert nxt["active_node_id"] == "m1_s3"

    # 2. Anti-leak guard on Q6 STEP_REVEALED: revealed `99475.2` allowed; upcoming `12057.6` (m1_s2) still blocked
    sess6 = new_session("g10-jemh112-ex-12-2-q6")
    assert handle_turn("220 cm, 24 cm, 60 cm, 8 cm and 8 g", sess6)["verdict"] == "ACCEPT"
    assert handle_turn("the mass of the pole", sess6)["verdict"] == "ACCEPT"
    assert handle_turn("find the volume of each cylinder, add the two volumes, then multiply by 8 g", sess6)["verdict"] == "ACCEPT"
    assert handle_turn("12 * 100 = 100000", sess6)["verdict"] == "WRONG_CLAIM"
    assert handle_turn("12 * 100 = 100000", sess6)["verdict"] == "WRONG_CLAIM"

    monkeypatch.setattr(openrouter_client, "should_call_remote_llm", lambda: True)
    monkeypatch.setattr(
        openrouter_client,
        "post_openrouter",
        lambda payload: {"feedback_message": "For the big cylinder we get 99475.2 cm^3. Now compute V2!"},
    )
    ok_turn = handle_turn("12 * 100 = 100000", sess6)
    assert ok_turn["verdict"] == "STEP_REVEALED"
    assert "99475.2" in ok_turn["feedback_msg"]
    assert "Now compute V2!" in ok_turn["feedback_msg"]

    # Retry reveal case where LLM leaks next step's answer `12057.6`
    sess6b = new_session("g10-jemh112-ex-12-2-q6")
    handle_turn("220 cm, 24 cm, 60 cm, 8 cm and 8 g", sess6b)
    handle_turn("the mass of the pole", sess6b)
    handle_turn("find the volume of each cylinder, add the two volumes, then multiply by 8 g", sess6b)
    handle_turn("12 * 100 = 100000", sess6b)
    handle_turn("12 * 100 = 100000", sess6b)
    monkeypatch.setattr(
        openrouter_client,
        "post_openrouter",
        lambda payload: {"feedback_message": "Big cylinder is 99475.2 and small cylinder next is 12057.6!"},
    )
    leaked_turn = handle_turn("12 * 100 = 100000", sess6b)
    assert leaked_turn["verdict"] == "STEP_REVEALED"
    assert "12057.6" not in leaked_turn["feedback_msg"]
    assert "99475.2" in leaked_turn["feedback_msg"]


def test_chatter_returns_no_match_and_json_fence_stripping():
    """Verify chatter passes cleanly as NO_MATCH, typo sentences match via Ranker, and OpenRouter fences strip."""
    dag_age = get_dag("g08-hegp206-age-q7")
    assert dag_age is not None
    nav = Navigator(dag_age, start_at_root=True, emit_conclusion_status=True)

    assert nav.process_input("Hello, I love India").status == "NO_MATCH"
    assert nav.process_input("let daughter presnt age be x").status == "STEP_JUMP"

    fenced = '```json\n{"feedback_message": "Nice work!"}\n```'
    assert openrouter_client._strip_json_fences(fenced) == '{"feedback_message": "Nice work!"}'


def test_working_partial_given_keeps_prior_input_and_never_spoils_missing_text():
    """Verify 2-turn WORKING -> ACCEPT combines all inputs in trail and omits missing answer text from feedback."""
    start = client.post("/api/v1/sessions/start", json={"problem_id": "g10-jemh103-ex-3-3-q2-ii"})
    assert start.status_code == 200
    sid = start.json()["session_id"]

    t1 = client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": "Five years ago, Nuri was thrice as old as Sonu."})
    assert t1.status_code == 200
    b1 = t1.json()
    assert b1["verdict"] == "ACCEPT"
    assert b1["active_node_id"] == "given_extraction"
    assert "ten years later" not in b1["feedback_message"].lower()

    t2 = client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": "Ten years later, Nuri will be twice as old as Sonu"})
    assert t2.status_code == 200
    b2 = t2.json()
    assert b2["verdict"] == "ACCEPT"
    assert b2["active_node_id"] == "goal_extraction"
    assert len(b2["trail"]) == 1
    assert b2["trail"][0]["nodeId"] == "given_extraction"
    assert "Five years ago" in b2["trail"][0]["input"]
    assert "Ten years later" in b2["trail"][0]["input"]
