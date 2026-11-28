"""
Pure metric functions (no I/O), unit-tested in tests/test_metrics.py.

Relevance is evidence-based: a retrieved chunk is relevant when it contains
one of the question's verbatim evidence quotes (see contains_evidence).
"""
from __future__ import annotations

import math
import re
import unicodedata
from functools import lru_cache
from statistics import mean
from typing import Iterable, Optional, Sequence


# --------------------------------------------------------------------------
# Evidence-based retrieval (chunking-independent)
#
# Chunk ids differ between chunking strategies, so relevance is defined by
# content instead: a chunk is relevant to a question when it contains one of
# the question's evidence quotes (short verbatim passages that answer it).
# --------------------------------------------------------------------------

_NON_WORD_RE = re.compile(r"[^0-9a-z]+")
_DIGITS_RE = re.compile(r"\d")


@lru_cache(maxsize=65536)
def normalize_for_match(text: str) -> str:
    """Lowercase, strip accents, punctuation, Markdown/table syntax; numbers
    keep their digits ("341,999" -> "341 999")."""
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return " ".join(_NON_WORD_RE.sub(" ", text).split())


def contains_evidence(text: str, evidence: str, threshold: float = 0.85) -> bool:
    """
    True if `text` contains `evidence`: as a normalised substring, or (to
    tolerate formatting differences such as table serialisation) when at least
    `threshold` of the evidence words occur in the text AND every number in the
    evidence occurs in it. Evidence shorter than 4 words must match exactly.
    """
    ev = normalize_for_match(evidence)
    tx = normalize_for_match(text)
    if not ev:
        return False
    if ev in tx:
        return True
    ev_words = ev.split()
    if len(ev_words) < 4:
        return False
    tx_words = set(tx.split())
    if any(w not in tx_words for w in ev_words if _DIGITS_RE.search(w)):
        return False
    return sum(w in tx_words for w in ev_words) / len(ev_words) >= threshold


def evidence_coverage(ranked_texts: Sequence[str], evidences: Sequence[str]) -> list[set[int]]:
    """For each rank, the indices of the evidence quotes that chunk contains."""
    return [
        {i for i, ev in enumerate(evidences) if contains_evidence(text, ev)}
        for text in ranked_texts
    ]


def ev_hit_at_k(coverage: Sequence[set[int]], k: int) -> float:
    return float(any(coverage[:k]))


def ev_recall_at_k(coverage: Sequence[set[int]], n_evidence: int, k: int) -> float:
    if n_evidence == 0:
        return 0.0
    found = set().union(*coverage[:k]) if coverage[:k] else set()
    return len(found) / n_evidence


def ev_reciprocal_rank(coverage: Sequence[set[int]], k: Optional[int] = None) -> float:
    for rank, covered in enumerate(coverage[:k] if k else coverage, start=1):
        if covered:
            return 1.0 / rank
    return 0.0


def ev_ndcg_at_k(coverage: Sequence[set[int]], n_evidence: int, k: int) -> float:
    """nDCG where a rank's gain is the number of evidence quotes it covers for
    the first time (duplicates, e.g. from overlapping chunks, earn nothing)."""
    if n_evidence == 0:
        return 0.0
    seen: set[int] = set()
    dcg = 0.0
    for rank, covered in enumerate(coverage[:k], start=1):
        new = covered - seen
        seen |= covered
        dcg += len(new) / math.log2(rank + 1)
    ideal = sum(1.0 / math.log2(r + 1) for r in range(1, min(n_evidence, k) + 1))
    return dcg / ideal


def ev_context_recall(context: str, evidences: Sequence[str]) -> float:
    """Share of evidence quotes present in the final context sent to the LLM."""
    if not evidences:
        return 0.0
    return sum(contains_evidence(context, ev) for ev in evidences) / len(evidences)


# --------------------------------------------------------------------------
# Aggregation
# --------------------------------------------------------------------------

def percentile(values: Sequence[float], p: float) -> Optional[float]:
    """Linear-interpolated percentile (p in 0..100), None for an empty list."""
    data = sorted(v for v in values if v is not None)
    if not data:
        return None
    if len(data) == 1:
        return float(data[0])
    pos = (len(data) - 1) * p / 100
    lo, hi = math.floor(pos), math.ceil(pos)
    return float(data[lo] + (data[hi] - data[lo]) * (pos - lo))


def safe_mean(values: Iterable[Optional[float]]) -> Optional[float]:
    data = [v for v in values if v is not None]
    return mean(data) if data else None


def rate(flags: Iterable[Optional[bool]]) -> Optional[float]:
    """Share of True among the non-None flags."""
    data = [bool(f) for f in flags if f is not None]
    return sum(data) / len(data) if data else None
