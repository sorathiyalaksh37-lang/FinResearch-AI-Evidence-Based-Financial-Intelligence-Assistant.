"""Base prompt template abstraction with deterministic safe rendering."""

from __future__ import annotations

from string import Template
from typing import Any, Mapping

from pydantic import BaseModel, Field


class PromptTemplateError(ValueError):
    """Base error for prompt template validation and rendering."""


class MissingPromptVariableError(PromptTemplateError):
    """Raised when one or more required template variables are missing or blank."""


class UnknownPromptError(KeyError):
    """Raised when a requested prompt name or version is not registered."""


class RenderedPrompt(BaseModel):
    """Deterministic rendered prompt ready for downstream LLMRequest construction."""

    prompt_name: str
    prompt_version: str
    system_instructions: str
    user_prompt: str
    required_variables: tuple[str, ...]
    metadata: dict[str, Any] = Field(default_factory=dict)


class PromptTemplate(BaseModel):
    """Versioned, deterministic prompt template using safe string.Template substitution."""

    name: str = Field(min_length=1)
    version: str = Field(min_length=1)
    description: str = Field(min_length=1)
    system_instructions: str = Field(min_length=1)
    user_template: str = Field(min_length=1)
    required_variables: tuple[str, ...] = Field(default_factory=tuple)

    def render(self, variables: Mapping[str, Any]) -> RenderedPrompt:
        """Render user_template deterministically after validating all required_variables."""
        missing: list[str] = []
        cleaned: dict[str, str] = {}
        for var in self.required_variables:
            if var not in variables or variables[var] is None:
                missing.append(var)
                continue
            val = str(variables[var])
            if not val.strip():
                missing.append(var)
                continue
            cleaned[var] = val

        if missing:
            raise MissingPromptVariableError(
                f"Prompt '{self.name}' (v{self.version}) missing required variable(s): {', '.join(missing)}"
            )

        # Include any optional non-None variables safely as strings without attribute traversal
        for k, v in variables.items():
            if k not in cleaned and v is not None:
                cleaned[k] = str(v)

        rendered_user = Template(self.user_template).safe_substitute(cleaned)
        return RenderedPrompt(
            prompt_name=self.name,
            prompt_version=self.version,
            system_instructions=self.system_instructions,
            user_prompt=rendered_user,
            required_variables=self.required_variables,
            metadata={"prompt_name": self.name, "prompt_version": self.version},
        )
