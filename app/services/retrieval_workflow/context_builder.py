"""
Pure retrieval helpers (no model / database imports) so they can be unit
tested without loading embeddings or connecting to Qdrant / FalkorDB.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

from qdrant_client.models import FieldCondition, Filter, MatchValue


@dataclass
class RetrievedChunk:
    chunk_id: str
    document_key: str
    index: int
    text: str
    score: float
    headings: list[str] = field(default_factory=list)
    # Text the chunk was embedded with (headings prepended by the chunker);
    # the reranker scores this so it sees the same context as the embedder.
    context_text: str = ""


def build_query_filter(
    user_id: Optional[str], document_key: Optional[str] = None
) -> Optional[Filter]:
    """Qdrant filter restricting a search to one user's (and optionally one document's) chunks."""
    conditions = []
    if user_id:
        conditions.append(
            FieldCondition(key="user_id", match=MatchValue(value=str(user_id)))
        )
    if document_key:
        conditions.append(
            FieldCondition(key="document_key", match=MatchValue(value=document_key))
        )
    return Filter(must=conditions) if conditions else None


def collect_context_chunks(
    hits: list[RetrievedChunk],
    fetch_neighbours: Optional[Callable[[str], dict]] = None,
) -> dict[str, dict[int, str]]:
    """
    Group hits (and, if `fetch_neighbours` is given, their PREV/NEXT chunks)
    by document: {document_key: {chunk_index: text}}. A chunk reached twice is
    kept once.
    """
    by_doc: dict[str, dict[int, str]] = {}
    for hit in hits:
        by_doc.setdefault(hit.document_key, {})[hit.index] = hit.text
        if fetch_neighbours is None:
            continue
        for neighbour in fetch_neighbours(hit.chunk_id).values():
            if neighbour.get("text") is not None and neighbour.get("index") is not None:
                by_doc[hit.document_key].setdefault(neighbour["index"], neighbour["text"])
    return by_doc


def format_context(by_doc: dict[str, dict[int, str]]) -> str:
    """
    Render per-document context blocks. Chunks are ordered by index,
    consecutive chunks are joined into one passage, and gaps are marked [...].
    """
    blocks = []
    for doc_key, index_to_text in by_doc.items():
        runs: list[list[int]] = []
        for idx in sorted(index_to_text):
            if runs and idx == runs[-1][-1] + 1:
                runs[-1].append(idx)
            else:
                runs.append([idx])

        run_texts = ["\n".join(index_to_text[i] for i in run) for run in runs]
        body = "\n\n[...]\n\n".join(run_texts)
        blocks.append(f"### Source: {doc_key}\n{body}")

    return "\n\n---\n\n".join(blocks)
