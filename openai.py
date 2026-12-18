"""OpenAI Chat Completions adapter, plus the OpenAI-compatible family.

Mistral, Ollama, OpenRouter, Groq, Together, vLLM and LM Studio all expose the same
``/chat/completions`` contract, so they share this implementation and differ only in
defaults.
"""

from __future__ import annotations

import json
from typing import Any, ClassVar

from amplora.llm.base import LLMProvider, LLMResponse, Message, Role, ToolCall, ToolSpec, Usage


class OpenAIProvider(LLMProvider):
    name: ClassVar[str] = "openai"
    default_base_url: ClassVar[str] = "https://api.openai.com/v1"
    requires_api_key: ClassVar[bool] = True
    max_tokens_field: ClassVar[str] = "max_completion_tokens"

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("base_url", self.default_base_url)
        if not kwargs.get("base_url"):
            kwargs["base_url"] = self.default_base_url
        super().__init__(**kwargs)

    # ------------------------------------------------------------------ conversion
    @staticmethod
    def to_wire_messages(messages: list[Message]) -> list[dict[str, Any]]:
        wire: list[dict[str, Any]] = []
        for m in messages:
            if m.role is Role.TOOL:
                wire.append({"role": "tool", "tool_call_id": m.tool_call_id, "content": m.content})
            elif m.role is Role.ASSISTANT and m.tool_calls:
                wire.append(
                    {
                        "role": "assistant",
                        "content": m.content or None,
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "type": "function",
                                "function": {
                                    "name": tc.name,
                                    "arguments": json.dumps(tc.arguments),
                                },
                            }
                            for tc in m.tool_calls
                        ],
                    }
                )
            else:
                wire.append({"role": m.role.value, "content": m.content})
        return wire

    @staticmethod
    def to_wire_tools(tools: list[ToolSpec]) -> list[dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.parameters,
                },
            }
            for t in tools
        ]

    def build_payload(
        self,
        messages: list[Message],
        *,
        tools: list[ToolSpec] | None,
        temperature: float | None,
        max_tokens: int | None,
        json_mode: bool,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": self.to_wire_messages(messages),
            self.max_tokens_field: max_tokens or self.default_max_tokens,
        }
        temp = self._resolve_temperature(temperature)
        if temp is not None:
            payload["temperature"] = temp
        if tools:
            payload["tools"] = self.to_wire_tools(tools)
            payload["tool_choice"] = "auto"
        if json_mode and not tools:
            payload["response_format"] = {"type": "json_object"}
        return payload

    def headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    @classmethod
    def parse_response(cls, data: dict[str, Any], *, provider: str) -> LLMResponse:
        choices = data.get("choices") or [{}]
        choice = choices[0]
        message = choice.get("message") or {}
        tool_calls: list[ToolCall] = []
        for raw in message.get("tool_calls") or []:
            fn = raw.get("function") or {}
            args_raw = fn.get("arguments") or "{}"
            try:
                args = json.loads(args_raw) if isinstance(args_raw, str) else dict(args_raw)
            except json.JSONDecodeError:
                args = {"_raw": args_raw}
            tool_calls.append(ToolCall(id=raw.get("id") or fn.get("name", "call"), name=fn["name"], arguments=args))
        usage = data.get("usage") or {}
        return LLMResponse(
            content=message.get("content") or "",
            tool_calls=tool_calls,
            usage=Usage(
                input_tokens=int(usage.get("prompt_tokens") or 0),
                output_tokens=int(usage.get("completion_tokens") or 0),
            ),
            model=data.get("model", ""),
            provider=provider,
            finish_reason=choice.get("finish_reason"),
        )

    # ------------------------------------------------------------------ API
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
        payload = self.build_payload(
            messages,
            tools=tools,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=json_mode,
        )
        data = await self._post_json(f"{self.base_url}/chat/completions", payload, self.headers())
        return self.parse_response(data, provider=self.name)


class MistralProvider(OpenAIProvider):
    name: ClassVar[str] = "mistral"
    default_base_url: ClassVar[str] = "https://api.mistral.ai/v1"
    max_tokens_field: ClassVar[str] = "max_tokens"


class OllamaProvider(OpenAIProvider):
    """Local models served by Ollama's OpenAI-compatible endpoint."""

    name: ClassVar[str] = "ollama"
    default_base_url: ClassVar[str] = "http://localhost:11434/v1"
    requires_api_key: ClassVar[bool] = False
    max_tokens_field: ClassVar[str] = "max_tokens"


class OpenAICompatibleProvider(OpenAIProvider):
    """Any OpenAI-compatible gateway: OpenRouter, Groq, Together, vLLM, LM Studio…"""

    name: ClassVar[str] = "openai_compatible"
    default_base_url: ClassVar[str] = ""
    requires_api_key: ClassVar[bool] = False
    max_tokens_field: ClassVar[str] = "max_tokens"
