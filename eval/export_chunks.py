"""
Export the evaluation user's chunks from Qdrant to eval/data/chunks.jsonl.

This file is the source material for writing the golden Q&A set (each
question points at the chunk indices that answer it) and lets the eval
resolve file names to the current document keys.

    docker compose exec api python -m eval.export_chunks
"""
from __future__ import annotations

import asyncio
import os
import re
from collections import Counter

from app.services.retrieval_workflow.context_builder import build_query_filter
from app.services.shared_clients import QDRANT_COLLECTION, qdrant_client
from eval.common import CHUNKS_PATH, write_jsonl
from eval.ingest_corpus import eval_user_id

_KEY_PREFIX = re.compile(r"^[0-9a-f-]{36}_")


def doc_name_from_key(document_key: str) -> str:
    """documents/<uuid>_<file name> -> <file name>"""
    return _KEY_PREFIX.sub("", os.path.basename(document_key))


def main() -> None:
    user_id = asyncio.run(eval_user_id())
    rows = []
    offset = None
    while True:
        points, offset = qdrant_client.scroll(
            collection_name=QDRANT_COLLECTION,
            scroll_filter=build_query_filter(user_id),
            limit=256,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )
        for p in points:
            payload = p.payload or {}
            rows.append(
                {
                    "doc_name": doc_name_from_key(payload["document_key"]),
                    "chunk_index": payload["chunk_index"],
                    "chunk_id": payload["chunk_id"],
                    "document_key": payload["document_key"],
                    "headings": (payload.get("meta") or {}).get("headings") or [],
                    "text": payload["raw_text"],
                }
            )
        if offset is None:
            break

    rows.sort(key=lambda r: (r["doc_name"], r["chunk_index"]))
    write_jsonl(CHUNKS_PATH, rows)

    counts = Counter(r["doc_name"] for r in rows)
    for name, n in sorted(counts.items()):
        print(f"{n:5} chunks  {name}")
    print(f"\nWrote {len(rows)} chunks to {CHUNKS_PATH}")


if __name__ == "__main__":
    main()
