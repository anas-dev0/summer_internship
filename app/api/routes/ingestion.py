from fastapi import APIRouter, UploadFile, File, HTTPException, Depends, BackgroundTasks
from uuid import uuid4
from app.api.deps import get_db, get_current_user
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Annotated
from app.models.documents import Document
from app.models.users import User
from app.schemas.doc import doc_out
from app.services.s3_client import s3_client
from app.core.config import settings
from app.schemas.reponse import APIResponse
from app.services.ingestion_workflow.graph import ingestion_graph
from app.db.session import AsyncSessionLocal  # your session factory
import logging
from app.models.documents import document_status
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/documents", tags=["ingestion"])


async def run_ingestion(document_id, object_key: str):
    """
    Runs in the background, after the HTTP response has already been sent.
    Uses its own DB session since the request-scoped session is closed by then.
    """
    async with AsyncSessionLocal() as db:
        try:
            doc = await db.get(Document, document_id)
            if doc is None:
                logger.error(f"Document {document_id} vanished before ingestion could run")
                return

            doc.status = document_status.PROSSESING
            await db.commit()

            await ingestion_graph.ainvoke({"document": object_key , "document_id" : document_id})

            doc.status = document_status.COMPLETED
            await db.commit()
            print("workfow completed successfully")

        except Exception as e:
            logger.exception(f"Ingestion failed for document {document_id} ({object_key})")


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
    except Exception as e:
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
    except Exception as e:
        await db.rollback()
        # Row was never created, so clean up the orphaned S3 object.
        s3_client.delete_object(Bucket=settings.BUCKET_NAME, Key=object_key)
        logger.exception("Failed to create document record")
        raise HTTPException(status_code=500, detail="Failed to save document record")

    background_tasks.add_task(run_ingestion, new_doc.id, object_key)

    response = doc_out(
        document_name=file.filename,
        uploader=current_user.full_name,
        uploaded_at=new_doc.uploaded_at,
        s3_path=new_doc.s3_path,
    )
    return APIResponse(code=201, message="document uploaded successfully", data=response)