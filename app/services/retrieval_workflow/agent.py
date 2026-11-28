import time
from functools import lru_cache
from typing import AsyncIterator, Optional

from langchain.agents import create_agent
from app.core.config import settings
from app.services.llm import make_chat_model
from langchain.messages import AIMessage , AIMessageChunk
from app.services.retrieval_workflow.tools import search_documents_tool

SYSTEM_PROMPT = """You are a helpful assistant answering questions about the \
user's uploaded documents.

- Call `search_documents` whenever the answer might depend on document content \
you don't already have in this conversation — don't rely on memory or guesses.
- You may call it more than once if the first search doesn't cover the question.
- If the tool returns no relevant passages, say so plainly instead of fabricating \
an answer.
- Cite the source document for any claim drawn from retrieved context.
"""

@lru_cache
def get_chat_agent(model_spec: Optional[str] = None):
    """One agent per chat model ("provider:model"), created on first use."""
    return create_agent(
        model=make_chat_model(model_spec or settings.CHAT_MODEL, temperature=0.2),
        tools=[search_documents_tool],
        system_prompt=SYSTEM_PROMPT,
    )


# Default agent, built at import so configuration errors surface at startup.
chat_agent = get_chat_agent(settings.CHAT_MODEL)



def _extract_text(message: AIMessage) -> str:
    """
    AIMessage.content from langchain_google_genai is not guaranteed to be a
    plain string — it can be a list of content blocks (e.g.
    [{"type": "text", "text": "..."}], possibly mixed with tool-call or
    other block types). Normalize to a single string before persisting.
    """
    content = message.content

    if isinstance(content, str):
        return content

    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
        return "".join(parts)

    return str(content)

async def generate_reply(
    messages: list[dict], config: Optional[dict] = None, model: Optional[str] = None
) -> str:
    result = await get_chat_agent(model or settings.CHAT_MODEL).ainvoke(
        {"messages": messages}, config=config
    )
    return _extract_text(result["messages"][-1])


def _extract_text_stream(content) -> str:
    """Normalize AIMessage(Chunk).content — str or list of content blocks — to str."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
        return "".join(parts)
    return str(content) if content else ""

async def stream_reply(
    messages: list[dict], config: Optional[dict] = None, model: Optional[str] = None
) -> AsyncIterator[dict]:
    """
    Stream agent events. The final "done" event carries the full text plus
    latency KPIs: ttft_ms (time to first answer token) and total_ms.
    """
    full_text = ""
    started = time.perf_counter()
    ttft_ms: Optional[float] = None

    async for event in get_chat_agent(model or settings.CHAT_MODEL).astream_events(
        {"messages": messages}, config=config, version="v2"
    ):
        kind = event["event"]

        if kind == "on_chat_model_stream":
            chunk: AIMessageChunk = event["data"]["chunk"]
            text = _extract_text_stream(chunk.content)
            if text:
                if ttft_ms is None:
                    ttft_ms = (time.perf_counter() - started) * 1000
                full_text += text
                yield {"type": "token", "text": text}

        elif kind == "on_tool_start":
            yield {"type": "tool_start", "name": event["name"]}

        elif kind == "on_tool_end":
            yield {"type": "tool_end", "name": event["name"]}

    yield {
        "type": "done",
        "full_text": full_text,
        "ttft_ms": ttft_ms,
        "total_ms": (time.perf_counter() - started) * 1000,
    }