from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Optional
from sentence_transformers import CrossEncoder
from qdrant_client.models import Filter, FieldCondition, MatchValue ,Prefetch, FusionQuery, Fusion, SparseVector

from app.services.shared_clients import (
    embedding_model,
    sparse_model,
    qdrant_client,
    falkor_graph,
    QDRANT_COLLECTION,
)

logger = logging.getLogger(__name__)

DEFAULT_TOP_K = 5
SCORE_THRESHOLD = 0.5  # tune against your embedding model / domain
FETCH_K_MULTIPLIER = 4 
reranker = CrossEncoder("BAAI/bge-reranker-base" , local_files_only=True)

@dataclass
class RetrievedChunk:
    chunk_id: str
    document_key: str
    index: int
    text: str
    score: float
    headings: list[str] = field(default_factory=list)


def semantic_search(
    query: str,
    top_k: int = DEFAULT_TOP_K,
    document_key: Optional[str] = None,
) -> list[RetrievedChunk]:
    """Hybrid dense+sparse search over Qdrant (RRF fusion), reranked with a cross-encoder."""
    dense_vector = embedding_model.encode([query], normalize_embeddings=True)[0].tolist()
    sparse_vector = next(sparse_model.embed([query]))

    query_filter = None
    if document_key:
        query_filter = Filter(
            must=[FieldCondition(key="document_key", match=MatchValue(value=document_key))]
        )

    fetch_k = top_k * FETCH_K_MULTIPLIER

    response = qdrant_client.query_points(
        collection_name=QDRANT_COLLECTION,
        prefetch=[
            Prefetch(
                query=dense_vector,
                using="dense",
                filter=query_filter,
                limit=fetch_k,
            ),
            Prefetch(
                query=SparseVector(
                    indices=sparse_vector.indices.tolist(),
                    values=sparse_vector.values.tolist(),
                ),
                using="sparse",
                filter=query_filter,
                limit=fetch_k,
            ),
        ],
        query=FusionQuery(fusion=Fusion.RRF),
        limit=fetch_k,          # keep a wider candidate pool for the reranker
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
                    score=point.score,   # RRF score, will be overwritten below
                    headings=(payload.get("meta") or {}).get("headings", []),
                )
            )
        except KeyError:
            logger.warning("Skipping malformed Qdrant payload: %s", payload)

    if not candidates:
        return []

    return _rerank(query, candidates, top_k)


def _rerank(query: str, candidates: list[RetrievedChunk], top_k: int) -> list[RetrievedChunk]:
    """Score (query, chunk_text) pairs with the cross-encoder and keep the top_k."""
    pairs = [(query, c.text) for c in candidates]
    scores = reranker.predict(pairs)

    for chunk, score in zip(candidates, scores):
        chunk.score = float(score)

    candidates.sort(key=lambda c: c.score, reverse=True)
    return candidates[:top_k]

def _fetch_adjacent(chunk_id: str) -> dict:
    """
    Pull the immediate PREV/NEXT neighbours of a chunk from FalkorDB.
    First/last chunks in a document naturally have only one neighbour —
    OPTIONAL MATCH returns null for the missing side, so no special-casing
    is needed here.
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
    For each semantic hit, pull its FalkorDB neighbours and merge everything
    into de-duplicated, per-document context blocks ordered by chunk index.
    Overlapping windows from multiple hits collapse so the same chunk never
    appears twice, and consecutive chunks are joined into one continuous
    passage instead of being repeated as separate fragments.
    """
    by_doc: dict[str, dict[int, str]] = {}

    for hit in hits:
        by_doc.setdefault(hit.document_key, {})[hit.index] = hit.text
        for neighbour in _fetch_adjacent(hit.chunk_id).values():
            if neighbour["text"] is not None:
                by_doc[hit.document_key].setdefault(neighbour["index"], neighbour["text"])

    blocks = []
    for doc_key, index_to_text in by_doc.items():
        sorted_indices = sorted(index_to_text)

        runs: list[list[int]] = []
        for idx in sorted_indices:
            if runs and idx == runs[-1][-1] + 1:
                runs[-1].append(idx)
            else:
                runs.append([idx])

        run_texts = ["\n".join(index_to_text[i] for i in run) for run in runs]
        body = "\n\n[...]\n\n".join(run_texts)
        blocks.append(f"### Source: {doc_key}\n{body}")

    return "\n\n---\n\n".join(blocks)


def retrieve_context(
    query: str,
    top_k: int = DEFAULT_TOP_K,
    document_key: Optional[str] = None,
) -> str:
    """Full pipeline: semantic search -> neighbour expansion -> formatted context."""
    hits = semantic_search(query, top_k=top_k, document_key=document_key)
    if not hits:
        return ""
    result = expand_with_context(hits)
    print(result)
    return result