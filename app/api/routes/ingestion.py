from fastapi import APIRouter, UploadFile, File, HTTPException, Depends, BackgroundTasks
from uuid import uuid4
from app.api.deps import get_db, get_current_user
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Annotated
from app.models.documents import Document
from app.models.users import User
from app.schemas.doc import DocumentRead, doc_out
from sqlalchemy import select
from app.services.s3_client import s3_client
from app.core.config import settings
from app.schemas.reponse import APIResponse
from app.services.ingestion_workflow.graph import ingestion_graph
from app.db.session import AsyncSessionLocal  # your session factory
import logging
import os
import time
from app.models.documents import document_status
from app.services.observability import langchain_config, new_trace_id, score
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/documents", tags=["ingestion"])


async def run_ingestion(document_id, object_key: str, user_id) -> None:
    """
    Runs in the background, after the HTTP response has already been sent.
    Uses its own DB session since the request-scoped session is closed by then.

    Every run is one Langfuse trace (each LangGraph node is a span), and its
    KPIs (duration, pages, chunks, OCR path, whether Gemini corrected the
    extraction, success/failure) are stored on the document row as well.
    """
    trace_id = new_trace_id()
    config = langchain_config(
        trace_id=trace_id,
        trace_name="ingestion",
        user_id=str(user_id),
        tags=["ingestion"],
        metadata={"document_id": str(document_id), "file": os.path.basename(object_key)},
    )
    started = time.perf_counter()

    async with AsyncSessionLocal() as db:
        doc = await db.get(Document, document_id)
        if doc is None:
            logger.error("Document %s vanished before ingestion could run", document_id)
            return

        doc.status = document_status.PROSSESING
        doc.error = None
        await db.commit()

        try:
            final_state = await ingestion_graph.ainvoke(
                {"document": object_key, "document_id": document_id, "user_id": str(user_id)},
                config=config,
            )
        except Exception as exc:
            logger.exception("Ingestion failed for document %s (%s)", document_id, object_key)
            doc.status = document_status.FAILED
            doc.error = f"{type(exc).__name__}: {exc}"[:2000]
            doc.processing_seconds = time.perf_counter() - started
            await db.commit()
            score(trace_id, "ingestion_success", 0, comment=doc.error)
            return

        elapsed = time.perf_counter() - started
        chunks = final_state.get("chunks") or []
        doc.status = document_status.COMPLETED
        doc.parsed_by = final_state.get("parsed_by")
        doc.page_count = final_state.get("page_count")
        doc.chunk_count = len(chunks)
        doc.verification_corrected = final_state.get("verification_corrected")
        doc.processing_seconds = elapsed
        await db.commit()
        logger.info(
            "Ingested %s in %.1fs (%s chunks, parsed_by=%s)",
            object_key, elapsed, len(chunks), doc.parsed_by,
        )

    score(trace_id, "ingestion_success", 1)
    score(trace_id, "ingestion_seconds", elapsed)
    score(trace_id, "chunk_count", len(chunks))
    if final_state.get("page_count"):
        score(trace_id, "seconds_per_page", elapsed / final_state["page_count"])
    if final_state.get("verification_corrected") is not None:
        score(trace_id, "verification_corrected", int(final_state["verification_corrected"]))


@router.post("/upload", response_model=APIResponse[doc_out])
async def upload_document(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
):
    object_key = f"documents/{uuid4()}_{file.filename}"

    try:
        s3_client.upload_fileobj(
            file.file,
            settings.BUCKET_NAME,
            object_key,
            ExtraArgs={
                "ContentType": file.content_type,
            },
        )
    except Exception:
        logger.exception(f"S3 upload failed for {object_key}")
        raise HTTPException(status_code=500, detail="Failed to upload file")

    try:
        new_doc = Document(
            document_name=file.filename,
            s3_path=object_key,
            user_id=current_user.id,
            status=document_status.PENDING,
        )
        db.add(new_doc)
        await db.commit()
        await db.refresh(new_doc)
    except Exception:
        await db.rollback()
        # Row was never created, so clean up the orphaned S3 object.
        s3_client.delete_object(Bucket=settings.BUCKET_NAME, Key=object_key)
        logger.exception("Failed to create document record")
        raise HTTPException(status_code=500, detail="Failed to save document record")

    background_tasks.add_task(run_ingestion, new_doc.id, object_key, current_user.id)

    response = doc_out(
        id=new_doc.id,
        status=new_doc.status,
        document_name=file.filename,
        uploader=current_user.full_name,
        uploaded_at=new_doc.uploaded_at,
        s3_path=new_doc.s3_path,
    )
    return APIResponse(code=201, message="document uploaded successfully", data=response)


@router.get("", response_model=list[DocumentRead])
async def list_documents(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """The current user's documents, newest first, with ingestion status."""
    result = await db.execute(
        select(Document)
        .where(Document.user_id == current_user.id)
        .order_by(Document.uploaded_at.desc())
    )
    return result.scalars().all()
