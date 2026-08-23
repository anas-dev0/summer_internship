from datetime import datetime
import uuid
from app.db.base_class import Base
from sqlalchemy import String, ForeignKey, DateTime, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from enum import Enum
from sqlalchemy import Enum as sqlenum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.users import User



class document_status(str,Enum):
    PROSSESING = "prossessing"
    COMPLETED = "completed"
    PENDING = "pending"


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
    # FK to User
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    uploader: Mapped["User"] = relationship(back_populates="documents")