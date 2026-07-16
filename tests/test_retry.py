"""Unit tests for retry logic in BaseProvider."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import openai
import pytest

from phoenix.llm.base import BaseProvider
from phoenix.llm.providers.openai import OpenAIProvider
from phoenix.llm.types import LLMRequest, Message, Role


def _mock_openai_response() -> MagicMock:
    """Create a mock response object needed to construct OpenAI exceptions."""
    resp = MagicMock()
    resp.request = MagicMock()
    return resp


def _rate_limit_error(msg: str = "too fast") -> openai.RateLimitError:
    return openai.RateLimitError(msg, response=_mock_openai_response(), body=None)


def _auth_error(msg: str = "bad key") -> openai.AuthenticationError:
    return openai.AuthenticationError(msg, response=_mock_openai_response(), body=None)


@pytest.fixture
def provider() -> OpenAIProvider:
    return OpenAIProvider(api_key="fake", max_retries=3)


@pytest.fixture
def simple_request() -> LLMRequest:
    return LLMRequest(messages=[Message(role=Role.USER, content="hi")])


# ------------------------------------------------------------------
# Error classification
# ------------------------------------------------------------------


class TestClassifyError:
    def test_rate_limit_is_retryable(self, provider):
        assert provider._classify_error(_rate_limit_error()) == BaseProvider.RETRYABLE

    def test_timeout_is_retryable(self, provider):
        assert provider._classify_error(openai.APITimeoutError("timeout")) == BaseProvider.RETRYABLE

    def test_connection_is_retryable(self, provider):
        err = openai.APIConnectionError(request=MagicMock())
        assert provider._classify_error(err) == BaseProvider.RETRYABLE

    def test_auth_is_fatal(self, provider):
        assert provider._classify_error(_auth_error()) == BaseProvider.FATAL

    def test_generic_error_is_fatal(self, provider):
        assert provider._classify_error(ValueError("something else")) == BaseProvider.FATAL


# ------------------------------------------------------------------
# Retry behavior
# ------------------------------------------------------------------


class TestRetryBehavior:
    def test_succeeds_on_first_attempt(self, provider, simple_request):
        with patch.object(provider._client.chat.completions, "create") as mock_create:
            mock_response = MagicMock()
            mock_response.choices = [MagicMock()]
            mock_response.choices[0].message.content = "OK"
            mock_response.choices[0].message.tool_calls = None
            mock_response.choices[0].finish_reason = "stop"
            mock_response.model = "gpt-4o"
            mock_response.usage = None
            mock_create.return_value = mock_response

            response = provider.chat(simple_request)

            assert response.content == "OK"
            assert mock_create.call_count == 1

    @patch("time.sleep", return_value=None)  # don't actually sleep
    def test_retries_on_rate_limit_then_succeeds(self, mock_sleep, provider, simple_request):
        with patch.object(provider._client.chat.completions, "create") as mock_create:
            # First call raises, second succeeds
            success_response = MagicMock()
            success_response.choices = [MagicMock()]
            success_response.choices[0].message.content = "OK after retry"
            success_response.choices[0].message.tool_calls = None
            success_response.choices[0].finish_reason = "stop"
            success_response.model = "gpt-4o"
            success_response.usage = None

            mock_create.side_effect = [
                _rate_limit_error("slow down"),
                success_response,
            ]

            response = provider.chat(simple_request)

            assert response.content == "OK after retry"
            assert mock_create.call_count == 2
            assert mock_sleep.call_count == 1
            assert mock_sleep.call_args[0][0] == 1  # 2^0 = 1s

    @patch("time.sleep", return_value=None)
    def test_retries_exhausted_raises_last_error(self, mock_sleep, provider, simple_request):
        with patch.object(provider._client.chat.completions, "create") as mock_create:
            mock_create.side_effect = _rate_limit_error("still too fast")

            with pytest.raises(openai.RateLimitError):
                provider.chat(simple_request)

            assert mock_create.call_count == 3  # max_retries
            assert mock_sleep.call_count == 2  # retry 1 (1s) + retry 2 (2s)

    @patch("time.sleep", return_value=None)
    def test_fatal_error_skips_retry(self, mock_sleep, provider, simple_request):
        with patch.object(provider._client.chat.completions, "create") as mock_create:
            mock_create.side_effect = _auth_error("invalid key")

            with pytest.raises(openai.AuthenticationError):
                provider.chat(simple_request)

            assert mock_create.call_count == 1  # no retry
            assert mock_sleep.call_count == 0

    @patch("time.sleep", return_value=None)
    def test_exponential_backoff_timing(self, mock_sleep, provider, simple_request):
        """Verify backoff: 2^0=1s, 2^1=2s."""
        with patch.object(provider._client.chat.completions, "create") as mock_create:
            success = MagicMock()
            success.choices = [MagicMock()]
            success.choices[0].message.content = "OK"
            success.choices[0].message.tool_calls = None
            success.choices[0].finish_reason = "stop"
            success.model = "gpt-4o"
            success.usage = None

            mock_create.side_effect = [
                _rate_limit_error("err1"),
                _rate_limit_error("err2"),
                success,
            ]

            provider.chat(simple_request)

            assert mock_create.call_count == 3
            assert mock_sleep.call_count == 2
            assert mock_sleep.call_args_list[0][0][0] == 1  # 2^0
            assert mock_sleep.call_args_list[1][0][0] == 2  # 2^1
