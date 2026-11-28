import pytest

from eval.metrics import (
    contains_evidence,
    ev_context_recall,
    ev_hit_at_k,
    ev_ndcg_at_k,
    ev_recall_at_k,
    ev_reciprocal_rank,
    evidence_coverage,
    normalize_for_match,
)


def test_normalization_strips_case_accents_and_markup():
    assert normalize_for_match("Économie de la **Tunisie** |  PIB: 341,999") == "economie de la tunisie pib 341 999"


def test_contains_evidence_exact_and_formatting_tolerant():
    para = "Sfax has a population of 341,999 (census 2022). Its main industries include phosphate."
    assert contains_evidence(para, "Sfax has a population of 341,999")
    # Same table row, serialised as Markdown vs by Docling.
    assert contains_evidence("| Postal code | 3000 |", "Postal code: 3000")
    assert contains_evidence("Postal code: 3000", "| Postal code | 3000 |")


def test_numbers_must_match_exactly():
    assert not contains_evidence("Sfax has a population of 341,998 people", "Sfax has a population of 341,999")


def test_word_overlap_threshold_and_short_evidence():
    text = "The medina of Kairouan was designated a UNESCO World Heritage Site in 1988."
    assert contains_evidence(text, "Kairouan medina designated UNESCO World Heritage Site 1988")
    assert not contains_evidence(text, "Kairouan Great Mosque founded by Uqba ibn Nafi 1988")
    assert not contains_evidence("tunis capital", "Sfax")  # short evidence: exact only
    assert contains_evidence("Sfax port", "Sfax")


def test_rank_metrics_from_coverage():
    texts = ["nothing here", "alpha beta gamma delta epsilon", "zeta eta theta iota kappa", "alpha beta gamma delta epsilon"]
    evidence = ["alpha beta gamma delta epsilon", "zeta eta theta iota kappa"]
    cov = evidence_coverage(texts, evidence)
    assert cov == [set(), {0}, {1}, {0}]
    assert ev_hit_at_k(cov, 1) == 0.0 and ev_hit_at_k(cov, 2) == 1.0
    assert ev_recall_at_k(cov, 2, 2) == 0.5 and ev_recall_at_k(cov, 2, 3) == 1.0
    assert ev_reciprocal_rank(cov) == 0.5
    # gains: rank2 -> 1 new, rank3 -> 1 new, rank4 duplicate -> 0
    import math
    expected = (1 / math.log2(3) + 1 / math.log2(4)) / (1 + 1 / math.log2(3))
    assert ev_ndcg_at_k(cov, 2, 10) == pytest.approx(expected)
    assert ev_context_recall("... alpha beta gamma delta epsilon ...", evidence) == 0.5
