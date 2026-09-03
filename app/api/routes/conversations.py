from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import logging
from app.api.deps import get_current_user, get_db
from app.models.users import User
from app.models.conversations import Conversation
from app.models.messages import Message, MessageRole
from app.schemas.conversations import ConversationCreate, ConversationRead
from app.schemas.messages import MessageCreate, MessageRead
from app.services.retrieval_workflow.agent import generate_reply , stream_reply
from collections.abc import AsyncIterable
from fastapi.sse import EventSourceResponse, ServerSentEvent
from app.db.session import AsyncSessionLocal
from app.services.create_title import generate_title
from app.services.conversation_context import build_agent_messages
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.post("", response_model=ConversationRead, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: ConversationCreate | None = "untitled",
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conversation = Conversation(
        user_id=current_user.id,
        title=(payload.title if payload and payload.title else "New Conversation"),
    )
    db.add(conversation)
    await db.commit()
    await db.refresh(conversation)
    return conversation


@router.get("", response_model=list[ConversationRead])
async def list_conversations(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Conversation)
        .where(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
    )
    return result.scalars().all()


async def _get_owned_conversation(
    conversation_id: uuid.UUID, db: AsyncSession, current_user: User
) -> Conversation:
    conversation = await db.get(Conversation, conversation_id)
    if conversation is None or conversation.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conversation


@router.get("/{conversation_id}/messages", response_model=list[MessageRead])
async def get_messages(
    conversation_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    await _get_owned_conversation(conversation_id, db, current_user)
    result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc())
    )
    return result.scalars().all()


@router.post(
    "/{conversation_id}/messages",
    response_model=MessageRead,
    status_code=status.HTTP_201_CREATED,
)
async def send_message(
    conversation_id: uuid.UUID,
    payload: MessageCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conversation = await _get_owned_conversation(conversation_id, db, current_user)

    result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc())
    )
    history = result.scalars().all()

    # Persist the user's turn first (flush only — not committed yet, so it
    # rolls back cleanly if generation fails below).
    user_message = Message(
        conversation_id=conversation_id,
        role=MessageRole.USER,
        content=payload.content,
    )
    db.add(user_message)
    await db.flush()

    try:
        agent_messages = await build_agent_messages(
            conversation, history, payload.content
        )
        reply_text = await generate_reply(agent_messages)
    except Exception:
        await db.rollback()
        raise HTTPException(status_code=502, detail="Failed to generate a response")

    assistant_message = Message(
        conversation_id=conversation_id,
        role=MessageRole.ASSISTANT,
        content=reply_text,
    )
    db.add(assistant_message)
    conversation.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(assistant_message)
    return assistant_message


@router.post("/{conversation_id}/messages/stream", response_class=EventSourceResponse)
async def send_message_stream(
    conversation_id: uuid.UUID,
    payload: MessageCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AsyncIterable[ServerSentEvent]:
    conversation = await _get_owned_conversation(conversation_id, db, current_user)
    if conversation.title == "untitled" :
        conversation.title = generate_title(payload.content)
        await db.commit()
        await db.refresh(conversation)
    result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc())
    )
    history = result.scalars().all()

    # Committed immediately, not just flushed — the client already has an
    # open connection reading a stream, so there's no clean way to "undo"
    # a message the user can see they sent if generation fails downstream.
    user_message = Message(
        conversation_id=conversation_id, role=MessageRole.USER, content=payload.content
    )
    db.add(user_message)
    await db.commit()

    full_text = ""
    try:
        agent_messages = await build_agent_messages(
            conversation, history, payload.content
        )
        async for event in stream_reply(agent_messages):
            if event["type"] == "done":
                full_text = event["full_text"]
                continue  # persist first, send our own "done" after

            yield ServerSentEvent(data=event, event=event["type"])

    except Exception:
        logger.exception(
            "Streaming generation failed for conversation %s", conversation_id
        )
        yield ServerSentEvent(data={"message": "Generation failed"}, event="error")
        full_text = None

    # Own DB session: decoupled from the request-scoped `db` dependency so
    # persistence isn't tied to the streaming response's lifecycle or
    # affected by a client disconnect mid-stream.
    if full_text:
        async with AsyncSessionLocal() as persist_db:
            assistant_message = Message(
                conversation_id=conversation_id,
                role=MessageRole.ASSISTANT,
                content=full_text,
            )
            persist_db.add(assistant_message)
            conv = await persist_db.get(Conversation, conversation_id)
            conv.summary = conversation.summary
            conv.summary_message_count = conversation.summary_message_count
            conv.updated_at = datetime.now(timezone.utc)
            await persist_db.commit()
            await persist_db.refresh(assistant_message)

        yield ServerSentEvent(data={"message_id": str(assistant_message.id)}, event="done")
    else:
        async with AsyncSessionLocal() as persist_db:
            conv = await persist_db.get(Conversation, conversation_id)
            conv.summary = conversation.summary
            conv.summary_message_count = conversation.summary_message_count
            await persist_db.commit()
        yield ServerSentEvent(data={"message_id": None}, event="done")