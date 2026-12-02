"""Qwen for every step (step_llm.py): it can only accept, and only what the numbers and option letters allow.
A fake Qwen stands in; conftest keeps the real one off."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.engine import step_llm

client = TestClient(app)
Q4 = "g10-jemh114-ex-14-1-q4"
NURI = "g10-jemh103-ex-3-3-q2-ii"
REASON = "probability cannot be negative so option (B) cannot be probability"


@pytest.fixture
def qwen(monkeypatch):
    """Qwen on, answering with reply["number"] (the 1-based index it picks); records every call."""
    monkeypatch.setenv("PLAN_LLM", "on")
    reply = {"number": 0, "quote": "", "calls": 0, "pick": None}

    def fake(system, user):
        reply["calls"] += 1
        if reply["pick"] and "Which of these methods" in system:
            return {"number": reply["pick"], "quote": user.split(": ", 1)[1]}
        if callable(reply["number"]):
            return {"number": reply["number"](system), "quote": ""}
        return {"number": reply["number"], "quote": ""}

    monkeypatch.setattr(step_llm, "_ask", fake)
    return reply


def _index_of(text):
    """A fake Qwen that picks the listed answer equal to text."""
    def pick(system):
        for line in system.splitlines():
            head, _, rest = line.partition(". ")
            if head.isdigit() and rest == text:
                return int(head)
        return 0
    return pick


def _start(pid, lines=()):
    sid = client.post("/api/v1/sessions/start", json={"problem_id": pid}).json()["session_id"]
    for line in lines:
        _step(sid, line)
    return sid


def _step(sid, line):
    return client.post(f"/api/v1/sessions/{sid}/step", json={"student_input": line}).json()


@pytest.mark.parametrize("answer,accepted,ok", [
    ("option (B) cannot be probability", "option (B)", True),
    ("option (A) cannot be probability", "option (B)", False),        # another option letter
    ("the answer is 9987.3 kg", "892.26 kg", False),                     # a number that is not in it
    ("three times 5 years back, double after 10", "five years ago 3 times, ten years later twice", True),
    ("four choices", "four options", True),
    ("it is negative", "-1.5 < 0", False),                               # none of its numbers
])
def test_safe_checks_numbers_and_option_letters(answer, accepted, ok):
    assert step_llm.safe(answer, accepted) is ok


def test_qwen_off_changes_nothing():
    sid = _start(Q4)
    assert _step(sid, "there are four choices given")["verdict"] == "GARBAGE"


def test_given_in_other_words_is_accepted(qwen):
    qwen["number"] = _index_of("four options")
    sid = _start(Q4)
    step = _step(sid, "there are four choices given")
    assert step["verdict"] == "ACCEPT" and step["history"][-1]["checked_by"] == "qwen"
    assert step["trail"][-1]["input"] == "there are four choices given"      # the student's words are kept


def test_guided_given_in_other_words_is_accepted(qwen):
    qwen["number"] = 1
    step = _step(_start(NURI), "Nuri's age was three times Sonu's 5 yrs back, and after 10 years it will be double")
    assert step["verdict"] == "ACCEPT" and step["history"][-1]["checked_by"] == "qwen"


def test_qwen_cannot_accept_wrong_numbers(qwen):
    qwen["number"] = 1                                                       # Qwen says yes; the numbers say no
    step = _step(_start(NURI), "Nuri was 4 times Sonu 6 years ago and 3 times after 12 years")
    assert step["verdict"] != "ACCEPT" and step["history"][-1]["checked_by"] == "rules"


def test_a_maths_mistake_never_goes_to_qwen(qwen):
    sid = _start(Q4, ["2/3, -1.5, 15%, 0.7", "which cannot be a probability"])
    client.post(f"/api/v1/sessions/{sid}/method", json={"method_id": "m1_range"})
    calls = qwen["calls"]
    assert _step(sid, "15% = 0.25")["verdict"] == "WRONG_CLAIM" and qwen["calls"] == calls


def test_qwen_picks_the_method_when_jev_finds_none(qwen):
    qwen["pick"] = 1
    check = client.post("/api/v1/jev/classify", json={"problem_id": Q4, "lines": [REASON]}).json()
    assert check["method"]["status"] == "selected" and check["method"]["methodId"] == "m1_range"
    assert check["method"]["by"] == "qwen"


def test_right_option_before_any_working_asks_for_the_reason(qwen):
    qwen["number"] = _index_of("-1.5 cannot be the probability of an event")
    sid = _start(Q4, ["2/3, -1.5, 15%, 0.7", "which cannot be a probability"])
    client.post(f"/api/v1/sessions/{sid}/method", json={"method_id": "m1_range"})
    step = _step(sid, REASON)
    assert step["verdict"] == "WORKING" and step["feedback_message"].startswith("Right: option (B). Now show why.")
    assert step["active_node_id"] == "m1_s1" and not step["completed"]


def test_wrong_option_stays_wrong_even_if_qwen_says_yes(qwen):
    qwen["number"] = _index_of("-1.5 cannot be the probability of an event")
    sid = _start(Q4, ["2/3, -1.5, 15%, 0.7", "which cannot be a probability", ])
    client.post(f"/api/v1/sessions/{sid}/method", json={"method_id": "m1_range"})
    _step(sid, "0 ≤ P(E) ≤ 1")
    step = _step(sid, "option (A) cannot be probability")
    assert step["verdict"] not in step_llm.ACCEPTED and not step["completed"]
