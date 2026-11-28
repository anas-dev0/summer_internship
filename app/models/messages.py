from datetime import datetime
import enum
import uuid
from app.db.base_class import Base
from sqlalchemy import String, SmallInteger, Text, ForeignKey, Enum, DateTime, func, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.conversations import Conversation

class MessageRole(str, enum.Enum):
    SYSTEM = "system"
    ASSISTANT = "assistant"
    USER = "user"
    TOOL = "tool"



class Message(Base):
    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    role: Mapped[MessageRole] = mapped_column(
        Enum(MessageRole, native_enum=False), nullable=False
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Langfuse trace that produced this (assistant) message, and the user's
    # rating of it: 1 = thumbs up, -1 = thumbs down, NULL = not rated.
    trace_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    feedback: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    # Chat model ("provider:model") that generated an assistant message.
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)

    # Foreign Key pointing to the parent Conversation
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    conversation: Mapped["Conversation"] = relationship(back_populates="messages")

# Composite index for ultra-fast ordered queries by conversation
Index("ix_messages_conversation_created", Message.conversation_id, Message.created_at)