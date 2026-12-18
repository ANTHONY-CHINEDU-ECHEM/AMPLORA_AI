"""Google Gemini ``generateContent`` adapter."""

from __future__ import annotations

import uuid
from typing import Any, ClassVar

from amplora.llm.base import LLMProvider, LLMResponse, Message, Role, ToolCall, ToolSpec, Usage
from amplora.llm.schema import sanitize_for_gemini


class GeminiProvider(LLMProvider):
    name: ClassVar[str] = "gemini"
    default_base_url: ClassVar[str] = "https://generativelanguage.googleapis.com/v1beta"

    def __init__(self, **kwargs: Any) -> None:
        if not kwargs.get("base_url"):
            kwargs["base_url"] = self.default_base_url
        super().__init__(**kwargs)

    # ------------------------------------------------------------------ conversion
    @staticmethod
    def to_wire_contents(messages: list[Message]) -> tuple[dict[str, Any] | None, list[dict]]:
        system_text = "\n\n".join(m.content for m in messages if m.role is Role.SYSTEM)
        system = {"parts": [{"text": system_text}]} if system_text else None
        contents: list[dict[str, Any]] = []
        for m in messages:
            if m.role is Role.SYSTEM:
                continue
            if m.role is Role.TOOL:
                role = "user"
                parts: list[dict[str, Any]] = [
                    {
                        "functionResponse": {
                            "name": m.name or "tool",
                            "response": {"result": m.content},
                        }
                    }
                ]
            elif m.role is Role.ASSISTANT:
                role = "model"
                parts = [{"text": m.content}] if m.content else []
                parts += [{"functionCall": {"name": tc.name, "args": tc.arguments}} for tc in m.tool_calls]
            else:
                role = "user"
                parts = [{"text": m.content or " "}]
            if not parts:
                continue
            if contents and contents[-1]["role"] == role:
                contents[-1]["parts"].extend(parts)
            else:
                contents.append({"role": role, "parts": parts})
        return system, contents

    @staticmethod
    def to_wire_tools(tools: list[ToolSpec]) -> list[dict[str, Any]]:
        return [
            {
                "functionDeclarations": [
                    {
                        "name": t.name,
                        "description": t.description,
                        "parameters": sanitize_for_gemini(t.parameters),
                    }
                    for t in tools
                ]
            }
        ]

    @staticmethod
    def parse_response(data: dict[str, Any], *, provider: str = "gemini") -> LLMResponse:
        candidates = data.get("candidates") or [{}]
        candidate = candidates[0]
        parts = (candidate.get("content") or {}).get("parts") or []
        text: list[str] = []
        calls: list[ToolCall] = []
        for part in parts:
            if "text" in part and not part.get("thought"):
                text.append(part["text"])
            if "functionCall" in part:
                fc = part["functionCall"]
                calls.append(
                    ToolCall(
                        id=fc.get("id") or f"call_{uuid.uuid4().hex[:10]}",
                        name=fc["name"],
                        arguments=fc.get("args") or {},
                    )
                )
        meta = data.get("usageMetadata") or {}
        return LLMResponse(
            content="".join(text),
            tool_calls=calls,
            usage=Usage(
                input_tokens=int(meta.get("promptTokenCount") or 0),
                output_tokens=int(meta.get("candidatesTokenCount") or 0),
            ),
            model=data.get("modelVersion", ""),
            provider=provider,
            finish_reason=candidate.get("finishReason"),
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
        system, contents = self.to_wire_contents(messages)
        generation: dict[str, Any] = {"maxOutputTokens": max_tokens or self.default_max_tokens}
        temp = self._resolve_temperature(temperature)
        if temp is not None:
            generation["temperature"] = temp
        if json_mode and not tools:
            generation["responseMimeType"] = "application/json"
        payload: dict[str, Any] = {"contents": contents, "generationConfig": generation}
        if system:
            payload["systemInstruction"] = system
        if tools:
            payload["tools"] = self.to_wire_tools(tools)
        headers = {"Content-Type": "application/json", "x-goog-api-key": self.api_key or ""}
        url = f"{self.base_url}/models/{self.model}:generateContent"
        data = await self._post_json(url, payload, headers)
        return self.parse_response(data, provider=self.name)
