"""Provider-independent LLM client abstraction."""

from __future__ import annotations

from abc import ABC, abstractmethod

from backend.app.llm.schemas import LLMModelInfo, LLMRequest, LLMResponse


class LLMClient(ABC):
    """Abstract base class for LLM provider adapters."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Return canonical provider identifier (e.g., 'openai')."""

    @abstractmethod
    def model_info(self) -> LLMModelInfo:
        """Return configured model and API interface metadata."""

    @abstractmethod
    def generate(self, request: LLMRequest) -> LLMResponse:
        """Execute a generation request and return a normalized LLMResponse."""
