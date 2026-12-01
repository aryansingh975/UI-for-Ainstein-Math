"""Deterministic Text and Math Normalization Pipeline for Navigator.

Transforms raw student input and DAG accept phrases into canonical forms for:
1. Exact string matching, token set equivalence, and Weighted Jaccard (`text_ranker.py`)
2. Input classification into `{"text": str, "tokens": frozenset, "math": str}` (`normalize_input`)
3. Multi-clause text splitting (`split_clauses`) for partial-step `WORKING` detection
"""

from __future__ import annotations

import re
from typing import Any


# ============================================================================
# 1. Stopwords & Symbol Canonicalization Tables
# ============================================================================

STOPWORDS: frozenset[str] = frozenset({
    # Articles & determiners
    "a", "an", "the",
    # Pronouns
    "i", "me", "my", "we", "us", "our", "you", "your",
    "it", "its", "he", "she", "they", "them", "their",
    "this", "that", "these", "those",
    # Auxiliary / modal verbs
    "is", "are", "was", "were", "am", "be", "been", "being",
    "do", "does", "did", "has", "have", "had",
    "can", "could", "will", "would", "should", "shall", "may", "might", "must",
    # Prepositions & conjunctions
    "of", "to", "for", "with", "by", "in", "on", "at", "from",
    "and", "or", "but", "so", "if", "then",
    # Conversational fillers
    "find", "finding", "what", "which", "how", "who", "where", "when", "why",
    "need", "want", "get", "got", "let", "lets", "try", "trying",
    "use", "using", "used", "think", "please", "tell", "show", "here", "there",
})

# Multi-character verbal operator phrases (checked longest-first)
_SYMBOL_PHRASES: list[tuple[str, str]] = [
    ("is equal to", "eq"),
    ("equal to", "eq"),
    ("equals", "eq"),
    ("divided by", "div"),
    ("times", "mul"),
]

# Single-character math operators mapped to canonical words
_SYMBOL_CHARS: dict[str, str] = {
    "=": "eq",
    "+": "plus",
    "-": "minus",
    "×": "mul",
    "*": "mul",
    "÷": "div",
    "/": "div",
}

_MATH_MARKER_RE = re.compile(
    r"[\d=<>≠≤≥+\-*/÷×^:²³±]|\\(?:frac|sqrt|times|cdot|div|leq|geq|neq)"
    r"|\b(?:sqrt|gcd|lcm|hcf)\s*\(",
    re.I,
)
_PURE_MATH_WORDS: frozenset[str] = frozenset({
    "and", "or", "so", "then", "is", "are", "was", "were", "be", "let",
    "equals", "equal", "eq", "plus", "minus", "times", "mul", "div", "divided", "by",
    "sqrt", "gcd", "lcm", "hcf", "pi",
    "cm", "mm", "km", "kg", "g", "m", "rs", "rupee", "rupees", "p",
    "cu", "sq", "cc", "cubic", "square", "cubed", "cm2", "cm3", "m2", "m3",
})
_CLAUSE_SPLIT_RE = re.compile(r"\s*(?:;|,|\band\b)\s*", re.I)


# ============================================================================
# 2. Unicode Cleanup Helpers
# ============================================================================


def clean_unicode_math(text: Any) -> str:
    """Clean Unicode dashes (−/–/— -> -), operators (×/÷), superscripts (² -> ^2), and apostrophes."""
    s = str(text).lower()
    s = re.sub(r"[−–—]", "-", s).replace("×", "*").replace("÷", "/").replace("·", "*")
    s = s.replace("²", "^2").replace("³", "^3").replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", " ", s).strip()


def compact_math(text: Any) -> str:
    """Remove all whitespace after `clean_unicode_math()` for strict math comparison."""
    return re.sub(r"\s+", "", clean_unicode_math(text))


# ============================================================================
# 3. Canonical Text, Tokenization & Clause Helpers
# ============================================================================


def normalize(text: str) -> str:
    """Normalize raw text into a canonical lowercase alphanumeric string."""
    s = str(text).lower().strip()
    s = re.sub(r"[−–—]", "-", s).replace("²", "2").replace("³", "3")

    # Strip English possessives ('s and s')
    s = re.sub(r"['’]s\b", "", s)
    s = re.sub(r"s['’]\b", "s", s)

    for phrase, token in _SYMBOL_PHRASES:
        s = s.replace(phrase, f" {token} ")

    for char, token in _SYMBOL_CHARS.items():
        s = s.replace(char, f" {token} ")

    s = s.replace(":", " ")
    s = re.sub(r"[^a-z0-9 ]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def tokenize(text: str, remove_stopwords: bool = True) -> list[str]:
    """Split a pre-normalized string on whitespace and optionally remove STOPWORDS."""
    words = text.split()
    if not remove_stopwords:
        return words

    # Fallback to unfiltered tokens if stopword stripping empties short inputs ('yes', 'is')
    filtered = [w for w in words if w not in STOPWORDS]
    return filtered if filtered else words


def to_token_set(text: str, remove_stopwords: bool = True) -> frozenset[str]:
    """Chain `normalize()` -> `tokenize()` -> `frozenset`."""
    return frozenset(tokenize(normalize(text), remove_stopwords=remove_stopwords))


def split_clauses(text: str) -> list[str]:
    """Split compound English or multi-part phrases on `,`, `;`, or `and`."""
    return [part.strip() for part in _CLAUSE_SPLIT_RE.split(str(text or "").strip()) if part and part.strip()]


def _has_prose_words(clean: str) -> bool:
    """Return True when `clean` contains natural-language words beyond symbols, units, and single variables."""
    s = clean_unicode_math(clean)
    # Remove single-letter-with-digit labels (`v1`, `m2`, `r1`), currency, and possessives before checking prose words
    s = re.sub(r"[\u20B9$]", " ", s)
    s = re.sub(r"['’]s\b", " ", s)
    s = re.sub(r"\b[a-z]\d+\b", " ", s)
    words = re.findall(r"[a-z]{2,}", s)
    return any(w not in _PURE_MATH_WORDS and w not in STOPWORDS for w in words)


def normalize_input(raw_input: str) -> dict[str, Any]:
    """Classify and normalize `raw_input` into `{"text": str, "tokens": frozenset, "math": str}`.

    Branches:
    - Pure math: `text == ""`, `tokens == frozenset()`, `math != ""`
    - Pure text: `text != ""`, `tokens != frozenset()`, `math == ""`
    - Mixed text+math: `text != ""`, `tokens != frozenset()`, `math != ""`
    """
    clean = str(raw_input or "").strip()
    if not clean:
        return {"text": "", "tokens": frozenset(), "math": ""}

    has_math = bool(_MATH_MARKER_RE.search(clean))
    if not has_math:
        return {
            "text": clean,
            "tokens": to_token_set(clean),
            "math": "",
        }

    if _has_prose_words(clean):
        return {
            "text": clean,
            "tokens": to_token_set(clean),
            "math": clean,
        }

    # Pure math expression/number/unit: leave prose channels empty so SymPy handles it directly
    return {
        "text": "",
        "tokens": frozenset(),
        "math": clean,
    }


# ============================================================================
# 4. Standalone CLI Inspection Tool
# ============================================================================


def main() -> None:
    """Interactive terminal helper to inspect normalizer output and tokens."""
    text = input("Enter your text: ")
    print("\nOriginal text:", text)
    print("Structured input:", normalize_input(text))
    normalized = normalize(text)
    print("After normalization:", normalized)
    tokens = tokenize(normalized)
    print("After tokenization:", tokens)
    print("Final token set:", to_token_set(text), "\n")


if __name__ == "__main__":
    main()
