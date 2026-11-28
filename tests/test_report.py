import json

from eval import report


def test_report_renders_retrieval_and_ingestion(tmp_path, monkeypatch):
    monkeypatch.setattr(report, "RESULTS_DIR", tmp_path)
    meta = {"created_at": "20261111T000000Z", "git_commit": "abc123"}
    cfg = lambda name, h5, cr: {  # noqa: E731
        "config": name, "questions": 10, "hit@1": 0.5, "hit@5": h5, "recall@5": h5,
        "mrr@10": 0.6, "ndcg@10": 0.65, "context_recall": cr, "context_tokens": 1500.0,
        "latency_p50_ms": 120.0, "latency_p95_ms": 300.0, "by_type": {},
    }
    results = {
        "retrieval": {**meta, "rank_depth": 10, "context_top_k": 5, "summary": [
            cfg("1. Fixed-size chunks + dense", 0.6, 0.6), cfg("2. Hybrid chunker + dense", 0.7, 0.7),
            cfg("3. + BM25 (hybrid search)", 0.75, 0.75), cfg("4. + cross-encoder reranker", 0.8, 0.8),
            cfg("5. + graph context expansion", 0.8, 0.9), cfg("BM25 only (hybrid chunker)", 0.5, 0.5)],
            "index_stats": {"hybrid_chunker": {"chunks": 240, "mean_tokens": 250.0},
                            "fixed_size": {"chunks": 180, "mean_tokens": 480.0}}},
        "ingestion": {**meta, "summary": {
            "documents": 3, "success_rate": 1.0, "total_pages": 9, "total_chunks": 40,
            "mean_chunks_per_document": 13.3, "verification_correction_rate": 0.33,
            "seconds_p50": 20.0, "seconds_p95": 60.0, "mean_seconds_per_page": 5.0,
            "ocr_path": {"documents": 1, "mean_seconds_per_page": 9.0},
            "text_path": {"documents": 2, "mean_seconds_per_page": None}}},
    }
    for name, payload in results.items():
        (tmp_path / f"{name}_latest.json").write_text(json.dumps(payload))

    report.main()
    text = (tmp_path / "REPORT.md").read_text(encoding="utf-8")
    for heading in ["## Retrieval", "## Ingestion"]:
        assert heading in text
    assert "**Hybrid chunker + dense**: Hit@5 60.0% → 70.0% (+10.0 pts)" in text
    assert "**+ graph context expansion**: Hit@5 80.0% → 80.0% (+0.0 pts), context recall 80.0% → 90.0%" in text
    assert "**Overall (1 → 5)**: Hit@5 60.0% → 80.0%" in text
    assert "Reference configurations" in text and "BM25 only" in text
