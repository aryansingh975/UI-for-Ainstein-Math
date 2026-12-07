"""Universal Plan Builder & Runner (`backend/app/engine/plan_runner.py`).

Supports two modes without depending on `guided.py`:
1. Explicit `choice` nodes (`concepts_required`, `plan_questions`): delegates to
   `concept_choice.evaluate_plan()` and Chapter 3 `plan_questions`.
2. Graph-derived Universal Plan (`build_plan_spec(graph)`): pure-Python builder that
   extracts candidate methods and ordered step concepts directly from ANY `graph.json`
   (all 44 existing Grade 8 & Grade 10 graphs plus any future graph) and evaluates
   prose plans progressively via normalized keyword/step overlap + optional `plan_llm`,
   while letting direct math calculations bypass straight into solving.
"""
from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field

from app.engine import linear_pair, llm_verifier, plan_llm
from app.engine.concept_choice import (
    ChoiceOutcome,
    PlanProgress,
    _DONT_KNOW,
    _without_unknowns,
    evaluate_plan,
    normalise_generic,
)
from app.engine.matcher import matches_accept_any
from app.engine.state_machine import (
    Session,
    first_step_of,
    has_completed_required_extraction,
    method_chain,
    method_of,
)
from app.engine.step_checks import (
    asks_for_help,
    classify_jev,
    glossary_help,
    glossary,
    help_terms,
    llm_tutor_enabled,
    nodes_map,
    next_of,
    question_after,
    start_parts,
    part_answered,
    parts_list,
    term_help,
    with_pi,
    has_token,
)
from app.schemas.graph import Node, SolutionGraph


# ============================================================================
# 1. Pure-Python Graph-Derived Plan Spec (`build_plan_spec`)
# ============================================================================

_PLAN_STOPWORDS = frozenset({
    "the", "and", "for", "with", "that", "this", "from", "into", "both", "each",
    "terms", "term", "step", "method", "find", "compute", "calculate", "determine",
    "write", "check", "state", "using", "then", "give", "given", "show", "how",
    "what", "which", "whether", "are", "was", "were", "will", "value", "values",
    "number", "numbers", "problem", "answer", "result", "final", "their", "its",
    "our", "your", "form", "set", "make", "take", "get", "use",
})


class PlanStepSpec(BaseModel):
    """One conceptual step inside a method, derived automatically from a DAG step node."""

    id: str
    label: str
    description: str = ""
    prompt: str = ""
    hint: str = ""
    keywords: List[str] = Field(default_factory=list)


class PlanMethodSpec(BaseModel):
    """One solving method inside a graph, derived automatically from `method` + `step` nodes."""

    method_node_id: str
    method_id: str
    label: str
    description: str = ""
    accept: List[str] = Field(default_factory=list)
    keywords: List[str] = Field(default_factory=list)
    steps: List[PlanStepSpec] = Field(default_factory=list)


class PlanSpec(BaseModel):
    """Complete plan specification automatically extracted from any `SolutionGraph`."""

    methods: List[PlanMethodSpec] = Field(default_factory=list)
    vocab: List[str] = Field(default_factory=list)


def _extract_keywords(*texts: str) -> List[str]:
    joined = " ".join(t for t in texts if t)
    norm = normalise_generic(joined)
    words = re.findall(r"[a-z]{3,}", norm)
    out: List[str] = []
    for w in words:
        if w not in _PLAN_STOPWORDS and w not in out:
            out.append(w)
    return out


def _is_conceptual_text(text: str) -> bool:
    """Return True when `text` is a conceptual prompt/hint rather than an arithmetic breakdown."""
    if not text or "=" in text:
        return False
    if re.search(r"\d\s*[×*÷/+\-]\s*\d", text):
        return False
    if len(re.findall(r"\d+", text)) > 2:
        return False
    return True


def _conceptual_plan_hint(node: Node, method_hint: str = "") -> str:
    """Pick a conceptual plan-stage nudge for `node` without leaking arithmetic step breakdowns."""
    for h in (node.hints or []):
        if _is_conceptual_text(h):
            return h
    if node.prompt and _is_conceptual_text(node.prompt):
        return node.prompt
    if method_hint and _is_conceptual_text(method_hint):
        return method_hint
    clean_lbl = re.sub(r"[\d.×÷*/+=()]+", " ", node.label or "")
    clean_lbl = re.sub(r"\s+", " ", clean_lbl).strip(" :,-")
    words = clean_lbl.split()
    while words and words[-1].lower() in {"by", "of", "with", "to", "for", "and", "or", "in", "on", "from"}:
        words.pop()
    clean_lbl = " ".join(words)
    if len(clean_lbl) >= 10 and len(words) >= 2:
        return f"What will you do next in your plan (e.g., how will you {clean_lbl.lower()})?"
    return "Once you do that, what will you do next to get the final answer?"


def _next_plan_question(
    method: PlanMethodSpec,
    found_ids: List[str],
    missing_ids: List[str],
    *,
    is_nudge: bool = False,
) -> str:
    """Build a Socratic question asking for the rest of the student's plan."""
    if not is_nudge:
        return "Once you do that, what will you do next to get the final answer?"

    step_by_id = {s.id: s for s in method.steps}
    # Prefer the first missing step whose label isn't a raw arithmetic computation (unless none exist)
    candidates = [step_by_id[sid] for sid in missing_ids if sid in step_by_id]
    conceptual = next((s for s in candidates if _is_conceptual_text(s.label)), None)
    target = conceptual or (candidates[-1] if candidates else None)
    if target is None:
        return "After that step, what will you calculate or compare next to solve the problem?"

    clean_lbl = re.sub(r"[\d.×÷*/+=()]+", " ", target.label or "")
    clean_lbl = re.sub(r"\s+", " ", clean_lbl).strip(" :,-")
    words = clean_lbl.split()
    while words and words[-1].lower() in {"by", "of", "with", "to", "for", "and", "or", "in", "on", "from"}:
        words.pop()
    clean_lbl = " ".join(words)
    if len(clean_lbl) >= 10 and len(words) >= 2:
        return f"What will you do next in your plan (for example, how will you {clean_lbl.lower()})?"
    return "After that step, what will you calculate or compare next to solve the problem?"


def build_plan_spec(graph: SolutionGraph) -> PlanSpec:
    """Pure-Python builder: derive a `PlanSpec` directly from `graph.nodes` and `graph.edges`."""
    nodes = nodes_map(graph)
    methods_spec: List[PlanMethodSpec] = []
    vocab_words: set[str] = set()

    for txt in (
        getattr(graph.graph_meta, "problem_text", ""),
        getattr(graph.graph_meta, "description", "") or "",
    ):
        vocab_words.update(re.findall(r"[a-z]{4,}", (txt or "").lower()))

    method_nodes = [n for n in graph.nodes if n.type == "method"]
    for mn in method_nodes:
        mid = method_of(mn.id) or mn.id
        chain_ids = method_chain(mn.id, graph)
        step_specs: List[PlanStepSpec] = []

        clean_label = re.sub(r"^Method\s+\d+\s*:\s*", "", mn.label or mn.id, flags=re.I).strip()
        vocab_words.update(re.findall(r"[a-z]{4,}", f"{clean_label} {mn.description or ''}".lower()))
        method_hint = next((h for h in (mn.hints or []) if _is_conceptual_text(h)), "")

        for nid in chain_ids:
            node = nodes.get(nid)
            if not node or node.type != "step":
                continue
            hint = _conceptual_plan_hint(node, method_hint=method_hint)
            vocab_words.update(re.findall(r"[a-z]{4,}", f"{node.label or ''} {node.description or ''}".lower()))
            non_numeric_accepts = [
                a for a in (node.accept or [])
                if re.search(r"[a-z]{3,}", a.lower()) and not re.search(r"\d", a)
            ]
            kws = _extract_keywords(node.label or "") or _extract_keywords(node.description or "", " ".join(non_numeric_accepts))
            if not kws:
                continue
            step_specs.append(
                PlanStepSpec(
                    id=node.id,
                    label=node.label or node.id,
                    description=node.description or "",
                    prompt=node.prompt or "",
                    hint=hint,
                    keywords=kws,
                )
            )

        m_kws = _extract_keywords(clean_label, mn.description or "", " ".join(mn.accept or []))
        methods_spec.append(
            PlanMethodSpec(
                method_node_id=mn.id,
                method_id=mid,
                label=mn.label or mn.id,
                description=mn.description or "",
                accept=list(mn.accept or []),
                keywords=m_kws,
                steps=step_specs,
            )
        )

    return PlanSpec(methods=methods_spec, vocab=sorted(vocab_words))


# ============================================================================
# 2. Explicit `choice.concepts_required` & `plan_questions` Runners
# ============================================================================

def run_explicit_plan(
    raw: str,
    parsed,
    current: Node,
    session: Session,
    graph: SolutionGraph,
    jev: Optional[dict],
):
    """Evaluate a turn at an explicit `choice` node that defines `concepts_required`."""
    from app.engine.tutor_engine import StepResult

    nodes = nodes_map(graph)
    methods = [m for m in next_of(current.id, graph) if m in nodes and nodes[m].type == "method"]
    explaining = bool((session.plan_progress or {}).get("explain"))
    out = evaluate_plan(
        raw,
        current,
        jev,
        session.scaffold_index,
        session.fail_streak,
        methods[0] if methods else None,
        None if explaining else plan_llm.check_plan(raw, current),
        session.plan_progress,
        plan_llm.says if llm_tutor_enabled(graph) else None,
    )
    session.scaffold_index = out.scaffold_index
    session.plan_progress = out.progress
    session.current_node_id = current.id
    if not out.accepted:
        if out.scaffold_index is None and out.category != "explain":
            session.fail_streak += 1
        hint = out.concept_hint["question"] if out.concept_hint else None
        return StepResult(verdict="PLAN_FEEDBACK", parsed=parsed, node_id=current.id), hint, None, out.model_dump()
    if parts_list(graph):
        session.fail_streak = 0
        session.scaffold_index = None
        session.plan_progress = None
        session.plan_completed = True
        start_parts(session, graph)
        return StepResult(verdict="ACCEPT", parsed=parsed, node_id=current.id, approach_only=True), None, None, out.model_dump()
    path = out.path if out.path in methods else methods[0]
    out.path = path
    session.fail_streak = 0
    session.scaffold_index = None
    session.plan_progress = None
    session.plan_completed = True
    session.method_id = method_of(path)
    session.free_solving = bool(current.solve_freely)
    session.current_node_id = current.id if session.free_solving else question_after(path, graph)
    return StepResult(verdict="ACCEPT", parsed=parsed, node_id=path, method_id=method_of(path), approach_only=True), None, None, out.model_dump()


def run_plan_questions(raw: str, answer: str, parsed, node: Node, session: Session, graph: SolutionGraph):
    """Handle Chapter 3 pair `plan_questions` question-by-question ladder after 'I don't know'."""
    from app.engine.step_checks import make_note
    from app.engine.tutor_engine import StepResult

    qs = node.plan_questions
    progress = session.plan_progress or {}
    if session.plan_q is None:
        if progress.get("found") or progress.get("given") or not asks_for_help(raw) or help_terms(raw, graph):
            return None
        session.plan_q, session.plan_q_fails = 0, 0
        session.prompt_override = qs[0]["question"]
        claim = {"kind": "help", "terms": [], "definitions": ["Let's work it out together, one question at a time."]}
        return StepResult(verdict="DONT_KNOW", parsed=parsed, node_id=node.id, claim=claim), qs[0]["question"], None, None
    q = qs[session.plan_q]
    form = next(n for n in nodes_map(graph).values() if getattr(n, "pair_form", None))
    spec = form.pair_form
    found = linear_pair.labels(raw, spec)
    if found:
        session.letters = found
    have = session.factored.get(form.id, [])
    step = linear_pair.step("pair_form", answer, spec, have, session.letters)
    if step and not step.get("wrong"):
        have = session.factored[form.id] = step.get("have", have)

    def ask_again(verdict: str, message: Optional[str]):
        session.plan_q_fails += 1
        hints = [linear_pair.relabel_for(h, session.letters) for h in q.get("hints", [])]
        hint = hints[min(session.plan_q_fails, len(hints)) - 1] if hints else q["question"]
        session.prompt_override = q["question"]
        if verdict == "DONT_KNOW":
            terms = help_terms(raw, graph)
            claim = {
                "kind": "help",
                "terms": [t["term"] for t in terms],
                "definitions": [term_help(t, session) for t in terms] or ["Here is a hint."],
            }
        else:
            claim = {"kind": "value", "isTrue": False, "text": raw, "message": message} if message else None
            verdict = "WRONG_CLAIM" if message else "WRONG_ANSWER"
        return StepResult(verdict=verdict, parsed=parsed, node_id=node.id, claim=claim), hint, None, None

    if step and step.get("done"):
        ok, session.plan_q = True, len(qs) - 1
    elif asks_for_help(raw):
        return ask_again("DONT_KNOW", None)
    elif step and step.get("wrong") and step.get("relation") == q.get("index") and q.get("check") == "equation":
        nxt = linear_pair.relabel_for(spec["relation_next"][q["index"]], session.letters)
        session.prompt_override = nxt
        return make_note("WORKING", f"Right: that is the relationship. {nxt}", parsed, node.id)
    elif step and step.get("wrong"):
        return ask_again("WRONG", step["message"])
    else:
        low = answer.lower().replace("−", "-").replace("–", "-")
        groups = q.get("keywords", [])
        by_words = bool(groups) and all(any(has_token(low, a) for a in g.lower().split("|")) for g in groups)
        check = q.get("check", "keywords")
        if check == "equation":
            ok = str(q["index"]) in have
        elif check == "past":
            ok = linear_pair.past_ages(answer, spec, session.letters) or by_words
        else:
            ok = by_words or bool(found)
        if not ok:
            return ask_again("WRONG", linear_pair.relabel_for(q["wrong"], session.letters) if q.get("wrong") else None)
    session.plan_q_fails = 0
    if session.plan_q + 1 < len(qs):
        session.plan_q += 1
        nxt = linear_pair.relabel_for(qs[session.plan_q]["question"], session.letters)
        session.prompt_override = nxt
        return make_note("WORKING", f"Right. {nxt}", parsed, node.id)
    session.plan_q = None
    session.plan_progress = None
    session.plan_completed = True
    session.trail.append({"input": raw, "nodeId": node.id})
    start_parts(session, graph)
    session.prompt_override = None
    if set(map(str, range(len(spec["equations"])))) <= set(have):
        part_answered(raw, parsed, form, session, graph)
    return make_note("WORKING", "Right: you have both equations. Now solve them.", parsed, node.id)


# ============================================================================
# 3. Universal Graph-Derived Plan Runner (All Grade 8/10 & Future Problems)
# ============================================================================

def _kw_match(norm_text: str, kw: str) -> bool:
    if re.search(rf"(?<![a-z]){re.escape(kw)}", norm_text):
        return True
    if len(kw) >= 6:
        stem = kw[:5]
        return re.search(rf"(?<![a-z]){re.escape(stem)}", norm_text) is not None
    return False


def _step_matched(norm_text: str, step: PlanStepSpec) -> bool:
    if not step.keywords:
        return False
    hits = sum(1 for kw in step.keywords if _kw_match(norm_text, kw))
    needed = 1 if len(step.keywords) == 1 else 2
    return hits >= needed


def _method_phrase_hits(norm_text: str, raw_low: str, m: PlanMethodSpec) -> int:
    hits = 0
    matched_tokens: set[str] = set()
    for acc in m.accept:
        a = acc.lower().strip()
        if len(a) >= 3 and (a in raw_low or a in norm_text) and a not in matched_tokens:
            matched_tokens.add(a)
            hits += 10 if " " in a else 3
    for kw in m.keywords:
        if kw not in matched_tokens and _kw_match(norm_text, kw):
            matched_tokens.add(kw)
            hits += 2
    return hits


def _has_math_calculation(raw: str, parsed) -> bool:
    """True when the student entered actual math/calculations rather than a high-level prose plan."""
    if parsed.numbers or parsed.ratios or parsed.fractions or parsed.claims:
        return True
    if "=" in raw or any(op in raw for op in ("+", "×", "÷", "^", "²", "³")):
        return True
    return False


def _choose_method_and_steps(
    norm_text: str,
    raw: str,
    spec: PlanSpec,
    prog: PlanProgress,
    jev: Optional[dict],
) -> Tuple[Optional[PlanMethodSpec], List[str], List[str]]:
    """Score every method in `PlanSpec` and pick the best matching `(method, found_ids, missing_ids)`."""
    raw_low = raw.lower()
    jev_mid = None
    if jev and jev.get("status") == "selected":
        jev_mid = method_of(jev.get("methodId")) or jev.get("methodId")

    best_m: Optional[PlanMethodSpec] = None
    best_score = -1
    best_found: List[str] = []

    for m in spec.methods:
        matched_steps = [s.id for s in m.steps if _step_matched(norm_text, s)]
        unique_kws = {
            kw
            for s in m.steps
            if s.id in matched_steps
            for kw in s.keywords
            if _kw_match(norm_text, kw)
        }
        m_hits = _method_phrase_hits(norm_text, raw_low, m)
        if not matched_steps and m_hits == 0:
            continue
        score = len(unique_kws) * 3 + min(len(matched_steps), 2) + m_hits * 2
        if prog.path and m.method_node_id == prog.path:
            score += 4
        if jev_mid and m.method_id == jev_mid:
            score += 2
        if score > best_score:
            best_score = score
            best_m = m
            best_found = matched_steps

    if best_m is None:
        return None, [], []
    order = [s.id for s in best_m.steps]
    found = [sid for sid in order if sid in best_found or sid in prog.found]
    missing = [sid for sid in order if sid not in found]
    return best_m, found, missing


def _is_deterministic_plan_complete(
    norm_text: str,
    raw: str,
    method: Optional[PlanMethodSpec],
    found: List[str],
    missing: List[str],
) -> bool:
    """Return True when deterministic keyword/step overlap already confirms a complete plan."""
    if method is None:
        return False
    if not missing:
        return True
    method_hit = _method_phrase_hits(norm_text, raw.lower(), method) >= 2
    step_by_id = {s.id: s for s in method.steps}
    remaining_touched = all(
        any(_kw_match(norm_text, kw) for kw in step_by_id[sid].keywords)
        for sid in missing
    )
    return len(found) >= 2 and (remaining_touched or (len(missing) <= 1 and method_hit))


def _fallback_llm_plan_judge(
    graph: SolutionGraph,
    session: Session,
    raw: str,
    claimed: str,
    spec: PlanSpec,
    prog: PlanProgress,
    active_method: Optional[PlanMethodSpec],
) -> Optional[Dict[str, Any]]:
    """Tier-2 LLM fallback: OpenRouter Qwen first, or local Ollama when no OpenRouter key is configured."""
    methods_payload = [
        {
            "method_id": m.method_id,
            "label": m.label,
            "steps": [{"id": s.id, "label": s.label} for s in m.steps],
        }
        for m in spec.methods
    ]
    problem_text = graph.graph_meta.problem_text
    student_text = claimed or raw
    verdict = llm_verifier.judge_generic_plan_with_qwen(
        problem_text,
        student_text,
        methods_payload,
        prior_plan_steps=list(getattr(session, "plan_steps", []) or []),
        already_found_ids=list(prog.found),
        current_method_id=active_method.method_id if active_method else None,
    )
    if verdict is not None:
        return verdict
    if plan_llm.enabled() and not llm_verifier.get_openrouter_api_key():
        return plan_llm.judge_generic_plan(problem_text, student_text, methods_payload)
    return None


def run_generic_plan(
    raw: str,
    session: Session,
    graph: SolutionGraph,
    direct_step_fn: Callable[[], Any],
) -> Optional[Tuple[Any, Optional[str], Optional[dict], Optional[dict]]]:
    """Evaluate a pre-method turn using the graph-derived `PlanSpec` unless math directly solves a step.

    Returns `None` when normal `tutor_engine.process_step` should handle the turn (e.g. direct math
    calculation, off-topic garbage before any plan started, or conclusion claim).
    """
    from app.engine.tutor_engine import StepResult, parse_step

    if session.completed or session.method_id or session.plan_completed:
        return None
    if session.current_node_id in ("given_extraction", "goal_extraction"):
        return None
    if not has_completed_required_extraction(session, graph):
        return None

    spec = build_plan_spec(graph)
    if not spec.methods:
        return None

    parsed = parse_step(raw)

    # 1. Direct math calculation / explicit equation bypasses the Plan stage seamlessly
    if _has_math_calculation(raw, parsed):
        return None

    # 2. Optional extraction turns still waiting before planning go straight to tutor_engine
    if session.current_node_id is None and not any(t.get("nodeId") == "goal_extraction" for t in session.trail):
        direct = direct_step_fn()
        if direct.node_id in ("given_extraction", "goal_extraction"):
            return None

    # 2. Single-keyword / short direct method choice (e.g. "cross multiply", "simplification")
    #    continues to work cleanly through tutor_engine's method waterfall when no partial plan exists
    if not session.plan_progress and len(parsed.words) <= 2 and not asks_for_help(raw):
        return None

    prog = PlanProgress.model_validate(session.plan_progress or {})
    is_help = asks_for_help(raw) or any(p in raw.lower() for p in _DONT_KNOW)

    if is_help:
        target_m = next((m for m in spec.methods if m.method_node_id == prog.path), spec.methods[0])
        if session.fail_streak >= 1 or prog.found:
            summary = target_m.description or " -> ".join(s.label for s in target_m.steps)
            first_nid = first_step_of(target_m.method_node_id, graph)
            session.plan_completed = True
            session.plan_progress = None
            session.fail_streak = 0
            session.method_id = target_m.method_id
            session.current_node_id = first_nid
            clean_m_label = re.sub(r"^Method\s+\d+\s*:\s*", "", target_m.label or "", flags=re.I).strip()
            outcome = ChoiceOutcome(
                category="dont_know",
                concepts_found=list(prog.found),
                concepts_missing=[],
                concept_ideas={s.id: s.label for s in target_m.steps},
                path=target_m.method_node_id,
                message=f"Here is a solid plan: {summary}. Let's start with Step 1!",
                accepted=True,
            )
            revealed_plan = summary or clean_m_label
            if revealed_plan and revealed_plan not in session.plan_steps:
                session.plan_steps.append(revealed_plan)
            return (
                StepResult(verdict="ACCEPT", parsed=parsed, node_id=first_nid, method_id=target_m.method_id, approach_only=True),
                None,
                None,
                outcome.model_dump(),
            )
        session.fail_streak += 1
        hint_q = _next_plan_question(
            target_m,
            list(prog.found),
            [s.id for s in target_m.steps if s.id not in prog.found],
            is_nudge=True,
        )
        prog.path = target_m.method_node_id
        session.plan_progress = prog.model_dump()
        outcome = ChoiceOutcome(
            category="dont_know",
            concepts_found=list(prog.found),
            concepts_missing=[s.id for s in target_m.steps if s.id not in prog.found],
            concept_ideas={s.id: s.label for s in target_m.steps},
            path=target_m.method_node_id,
            message=f"That's fine — let's build the plan together. {hint_q}",
            accepted=False,
            next_question=hint_q,
            progress=session.plan_progress,
        )
        return StepResult(verdict="PLAN_FEEDBACK", parsed=parsed, node_id=session.current_node_id), hint_q, None, outcome.model_dump()

    # 3. Tier 1: Deterministic overlap against graph-derived methods & steps (always runs first)
    claimed = _without_unknowns(raw)
    norm_text = normalise_generic(claimed, spec.vocab)
    jev = classify_jev(raw, graph)
    method, found, missing = _choose_method_and_steps(norm_text, raw, spec, prog, jev)
    det_complete = _is_deterministic_plan_complete(norm_text, raw, method, found, missing)
    grew_progress = method is not None and len(found) > len(prog.found)

    # 4. Tier 2: LLM fallback ONLY when deterministic Python neither completed nor advanced the plan
    llm_verdict = None
    if (method is None or (not det_complete and not grew_progress)) and len((claimed or raw).split()) >= 3:
        llm_verdict = _fallback_llm_plan_judge(graph, session, raw, claimed, spec, prog, method)
        if llm_verdict and llm_verdict.get("method_id"):
            m_llm = next((m for m in spec.methods if m.method_id == llm_verdict["method_id"]), None)
            if m_llm and (method is None or m_llm.method_id == method.method_id):
                order = [s.id for s in m_llm.steps]
                llm_steps = [sid for sid in llm_verdict.get("steps_mentioned", []) if sid in order]
                if llm_steps or llm_verdict.get("category") == "complete":
                    method = m_llm
                    found = [sid for sid in order if sid in found or sid in prog.found or sid in llm_steps]
                    missing = [sid for sid in order if sid not in found]
                    det_complete = _is_deterministic_plan_complete(norm_text, raw, method, found, missing)
                    grew_progress = len(found) > len(prog.found)

    # Completely off-topic text before any plan started (e.g. "hello world") → let tutor_engine return GARBAGE
    if method is None and not prog.found:
        return None

    # Off-topic/unmatched while a plan is already in progress
    if method is None:
        target_m = next((m for m in spec.methods if m.method_node_id == prog.path), spec.methods[0])
        order = [s.id for s in target_m.steps]
        missing = [sid for sid in order if sid not in prog.found]
        hint_q = _next_plan_question(target_m, list(prog.found), missing, is_nudge=True)
        session.fail_streak += 1
        outcome = ChoiceOutcome(
            category="off_topic",
            concepts_found=list(prog.found),
            concepts_missing=missing,
            concept_ideas={s.id: s.label for s in target_m.steps},
            path=target_m.method_node_id,
            message=f"Let's stay focused on your plan. {hint_q}",
            accepted=False,
            next_question=hint_q,
            progress=session.plan_progress,
        )
        return StepResult(verdict="PLAN_FEEDBACK", parsed=parsed, node_id=session.current_node_id), hint_q, None, outcome.model_dump()

    ideas = {s.id: s.label for s in method.steps}
    # Accept when deterministic check passed, OR LLM fallback confirmed the full plan
    enough_for_complete = det_complete or (
        llm_verdict is not None
        and llm_verdict.get("category") == "complete"
        and llm_verdict.get("method_id") == method.method_id
        and (len(found) >= 1 or bool(llm_verdict.get("steps_mentioned")))
    )

    if enough_for_complete:
        session.fail_streak = 0
        session.plan_progress = None
        session.plan_completed = True
        session.planned_method_id = method.method_id
        session.method_id = None
        session.current_node_id = None
        outcome = ChoiceOutcome(
            category="correct",
            concepts_found=found,
            concepts_missing=[],
            concept_ideas=ideas,
            path=method.method_node_id,
            message="Great plan! Let's execute it step-by-step.",
            accepted=True,
        )
        return (
            StepResult(verdict="ACCEPT", parsed=parsed, node_id=None, method_id=None, approach_only=True),
            None,
            None,
            outcome.model_dump(),
        )

    # Partial plan: record found steps cleanly and ask a planning question for the missing part
    prog.found = found
    prog.path = method.method_node_id
    session.plan_progress = prog.model_dump()
    if grew_progress:
        session.fail_streak = 0
    else:
        session.fail_streak += 1
    found_summary = ", ".join(ideas[sid] for sid in found) if found else method.label
    llm_feedback = (llm_verdict or {}).get("feedback") or ""
    if "?" in llm_feedback and "=" not in llm_feedback:
        msg = llm_feedback
        q_part = next((s.strip() for s in reversed(llm_feedback.split(".")) if "?" in s), llm_feedback)
    else:
        q_part = _next_plan_question(method, found, missing, is_nudge=not grew_progress)
        msg = f"Good start — {found_summary} is on track! {q_part}"
    outcome = ChoiceOutcome(
        category="partial",
        concepts_found=found,
        concepts_missing=missing,
        concept_ideas=ideas,
        path=method.method_node_id,
        message=msg,
        accepted=False,
        next_question=q_part,
        progress=session.plan_progress,
    )
    return StepResult(verdict="PLAN_FEEDBACK", parsed=parsed, node_id=session.current_node_id), q_part, None, outcome.model_dump()
