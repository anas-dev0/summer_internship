from langchain_google_genai import ChatGoogleGenerativeAI
from langchain.agents import create_agent
from typing import AsyncIterator
from app.core.config import settings
from langchain.messages import AIMessage , AIMessageChunk
from app.services.retrieval_workflow.tools import search_documents_tool

llm = ChatGoogleGenerativeAI(
    model="gemini-2.5-flash",
    temperature=0.2,
    api_key=settings.GEMENI_API_KEY,
)

SYSTEM_PROMPT = """You are a helpful assistant answering questions about the \
user's uploaded documents.

- Call `search_documents` whenever the answer might depend on document content \
you don't already have in this conversation — don't rely on memory or guesses.
- You may call it more than once if the first search doesn't cover the question.
- If the tool returns no relevant passages, say so plainly instead of fabricating \
an answer.
- Cite the source document for any claim drawn from retrieved context.
"""

chat_agent = create_agent(
    model=llm,
    tools=[search_documents_tool],
    system_prompt=SYSTEM_PROMPT,
)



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

async def generate_reply(messages: list[dict]) -> str:
    result = await chat_agent.ainvoke({"messages": messages})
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

async def stream_reply(messages: list[dict]) -> AsyncIterator[dict]:
    full_text = ""

    async for event in chat_agent.astream_events(
        {"messages": messages}, version="v2"
    ):
        kind = event["event"]

        if kind == "on_chat_model_stream":
            chunk: AIMessageChunk = event["data"]["chunk"]
            text = _extract_text_stream(chunk.content)
            if text:
                full_text += text
                yield {"type": "token", "text": text}

        elif kind == "on_tool_start":
            yield {"type": "tool_start", "name": event["name"]}

        elif kind == "on_tool_end":
            yield {"type": "tool_end", "name": event["name"]}

    yield {"type": "done", "full_text": full_text}