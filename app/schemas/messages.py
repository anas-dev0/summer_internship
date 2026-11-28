from datetime import datetime
import uuid
from typing import Literal
from pydantic import BaseModel, Field
from app.models.messages import MessageRole


class MessageCreate(BaseModel):
    content: str
    # Optional chat model ("provider:model") from GET /models; default if omitted.
    model: str | None = Field(default=None, max_length=128)


class MessageFeedback(BaseModel):
    value: Literal[1, -1]
    comment: str | None = Field(default=None, max_length=2000)


class MessageRead(BaseModel):
    id: uuid.UUID
    role: MessageRole
    content: str
    created_at: datetime
    feedback: int | None = None
    model: str | None = None

    class Config:
        from_attributes = True