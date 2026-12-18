"""Anthropic Messages API adapter."""

from __future__ import annotations

from typing import Any, ClassVar

from amplora.llm.base import LLMProvider, LLMResponse, Message, Role, ToolCall, ToolSpec, Usage


class AnthropicProvider(LLMProvider):
    name: ClassVar[str] = "anthropic"
    default_base_url: ClassVar[str] = "https://api.anthropic.com"

    def __init__(self, *, api_version: str = "2023-06-01", **kwargs: Any) -> None:
        if not kwargs.get("base_url"):
            kwargs["base_url"] = self.default_base_url
        super().__init__(**kwargs)
        self.api_version = api_version

    # ------------------------------------------------------------------ conversion
    @staticmethod
    def split_system(messages: list[Message]) -> tuple[str, list[Message]]:
        system = "\n\n".join(m.content for m in messages if m.role is Role.SYSTEM and m.content)
        return system, [m for m in messages if m.role is not Role.SYSTEM]

    @staticmethod
    def to_wire_messages(messages: list[Message]) -> list[dict[str, Any]]:
        """Convert to Anthropic's block format, merging consecutive same-role turns.

        Tool results are sent as ``tool_result`` blocks inside a *user* turn, and the API
        requires strict user/assistant alternation, so adjacent turns are merged.
        """
        wire: list[dict[str, Any]] = []
        for m in messages:
            if m.role is Role.TOOL:
                role = "user"
                blocks: list[dict[str, Any]] = [
                    {"type": "tool_result", "tool_use_id": m.tool_call_id, "content": m.content}
                ]
            elif m.role is Role.ASSISTANT:
                role = "assistant"
                blocks = [{"type": "text", "text": m.content}] if m.content else []
                blocks += [
                    {"type": "tool_use", "id": tc.id, "name": tc.name, "input": tc.arguments} for tc in m.tool_calls
                ]
            else:
                role = "user"
                blocks = [{"type": "text", "text": m.content or " "}]
            if not blocks:
                continue
            if wire and wire[-1]["role"] == role:
                wire[-1]["content"].extend(blocks)
            else:
                wire.append({"role": role, "content": blocks})
        return wire

    @staticmethod
    def to_wire_tools(tools: list[ToolSpec]) -> list[dict[str, Any]]:
        return [{"name": t.name, "description": t.description, "input_schema": t.parameters} for t in tools]

    def headers(self) -> dict[str, str]:
        return {
            "x-api-key": self.api_key or "",
            "anthropic-version": self.api_version,
            "content-type": "application/json",
        }

    @staticmethod
    def parse_response(data: dict[str, Any], *, provider: str = "anthropic") -> LLMResponse:
        text_parts: list[str] = []
        tool_calls: list[ToolCall] = []
        for block in data.get("content") or []:
            if block.get("type") == "text":
                text_parts.append(block.get("text", ""))
            elif block.get("type") == "tool_use":
                tool_calls.append(ToolCall(id=block["id"], name=block["name"], arguments=block.get("input") or {}))
        usage = data.get("usage") or {}
        return LLMResponse(
            content="".join(text_parts),
            tool_calls=tool_calls,
            usage=Usage(
                input_tokens=int(usage.get("input_tokens") or 0),
                output_tokens=int(usage.get("output_tokens") or 0),
            ),
            model=data.get("model", ""),
            provider=provider,
            finish_reason=data.get("stop_reason"),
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
        system, rest = self.split_system(messages)
        if json_mode:
            system = (system + "\n\nRespond with a single valid JSON object and nothing else.").strip()
        payload: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens or self.default_max_tokens,
            "messages": self.to_wire_messages(rest),
        }
        if system:
            payload["system"] = system
        temp = self._resolve_temperature(temperature)
        if temp is not None:
            payload["temperature"] = min(temp, 1.0)
        if tools:
            payload["tools"] = self.to_wire_tools(tools)
        data = await self._post_json(f"{self.base_url}/v1/messages", payload, self.headers())
        return self.parse_response(data, provider=self.name)
