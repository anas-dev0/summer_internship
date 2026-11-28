import logging
from typing import Optional

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from app.services.retrieval_workflow.retriever import retrieve_context

logger = logging.getLogger(__name__)

NO_RESULTS = "No relevant passages found in the document store."


class RetrieveDocsInput(BaseModel):
    query: str = Field(
        description=(
            "A focused, self-contained search query capturing what information is "
            "needed. Rewrite the user's message into a good search query — resolve "
            "pronouns and add context from earlier in the conversation if needed."
        )
    )
    document_key: Optional[str] = Field(
        default=None,
        description="Restrict the search to one specific document if the user named one.",
    )


@tool("search_documents", args_schema=RetrieveDocsInput)
def search_documents_tool(
    query: str,
    document_key: Optional[str] = None,
    config: RunnableConfig = None,
) -> str:
    """
    Search the user's ingested documents for information relevant to a query.
    Use this whenever answering requires facts, figures, or content that would
    plausibly live in the document store rather than general knowledge. Returns
    matching passages with surrounding context, grouped by source document.
    """
    # user_id / trace_id are injected by the server through the RunnableConfig;
    # the model never sees or controls them.
    configurable = (config or {}).get("configurable", {})
    user_id = configurable.get("user_id")
    if not user_id:
        # Fail closed: never search across every user's documents.
        logger.error("search_documents called without a user_id")
        return NO_RESULTS

    context = retrieve_context(
        query,
        document_key=document_key,
        user_id=str(user_id),
        trace_id=configurable.get("trace_id"),
    )
    return context or NO_RESULTS
