"""
Langfuse tracing helpers.

Every chat request and every document ingestion gets one Langfuse trace.
LangChain / LangGraph runs attach to it through a `CallbackHandler`, and the
non-LangChain steps (embedding, Qdrant, reranking, FalkorDB, OCR) attach to it
through `span(...)`. Custom KPIs (TTFT, ingestion duration, user feedback, ...)
are recorded as Langfuse scores with `score(...)`.

Tracing is fully optional: when LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY are
not set, every helper here is a no-op and the app behaves exactly the same.
"""
from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Any, Iterator, Optional

from app.core.config import settings

logger = logging.getLogger(__name__)

TRACING_ENABLED = bool(settings.LANGFUSE_PUBLIC_KEY and settings.LANGFUSE_SECRET_KEY)

_client = None
if TRACING_ENABLED:
    try:
        from langfuse import Langfuse

        # Instantiating the client registers it as the process-wide singleton
        # used by `langfuse.get_client()` and the LangChain CallbackHandler.
        _client = Langfuse(
            public_key=settings.LANGFUSE_PUBLIC_KEY,
            secret_key=settings.LANGFUSE_SECRET_KEY,
            host=settings.LANGFUSE_HOST,
            environment=settings.ENVIRONMENT,
        )
    except Exception:  # never let observability break the app
        logger.exception("Langfuse initialisation failed; tracing disabled")
        TRACING_ENABLED = False
        _client = None


def new_trace_id() -> Optional[str]:
    """Pre-generate a trace id so several LangChain calls share one trace."""
    if _client is None:
        return None
    return _client.create_trace_id()


def langchain_config(
    *,
    trace_id: Optional[str] = None,
    trace_name: Optional[str] = None,
    session_id: Optional[str] = None,
    user_id: Optional[str] = None,
    tags: Optional[list[str]] = None,
    metadata: Optional[dict[str, Any]] = None,
    configurable: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """
    Build a LangChain RunnableConfig.

    `configurable` is always set (it carries runtime values such as user_id to
    tools); the Langfuse callback and trace attributes are only added when
    tracing is enabled.
    """
    config: dict[str, Any] = {"configurable": dict(configurable or {})}
    if trace_id:
        config["configurable"]["trace_id"] = trace_id

    if _client is None:
        return config

    from langfuse.langchain import CallbackHandler

    trace_metadata: dict[str, Any] = dict(metadata or {})
    if trace_name:
        trace_metadata["langfuse_trace_name"] = trace_name
    if session_id:
        trace_metadata["langfuse_session_id"] = str(session_id)
    if user_id:
        trace_metadata["langfuse_user_id"] = str(user_id)
    if tags:
        trace_metadata["langfuse_tags"] = tags

    handler = CallbackHandler(
        trace_context={"trace_id": trace_id} if trace_id else None
    )
    config["callbacks"] = [handler]
    config["metadata"] = trace_metadata
    return config


def _inside_observation() -> bool:
    """True when an OpenTelemetry (Langfuse) span is active in this context."""
    from opentelemetry import trace

    return trace.get_current_span().get_span_context().is_valid


@contextmanager
def span(
    name: str,
    *,
    trace_id: Optional[str] = None,
    as_type: str = "span",
    input: Any = None,
    metadata: Optional[dict[str, Any]] = None,
) -> Iterator[Any]:
    """
    Open a Langfuse observation around a block of code.

    - With `trace_id`: the observation is attached to that trace (used at the
      entry of a code path that LangChain callbacks don't cover).
    - Without `trace_id`: it nests under the current observation if there is
      one, otherwise nothing is recorded (keeps offline evals untraced).

    Yields the observation (or None), so callers can `obs.update(output=...)`.
    """
    if _client is None:
        yield None
        return

    if trace_id is None and not _inside_observation():
        yield None
        return

    kwargs: dict[str, Any] = {"name": name, "as_type": as_type}
    if trace_id:
        kwargs["trace_context"] = {"trace_id": trace_id}
    if input is not None:
        kwargs["input"] = input
    if metadata:
        kwargs["metadata"] = metadata

    try:
        cm = _client.start_as_current_observation(**kwargs)
    except Exception:
        logger.exception("Could not open Langfuse span %s", name)
        yield None
        return

    with cm as observation:
        yield observation


def score(
    trace_id: Optional[str],
    name: str,
    value: float | str,
    *,
    data_type: Optional[str] = None,
    comment: Optional[str] = None,
) -> None:
    """Attach a score (custom KPI) to a trace. Silently ignored when disabled."""
    if _client is None or not trace_id:
        return
    try:
        _client.create_score(
            trace_id=trace_id,
            name=name,
            value=value,
            data_type=data_type,
            comment=comment,
        )
    except Exception:
        logger.exception("Could not record Langfuse score %s", name)


def flush() -> None:
    if _client is not None:
        try:
            _client.flush()
        except Exception:
            logger.exception("Langfuse flush failed")
