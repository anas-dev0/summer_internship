"""
Bounded conversation context with incremental, token-based summarisation.

Every turn, the model receives:  [conversation memory] + recent messages + new prompt,
kept within CONVERSATION_CONTEXT_MAX_TOKENS (counted with the Gemini tokenizer,
see app/services/token_counter.py).

Summarisation uses a high/low watermark so it runs once every several turns
instead of on every message:

- trigger: memory + unsummarised history + new prompt exceed
  CONVERSATION_SUMMARIZE_AT (default 90%) of the budget;
- action: the oldest messages are folded into the stored summary until the
  recent messages + new prompt fit in CONVERSATION_SUMMARIZE_TO (default 50%).
  The summary itself is capped at SUMMARY_SHARE (25%) of the budget, so right
  after summarising the context is at most ~75% full.

Stored messages are never deleted or changed; the summary and the number of
messages it covers are saved on the conversation.

The budget covers the conversation only: the agent's system prompt and the
passages returned by the search tool come on top of it, which is why the
default (32k tokens) is far below Gemini 2.5 Flash's 1M-token window. Very
long prompts are slower and costlier, exceed free-tier tokens-per-minute
limits, and models use information buried in them less reliably.
"""
from collections.abc import Sequence
from typing import Any, Optional

from app.core.config import settings
from app.models.conversations import Conversation
from app.models.messages import Message
from app.services.llm import make_chat_model
from app.services.observability import score
from app.services.token_counter import (
    MESSAGE_OVERHEAD_TOKENS,
    clip_to_tokens,
    count_tokens,
    message_tokens,
)

summary_llm = make_chat_model(settings.UTILITY_MODEL, temperature=0)

SUMMARY_SHARE = 0.25  # max share of the budget the memory may use

SUMMARY_PROMPT = """Update the conversation memory below using the new messages.
Keep concrete facts, user preferences, decisions, document names, numbers,
conclusions and unresolved questions. Remove greetings and repetition. The
result must be self-contained and concise (at most {max_words} words) because
it will be sent to another model as context.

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


def _render(message: Message) -> str:
    return f"{message.role.value}: {message.content}"


def _summary_cap() -> int:
    return int(settings.CONVERSATION_CONTEXT_MAX_TOKENS * SUMMARY_SHARE)


async def _summarize(
    existing_summary: str, messages: str, config: Optional[dict[str, Any]] = None
) -> str:
    result = await summary_llm.ainvoke(
        SUMMARY_PROMPT.format(
            existing_summary=existing_summary or "(none)",
            messages=messages,
            # ~0.75 words per token, with margin
            max_words=max(50, int(_summary_cap() * 0.6)),
        ),
        config=config,
    )
    return _content_text(result.content).strip()


async def _fold_into_summary(
    summary: str, messages: Sequence[Message], config: Optional[dict[str, Any]]
) -> str:
    """Summarise `messages` into `summary`, in chunks of at most
    CONVERSATION_SUMMARY_CHUNK_TOKENS tokens per LLM call."""
    chunk_limit = settings.CONVERSATION_SUMMARY_CHUNK_TOKENS
    chunk: list[str] = []
    chunk_tokens = 0
    for message in messages:
        text = clip_to_tokens(_render(message), chunk_limit)  # one huge message
        tokens = count_tokens(text)
        if chunk and chunk_tokens + tokens > chunk_limit:
            summary = await _summarize(summary, "\n".join(chunk), config)
            chunk, chunk_tokens = [], 0
        chunk.append(text)
        chunk_tokens += tokens
    if chunk:
        summary = await _summarize(summary, "\n".join(chunk), config)
    return summary


async def build_agent_messages(
    conversation: Conversation,
    history: Sequence[Message],
    new_content: str,
    *,
    config: Optional[dict[str, Any]] = None,
    trace_id: Optional[str] = None,
) -> list[dict[str, str]]:
    """
    Return the bounded model input for this turn (see module docstring).

    `config` is forwarded to the summarisation LLM (Langfuse callbacks);
    when a summary is produced, its compression ratio (tokens replaced per
    summary token) is recorded on `trace_id`.
    """
    budget = settings.CONVERSATION_CONTEXT_MAX_TOKENS
    summary = conversation.summary or ""
    start = min(conversation.summary_message_count, len(history))
    unsummarized = list(history[start:])

    # A single prompt may use at most half of the budget.
    new_for_model = clip_to_tokens(new_content, budget // 2)
    new_tokens = message_tokens(new_for_model)

    def memory_tokens(text: str) -> int:
        return message_tokens(clip_to_tokens(text, _summary_cap())) if text else 0

    used = memory_tokens(summary) + sum(message_tokens(m.content) for m in unsummarized) + new_tokens

    if used > settings.CONVERSATION_SUMMARIZE_AT * budget:
        # Keep the newest messages that fit under the low watermark.
        target = int(settings.CONVERSATION_SUMMARIZE_TO * budget) - new_tokens
        keep_from, kept_tokens = len(unsummarized), 0
        for i in range(len(unsummarized) - 1, -1, -1):
            tokens = message_tokens(unsummarized[i].content)
            if kept_tokens + tokens > target:
                break
            kept_tokens += tokens
            keep_from = i

        evicted = unsummarized[:keep_from]
        if evicted:
            replaced_tokens = count_tokens(summary) + sum(count_tokens(m.content) for m in evicted)
            summary = await _fold_into_summary(summary, evicted, config)
            conversation.summary = summary
            conversation.summary_message_count = start + len(evicted)
            if summary:
                score(trace_id, "summary_compression_ratio", replaced_tokens / count_tokens(summary))
        unsummarized = unsummarized[keep_from:]

    # Assemble: memory, then as many recent messages as fit (newest first).
    summary_for_model = clip_to_tokens(summary, _summary_cap())
    memory_content = f"Conversation memory:\n{summary_for_model}" if summary_for_model else ""
    remaining = budget - new_tokens - (message_tokens(memory_content) if memory_content else 0)
    model_recent: list[dict[str, str]] = []
    for message in reversed(unsummarized):
        available = remaining - MESSAGE_OVERHEAD_TOKENS
        if available <= 0:
            break
        content = clip_to_tokens(message.content, available)
        if not content:
            break
        model_recent.insert(0, {"role": message.role.value, "content": content})
        remaining -= message_tokens(content)

    model_messages: list[dict[str, str]] = []
    if memory_content:
        model_messages.append({"role": "system", "content": memory_content})
    model_messages.extend(model_recent)
    model_messages.append({"role": "user", "content": new_for_model})
    return model_messages


def context_tokens(model_messages: list[dict[str, str]]) -> int:
    """Token size of a list built by build_agent_messages (for evals/KPIs)."""
    return sum(message_tokens(m["content"]) for m in model_messages)
