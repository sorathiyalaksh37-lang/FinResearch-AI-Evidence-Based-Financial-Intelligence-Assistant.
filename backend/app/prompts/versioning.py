"""In-memory prompt version registry (no database dependency)."""

from __future__ import annotations

from backend.app.prompts.base import PromptTemplate, UnknownPromptError
from backend.app.prompts.templates import ALL_TEMPLATES


class PromptRegistry:
    """Deterministic registry storing versioned PromptTemplate instances."""

    def __init__(self) -> None:
        self._templates: dict[str, dict[str, PromptTemplate]] = {}
        self._latest_version: dict[str, str] = {}

    def register(self, template: PromptTemplate) -> None:
        by_ver = self._templates.setdefault(template.name, {})
        by_ver[template.version] = template
        self._latest_version[template.name] = template.version

    def get(self, name: str, *, version: str | None = None) -> PromptTemplate:
        if name not in self._templates:
            raise UnknownPromptError(f"Unknown prompt template '{name}'.")
        target_ver = version or self._latest_version[name]
        if target_ver not in self._templates[name]:
            available = sorted(self._templates[name].keys())
            raise UnknownPromptError(
                f"Unknown version '{target_ver}' for prompt '{name}'. Available: {available}"
            )
        return self._templates[name][target_ver]

    def list_prompts(self) -> list[tuple[str, str]]:
        return sorted(
            (name, ver)
            for name, versions in self._templates.items()
            for ver in versions
        )


def build_default_registry() -> PromptRegistry:
    registry = PromptRegistry()
    for tpl in ALL_TEMPLATES:
        registry.register(tpl)
    return registry


DEFAULT_PROMPT_REGISTRY = build_default_registry()
