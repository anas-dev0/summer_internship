import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class doc_out(BaseModel):
    id: Optional[uuid.UUID] = None
    document_name: str
    uploader: str
    s3_path: str
    uploaded_at: datetime
    status: Optional[str] = None


class DocumentRead(BaseModel):
    id: uuid.UUID
    document_name: str
    status: str
    uploaded_at: datetime
    chunk_count: Optional[int] = None
    page_count: Optional[int] = None
    parsed_by: Optional[str] = None
    processing_seconds: Optional[float] = None
    error: Optional[str] = None

    class Config:
        from_attributes = True


class ChatModelOption(BaseModel):
    id: str
    label: str
    provider: str
    default: bool
    available: bool
