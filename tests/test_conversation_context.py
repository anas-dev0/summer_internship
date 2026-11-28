import asyncio
from types import SimpleNamespace

import pytest

from app.core.config import settings
from app.models.messages import MessageRole
from app.services import conversation_context as cc
from app.services import token_counter


@pytest.fixture(autouse=True)
def estimated_tokens(monkeypatch):
    """Deterministic counting (1 token / 3 chars) so tests don't depend on
    downloading the Gemini tokenizer."""
    monkeypatch.setattr(token_counter, "_get_tokenizer", lambda: None)
    token_counter.count_tokens.cache_clear()
    yield
    token_counter.count_tokens.cache_clear()


@pytest.fixture
def small_budget(monkeypatch):
    monkeypatch.setattr(settings, "CONVERSATION_CONTEXT_MAX_TOKENS", 1000)
    monkeypatch.setattr(settings, "CONVERSATION_SUMMARIZE_AT", 0.9)
    monkeypatch.setattr(settings, "CONVERSATION_SUMMARIZE_TO", 0.5)
    monkeypatch.setattr(settings, "CONVERSATION_SUMMARY_CHUNK_TOKENS", 400)


@pytest.fixture
def summarizer(monkeypatch):
    calls = []

    async def fake(existing, messages, config=None):
        calls.append(messages)
        return (existing + " | " if existing else "") + f"summary#{len(calls)}"

    monkeypatch.setattr(cc, "_summarize", fake)
    return calls


def msg(role, content):
    return SimpleNamespace(role=role, content=content)


def history(n_pairs, size=300):
    """~ (size/3 + 4) tokens per message."""
    out = []
    for i in range(n_pairs):
        out.append(msg(MessageRole.USER, f"q{i} " + "x" * size))
        out.append(msg(MessageRole.ASSISTANT, f"a{i} " + "y" * size))
    return out


def build(conv, hist, prompt="current question"):
    return asyncio.run(cc.build_agent_messages(conv, hist, prompt))


def new_conv():
    return SimpleNamespace(summary=None, summary_message_count=0)


def test_below_threshold_nothing_is_summarised(small_budget, summarizer):
    conv = new_conv()
    hist = history(3)  # ~640 tokens < 90% of 1000
    out = build(conv, hist)
    assert summarizer == [] and conv.summary is None
    assert len(out) == len(hist) + 1
    assert out[-1] == {"role": "user", "content": "current question"}


def test_crossing_90_percent_summarises_down_to_50_percent(small_budget, summarizer):
    conv = new_conv()
    hist = history(5)  # ~1,070 tokens > 900
    out = build(conv, hist)

    assert summarizer, "summarisation must trigger above 90%"
    recent = out[1:-1]  # minus memory and current prompt
    recent_tokens = sum(token_counter.message_tokens(m["content"]) for m in recent)
    prompt_tokens = token_counter.message_tokens("current question")
    assert recent_tokens + prompt_tokens <= 0.5 * 1000
    assert out[0]["role"] == "system" and "summary#" in out[0]["content"]
    assert conv.summary_message_count == len(hist) - len(recent)
    assert cc.context_tokens(out) <= 1000


def test_watermarks_prevent_summarising_every_turn(small_budget, summarizer):
    conv = new_conv()
    hist = history(5)
    build(conv, hist)
    calls_after_first = len(summarizer)

    # One more exchange: still under 90% after the previous summary -> no call.
    hist += history(1)
    build(conv, hist)
    assert len(summarizer) == calls_after_first

    # Keep chatting until 90% is crossed again -> summarised again, incrementally.
    for _ in range(3):
        hist += history(1)
        build(conv, hist)
    assert len(summarizer) > calls_after_first
    assert conv.summary.startswith("summary#1")


def test_summary_input_is_chunked(small_budget, summarizer):
    conv = new_conv()
    build(conv, history(8))
    assert len(summarizer) >= 2
    assert all(token_counter.count_tokens(c) <= 400 for c in summarizer)


def test_huge_prompt_and_message_are_clipped(small_budget, summarizer):
    conv = new_conv()
    out = build(conv, [msg(MessageRole.USER, "z" * 6000)], prompt="p" * 6000)
    assert token_counter.count_tokens(out[-1]["content"]) <= 500  # at most half the budget
    assert out[-1]["content"].startswith("[earlier content clipped]")
    assert cc.context_tokens(out) <= 1000
