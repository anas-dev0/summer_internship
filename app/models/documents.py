from datetime import datetime
import uuid
from app.db.base_class import Base
from sqlalchemy import String, Text, Integer, Float, Boolean, ForeignKey, DateTime, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.users import User



class document_status(str,Enum):
    PROSSESING = "prossessing"
    COMPLETED = "completed"
    PENDING = "pending"
    FAILED = "failed"


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    document_name: Mapped[str] = mapped_column(String(255), nullable=False)
    s3_path: Mapped[str] = mapped_column(String(512), nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    status : Mapped[document_status] = mapped_column(String,nullable=False , default=document_status.PENDING)
    markdown : Mapped[str] = mapped_column(String , nullable=True)
    html : Mapped[str] = mapped_column(String , nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Ingestion metrics (filled by the ingestion workflow, used for KPIs)
    parsed_by: Mapped[str | None] = mapped_column(String(16), nullable=True)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    chunk_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    verification_corrected: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    processing_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    # FK to User
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    uploader: Mapped["User"] = relationship(back_populates="documents")