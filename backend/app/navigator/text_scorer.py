"""Pure Text Scoring Engine for Navigator (`navigator/text_scorer.py`).

Computes purely lexical / token similarity with zero SymPy dependencies:
1. Exact string match
2. Exact token set equivalence
3. Short-input guardrail
4. Character bigram Dice + specificity-weighted Jaccard + grounded input coverage
"""

from __future__ import annotations

try:
    from .normalizer import normalize, to_token_set
except ImportError:
    from normalizer import normalize, to_token_set


def char_bigrams(word: str) -> set[str]:
    """Generate boundary-padded character bigrams (`^w`, `wo`, `o$`) for fuzzy typo scoring."""
    padded = f"^{word}$"
    return {padded[i : i + 2] for i in range(len(padded) - 1)}


def token_char_sim(t1: str, t2: str) -> float:
    """Compute character similarity between two tokens (`1.0` exact, `0.85` prefix, >=0.70 Dice)."""
    if t1 == t2:
        return 1.0
    if len(t1) >= 4 and len(t2) >= 4 and (t1.startswith(t2) or t2.startswith(t1)):
        return 0.85
    if len(t1) < 3 or len(t2) < 3 or abs(len(t1) - len(t2)) > 3:
        return 0.0
    b1, b2 = char_bigrams(t1), char_bigrams(t2)
    dice = 2.0 * len(b1 & b2) / (len(b1) + len(b2))
    return dice if dice >= 0.70 else 0.0


def exact_match(normalized_input: str, normalized_phrase: str) -> bool:
    """Return True if two already-normalized strings match non-empty character-for-character."""
    return normalized_input == normalized_phrase and bool(normalized_input)


def jaccard_similarity(tokens_a: frozenset[str], tokens_b: frozenset[str]) -> float:
    """Standard Jaccard similarity: `|A ∩ B| / |A ∪ B|`."""
    if not tokens_a and not tokens_b:
        return 0.0
    if tokens_a == tokens_b:
        return 1.0
    inter = tokens_a & tokens_b
    union = tokens_a | tokens_b
    return len(inter) / len(union) if union else 0.0


def weighted_jaccard(tokens_a: frozenset[str], tokens_b: frozenset[str]) -> float:
    """Token-length-weighted Jaccard similarity."""
    if not tokens_a and not tokens_b:
        return 0.0
    inter = tokens_a & tokens_b
    union = tokens_a | tokens_b
    weighted_union = sum(len(t) for t in union)
    if weighted_union == 0:
        return 0.0
    return sum(len(t) for t in inter) / weighted_union


def score_phrase(input_text: str, accept_phrase: str) -> tuple[float, str]:
    """Score one student phrase against one node `accept` phrase (`(score, match_type)`)."""
    norm_input = normalize(input_text)
    norm_phrase = normalize(accept_phrase)

    if exact_match(norm_input, norm_phrase):
        return 1.0, "EXACT_STRING_MATCH"

    tokens_a = to_token_set(input_text)
    tokens_b = to_token_set(accept_phrase)
    if not tokens_a or not tokens_b:
        return 0.0, "NO_TOKENS"

    if tokens_a == tokens_b:
        return 1.0, "EXACT_TOKEN_MATCH"

    # Prevent single-character inputs ('x', 'y') from falsely matching multi-token formulas
    is_short_input = (len(tokens_a) == 1 and max(len(t) for t in tokens_a) <= 2) or len(norm_input) <= 2
    if is_short_input:
        single_tok = next(iter(tokens_a)) if tokens_a else norm_input
        if single_tok not in tokens_b:
            return 0.0, "SHORT_INPUT_MISMATCH"
        return 1.0 / len(tokens_b), "SHORT_INPUT_GUARDRAIL"

    w_a = {t: len(t) for t in tokens_a}
    w_b = {t: len(t) for t in tokens_b}
    match_a = {ta: max((token_char_sim(ta, tb) for tb in tokens_b), default=0.0) for ta in tokens_a}
    match_b = {tb: max((token_char_sim(tb, ta) for ta in tokens_a), default=0.0) for tb in tokens_b}

    inter_w = (sum(w_a[ta] * match_a[ta] for ta in tokens_a) + sum(w_b[tb] * match_b[tb] for tb in tokens_b)) / 2.0
    total_w = sum(w_a.values()) + sum(w_b.values())
    union_w = total_w - inter_w
    jaccard = inter_w / union_w if union_w > 0 else 0.0
    cov_input = sum(w_a[ta] * match_a[ta] for ta in tokens_a) / sum(w_a.values())
    final_score = 0.4 * jaccard + 0.6 * (cov_input * max(match_a.values(), default=0.0))

    return min(1.0, final_score), "FUZZY_WEIGHTED_JACCARD"
