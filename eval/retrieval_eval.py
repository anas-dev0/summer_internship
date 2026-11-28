"""
Retrieval benchmark: from traditional RAG to Kortex's production pipeline,
one stage at a time.

  1. Fixed-size chunks + dense        traditional RAG (512-token windows, BGE-M3)
  2. Hybrid chunker + dense           Docling structure-aware chunks with headings
  3. + BM25 (hybrid search)           dense + sparse fused with reciprocal rank fusion
  4. + cross-encoder reranker         BGE reranker over a 4x wider candidate pool
  5. + graph context expansion        FalkorDB PREV/NEXT neighbours (production)

Relevance is judged by content, not by chunk id, so different chunkings are
comparable: a retrieved chunk is relevant when it contains one of the
question's evidence quotes (eval.metrics.contains_evidence).

Metrics over the answerable golden questions: Hit@1, Hit@5, Recall@5
(share of evidence quotes in the top 5), MRR@10, nDCG@10, context recall
(evidence present in the context the LLM receives: top 5 chunks, plus graph
neighbours for config 5), context size in tokens, and latency p50/p95.
No LLM calls.

    docker compose exec api python -m eval.retrieval_eval [--extra]
"""
from __future__ import annotations

import argparse
import asyncio
import time

from app.services.retrieval_workflow.context_builder import collect_context_chunks, format_context
from app.services.retrieval_workflow.retriever import DEFAULT_TOP_K, fetch_adjacent, semantic_search
from app.services.shared_clients import QDRANT_COLLECTION, qdrant_client
from app.services.retrieval_workflow.context_builder import build_query_filter
from app.services.token_counter import count_tokens
from eval.common import FIXED_COLLECTION, load_golden, print_table, save_results
from eval.ingest_corpus import eval_user_id
from eval.metrics import (
    contains_evidence,
    ev_context_recall,
    ev_hit_at_k,
    ev_ndcg_at_k,
    ev_recall_at_k,
    ev_reciprocal_rank,
    evidence_coverage,
    percentile,
    safe_mean,
)

RANK_DEPTH = 10  # ranking metrics use the top 10; the LLM context uses the top 5

CONFIGS = [
    {"name": "1. Fixed-size chunks + dense", "collection": FIXED_COLLECTION,
     "mode": "dense", "rerank": False, "graph": False},
    {"name": "2. Hybrid chunker + dense", "collection": QDRANT_COLLECTION,
     "mode": "dense", "rerank": False, "graph": False},
    {"name": "3. + BM25 (hybrid search)", "collection": QDRANT_COLLECTION,
     "mode": "hybrid", "rerank": False, "graph": False},
    {"name": "4. + cross-encoder reranker", "collection": QDRANT_COLLECTION,
     "mode": "hybrid", "rerank": True, "graph": False},
    {"name": "5. + graph context expansion", "collection": QDRANT_COLLECTION,
     "mode": "hybrid", "rerank": True, "graph": True},
]
# Reference points, not part of the main progression (--extra).
EXTRA_CONFIGS = [
    {"name": "BM25 only (hybrid chunker)", "collection": QDRANT_COLLECTION,
     "mode": "sparse", "rerank": False, "graph": False},
    {"name": "Fixed-size + hybrid + reranker", "collection": FIXED_COLLECTION,
     "mode": "hybrid", "rerank": True, "graph": False},
]


def build_context(hits, graph: bool) -> str:
    if graph:
        return format_context(collect_context_chunks(hits, fetch_adjacent))
    return "\n\n".join(h.text for h in hits)


def evaluate_config(cfg: dict, items: list[dict], user_id: str) -> tuple[dict, list[dict]]:
    per_question = []
    for item in items:
        evidences = item["evidence"]
        started = time.perf_counter()
        hits = semantic_search(
            item["question"],
            top_k=RANK_DEPTH,
            user_id=user_id,
            mode=cfg["mode"],
            rerank=cfg["rerank"],
            collection=cfg["collection"],
        )
        context = build_context(hits[:DEFAULT_TOP_K], cfg["graph"])
        latency_ms = (time.perf_counter() - started) * 1000

        coverage = evidence_coverage([h.text for h in hits], evidences)
        n = len(evidences)
        per_question.append({
            "id": item["id"],
            "type": item["type"],
            "language": item.get("language"),
            "hit@1": ev_hit_at_k(coverage, 1),
            "hit@5": ev_hit_at_k(coverage, 5),
            "recall@5": ev_recall_at_k(coverage, n, 5),
            "mrr@10": ev_reciprocal_rank(coverage, RANK_DEPTH),
            "ndcg@10": ev_ndcg_at_k(coverage, n, RANK_DEPTH),
            "context_recall": ev_context_recall(context, evidences),
            "context_tokens": count_tokens(context),
            "latency_ms": latency_ms,
            "first_relevant_rank": next((r for r, c in enumerate(coverage, 1) if c), None),
            "retrieved": [h.chunk_id for h in hits],
        })

    metrics = ["hit@1", "hit@5", "recall@5", "mrr@10", "ndcg@10", "context_recall", "context_tokens"]
    summary = {"config": cfg["name"], "questions": len(items)}
    summary.update({m: safe_mean(q[m] for q in per_question) for m in metrics})
    latencies = [q["latency_ms"] for q in per_question]
    summary["latency_p50_ms"] = percentile(latencies, 50)
    summary["latency_p95_ms"] = percentile(latencies, 95)

    def breakdown(key: str) -> dict:
        out = {}
        for value in sorted({q[key] for q in per_question if q[key]}):
            subset = [q for q in per_question if q[key] == value]
            out[value] = {
                "questions": len(subset),
                "hit@5": safe_mean(q["hit@5"] for q in subset),
                "mrr@10": safe_mean(q["mrr@10"] for q in subset),
                "context_recall": safe_mean(q["context_recall"] for q in subset),
            }
        return out

    summary["by_type"] = breakdown("type")
    summary["by_language"] = breakdown("language")
    return summary, per_question


def index_stats(collection: str, user_id: str) -> dict:
    texts, offset = [], None
    while True:
        points, offset = qdrant_client.scroll(
            collection_name=collection, scroll_filter=build_query_filter(user_id),
            limit=512, offset=offset, with_payload=["raw_text"], with_vectors=False,
        )
        texts += [p.payload["raw_text"] for p in points]
        if offset is None:
            break
    sizes = [count_tokens(t) for t in texts]
    return {"chunks": len(texts), "mean_tokens": safe_mean(sizes),
            "p95_tokens": percentile(sizes, 95)}


def check_evidence_reachable(items: list[dict], user_id: str) -> list[str]:
    """Evidence quotes found in no chunk of an index are labelling errors."""
    problems = []
    for collection in (QDRANT_COLLECTION, FIXED_COLLECTION):
        texts, offset = [], None
        while True:
            points, offset = qdrant_client.scroll(
                collection_name=collection, scroll_filter=build_query_filter(user_id),
                limit=512, offset=offset, with_payload=["raw_text"], with_vectors=False,
            )
            texts += [p.payload["raw_text"] for p in points]
            if offset is None:
                break
        for item in items:
            for ev in item["evidence"]:
                if not any(contains_evidence(t, ev) for t in texts):
                    problems.append(f"{item['id']} [{collection}] evidence not found: {ev[:70]!r}")
    return problems


def main(extra: bool, strict: bool) -> None:
    user_id = asyncio.run(eval_user_id())
    items = [i for i in load_golden() if i["type"] != "unanswerable"]
    if not qdrant_client.collection_exists(FIXED_COLLECTION):
        raise SystemExit("Fixed-size baseline index missing: run `python -m eval.build_fixed_index`.")

    problems = check_evidence_reachable(items, user_id)
    if problems:
        print("Evidence that no chunk contains (fix golden.jsonl):")
        print("\n".join("  " + p for p in problems))
        if strict:
            raise SystemExit(1)
        print()

    stats = {
        "hybrid_chunker": index_stats(QDRANT_COLLECTION, user_id),
        "fixed_size": index_stats(FIXED_COLLECTION, user_id),
    }
    print(f"Index sizes: hybrid chunker {stats['hybrid_chunker']['chunks']} chunks "
          f"(mean {stats['hybrid_chunker']['mean_tokens']:.0f} tokens), fixed-size "
          f"{stats['fixed_size']['chunks']} chunks (mean {stats['fixed_size']['mean_tokens']:.0f} tokens)\n")

    semantic_search("warm up", top_k=1, user_id=user_id)  # load models before timing

    summaries, details = [], {}
    for cfg in CONFIGS + (EXTRA_CONFIGS if extra else []):
        print(f"Evaluating {cfg['name']} on {len(items)} questions ...", flush=True)
        summary, per_question = evaluate_config(cfg, items, user_id)
        summaries.append(summary)
        details[cfg["name"]] = per_question

    print()
    print_table(
        summaries,
        ["config", "hit@1", "hit@5", "recall@5", "mrr@10", "ndcg@10",
         "context_recall", "context_tokens", "latency_p50_ms", "latency_p95_ms"],
    )
    path = save_results(
        "retrieval",
        {"rank_depth": RANK_DEPTH, "context_top_k": DEFAULT_TOP_K, "index_stats": stats,
         "label_problems": problems, "summary": summaries, "per_question": details},
    )
    print(f"\nSaved {path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Retrieval benchmark")
    parser.add_argument("--extra", action="store_true", help="also run reference configs")
    parser.add_argument("--strict", action="store_true", help="stop if evidence is unreachable")
    args = parser.parse_args()
    main(args.extra, args.strict)
