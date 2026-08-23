from datetime import datetime
import uuid
from pydantic import BaseModel


class ConversationCreate(BaseModel):
    title: str | None = "untitled"


class ConversationRead(BaseModel):
    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True