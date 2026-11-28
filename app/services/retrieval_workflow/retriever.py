from __future__ import annotations

import logging
from typing import Literal, Optional

from qdrant_client.models import Fusion, FusionQuery, Prefetch, SparseVector
from sentence_transformers import CrossEncoder

from app.services.observability import span
from app.services.retrieval_workflow.context_builder import (
    RetrievedChunk,
    build_query_filter,
    collect_context_chunks,
    format_context,
)
from app.services.shared_clients import (
    QDRANT_COLLECTION,
    embedding_model,
    falkor_graph,
    qdrant_client,
    sparse_model,
)

logger = logging.getLogger(__name__)

DEFAULT_TOP_K = 5
FETCH_K_MULTIPLIER = 4
reranker = CrossEncoder("BAAI/bge-reranker-base", local_files_only=True)

SearchMode = Literal["dense", "sparse", "hybrid"]

__all__ = [
    "RetrievedChunk",
    "semantic_search",
    "expand_with_context",
    "retrieve_context",
    "fetch_adjacent",
]


def semantic_search(
    query: str,
    top_k: int = DEFAULT_TOP_K,
    document_key: Optional[str] = None,
    *,
    user_id: Optional[str] = None,
    mode: SearchMode = "hybrid",
    rerank: bool = True,
    trace_id: Optional[str] = None,
    collection: str = QDRANT_COLLECTION,
) -> list[RetrievedChunk]:
    """
    Search Qdrant and return the top_k chunks.

    mode="hybrid" (default) fuses dense BGE-M3 and sparse BM25 results with
    reciprocal rank fusion; "dense" / "sparse" use a single retriever (used by
    the evaluation ablations). `collection` lets the evaluation search an
    alternative index (e.g. fixed-size chunks). With rerank=True a wider candidate pool
    (top_k * FETCH_K_MULTIPLIER) is rescored by the BGE cross-encoder.
    """
    with span(
        "semantic_search",
        trace_id=trace_id,
        as_type="retriever",
        input={"query": query, "document_key": document_key},
        metadata={"mode": mode, "rerank": rerank, "top_k": top_k},
    ) as obs:
        query_filter = build_query_filter(user_id, document_key)
        fetch_k = top_k * FETCH_K_MULTIPLIER if rerank else top_k

        with span("embed_query", as_type="embedding"):
            dense_vector = None
            sparse_query = None
            if mode in ("dense", "hybrid"):
                dense_vector = embedding_model.encode(
                    [query], normalize_embeddings=True
                )[0].tolist()
            if mode in ("sparse", "hybrid"):
                sparse_vector = next(sparse_model.embed([query]))
                sparse_query = SparseVector(
                    indices=sparse_vector.indices.tolist(),
                    values=sparse_vector.values.tolist(),
                )

        with span("qdrant_search", metadata={"mode": mode, "limit": fetch_k}):
            if mode == "hybrid":
                response = qdrant_client.query_points(
                    collection_name=collection,
                    prefetch=[
                        Prefetch(query=dense_vector, using="dense", filter=query_filter, limit=fetch_k),
                        Prefetch(query=sparse_query, using="sparse", filter=query_filter, limit=fetch_k),
                    ],
                    query=FusionQuery(fusion=Fusion.RRF),
                    limit=fetch_k,
                    with_payload=True,
                )
            else:
                response = qdrant_client.query_points(
                    collection_name=collection,
                    query=dense_vector if mode == "dense" else sparse_query,
                    using=mode,
                    query_filter=query_filter,
                    limit=fetch_k,
                    with_payload=True,
                )

        candidates = []
        for point in response.points:
            payload = point.payload or {}
            try:
                candidates.append(
                    RetrievedChunk(
                        chunk_id=payload["chunk_id"],
                        document_key=payload["document_key"],
                        index=payload["chunk_index"],
                        text=payload["raw_text"],
                        score=point.score,
                        headings=(payload.get("meta") or {}).get("headings", []),
                        context_text=payload.get("contextualzed_text") or "",
                    )
                )
            except KeyError:
                logger.warning("Skipping malformed Qdrant payload: %s", payload)

        if rerank and candidates:
            with span("rerank", metadata={"candidates": len(candidates)}):
                hits = _rerank(query, candidates, top_k)
        else:
            hits = candidates[:top_k]

        if obs is not None:
            obs.update(
                output=[
                    {"chunk_id": h.chunk_id, "score": round(h.score, 4)} for h in hits
                ]
            )
        return hits


def _rerank(query: str, candidates: list[RetrievedChunk], top_k: int) -> list[RetrievedChunk]:
    """
    Score (query, chunk) pairs with the cross-encoder and keep the top_k.
    Chunks are scored with the same contextualised text they were embedded
    with (section headings + text): scoring the bare text hides context such
    as which section a table row belongs to.
    """
    pairs = [(query, c.context_text or c.text) for c in candidates]
    scores = reranker.predict(pairs)

    for chunk, score in zip(candidates, scores):
        chunk.score = float(score)

    candidates.sort(key=lambda c: c.score, reverse=True)
    return candidates[:top_k]


def fetch_adjacent(chunk_id: str) -> dict:
    """
    Pull the immediate PREV/NEXT neighbours of a chunk from FalkorDB.
    First/last chunks in a document naturally have only one neighbour —
    OPTIONAL MATCH returns null for the missing side.
    """
    try:
        result = falkor_graph.query(
            """
            MATCH (c:Chunk {id: $id})
            OPTIONAL MATCH (c)-[:PREV]->(p)
            OPTIONAL MATCH (c)-[:NEXT]->(n)
            RETURN p.id AS prev_id, p.text AS prev_text, p.index AS prev_index,
                   n.id AS next_id, n.text AS next_text, n.index AS next_index
            """,
            {"id": chunk_id},
        )
    except Exception:
        logger.exception("FalkorDB neighbour lookup failed for chunk %s", chunk_id)
        return {}

    if not result.result_set:
        return {}

    prev_id, prev_text, prev_index, next_id, next_text, next_index = result.result_set[0]
    neighbours = {}
    if prev_id is not None:
        neighbours["prev"] = {"chunk_id": prev_id, "text": prev_text, "index": prev_index}
    if next_id is not None:
        neighbours["next"] = {"chunk_id": next_id, "text": next_text, "index": next_index}
    return neighbours


def expand_with_context(hits: list[RetrievedChunk]) -> str:
    """
    For each hit, pull its FalkorDB neighbours and merge everything into
    de-duplicated, per-document context blocks ordered by chunk index.
    """
    with span("graph_expansion", metadata={"hits": len(hits)}):
        return format_context(collect_context_chunks(hits, fetch_adjacent))


def retrieve_context(
    query: str,
    top_k: int = DEFAULT_TOP_K,
    document_key: Optional[str] = None,
    *,
    user_id: Optional[str] = None,
    trace_id: Optional[str] = None,
) -> str:
    """Full pipeline: hybrid search -> rerank -> neighbour expansion -> formatted context."""
    with span(
        "retrieve_context", trace_id=trace_id, as_type="retriever", input={"query": query}
    ) as obs:
        hits = semantic_search(
            query, top_k=top_k, document_key=document_key, user_id=user_id
        )
        context = expand_with_context(hits) if hits else ""
        if obs is not None:
            obs.update(output={"hits": len(hits), "context_chars": len(context)})
        return context
