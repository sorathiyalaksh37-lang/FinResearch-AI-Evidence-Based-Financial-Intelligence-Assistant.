"""Lazy-loaded BAAI/bge-base-en-v1.5 tokenizer interface for exact token counting."""

from __future__ import annotations

from typing import Protocol


class TokenizerLoadError(RuntimeError):
    """Raised when the configured embedding tokenizer cannot be loaded."""


class TokenizerInterface(Protocol):
    model_name: str

    def count_tokens(self, text: str) -> int: ...

    def encode(self, text: str) -> list[int]: ...

    def decode(self, token_ids: list[int]) -> str: ...


class BGETokenizer:
    """Wrapper around Hugging Face BAAI/bge-base-en-v1.5 BertTokenizer.

    Counts tokens with ``add_special_tokens=True`` (including ``[CLS]`` and
    ``[SEP]`` = +2 tokens) so chunk sizes reflect the exact sequence length
    received by the embedding model (512 max).
    """

    DEFAULT_MODEL_NAME = "BAAI/bge-base-en-v1.5"

    def __init__(self, model_name: str = DEFAULT_MODEL_NAME) -> None:
        self.model_name = model_name
        self._tokenizer = None

    def _ensure_loaded(self):
        if self._tokenizer is None:
            try:
                from transformers import AutoTokenizer

                self._tokenizer = AutoTokenizer.from_pretrained(self.model_name)
            except Exception as exc:
                raise TokenizerLoadError(
                    f"Failed to load tokenizer '{self.model_name}': {exc}"
                ) from exc
        return self._tokenizer

    def count_tokens(self, text: str) -> int:
        if not text:
            return 0
        tok = self._ensure_loaded()
        return len(tok.encode(text, add_special_tokens=True, truncation=False))

    def encode(self, text: str) -> list[int]:
        tok = self._ensure_loaded()
        return tok.encode(text, add_special_tokens=False, truncation=False)

    def decode(self, token_ids: list[int]) -> str:
        tok = self._ensure_loaded()
        return tok.decode(token_ids, skip_special_tokens=True).strip()
