"""Phoenix error types.

These wrap provider-specific exceptions into a unified hierarchy,
so callers can catch Phoenix errors without knowing the underlying SDK.
"""

from __future__ import annotations


class PhoenixError(Exception):
    """Base exception for all Phoenix errors."""


class ProviderError(PhoenixError):
    """Generic provider error — API returned an error response."""

    def __init__(self, message: str, provider: str = "", status_code: int = 0) -> None:
        super().__init__(message)
        self.provider = provider
        self.status_code = status_code


class ProviderAuthError(ProviderError):
    """Authentication failed — invalid or missing API key."""


class ProviderRateLimitError(ProviderError):
    """Rate limit exceeded — too many requests."""


class ProviderTimeoutError(ProviderError):
    """Request timed out."""


class ProviderConnectionError(ProviderError):
    """Network-level connection failure."""
