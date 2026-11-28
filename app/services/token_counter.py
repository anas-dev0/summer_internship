"""
Token counting for Gemini prompts.

Uses the Gemini SDK's local tokenizer (google.genai.local_tokenizer): Gemini
2.5 models share their SentencePiece vocabulary with Gemma 3, so counts are
computed offline, without an API call or quota use (~1 ms per message).

The tokenizer file is downloaded once and cached (the Dockerfile preloads it).
If it cannot be loaded (offline, missing `sentencepiece`), counting falls back
to a conservative estimate of 1 token per 3 characters, so the context budget
is respected either way.
"""
from __future__ import annotations

import logging
from functools import lru_cache

logger = logging.getLogger(__name__)

TOKENIZER_MODEL = "gemini-2.5-flash"
CHARS_PER_TOKEN_FALLBACK = 3  # deliberately pessimistic (real ratio is ~4 for English)

# Role / turn framing added by the API around each message.
MESSAGE_OVERHEAD_TOKENS = 4

_tokenizer = None
_tokenizer_failed = False


def _get_tokenizer():
    global _tokenizer, _tokenizer_failed
    if _tokenizer is None and not _tokenizer_failed:
        try:
            import warnings

            from google.genai.local_tokenizer import LocalTokenizer

            # The SDK flags its local tokenizer as experimental (text only,
            # which is all we count).
            warnings.filterwarnings("ignore", message=".*local tokenizer.*experimental.*")
            _tokenizer = LocalTokenizer(model_name=TOKENIZER_MODEL)
        except Exception:
            logger.warning(
                "Gemini local tokenizer unavailable; estimating tokens from characters",
                exc_info=True,
            )
            _tokenizer_failed = True
    return _tokenizer


@lru_cache(maxsize=8192)
def count_tokens(text: str) -> int:
    """Tokens in `text` (cached: history messages are re-counted every turn)."""
    if not text:
        return 0
    tokenizer = _get_tokenizer()
    if tokenizer is not None:
        try:
            return tokenizer.count_tokens(text).total_tokens
        except Exception:
            logger.debug("local token count failed; using estimate", exc_info=True)
    return -(-len(text) // CHARS_PER_TOKEN_FALLBACK)  # ceil division


def message_tokens(text: str) -> int:
    return count_tokens(text) + MESSAGE_OVERHEAD_TOKENS


def clip_to_tokens(text: str, max_tokens: int, *, keep: str = "end") -> str:
    """
    Shorten `text` to at most `max_tokens` tokens, keeping the end (default,
    most recent content) or the start, and marking the cut.
    """
    if max_tokens <= 0:
        return ""
    if count_tokens(text) <= max_tokens:
        return text
    marker = "[earlier content clipped]\n" if keep == "end" else "\n[content clipped]"
    budget = max_tokens - count_tokens(marker)
    if budget <= 0:
        return ""
    # Proportional first guess, then shrink until it fits.
    ratio = budget / count_tokens(text)
    length = max(1, int(len(text) * ratio))
    while length > 0:
        part = text[-length:] if keep == "end" else text[:length]
        if count_tokens(part) <= budget:
            return marker + part if keep == "end" else part + marker
        length = int(length * 0.9)
    return ""
