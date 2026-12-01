"""Lexical Node Ranking, Safety Gate & Partial-Clause Matcher (`navigator/text_ranker.py`).

Implements:
1. Standalone 4-stage node resolution (`Exact String -> Exact Token -> Fuzzy Weighted Jaccard -> Tie-Breaker`)
2. Plain-text safety gates (`match_node_safe`, `resolve_nodes_safe`, `forbidden_hit`, `numbers_compatible`)
3. Partial multi-clause text matching (`match_partial_clauses`) for `WORKING` progress
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

try:
    from .graph_loader import load_dag
    from .normalizer import normalize, split_clauses, to_token_set
    from .text_scorer import exact_match, score_phrase
except ImportError:
    from graph_loader import load_dag  # type: ignore[no-redef]
    from normalizer import normalize, split_clauses, to_token_set
    from text_scorer import exact_match, score_phrase

DEFAULT_THRESHOLD: float = 0.5
_FLOAT_EPS: float = 1e-9

_MATH_OP_RE = re.compile(r"[=+\-*/÷×^:]")
_NEGATION_RE = re.compile(
    r"\b(?:not|n't|isn't|aren't|doesn't|don't|never|neither|wrong)\b|≠|!=",
    re.I,
)

_WORD_NUMBERS = {
    "one": "1",
    "two": "2",
    "twice": "2",
    "three": "3",
    "thrice": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
    "eleven": "11",
    "twelve": "12",
}


# ============================================================================
# 1. Text & Numeric Safety Gates
# ============================================================================


def extract_numbers(text: str, include_words: bool = False) -> List[float]:
    """Extract numeric literals (collapsing thousands commas and optional English number words)."""
    clean = re.sub(r"(?<=\d),(?=\d)", "", text or "")
    if include_words:
        clean = re.sub(
            r"\b(" + "|".join(_WORD_NUMBERS) + r")\b",
            lambda m: _WORD_NUMBERS[m.group(1).lower()],
            clean,
            flags=re.I,
        )
    return [float(x) for x in re.findall(r"\d+(?:\.\d+)?", clean)]


def has_math_operators(text: str) -> bool:
    """Return True when input contains math operators (`=`, `+`, `-`, `*`, `/`, `^`, `:`)."""
    return bool(_MATH_OP_RE.search(text or ""))


def has_negation(text: str) -> bool:
    """Return True when input contains negation tokens or `!=` / `≠`."""
    return bool(_NEGATION_RE.search(text or ""))


def has_math_or_negation(text: str) -> bool:
    """Return True when an input contains math operators or negation."""
    return has_math_operators(text) or has_negation(text)


def numbers_compatible(raw_input: str, matched_phrase: str, allow_subset: bool = False, include_words: bool = False) -> bool:
    """Ensure fuzzy matching never approves conflicting numeric constants."""
    in_text = raw_input or ""
    ph_text = matched_phrase or ""
    if allow_subset and not re.search(r"₹|\b\d+\s*p\b", in_text, re.I) and re.search(r"₹|\b\d+\s*p\b", ph_text, re.I):
        ph_text = re.sub(r"₹\s*\d+(?:\.\d+)?|\b\d+(?:\.\d+)?\s*p\b", " ", ph_text, flags=re.I)

    in_nums = extract_numbers(in_text, include_words=include_words)
    ph_nums = extract_numbers(ph_text, include_words=include_words)
    if not in_nums and not ph_nums:
        return True
    if allow_subset:
        if not in_nums:
            return True
        if not ph_nums:
            return False
        return all(any(abs(n - p) < 1e-6 for p in ph_nums) for n in in_nums)
    if bool(in_nums) != bool(ph_nums):
        return False
    return all(any(abs(n - p) < 1e-6 for p in ph_nums) for n in in_nums) and len(in_nums) == len(ph_nums)


def forbidden_hit(raw_input: str, node: Any) -> bool:
    """Return True if student text contains any `node.forbidden` blocking token."""
    raw_low = (raw_input or "").lower()
    forbidden = node.get("forbidden") if isinstance(node, dict) else getattr(node, "forbidden", None)
    for w in forbidden or []:
        word = w.lower()
        if re.fullmatch(r"[a-z]", word):
            if re.search(rf"(?<![a-z]){word}(?![a-z])", raw_low):
                return True
        elif re.fullmatch(r"[a-z]+", word):
            if re.search(rf"(?<![a-z]){re.escape(word)}", raw_low):
                return True
        elif re.fullmatch(r"[\d.]+", word):
            if re.search(rf"(?<![\d.]){re.escape(word)}(?![\d])", raw_low):
                return True
        elif word in raw_low:
            return True
    return False


# ============================================================================
# 2. Standalone Text Scoring & Ranking
# ============================================================================


def score_node(
    input_text: str,
    node: dict[str, Any],
) -> tuple[float, str, str]:
    """Return `(best_score, match_type, best_phrase)` across `node['accept']` phrases."""
    accepts = node.get("accept") or []
    if not accepts:
        return 0.0, "NO_ACCEPT_PHRASES", ""

    best_score = -1.0
    best_type = "NONE"
    best_phrase = ""

    for phrase in accepts:
        s, m_type = score_phrase(input_text, phrase)
        tokens = to_token_set(phrase)
        if s > best_score or (abs(s - best_score) < _FLOAT_EPS and len(tokens) > len(to_token_set(best_phrase))):
            best_score = s
            best_type = m_type
            best_phrase = phrase

    return max(0.0, best_score), best_type, best_phrase


def rank_all_nodes(
    input_text: str,
    nodes: list[dict[str, Any]],
) -> list[tuple[dict[str, Any], float, str, str]]:
    """Score every candidate node and return a descending leaderboard."""
    scored = []
    for node in nodes:
        s, m_type, best_p = score_node(input_text, node)
        scored.append((node, s, m_type, best_p))
    scored.sort(key=lambda item: item[1], reverse=True)
    return scored


def _best_matching_phrase_token_count(input_text: str, node: dict[str, Any]) -> int:
    """Count tokens on the highest-scoring accept phrase for specificity tie-breaking."""
    accepts = node.get("accept") or []
    if not accepts:
        return 0
    best_count = 0
    best_score = -1.0
    for phrase in accepts:
        s, _ = score_phrase(input_text, phrase)
        tokens = to_token_set(phrase)
        if s > best_score or (abs(s - best_score) < _FLOAT_EPS and len(tokens) > best_count):
            best_score = s
            best_count = len(tokens)
    return best_count


def resolve_with_details(
    input_text: str,
    nodes: list[dict[str, Any]],
    threshold: float = DEFAULT_THRESHOLD,
) -> tuple[dict[str, Any] | None, float, str, str, list[dict[str, Any]]]:
    """Run the 4-stage lexical resolution pipeline (`Exact -> Exact Token -> Fuzzy -> Tie-Break`)."""
    if not nodes or not input_text.strip():
        return None, 0.0, "EMPTY_INPUT", "", []

    norm_input = normalize(input_text)
    tokens_input = to_token_set(input_text)
    exact_candidates_map: dict[str, dict[str, Any]] = {}

    for node in nodes:
        node_id = str(node.get("id"))
        for phrase in node.get("accept") or []:
            norm_phrase = normalize(phrase)
            m_type = None
            if exact_match(norm_input, norm_phrase):
                m_type = "EXACT_STRING_MATCH"
            elif tokens_input and tokens_input == to_token_set(phrase):
                m_type = "EXACT_TOKEN_MATCH"
            if m_type:
                t_count = len(to_token_set(phrase))
                if node_id not in exact_candidates_map or t_count > exact_candidates_map[node_id]["token_count"]:
                    exact_candidates_map[node_id] = {
                        "node": node,
                        "score": 1.0,
                        "match_type": m_type,
                        "phrase": phrase,
                        "token_count": t_count,
                    }

    if exact_candidates_map:
        candidates = list(exact_candidates_map.values())
        if len(candidates) > 1:
            winner_cand = max(candidates, key=lambda c: c["token_count"])
            match_type = f"{winner_cand['match_type']}_TIE_BROKEN_BY_SPECIFICITY"
            return winner_cand["node"], 1.0, match_type, winner_cand["phrase"], candidates
        sole_cand = candidates[0]
        return sole_cand["node"], 1.0, sole_cand["match_type"], sole_cand["phrase"], []

    leaderboard = rank_all_nodes(input_text, nodes)
    if not leaderboard or leaderboard[0][1] == 0.0:
        return None, 0.0, "NO_MATCH", "", []

    top_node, top_score, top_type, top_phrase = leaderboard[0]
    if top_score <= threshold:
        return None, top_score, "BELOW_THRESHOLD", top_phrase, []

    tied_items = [item for item in leaderboard if abs(item[1] - top_score) < _FLOAT_EPS]
    if len(tied_items) > 1:
        tied_candidates = [
            {
                "node": item[0],
                "score": item[1],
                "match_type": item[2],
                "phrase": item[3],
                "token_count": _best_matching_phrase_token_count(input_text, item[0]),
            }
            for item in tied_items
        ]
        winner_cand = max(tied_candidates, key=lambda c: c["token_count"])
        match_type = f"{winner_cand['match_type']}_TIE_BROKEN_BY_SPECIFICITY"
        return winner_cand["node"], top_score, match_type, winner_cand["phrase"], tied_candidates

    return top_node, top_score, top_type, top_phrase, []


def resolve_with_score(
    input_text: str,
    nodes: list[dict[str, Any]],
    threshold: float = DEFAULT_THRESHOLD,
) -> tuple[dict[str, Any] | None, float, str, str]:
    """Return `(winner, score, match_type, phrase)` from `resolve_with_details()`."""
    winner, score, match_type, matched_phrase, _ = resolve_with_details(input_text, nodes, threshold=threshold)
    return winner, score, match_type, matched_phrase


def resolve(
    input_text: str,
    nodes: list[dict[str, Any]],
    threshold: float = DEFAULT_THRESHOLD,
) -> dict[str, Any] | None:
    """Return only the winning node dict or None."""
    node, _, _, _ = resolve_with_score(input_text, nodes, threshold)
    return node


# ============================================================================
# 3. Safety-Guarded Text Matcher (`match_node_safe`, `resolve_exact_safe`, Partial Clauses)
# ============================================================================


def _node_as_dict(node: Any) -> Dict[str, Any]:
    if isinstance(node, dict):
        return node
    return {
        "id": node.id,
        "type": node.type,
        "label": getattr(node, "label", "") or "",
        "accept": list(getattr(node, "accept", None) or []),
        "forbidden": list(getattr(node, "forbidden", None) or []),
    }


def match_node_safe(
    raw_input: str,
    node: Any,
    threshold: float = 0.70,
) -> Dict[str, Any]:
    """Run guarded text matching on one node (rejecting equations/negations/wrong numbers)."""
    if not raw_input or not raw_input.strip():
        return {"accepted": False, "score": 0.0, "needs_sympy": False}

    nd = _node_as_dict(node)
    if not nd.get("accept"):
        return {"accepted": False, "score": 0.0, "needs_sympy": has_math_or_negation(raw_input)}

    if forbidden_hit(raw_input, nd):
        return {"accepted": False, "score": 0.0, "needs_sympy": has_math_or_negation(raw_input)}

    has_ops = has_math_operators(raw_input)
    is_neg = has_negation(raw_input)
    score, match_type, best_phrase = score_node(raw_input, nd)

    if match_type in ("EXACT_STRING_MATCH", "EXACT_TOKEN_MATCH") and score >= 1.0 - _FLOAT_EPS:
        if is_neg != has_negation(best_phrase):
            return {"accepted": False, "score": float(score), "needs_sympy": True}
        if match_type == "EXACT_TOKEN_MATCH" and re.search(r"[:/\-÷^]", raw_input):
            return {"accepted": False, "score": float(score), "needs_sympy": True}
        if has_ops and not numbers_compatible(raw_input, best_phrase):
            return {"accepted": False, "score": float(score), "needs_sympy": True}
        return {
            "accepted": True,
            "score": float(score),
            "match_type": match_type,
            "source": "navigator_exact",
            "phrase": best_phrase,
            "needs_sympy": False,
        }

    if score >= threshold:
        if has_ops or (is_neg and is_neg != has_negation(best_phrase)):
            return {"accepted": False, "score": float(score), "needs_sympy": True}
        is_extraction = nd.get("type") == "extraction"
        if not numbers_compatible(raw_input, best_phrase, allow_subset=is_extraction, include_words=True):
            return {"accepted": False, "score": float(score), "needs_sympy": False}
        return {
            "accepted": True,
            "score": float(score),
            "match_type": match_type,
            "source": "navigator_jaccard",
            "phrase": best_phrase,
            "needs_sympy": False,
        }

    return {"accepted": False, "score": float(score), "needs_sympy": True}


def resolve_nodes_safe(
    raw_input: str,
    nodes: List[Any],
    threshold: float = 0.70,
) -> Optional[Tuple[Any, Dict[str, Any]]]:
    """Select the highest-scoring safe text match across candidate nodes with longest-phrase tie-break."""
    best_node: Optional[Any] = None
    best_res: Dict[str, Any] = {"accepted": False, "score": 0.0}
    best_toks = -1

    for node in nodes:
        res = match_node_safe(raw_input, node, threshold=threshold)
        if not res.get("accepted"):
            continue
        sc = float(res.get("score", 0.0))
        toks = len(to_token_set(res.get("phrase", "")))
        if sc > float(best_res.get("score", 0.0)) + _FLOAT_EPS or (
            abs(sc - float(best_res.get("score", 0.0))) < _FLOAT_EPS and toks > best_toks
        ):
            best_node = node
            best_res = res
            best_toks = toks

    return (best_node, best_res) if best_node is not None else None


def resolve_exact_safe(raw_input: str, candidates: List[dict[str, Any]]) -> Tuple[dict[str, Any] | None, float, str]:
    """Strict exact string / token-set scan (`threshold=0.9999`) prioritizing longest phrases."""
    best_exact: dict[str, Any] | None = None
    best_tokens = -1
    best_type = "EXACT_STRING_MATCH"
    for node in candidates:
        res = match_node_safe(raw_input, node, threshold=0.9999)
        if res.get("accepted"):
            toks = len(to_token_set(str(res.get("phrase") or "")))
            if toks > best_tokens:
                best_exact = node
                best_tokens = toks
                best_type = str(res.get("match_type") or "EXACT_STRING_MATCH")
    return (best_exact, 1.0, best_type) if best_exact is not None else (None, 0.0, "NO_MATCH")


def match_partial_clauses(
    raw_input: str,
    node: dict[str, Any],
    existing_have: List[str] | None = None,
    clause_threshold: float = 0.72,
) -> Optional[Dict[str, Any]]:
    """Check whether `raw_input` satisfies 1+ clauses of a multi-clause prose `accept` phrase.

    Returns `{"done": bool, "have": list[str], "missing": list[str], "score": float, "message": str}`
    when at least one new clause matches, or None otherwise.
    """
    if not raw_input or not raw_input.strip() or not node or forbidden_hit(raw_input, node):
        return None
    if has_math_operators(raw_input):
        return None

    stripped_raw = raw_input.strip()
    in_clauses = list(dict.fromkeys([stripped_raw, *split_clauses(stripped_raw)]))
    have_set = set(existing_have or [])
    best_result: Optional[Dict[str, Any]] = None

    for phrase in node.get("accept") or []:
        if "=" in phrase:
            continue
        clauses = split_clauses(phrase)
        if len(clauses) < 2 or any(len(to_token_set(c)) < 2 for c in clauses):
            continue

        matched_indices = set(have_set)
        hit_any_new = False
        best_score = 0.0

        for inc in in_clauses:
            inc_neg = has_negation(inc)
            for idx, target_clause in enumerate(clauses):
                if len(to_token_set(target_clause)) < 2:
                    continue
                if inc_neg != has_negation(target_clause):
                    continue
                if not numbers_compatible(inc, target_clause, allow_subset=False, include_words=True):
                    continue
                sc, _ = score_phrase(inc, target_clause)
                if sc >= clause_threshold:
                    key = str(idx)
                    if key not in matched_indices:
                        hit_any_new = True
                    matched_indices.add(key)
                    best_score = max(best_score, sc)

        if not hit_any_new:
            continue

        missing = [c for idx, c in enumerate(clauses) if str(idx) not in matched_indices]
        done = len(missing) == 0
        ordered_have = [str(i) for i in range(len(clauses)) if str(i) in matched_indices]
        msg = (
            f"Good start ({len(ordered_have)}/{len(clauses)} parts noted). Ask the student for the remaining part without revealing it."
            if missing
            else "All parts stated."
        )
        candidate = {
            "done": done,
            "have": ordered_have,
            "missing": missing,
            "score": best_score,
            "message": msg,
        }
        if best_result is None or candidate["done"] or len(candidate["have"]) > len(best_result["have"]):
            best_result = candidate

    return best_result


# ============================================================================
# 4. Standalone Ranker CLI Inspection Tool
# ============================================================================


def main(argv: list[str] | None = None) -> None:
    """CLI runner to evaluate student input against DAG nodes using text_ranker."""
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description="Evaluate student input against DAG nodes using text_ranker.")
    parser.add_argument("graph_path", help="Path to graph.json file.")
    parser.add_argument("user_input", nargs="?", default=None, help="Optional student input string.")
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD, help=f"Minimum score threshold (default: {DEFAULT_THRESHOLD}).")
    args = parser.parse_args(argv)

    graph_path = Path(args.graph_path)
    if not graph_path.exists():
        raise FileNotFoundError(f"Graph file not found: {graph_path}")

    dag = load_dag(graph_path)
    nodes = dag.get("nodes", [])
    print(f"Loaded DAG: {graph_path.name} ({len(nodes)} nodes)")
    if args.user_input:
        winner, score, match_type, matched_phrase, _ = resolve_with_details(args.user_input, nodes, threshold=args.threshold)
        print(f"Winner: {winner['id'] if winner else None} ({score:.4f}, {match_type}, {matched_phrase!r})")


if __name__ == "__main__":
    main()
