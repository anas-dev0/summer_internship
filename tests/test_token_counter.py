import pytest

from app.services import token_counter as tc


@pytest.fixture(autouse=True)
def estimated_tokens(monkeypatch):
    monkeypatch.setattr(tc, "_get_tokenizer", lambda: None)
    tc.count_tokens.cache_clear()
    yield
    tc.count_tokens.cache_clear()


def test_fallback_estimate_is_pessimistic():
    assert tc.count_tokens("") == 0
    assert tc.count_tokens("abc") == 1
    assert tc.count_tokens("abcd") == 2  # ceil(4/3)
    assert tc.message_tokens("abc") == 1 + tc.MESSAGE_OVERHEAD_TOKENS


@pytest.mark.parametrize("keep", ["end", "start"])
def test_clip_to_tokens(keep):
    text = "".join(f"w{i} " for i in range(2000))
    clipped = tc.clip_to_tokens(text, 100, keep=keep)
    assert tc.count_tokens(clipped) <= 100
    assert "clipped" in clipped
    if keep == "end":
        assert clipped.endswith(text[-20:])
    else:
        assert clipped.startswith(text[:20])


def test_clip_leaves_short_text_alone():
    assert tc.clip_to_tokens("short", 100) == "short"
    assert tc.clip_to_tokens("anything", 0) == ""
