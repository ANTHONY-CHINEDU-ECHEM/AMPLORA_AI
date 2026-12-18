"""Provider-agnostic chat primitives and the :class:`LLMProvider` contract.

Every provider adapter converts these neutral types to and from its own wire format, so
the agent, skills and router never deal with vendor-specific payloads.
"""

from __future__ import annotations

import asyncio
import json
import random
from abc import ABC, abstractmethod
from enum import StrEnum
from typing import Any, ClassVar

import httpx
from pydantic import BaseModel, ConfigDict, Field

from amplora.exceptions import (
    AuthenticationError,
    InvalidRequestError,
    ProviderError,
    ProviderUnavailableError,
    RateLimitError,
)
from amplora.logging import get_logger

log = get_logger("llm")


class Role(StrEnum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class ToolCall(BaseModel):
    """A function call requested by the model."""

    id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class Message(BaseModel):
    """One turn in a conversation."""

    model_config = ConfigDict(use_enum_values=False)

    role: Role
    content: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    tool_call_id: str | None = None
    name: str | None = None  # tool name for TOOL messages

    @classmethod
    def system(cls, content: str) -> Message:
        return cls(role=Role.SYSTEM, content=content)

    @classmethod
    def user(cls, content: str) -> Message:
        return cls(role=Role.USER, content=content)

    @classmethod
    def assistant(cls, content: str = "", tool_calls: list[ToolCall] | None = None) -> Message:
        return cls(role=Role.ASSISTANT, content=content, tool_calls=tool_calls or [])

    @classmethod
    def tool(cls, *, call_id: str, name: str, content: str) -> Message:
        return cls(role=Role.TOOL, content=content, tool_call_id=call_id, name=name)


class ToolSpec(BaseModel):
    """A function the model may call, described with JSON Schema."""

    name: str
    description: str
    parameters: dict[str, Any]


class Usage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    def __add__(self, other: Usage) -> Usage:
        return Usage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
        )


class LLMResponse(BaseModel):
    content: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    usage: Usage = Field(default_factory=Usage)
    model: str = ""
    provider: str = ""
    finish_reason: str | None = None

    @property
    def wants_tools(self) -> bool:
        return bool(self.tool_calls)


class LLMProvider(ABC):
    """Base class for all provider adapters.

    Subclasses implement :meth:`chat`. HTTP plumbing — retries with exponential back-off
    and jitter, ``Retry-After`` handling and status-code → exception mapping — lives here
    so every adapter behaves identically under failure.
    """

    name: ClassVar[str] = "base"
    supports_tools: ClassVar[bool] = True

    def __init__(
        self,
        *,
        model: str,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = 90.0,
        max_retries: int = 2,
        default_max_tokens: int = 2048,
        default_temperature: float | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.model = model
        self.api_key = api_key
        self.base_url = (base_url or "").rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self.default_max_tokens = default_max_tokens
        self.default_temperature = default_temperature
        self._client = client
        self._owns_client = client is None

    # ------------------------------------------------------------------ public API
    @abstractmethod
    async def chat(
        self,
        messages: list[Message],
        *,
        tools: list[ToolSpec] | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_mode: bool = False,
        response_schema: dict[str, Any] | None = None,
    ) -> LLMResponse:
        """Send a conversation and return the model's reply."""

    async def aclose(self) -> None:
        if self._client is not None and self._owns_client:
            await self._client.aclose()
            self._client = None

    def describe(self) -> dict[str, Any]:
        return {"provider": self.name, "model": self.model, "base_url": self.base_url or None}

    # ------------------------------------------------------------------ HTTP helpers
    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self.timeout)
            self._owns_client = True
        return self._client

    async def _post_json(self, url: str, payload: dict[str, Any], headers: dict[str, str]) -> dict[str, Any]:
        attempt = 0
        while True:
            try:
                response = await self.client.post(url, json=payload, headers=headers)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                error: ProviderError = ProviderUnavailableError(
                    f"network error: {exc.__class__.__name__}", provider=self.name
                )
                retry_after = None
            else:
                if response.status_code < 400:
                    try:
                        data: dict[str, Any] = response.json()
                    except json.JSONDecodeError as exc:
                        raise ProviderUnavailableError("provider returned non-JSON body", provider=self.name) from exc
                    return data
                error = self._map_error(response)
                retry_after = _parse_retry_after(response.headers.get("retry-after"))

            if not error.retryable or attempt >= self.max_retries:
                raise error
            delay = retry_after if retry_after is not None else _backoff(attempt)
            log.warning(
                "provider call failed, retrying",
                extra={"provider": self.name, "attempt": attempt + 1, "delay_s": round(delay, 2)},
            )
            await asyncio.sleep(delay)
            attempt += 1

    def _map_error(self, response: httpx.Response) -> ProviderError:
        status = response.status_code
        detail = _extract_error_message(response)
        if status in (401, 403):
            return AuthenticationError(detail, provider=self.name, status_code=status)
        if status == 429:
            return RateLimitError(detail, provider=self.name, status_code=status)
        if status >= 500 or status == 408:
            return ProviderUnavailableError(detail, provider=self.name, status_code=status)
        return InvalidRequestError(detail, provider=self.name, status_code=status)

    def _resolve_temperature(self, temperature: float | None) -> float | None:
        return temperature if temperature is not None else self.default_temperature


def _backoff(attempt: int, base: float = 0.5, cap: float = 8.0) -> float:
    """Exponential back-off with full jitter."""
    return float(min(cap, base * (2**attempt)) * random.uniform(0.5, 1.0))


def _parse_retry_after(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return max(0.0, min(float(value), 30.0))
    except ValueError:
        return None


def _extract_error_message(response: httpx.Response) -> str:
    try:
        body = response.json()
    except (json.JSONDecodeError, ValueError):
        return response.text[:300] or response.reason_phrase
    if isinstance(body, dict):
        err = body.get("error", body)
        if isinstance(err, dict):
            return str(err.get("message") or err.get("type") or err)[:300]
        return str(err)[:300]
    return str(body)[:300]
