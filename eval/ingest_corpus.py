"""
Ingest every file in eval/corpus/ for the dedicated evaluation user, through
the exact same code path as a real upload (`run_ingestion`), and record the
ingestion KPIs.

    docker compose exec api python -m eval.ingest_corpus [--reset]

Resumable: files already ingested successfully are skipped and failed ones
are retried, so on the Gemini free tier (one verification request per
document) you can simply re-run it the next day if the quota runs out.

--reset first deletes the evaluation user's previous documents from
PostgreSQL, Qdrant and FalkorDB (other users are never touched).
"""
from __future__ import annotations

import argparse
import asyncio
import mimetypes
import secrets
import uuid

from qdrant_client.models import FilterSelector
from sqlalchemy import delete, select

from app.api.routes.auth import get_password_hash
from app.api.routes.ingestion import run_ingestion
from app.core.config import settings
from app.db.init_db import init_db
from app.db.session import AsyncSessionLocal
from app.models.documents import Document, document_status
from app.models.users import User
from app.services.observability import flush
from app.services.retrieval_workflow.context_builder import build_query_filter
from app.services.s3_client import s3_client
from app.services.shared_clients import QDRANT_COLLECTION, falkor_graph, qdrant_client
from eval.common import (
    CORPUS_DIR,
    EVAL_USER_EMAIL,
    EVAL_USER_NAME,
    print_table,
    quota_error_kind,
    save_results,
)
from eval.metrics import percentile, rate, safe_mean

SUPPORTED = {".pdf", ".png", ".jpg", ".jpeg", ".txt", ".docx"}


async def get_or_create_eval_user() -> User:
    async with AsyncSessionLocal() as db:
        user = (
            await db.execute(select(User).where(User.email == EVAL_USER_EMAIL))
        ).scalar_one_or_none()
        if user is None:
            user = User(
                email=EVAL_USER_EMAIL,
                full_name=EVAL_USER_NAME,
                # Nobody logs in as this user; random unusable password.
                hashed_password=get_password_hash(secrets.token_urlsafe(32)),
            )
            db.add(user)
            await db.commit()
            await db.refresh(user)
        return user


async def eval_user_id() -> str:
    return str((await get_or_create_eval_user()).id)


def _delete_from_stores(user_id: str, doc: Document) -> None:
    qdrant_client.delete(
        collection_name=QDRANT_COLLECTION,
        points_selector=FilterSelector(filter=build_query_filter(user_id, doc.s3_path)),
    )
    falkor_graph.query(
        """
        MATCH (d:Document {key: $key})
        OPTIONAL MATCH (d)-[:CONTAINS]->(c:Chunk)
        DETACH DELETE c, d
        """,
        {"key": doc.s3_path},
    )
    try:
        s3_client.delete_object(Bucket=settings.BUCKET_NAME, Key=doc.s3_path)
    except Exception:
        pass


async def delete_documents(user: User, docs: list[Document]) -> None:
    for doc in docs:
        _delete_from_stores(str(user.id), doc)
    async with AsyncSessionLocal() as db:
        await db.execute(delete(Document).where(Document.id.in_([d.id for d in docs])))
        await db.commit()


async def eval_documents(user: User) -> list[Document]:
    async with AsyncSessionLocal() as db:
        return list(
            (await db.execute(select(Document).where(Document.user_id == user.id))).scalars().all()
        )


async def reset(user: User) -> None:
    docs = await eval_documents(user)
    await delete_documents(user, docs)
    print(f"Reset: removed {len(docs)} previous evaluation documents.")


async def ingest_file(user: User, path) -> uuid.UUID:
    object_key = f"documents/{uuid.uuid4()}_{path.name}"
    with path.open("rb") as f:
        s3_client.upload_fileobj(
            f,
            settings.BUCKET_NAME,
            object_key,
            ExtraArgs={"ContentType": mimetypes.guess_type(path.name)[0] or "application/octet-stream"},
        )
    async with AsyncSessionLocal() as db:
        doc = Document(
            document_name=path.name,
            s3_path=object_key,
            user_id=user.id,
            status=document_status.PENDING,
        )
        db.add(doc)
        await db.commit()
        await db.refresh(doc)
    print(f"Ingesting {path.name} ...", flush=True)
    await run_ingestion(doc.id, object_key, user.id)
    return doc.id


async def main(do_reset: bool) -> None:
    await init_db()
    files = sorted(p for p in CORPUS_DIR.iterdir() if p.suffix.lower() in SUPPORTED)
    if not files:
        raise SystemExit(f"No documents in {CORPUS_DIR} (supported: {sorted(SUPPORTED)})")

    user = await get_or_create_eval_user()
    if do_reset:
        await reset(user)

    existing = await eval_documents(user)
    completed = {d.document_name for d in existing if d.status == document_status.COMPLETED}
    stale = [d for d in existing if d.status != document_status.COMPLETED]
    if stale:  # failed or interrupted runs: clean up and retry those files
        await delete_documents(user, stale)

    for path in files:
        if path.name in completed:
            print(f"Skipping {path.name} (already ingested)")
            continue
        doc_id = await ingest_file(user, path)
        async with AsyncSessionLocal() as db:
            doc = await db.get(Document, doc_id)
        if doc.status == document_status.FAILED:
            print(f"  failed: {doc.error[:200]}")
            if quota_error_kind(doc.error) == "daily":
                print("\nDaily Gemini quota reached. Run this command again tomorrow: "
                      "finished documents are kept and the rest will be ingested.")
                return

    docs = [d for d in await eval_documents(user) if d.document_name in {p.name for p in files}]

    rows = [
        {
            "document": d.document_name,
            "status": d.status,
            "parsed_by": d.parsed_by,
            "pages": d.page_count,
            "chunks": d.chunk_count,
            "corrected": d.verification_corrected,
            "seconds": d.processing_seconds,
            "s_per_page": (d.processing_seconds / d.page_count)
            if d.processing_seconds and d.page_count
            else None,
            "error": d.error,
        }
        for d in docs
    ]
    ok = [r for r in rows if r["status"] == document_status.COMPLETED]

    def by_path(kind: str) -> dict:
        subset = [r for r in ok if r["parsed_by"] == kind]
        return {
            "documents": len(subset),
            "mean_seconds_per_page": safe_mean(r["s_per_page"] for r in subset),
        }

    summary = {
        "documents": len(rows),
        "success_rate": len(ok) / len(rows),
        "total_pages": sum(r["pages"] or 0 for r in ok),
        "total_chunks": sum(r["chunks"] or 0 for r in ok),
        "mean_chunks_per_document": safe_mean(r["chunks"] for r in ok),
        "verification_correction_rate": rate(r["corrected"] for r in ok),
        "seconds_p50": percentile([r["seconds"] for r in ok], 50),
        "seconds_p95": percentile([r["seconds"] for r in ok], 95),
        "mean_seconds_per_page": safe_mean(r["s_per_page"] for r in ok),
        "ocr_path": by_path("ocr"),
        "text_path": by_path("non_ocr"),
    }

    print()
    print_table(rows, ["document", "status", "parsed_by", "pages", "chunks", "corrected", "seconds", "s_per_page"])
    print()
    for k, v in summary.items():
        print(f"{k:32} {v}")
    path = save_results("ingestion", {"summary": summary, "documents": rows})
    print(f"\nSaved {path}")
    print("Next: python -m eval.export_chunks")
    flush()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--reset", action="store_true", help="delete previous eval documents first")
    args = parser.parse_args()
    asyncio.run(main(args.reset))
