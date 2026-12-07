"""Tests for the Universal Graph-Derived Plan engine (`plan_runner.py`) without `guided.py`."""
from __future__ import annotations

import importlib
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.graph_loader import load_all_graphs, get_graph
from app.schemas.graph import SolutionGraph
from app.engine import llm_verifier, plan_llm
from app.engine.plan_runner import build_plan_spec, run_generic_plan
from app.engine.state_machine import new_session, apply_result
from app.engine.tutor_engine import process_step

client = TestClient(app)


def test_guided_module_is_deleted():
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("app.engine.guided")


def test_build_plan_spec_works_for_all_existing_grade8_and_grade10_graphs():
    graphs = load_all_graphs()
    assert len(graphs) == 44
    for pid, g in graphs.items():
        spec = build_plan_spec(g)
        method_nodes = [n for n in g.nodes if n.type == "method"]
        assert len(spec.methods) == len(method_nodes), f"{pid} method count mismatch"
        if method_nodes:
            assert any(m.steps or m.keywords for m in spec.methods), f"{pid} produced empty plan spec"


def test_grade8_ratio_partial_then_complete_prose_plan_via_api():
    sid = client.post("/api/v1/sessions/start", json={"problem_id": "g08-hegp107-ex001"}).json()["session_id"]
    client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": "3:4 and 72:96"})
    client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": "whether the ratios are proportional"})

    # Partial plan: cross multiply without comparing products yet
    p1 = client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": "cross multiply both fractions"}).json()
    assert p1["verdict"] == "PLAN_FEEDBACK"
    assert p1["choice"]["category"] == "partial"
    assert p1["choice"]["accepted"] is False
    assert p1["method_id"] is None
    assert p1["history"][-1]["is_correct"] is True
    assert (p1["next_prompt"] or "").endswith("?")
    assert "For ratios" not in (p1["next_prompt"] or "")
    assert "=" not in (p1["next_prompt"] or "")
    assert "Ã" not in (p1["next_prompt"] or "") and "Ã" not in (p1["feedback_message"] or "")
    assert p1["plan_steps"] == ["cross multiply both fractions"]

    # Finish plan: compare products -> full plan preserved in plan_steps, method stays unlocked until Step 1 math, neutral start prompt
    p2 = client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": "compare if both products are equal"}).json()
    assert p2["verdict"] == "ACCEPT"
    assert p2["choice"]["accepted"] is True
    assert p2["approach_only"] is True
    assert p2["plan_completed"] is True
    assert p2["method_id"] is None
    assert p2["method_label"] is None
    assert "Method" not in (p2["feedback_message"] or "")
    assert p2["next_prompt"] == "Start writing your first calculation step."
    assert p2["plan_steps"] == ["cross multiply both fractions", "compare if both products are equal"]
    assert [t["nodeId"] for t in p2["trail"]] == ["given_extraction", "goal_extraction"]
    assert p2["history"][-1]["approach_only"] is True

    # Student can start calculating using any valid method (Navigator detects & locks it on Step 1!)
    c1 = client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": "3 * 96 = 288"}).json()
    assert c1["verdict"] == "ACCEPT"
    assert c1["method_id"] == "m5"


def test_grade8_ratio_complete_prose_plan_and_subsequent_math():
    sid = client.post("/api/v1/sessions/start", json={"problem_id": "g08-hegp107-ex001"}).json()["session_id"]
    client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": "3:4 and 72:96"})
    client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": "whether the ratios are proportional"})

    plan = client.post(
        f"/api/v1/sessions/{sid}/step",
        json={"student_input": "firstly i will find hcf then divide with the ratio"},
    ).json()
    assert plan["verdict"] == "ACCEPT"
    assert plan["choice"]["accepted"] is True
    assert plan["plan_completed"] is True
    assert plan["method_id"] is None
    assert "Method" not in (plan["feedback_message"] or "")
    assert plan["next_prompt"] == "Start writing your first calculation step."

    calc = client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": "24"}).json()
    assert calc["verdict"] == "ACCEPT"
    assert calc["method_id"] == "m1"

    # Stuck ("i dont know") after plan completion activates planned method Step 1 ("What is the HCF of 72 and 96?")
    sid2 = client.post("/api/v1/sessions/start", json={"problem_id": "g08-hegp107-ex001"}).json()["session_id"]
    client.post(f"/api/v1/sessions/{sid2}/step", json={"student_input": "3:4 and 72:96"})
    client.post(f"/api/v1/sessions/{sid2}/step", json={"student_input": "whether the ratios are proportional"})
    client.post(
        f"/api/v1/sessions/{sid2}/step",
        json={"student_input": "firstly i will find hcf then divide with the ratio"},
    )
    dk = client.post(f"/api/v1/sessions/{sid2}/step", json={"student_input": "i dont know"}).json()
    assert dk["verdict"] == "DONT_KNOW"
    assert dk["method_id"] == "m1"
    assert "HCF" in (dk["next_prompt"] or "")


def test_grade8_dont_know_nudges_then_reveals_plan():
    sid = client.post("/api/v1/sessions/start", json={"problem_id": "g08-hegp107-ex001"}).json()["session_id"]
    client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": "3:4 and 72:96"})
    client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": "whether the ratios are proportional"})

    d1 = client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": "i dont know"}).json()
    assert d1["verdict"] == "PLAN_FEEDBACK"
    assert d1["choice"]["category"] == "dont_know"
    assert d1["choice"]["accepted"] is False

    d2 = client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": "no idea"}).json()
    assert d2["verdict"] == "ACCEPT"
    assert d2["choice"]["category"] == "dont_know"
    assert d2["choice"]["accepted"] is True
    assert d2["method_id"] == "m1"


def test_grade10_nonguided_circles_supports_prose_plan():
    sid = client.post("/api/v1/sessions/start", json={"problem_id": "g10-jemh110-ex-10-2-q6"}).json()["session_id"]
    client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": "OQ = 5 cm, PQ = 4 cm"})
    client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": "radius of the circle"})

    spec = build_plan_spec(get_graph("g10-jemh110-ex-10-2-q6"))
    assert len(spec.methods) >= 2

    res = client.post(
        f"/api/v1/sessions/{sid}/step",
        json={"student_input": "use pythagoras theorem to subtract square of tangent from hypotenuse"},
    ).json()
    assert res["verdict"] in ("PLAN_FEEDBACK", "ACCEPT")
    assert res["choice"] is not None


def test_future_synthetic_graph_supports_plan_without_choice_node():
    raw_graph = {
        "graph_meta": {
            "graph_id": "future-rect-area",
            "problem_uuid": "g08-future-rect-01",
            "problem_text": "Find the area of a rectangle of length 12 cm and breadth 5 cm.",
            "navigation_label": "Rectangle Area",
            "problem_context": {"grade": 8, "chapter": "Mensuration"},
        },
        "start_node": "start",
        "conclusion_node": "conclusion",
        "nodes": [
            {"id": "start", "type": "start", "label": "Start", "prompt": "Solve", "accept": []},
            {
                "id": "m1_formula",
                "type": "method",
                "label": "Method 1: Area Formula",
                "description": "Multiply length and breadth using area formula",
                "accept": ["formula", "multiply length breadth"],
            },
            {
                "id": "m1_s1",
                "type": "step",
                "label": "Apply area = length * breadth",
                "description": "Write the product of length and breadth",
                "prompt": "Compute 12 * 5",
                "accept": ["12 * 5 = 60", "60"],
                "hints": ["Multiply the length by the breadth."],
            },
            {
                "id": "m1_s2",
                "type": "step",
                "label": "Include square cm unit",
                "description": "Attach cm^2 unit to the numeric area",
                "prompt": "State the area with unit",
                "accept": ["60 cm^2", "60 sq cm"],
                "hints": ["Remember to write square centimetres."],
            },
            {"id": "conclusion", "type": "conclusion", "label": "Conclusion", "prompt": "Final answer?", "accept": ["60 cm^2"]},
        ],
        "edges": [
            {"from": "start", "to": "m1_formula"},
            {"from": "m1_formula", "to": "m1_s1"},
            {"from": "m1_s1", "to": "m1_s2"},
            {"from": "m1_s2", "to": "conclusion"},
        ],
    }
    graph = SolutionGraph.model_validate(raw_graph)
    spec = build_plan_spec(graph)
    assert len(spec.methods) == 1 and len(spec.methods[0].steps) == 2

    session = new_session(graph)
    partial = run_generic_plan("multiply length and breadth", session, graph, lambda: process_step("multiply length and breadth", session, graph))
    assert partial is not None and partial[0].verdict == "PLAN_FEEDBACK"

    complete = run_generic_plan("attach square unit to the area", session, graph, lambda: process_step("attach square unit to the area", session, graph))
    assert complete is not None and complete[0].verdict == "ACCEPT" and complete[3]["accepted"] is True
    assert session.planned_method_id == "m1" and session.method_id is None and session.plan_completed is True


def test_generic_plan_llm_judge_respects_plan_llm_off(monkeypatch):
    monkeypatch.setenv("PLAN_LLM", "off")
    monkeypatch.setattr(plan_llm, "_post", lambda *a, **k: pytest.fail("Ollama must not be called when PLAN_LLM=off"))
    assert plan_llm.judge_generic_plan("Find x", "solve for x", [{"method_id": "m1", "label": "M1", "steps": []}]) is None


def test_deterministic_plan_skips_llm_fallback_and_offtopic_triggers_fallback(monkeypatch):
    g = get_graph("g08-hegp107-ex001")
    session = new_session(g)
    session.trail.append({"input": "3:4 and 72:96", "nodeId": "given_extraction"})
    session.trail.append({"input": "whether proportional", "nodeId": "goal_extraction"})

    calls = {"qwen": 0, "ollama": 0}

    def fail_qwen(*a, **k):
        calls["qwen"] += 1
        pytest.fail("OpenRouter LLM fallback must not run when Python already matched the plan")

    def fail_ollama(*a, **k):
        calls["ollama"] += 1
        pytest.fail("Ollama fallback must not run when Python already matched the plan")

    monkeypatch.setenv("PLAN_LLM", "on")
    monkeypatch.setattr(llm_verifier, "judge_generic_plan_with_qwen", fail_qwen)
    monkeypatch.setattr(plan_llm, "judge_generic_plan", fail_ollama)

    # Clear deterministic complete plan -> must NOT call any LLM
    ok = run_generic_plan(
        "firstly i will cross mulitply both the ratios then i will compare both the products",
        session,
        g,
        lambda: process_step("firstly i will cross mulitply both the ratios then i will compare both the products", session, g),
    )
    assert ok is not None and ok[0].verdict == "ACCEPT" and calls == {"qwen": 0, "ollama": 0}

    # Now verify creative paraphrase where Python fails (method=None) DOES invoke Tier-2 LLM fallback
    session2 = new_session(g)
    session2.trail.append({"input": "3:4 and 72:96", "nodeId": "given_extraction"})
    session2.trail.append({"input": "whether proportional", "nodeId": "goal_extraction"})
    # Partial first step via Python
    part = run_generic_plan("cross multiply both fractions", session2, g, lambda: process_step("cross multiply both fractions", session2, g))
    assert part is not None and part[0].verdict == "PLAN_FEEDBACK" and calls == {"qwen": 0, "ollama": 0}

    # Second turn uses phrasing with zero matching keywords -> LLM fallback rescues it
    monkeypatch.setattr(
        llm_verifier,
        "judge_generic_plan_with_qwen",
        lambda *a, **k: {
            "category": "complete",
            "method_id": "m5",
            "steps_mentioned": ["m5_s4"],
            "missing_step_id": None,
            "feedback": "",
        },
    )
    rescued = run_generic_plan(
        "see whether those two values match each other",
        session2,
        g,
        lambda: process_step("see whether those two values match each other", session2, g),
    )
    assert rescued is not None and rescued[0].verdict == "ACCEPT" and session2.planned_method_id == "m5" and session2.method_id is None


def test_n_clause_multi_step_walking_and_partial_prefix_banking():
    # 1. All 4 steps + opening method setup across 'and' / 'then' / 'so' on Mother-Daughter Age graph
    sid = client.post("/api/v1/sessions/start", json={"problem_id": "g08-hegp206-age-q7"}).json()["session_id"]
    client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": "mother is 5 times daughter's age, after 6 years mother is 3 times daughter's age"})
    client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": "present age of daughter"})

    full = client.post(
        f"/api/v1/sessions/{sid}/step",
        json={
            "student_input": (
                "let daughter be x and mother = 5x and x + 6 and 5x + 6 "
                "then 5x + 6 = 3(x + 6) then 5x + 6 = 3x + 18 then 2x = 12 and x = 6 so daughter is 6"
            )
        },
    ).json()
    assert full["verdict"] == "MULTI_STEP_ACCEPT"
    assert full["completed"] is True
    assert full["method_id"] == "m1"
    assert len(full["trail"]) >= 6  # given, goal, plus m1_step1..m1_step4..conclusion
    assert full["history"][-1]["trail_count"] >= 4

    # 2. Valid prefix + typo/false claim on later clause banks valid prefix and cuts only the broken clause
    sid2 = client.post("/api/v1/sessions/start", json={"problem_id": "g08-hegp107-ex001"}).json()["session_id"]
    client.post(f"/api/v1/sessions/{sid2}/step", json={"student_input": "3:4 and 72:96"})
    client.post(f"/api/v1/sessions/{sid2}/step", json={"student_input": "whether ratios are proportional"})

    partial_err = client.post(
        f"/api/v1/sessions/{sid2}/step",
        json={"student_input": "24 then 72/24 = 5"},
    ).json()
    assert partial_err["verdict"] == "WRONG_CLAIM"
    assert partial_err["history"][-1]["trail_count"] == 1
    assert partial_err["history"][-1]["failed_clause"] == "72/24 = 5"
    assert [t["nodeId"] for t in partial_err["trail"]] == ["given_extraction", "goal_extraction", "m1_s1"]
