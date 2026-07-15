"""Unit tests for ProviderRegistry."""

from __future__ import annotations

import pytest

from phoenix.llm.base import BaseProvider
from phoenix.llm.providers.anthropic import AnthropicProvider
from phoenix.llm.providers.openai import OpenAIProvider
from phoenix.llm.registry import create_provider, list_providers, register_provider


class TestCreateProvider:
    def test_creates_openai(self):
        provider = create_provider("openai")
        assert isinstance(provider, OpenAIProvider)
        assert provider.default_model == "gpt-4o"

    def test_creates_anthropic(self):
        provider = create_provider("anthropic")
        assert isinstance(provider, AnthropicProvider)
        assert provider.default_model == "claude-sonnet-4-6"

    def test_unknown_provider_raises_value_error(self):
        with pytest.raises(ValueError, match="Unknown provider"):
            create_provider("nonexistent")

    def test_uses_default_from_settings(self):
        provider = create_provider()
        assert isinstance(provider, OpenAIProvider)


class TestListProviders:
    def test_returns_known_providers(self):
        providers = list_providers()
        assert "openai" in providers
        assert "anthropic" in providers


class TestRegisterProvider:
    def test_register_and_use_custom_provider(self):
        register_provider("test_openai", OpenAIProvider, "openai")
        provider = create_provider("test_openai")
        assert isinstance(provider, OpenAIProvider)

    def test_register_overwrites_existing(self):
        register_provider("openai", AnthropicProvider, "anthropic")
        provider = create_provider("openai")
        assert isinstance(provider, AnthropicProvider)

        # Restore
        register_provider("openai", OpenAIProvider, "openai")
