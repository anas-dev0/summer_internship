from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Optional

from qdrant_client.models import Filter, FieldCondition, MatchValue

from app.services.shared_clients import (
    embedding_model,
    qdrant_client,
    falkor_graph,
    QDRANT_COLLECTION,
)

logger = logging.getLogger(__name__)

DEFAULT_TOP_K = 5
SCORE_THRESHOLD = 0.5  # tune against your embedding model / domain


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
    """Dense semantic search over Qdrant, optionally scoped to one document."""
    vector = embedding_model.encode([query], normalize_embeddings=True)[0].tolist()

    query_filter = None
    if document_key:
        query_filter = Filter(
            must=[FieldCondition(key="document_key", match=MatchValue(value=document_key))]
        )

    response = qdrant_client.query_points(
        collection_name=QDRANT_COLLECTION,
        query=vector,
        limit=top_k,
        query_filter=query_filter,
        score_threshold=SCORE_THRESHOLD,
        with_payload=True,
    )

    results = []
    for point in response.points:
        payload = point.payload or {}
        try:
            results.append(
                RetrievedChunk(
                    chunk_id=payload["chunk_id"],
                    document_key=payload["document_key"],
                    index=payload["chunk_index"],
                    text=payload["raw_text"],
                    score=point.score,
                    headings=(payload.get("meta") or {}).get("headings", []),
                )
            )
        except KeyError:
            logger.warning("Skipping malformed Qdrant payload: %s", payload)

    return results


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