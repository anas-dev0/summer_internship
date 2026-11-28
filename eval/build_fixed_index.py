"""
Baseline index for the retrieval benchmark: "traditional RAG" fixed-size
chunking of the same extracted Markdown that the production pipeline uses.

Each evaluation document's Markdown (stored by ingestion) is cut into windows
of --size BGE-M3 tokens with --overlap tokens of overlap, embedded with the
same BGE-M3 (dense) and BM25 (sparse) models, and written to a separate Qdrant
collection that only the evaluation reads. No headings are prepended
(no contextualisation): that is part of what the hybrid chunker adds.

    docker compose exec api python -m eval.build_fixed_index [--size 512 --overlap 64]
"""
from __future__ import annotations

import argparse
import asyncio
import uuid

from qdrant_client.models import Distance, PointStruct, SparseVector, SparseVectorParams, VectorParams
from sqlalchemy import select
from transformers import AutoTokenizer

from app.db.session import AsyncSessionLocal
from app.models.documents import Document, document_status
from app.services.shared_clients import EMBEDDING_DIM, embedding_model, qdrant_client, sparse_model
from eval.common import FIXED_COLLECTION
from eval.ingest_corpus import get_or_create_eval_user
from eval.metrics import safe_mean

NAMESPACE = uuid.UUID("c1a5c1a5-0000-4000-8000-0000000f12ed")


def fixed_windows(text: str, tokenizer, size: int, overlap: int) -> list[str]:
    """Split `text` into windows of `size` tokens overlapping by `overlap`,
    returned as the original character spans (not re-decoded text)."""
    enc = tokenizer(text, add_special_tokens=False, return_offsets_mapping=True)
    offsets = enc["offset_mapping"]
    step = max(1, size - overlap)
    windows = []
    for start in range(0, len(offsets), step):
        span = offsets[start:start + size]
        if not span:
            break
        chunk = text[span[0][0]:span[-1][1]].strip()
        if chunk:
            windows.append(chunk)
        if start + size >= len(offsets):
            break
    return windows


async def load_documents() -> tuple[str, list[Document]]:
    user = await get_or_create_eval_user()
    async with AsyncSessionLocal() as db:
        docs = (
            await db.execute(
                select(Document).where(
                    Document.user_id == user.id,
                    Document.status == document_status.COMPLETED,
                )
            )
        ).scalars().all()
    return str(user.id), [d for d in docs if d.markdown]


def main(size: int, overlap: int) -> None:
    user_id, docs = asyncio.run(load_documents())
    if not docs:
        raise SystemExit("No ingested evaluation documents; run eval.ingest_corpus first.")

    tokenizer = AutoTokenizer.from_pretrained("BAAI/bge-m3", local_files_only=True)
    if qdrant_client.collection_exists(FIXED_COLLECTION):
        qdrant_client.delete_collection(FIXED_COLLECTION)
    qdrant_client.create_collection(
        collection_name=FIXED_COLLECTION,
        vectors_config={"dense": VectorParams(size=EMBEDDING_DIM, distance=Distance.COSINE)},
        sparse_vectors_config={"sparse": SparseVectorParams()},
    )

    sizes = []
    total = 0
    for doc in docs:
        chunks = fixed_windows(doc.markdown, tokenizer, size, overlap)
        dense = embedding_model.encode(chunks, normalize_embeddings=True, batch_size=16)
        sparse = list(sparse_model.embed(chunks))
        points = []
        for i, (text, dvec, svec) in enumerate(zip(chunks, dense, sparse)):
            chunk_id = f"{doc.s3_path}::fixed::{i}"
            points.append(PointStruct(
                id=str(uuid.uuid5(NAMESPACE, chunk_id)),
                vector={
                    "dense": dvec.tolist(),
                    "sparse": SparseVector(indices=svec.indices.tolist(), values=svec.values.tolist()),
                },
                payload={
                    "chunk_id": chunk_id,
                    "raw_text": text,
                    "meta": {"headings": []},
                    "document_key": doc.s3_path,
                    "user_id": user_id,
                    "chunk_index": i,
                },
            ))
            sizes.append(len(tokenizer(text, add_special_tokens=False)["input_ids"]))
        qdrant_client.upsert(collection_name=FIXED_COLLECTION, points=points)
        total += len(points)
        print(f"{len(points):5} fixed chunks  {doc.document_name}", flush=True)

    print(f"\n{total} chunks of <= {size} tokens (overlap {overlap}), "
          f"mean {safe_mean(sizes):.0f} tokens -> collection '{FIXED_COLLECTION}'")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build the fixed-size chunking baseline index")
    parser.add_argument("--size", type=int, default=512, help="tokens per chunk (BGE-M3 tokenizer)")
    parser.add_argument("--overlap", type=int, default=64, help="tokens shared by consecutive chunks")
    args = parser.parse_args()
    main(args.size, args.overlap)
