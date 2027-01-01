"""Configurable token counting abstraction for RAG context budgeting."""

from __future__ import annotations

import math
from typing import Protocol, runtime_checkable


@runtime_checkable
class TokenCounter(Protocol):
    """Protocol allowing replaceable tokenizers without changing ContextBuilder."""

    @property
    def tokenizer_name(self) -> str: ...

    @property
    def is_fallback(self) -> bool: ...

    def count_tokens(self, text: str) -> int: ...


class HeuristicFallbackTokenCounter:
    """Deterministic conservative word-to-token upper-bound estimator (1.35x + 16)."""

    def __init__(self, reason: str = "configured_fallback") -> None:
        self._reason = reason

    @property
    def tokenizer_name(self) -> str:
        return f"heuristic_fallback({self._reason})"

    @property
    def is_fallback(self) -> bool:
        return True

    def count_tokens(self, text: str) -> int:
        if not text:
            return 0
        words = len(text.split())
        chars_est = math.ceil(len(text) / 3.5)
        return max(math.ceil(words * 1.35), chars_est) + 4


class TiktokenTokenCounter:
    """Token counter backed by tiktoken without binding to an unconfirmed model."""

    def __init__(self, encoding_name: str = "cl100k_base") -> None:
        import tiktoken

        self._encoding_name = encoding_name
        self._encoding = tiktoken.get_encoding(encoding_name)

    @property
    def tokenizer_name(self) -> str:
        return f"tiktoken:{self._encoding_name}"

    @property
    def is_fallback(self) -> bool:
        return False

    def count_tokens(self, text: str) -> int:
        if not text:
            return 0
        return len(self._encoding.encode(text))


def get_token_counter(
    encoding_name: str = "cl100k_base",
    *,
    force_fallback: bool = False,
) -> TokenCounter:
    """Return a TiktokenTokenCounter or deterministic HeuristicFallbackTokenCounter on error."""
    if force_fallback:
        return HeuristicFallbackTokenCounter("forced")
    try:
        return TiktokenTokenCounter(encoding_name=encoding_name)
    except Exception as exc:  # pragma: no cover - defensive fallback
        return HeuristicFallbackTokenCounter(type(exc).__name__)
