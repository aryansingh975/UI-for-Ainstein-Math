"""Draft graphs from the solver library, and check graph answers against it (`backend/tools/draft_graph.py`).

`tools/algebra_steps.py` (a copy of algebra_steps (1).py) holds step-by-step solvers for NCERT questions, each
with its answer, and each proving its own answer. This tool does not run inside the app; it helps build graphs.

    # list the solver's questions for a chapter
    python tools/draft_graph.py list algebra-play

    # write a DRAFT graph.json for one question (steps and answer from the solver)
    python tools/draft_graph.py draft "P2 6.6-2" g08-hegp206-reverse-sum-q2 ../database/class8_NCERT/chapter-11/algebra-play

    # compare every graph's final answer with the solver (graphs say which question they are with "solver_key")
    python tools/draft_graph.py audit ../database/class8_NCERT/chapter-11/algebra-play

A draft still needs the hand-written parts: the book's exact wording, given / goal, the plan ideas,
misconceptions, hints that don't give answers away, and the checker fields (identity_step, pair_form, ...).
It is marked "draft": true in graph_meta until that is done.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import algebra_steps as A  # noqa: E402


def _key(entry) -> str:
    m = re.match(r"\[([^\]]+)\]", entry["question"])
    return m.group(1) if m else ""


def registry() -> dict:
    return {_key(e): e for e in A.ALG_REGISTRY}


def solve(entry):
    """The solver's steps for one question: a list of (description, evidence)."""
    return entry["func"](*entry["args"], **entry["kwargs"])


def _numbers(text: str) -> set:
    return set(re.findall(r"\d+(?:\.\d+)?", str(text)))


def cmd_list(topic: str) -> None:
    for k, e in registry().items():
        if e["topic"] == topic:
            print(f"{k:12} {', '.join(e['tags']):38} {e['question'][len(k) + 3:][:90]}")


def cmd_draft(key: str, uuid: str, folder: str) -> None:
    e = registry()[key]
    question = e["question"][len(key) + 3:]
    steps = [(d, ev) for d, ev in solve(e) if not str(d).lower().startswith(("checked", "brute-force"))]
    nodes = [
        {"id": "start", "type": "start", "label": "Problem Statement", "description": question,
         "prompt": "Read the problem. Answer each question to solve it step by step.", "accept": [],
         "hints": ["Answer the question shown above the box."]},
        {"id": "given_extraction", "type": "extraction", "label": "What Is Given", "description": "TODO",
         "prompt": "What is given in the question?", "accept": ["TODO"], "hints": ["TODO", "TODO", "TODO"], "optional": False},
        {"id": "goal_extraction", "type": "extraction", "label": "What We Need to Find", "description": "TODO",
         "prompt": "What do we need to find?", "accept": ["TODO"], "hints": ["TODO", "TODO", "TODO"], "optional": False},
        {"id": "method_choice", "type": "choice", "label": "Describe the Plan", "description": "TODO",
         "prompt": "Describe your plan: TODO", "accept": [], "hints": [], "concepts_required": [], "path_signals": {},
         "default_path": "method1", "misconceptions": [], "concept_hints": [], "partial_prefix": "Good, {found} is right.",
         "max_hints": 4, "reveal": "TODO", "solve_freely": True},
        {"id": "method1", "type": "method", "label": "Path A: TODO", "description": "TODO", "prompt": "TODO", "accept": [], "hints": [],
         "jev_description": " ; ".join(f"{d}: {ev}" for d, ev in steps)},
    ]
    ids = []
    for i, (d, ev) in enumerate(steps, start=1):
        nid = f"m1_s{i}"
        ids.append(nid)
        nodes.append({"id": nid, "type": "step", "label": str(d)[:60], "description": f"{d}: {ev}",
                      "prompt": "TODO (a question that does not give the answer away)", "accept": [str(ev)],
                      "hints": ["TODO", "TODO", str(ev)]})
    nodes.append({"id": "conclusion", "type": "conclusion", "label": "Final Answer", "description": e["answer"],
                  "prompt": "TODO", "accept": [e["answer"]], "hints": ["TODO", "TODO", e["answer"]]})
    chain = ["start", "given_extraction", "goal_extraction", "method_choice", "method1", *ids, "conclusion"]
    edges = [{"from": a, "to": b, "label": next(n["label"] for n in nodes if n["id"] == b)} for a, b in zip(chain, chain[1:])]
    graph = {
        "graph_meta": {
            "graph_id": f"sg-{uuid}", "problem_uuid": uuid, "problem_text": question, "solver_key": key, "draft": True,
            "equation": None, "variable": "x", "use_jev": True, "guided": True, "llm_tutor": True, "sympy_can_finish": False,
            "graph_type": "directed_acyclic_graph", "version": "2.0.0",
            "description": f"DRAFT from tools/algebra_steps.py ({key}). Answer: {e['answer']}",
            "problem_context": {"topic": e["topic"], "grade": e["grade"], "tags": list(e["tags"])},
            "navigation_label": question[:50], "total_methods": 1, "total_nodes": len(nodes), "total_edges": len(edges),
        },
        "start_node": "start", "conclusion_node": "conclusion", "nodes": nodes, "edges": edges,
    }
    out = Path(folder) / uuid / "graph.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        sys.exit(f"{out} already exists: not overwritten")
    out.write_text(json.dumps(graph, ensure_ascii=False, indent=2) + "\n")
    print(f"draft written: {out} ({len(ids)} steps; answer: {e['answer']})")


def cmd_audit(folder: str) -> int:
    reg, bad = registry(), 0
    for path in sorted(Path(folder).glob("*/graph.json")):
        g = json.loads(path.read_text())
        meta = g.get("graph_meta") or {}
        key = meta.get("solver_key")
        if not key:
            print(f"?    {path.parent.name:28} no solver_key")
            continue
        concl = next((n for n in g["nodes"] if n.get("type") == "conclusion"), {})
        ours = _numbers(concl.get("description", ""))
        answer = reg[key]["answer"]
        part = meta.get("solver_part")            # a graph for one part of a multi-part question: '(ii)'
        if part and part in answer:
            answer = re.split(r"\((?:i{1,3}|iv|v)\)", answer.split(part, 1)[1])[0]
        theirs = _numbers(re.sub(r"\([^)]*\)", "", answer))   # bracketed notes are not the answer
        ok = theirs <= ours
        bad += not ok
        print(f"{'OK ' if ok else 'BAD'}  {path.parent.name:28} {key:10} ours: {concl.get('description', '')[:60]!r}  solver: {reg[key]['answer'][:60]!r}")
    return bad


if __name__ == "__main__":
    cmd, *rest = sys.argv[1:] or ["help"]
    if cmd == "list":
        cmd_list(*rest)
    elif cmd == "draft":
        cmd_draft(*rest)
    elif cmd == "audit":
        sys.exit(1 if cmd_audit(*rest) else 0)
    else:
        print(__doc__)
