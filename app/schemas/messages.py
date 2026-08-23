from datetime import datetime
import uuid
from pydantic import BaseModel
from app.models.messages import MessageRole


class MessageCreate(BaseModel):
    content: str


class MessageRead(BaseModel):
    id: uuid.UUID
    role: MessageRole
    content: str
    created_at: datetime

    class Config:
        from_attributes = True