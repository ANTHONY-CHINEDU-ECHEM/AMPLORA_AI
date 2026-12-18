"""Fallback routing across providers with per-provider usage accounting."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, ClassVar

from amplora.exceptions import AmploraError, ProviderError
from amplora.llm.base import LLMProvider, LLMResponse, Message, ToolSpec, Usage
from amplora.logging import get_logger

log = get_logger("llm.router")


class LLMRouter(LLMProvider):
    """Try providers in order; fall over on retryable failures.

    Authentication and invalid-request errors are *not* retried elsewhere by default,
    because they usually indicate a configuration problem the operator should see.
    Set ``fail_over_on_any_error=True`` to fall over on every provider error.
    """

    name: ClassVar[str] = "router"

    def __init__(self, providers: list[LLMProvider], *, fail_over_on_any_error: bool = False) -> None:
        if not providers:
            raise AmploraError("LLMRouter needs at least one provider")
        super().__init__(model=providers[0].model)
        self.providers = providers
        self.fail_over_on_any_error = fail_over_on_any_error
        self.usage_by_provider: dict[str, Usage] = defaultdict(Usage)
        self.last_provider: str | None = None

    @property
    def primary(self) -> LLMProvider:
        return self.providers[0]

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
        errors: list[str] = []
        for index, provider in enumerate(self.providers):
            try:
                response = await provider.chat(
                    messages,
                    tools=tools,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    json_mode=json_mode,
                    response_schema=response_schema,
                )
            except ProviderError as exc:
                errors.append(str(exc))
                is_last = index == len(self.providers) - 1
                if is_last or not (exc.retryable or self.fail_over_on_any_error):
                    raise
                log.warning("falling back to next provider", extra={"failed": provider.name})
                continue
            self.last_provider = provider.name
            self.usage_by_provider[provider.name] = self.usage_by_provider[provider.name] + response.usage
            return response
        raise AmploraError("; ".join(errors))  # pragma: no cover - loop always returns/raises

    async def aclose(self) -> None:
        for provider in self.providers:
            await provider.aclose()

    def describe(self) -> dict[str, Any]:
        return {"provider": "router", "chain": [p.describe() for p in self.providers]}
