from collections.abc import Sequence

from langchain_google_genai import ChatGoogleGenerativeAI

from app.core.config import settings
from app.models.conversations import Conversation
from app.models.messages import Message


summary_llm = ChatGoogleGenerativeAI(
    model="gemini-2.5-flash",
    temperature=0,
    api_key=settings.GEMENI_API_KEY,
)

SUMMARY_PROMPT = """Update the conversation memory below using the new messages.
Keep concrete facts, user preferences, decisions, document names, conclusions,
and unresolved questions. Remove greetings and repetition. The result must be
self-contained and concise because it will be sent to another model as context.

Existing memory:
{existing_summary}

New messages:
{messages}
"""


def _content_text(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            block if isinstance(block, str) else block.get("text", "")
            for block in content
            if isinstance(block, str)
            or isinstance(block, dict) and block.get("type") == "text"
        )
    return str(content)


def _render_messages(messages: Sequence[Message]) -> str:
    return "\n".join(f"{message.role.value}: {message.content}" for message in messages)


def _clip_text(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return "[earlier content clipped]\n" + text[-max(0, max_chars - 26) :]


async def _summarize(existing_summary: str, messages: str) -> str:
    result = await summary_llm.ainvoke(
        SUMMARY_PROMPT.format(
            existing_summary=existing_summary or "(none)", messages=messages
        )
    )
    return _content_text(result.content).strip()


async def build_agent_messages(
    conversation: Conversation,
    history: Sequence[Message],
    new_content: str,
) -> list[dict[str, str]]:
    """Return bounded model context without deleting or changing stored messages."""
    summary = conversation.summary or ""
    summarized_count = min(conversation.summary_message_count, len(history))
    unsummarized = list(history[summarized_count:])

    new_for_model = _clip_text(new_content, settings.CONVERSATION_CONTEXT_MAX_CHARS)
    recent_budget = min(
        settings.CONVERSATION_RECENT_CHARS,
        max(0, settings.CONVERSATION_CONTEXT_MAX_CHARS - len(new_for_model)),
    )
    recent: list[Message] = []
    recent_size = 0
    for message in reversed(unsummarized):
        message_size = len(message.content) + 24
        if recent and recent_size + message_size > recent_budget:
            break
        recent.insert(0, message)
        recent_size += message_size

    cutoff = summarized_count + len(unsummarized) - len(recent)
    if cutoff > summarized_count:
        source = history[summarized_count:cutoff]
        chunk: list[Message] = []
        chunk_size = 0
        for message in source:
            message_size = len(message.content) + 24
            if chunk and chunk_size + message_size > settings.CONVERSATION_SUMMARY_CHUNK_CHARS:
                summary = await _summarize(summary, _render_messages(chunk))
                chunk = []
                chunk_size = 0
            chunk.append(message)
            chunk_size += message_size
        if chunk:
            summary = await _summarize(summary, _render_messages(chunk))
        conversation.summary = summary
        conversation.summary_message_count = cutoff

    summary_for_model = _clip_text(
        summary, settings.CONVERSATION_CONTEXT_MAX_CHARS // 3
    )
    recent_budget = max(
        0,
        settings.CONVERSATION_CONTEXT_MAX_CHARS
        - len(new_for_model)
        - len(summary_for_model)
        - 64,
    )
    model_recent: list[dict[str, str]] = []
    used_recent = 0
    for message in reversed(recent):
        available = recent_budget - used_recent - 24
        if available <= 0:
            break
        content = _clip_text(message.content, available)
        model_recent.insert(0, {"role": message.role.value, "content": content})
        used_recent += len(content) + 24

    model_messages: list[dict[str, str]] = []
    if summary_for_model:
        model_messages.append(
            {
                "role": "system",
                "content": f"Conversation memory:\n{summary_for_model}",
            }
        )
    model_messages.extend(model_recent)
    model_messages.append({"role": "user", "content": new_for_model})
    return model_messages