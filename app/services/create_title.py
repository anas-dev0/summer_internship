from typing import Any, Optional

from app.core.config import settings
from app.services.llm import make_chat_model
from app.services.retrieval_workflow.agent import _extract_text_stream

llm = make_chat_model(settings.UTILITY_MODEL, temperature=0)

TITLE_PROMPT = (
    "Generate a short conversation title (max 8 words) based on this user's "
    "first prompt. Respond with the title only, nothing more: {prompt}"
)


async def generate_title(first_prompt: str, config: Optional[dict[str, Any]] = None) -> str:
    result = await llm.ainvoke(TITLE_PROMPT.format(prompt=first_prompt), config=config)
    title = _extract_text_stream(result.content).strip().strip('"')
    return title[:255] or "New Conversation"
