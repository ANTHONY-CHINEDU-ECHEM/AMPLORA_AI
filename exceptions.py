"""Exception hierarchy used across Amplora.

Every error raised intentionally by Amplora derives from :class:`AmploraError`, so callers
can catch one base class. Provider errors are further split so the router can decide
whether a failure is worth retrying on a fallback provider.
"""

from __future__ import annotations


class AmploraError(Exception):
    """Base class for all Amplora errors."""


class ConfigurationError(AmploraError):
    """Raised when settings are missing or invalid."""


# --------------------------------------------------------------------------- LLM errors
class ProviderError(AmploraError):
    """Base class for LLM provider failures."""

    retryable: bool = False

    def __init__(self, message: str, *, provider: str = "", status_code: int | None = None):
        super().__init__(message)
        self.provider = provider
        self.status_code = status_code

    def __str__(self) -> str:
        prefix = f"[{self.provider}] " if self.provider else ""
        code = f" (HTTP {self.status_code})" if self.status_code else ""
        return f"{prefix}{super().__str__()}{code}"


class AuthenticationError(ProviderError):
    """The provider rejected the credentials (401/403)."""


class InvalidRequestError(ProviderError):
    """The request was malformed or rejected by the provider (400/404/422)."""


class RateLimitError(ProviderError):
    """The provider throttled the request (429)."""

    retryable = True


class ProviderUnavailableError(ProviderError):
    """Network failure, timeout or 5xx from the provider."""

    retryable = True


class StructuredOutputError(AmploraError):
    """The model failed to return output matching the requested schema."""


# --------------------------------------------------------------------------- Agent / tools
class ToolNotFoundError(AmploraError):
    """The agent requested a tool that is not registered."""


class ToolExecutionError(AmploraError):
    """A tool raised an unexpected error while executing."""


class ApprovalRequiredError(AmploraError):
    """A side-effecting action needs human approval before it can run."""

    def __init__(self, message: str, *, action_id: str | None = None):
        super().__init__(message)
        self.action_id = action_id


# --------------------------------------------------------------------------- Integrations
class IntegrationError(AmploraError):
    """An external marketing platform call failed."""


class IntegrationNotConfiguredError(IntegrationError):
    """The connector is missing the credentials it needs."""


class NotFoundError(AmploraError):
    """A requested record does not exist."""
