"""Provider registry — factory for creating LLM providers by name.

This is the public API for switching providers without importing specific classes:

    from phoenix.llm.registry import create_provider

    llm = create_provider("anthropic")  # reads settings automatically
    llm = create_provider("openai")     # switch in one line
"""

from __future__ import annotations

from phoenix.config import settings
from phoenix.llm.base import BaseProvider
from phoenix.llm.providers.anthropic import AnthropicProvider
from phoenix.llm.providers.openai import OpenAIProvider

# Registry of known providers. Third-party providers can register via register_provider().
_providers: dict[str, type[BaseProvider]] = {
    "openai": OpenAIProvider,
    "anthropic": AnthropicProvider,
    "deepseek": OpenAIProvider
}

# Mapping from provider name to settings attribute prefix.
_SETTINGS_PREFIX: dict[str, str] = {
    "openai": "openai",
    "anthropic": "anthropic",
    "deepseek":"deepseek"
}


def create_provider(name: str | None = None) -> BaseProvider:
    """Create a provider instance from a name string.

    Args:
        name: Provider name ("openai", "anthropic"). Defaults to settings.default_provider.

    Returns:
        A configured BaseProvider instance ready for chat() calls.
    """
    name = name or settings.default_provider
    prefix = _SETTINGS_PREFIX.get(name)

    if prefix is None:
        known = list(_providers.keys())
        raise ValueError(f"Unknown provider: '{name}'. Known providers: {known}")

    cls = _providers[name]

    # Resolve settings dynamically by convention: {prefix}_api_key, {prefix}_base_url, etc.
    return cls(
        api_key=getattr(settings, f"{prefix}_api_key"),
        base_url=getattr(settings, f"{prefix}_base_url"),
        default_model=getattr(settings, f"{prefix}_default_model"),
        max_retries=settings.llm_max_retries,
    )


def register_provider(name: str, provider_cls: type[BaseProvider], settings_prefix: str) -> None:
    """Register a new provider at runtime.

    Args:
        name: The name used in create_provider().
        provider_cls: The BaseProvider subclass.
        settings_prefix: The prefix for settings attributes (e.g. "deepseek").
    """
    _providers[name] = provider_cls
    _SETTINGS_PREFIX[name] = settings_prefix


def list_providers() -> list[str]:
    """Return names of all registered providers."""
    return list(_providers.keys())
