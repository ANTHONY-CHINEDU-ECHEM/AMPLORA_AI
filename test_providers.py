"""Wire-format and error-handling tests for every LLM adapter (HTTP mocked with respx)."""

from __future__ import annotations

import json

import httpx
import pytest
import respx

from amplora.exceptions import AuthenticationError, InvalidRequestError, RateLimitError
from amplora.llm.anthropic import AnthropicProvider
from amplora.llm.base import Message, ToolCall, ToolSpec
from amplora.llm.gemini import GeminiProvider
from amplora.llm.openai import MistralProvider, OllamaProvider, OpenAIProvider

TOOL = ToolSpec(
    name="score_subject_lines",
    description="Score subject lines.",
    parameters={
        "type": "object",
        "properties": {"subjects": {"type": "array", "items": {"type": "string"}}},
        "required": ["subjects"],
    },
)
CONVO = [
    Message.system("You are Amplora."),
    Message.user("Score: Spring sale"),
    Message.assistant("", [ToolCall(id="c1", name="score_subject_lines", arguments={"subjects": ["Spring sale"]})]),
    Message.tool(call_id="c1", name="score_subject_lines", content='{"ok": true}'),
]


# ----------------------------------------------------------------------------- OpenAI family
@respx.mock
async def test_openai_payload_and_tool_call_parsing() -> None:
    route = respx.post("https://api.openai.com/v1/chat/completions").mock(
        return_value=httpx.Response(
            200,
            json={
                "model": "gpt-test",
                "choices": [
                    {
                        "finish_reason": "tool_calls",
                        "message": {
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "call_9",
                                    "type": "function",
                                    "function": {
                                        "name": "score_subject_lines",
                                        "arguments": '{"subjects": ["A"]}',
                                    },
                                }
                            ],
                        },
                    }
                ],
                "usage": {"prompt_tokens": 12, "completion_tokens": 5},
            },
        )
    )
    provider = OpenAIProvider(model="gpt-test", api_key="sk-test")
    response = await provider.chat(CONVO, tools=[TOOL], temperature=0.2)

    body = json.loads(route.calls.last.request.content)
    assert route.calls.last.request.headers["authorization"] == "Bearer sk-test"
    assert body["model"] == "gpt-test"
    assert body["temperature"] == 0.2
    assert body["max_completion_tokens"] == 2048
    assert body["tools"][0]["function"]["name"] == "score_subject_lines"
    assert body["messages"][2]["tool_calls"][0]["function"]["arguments"] == '{"subjects": ["Spring sale"]}'
    assert body["messages"][3] == {"role": "tool", "tool_call_id": "c1", "content": '{"ok": true}'}
    assert response.tool_calls[0].arguments == {"subjects": ["A"]}
    assert response.usage.total_tokens == 17
    await provider.aclose()


@respx.mock
async def test_openai_json_mode_and_no_temperature_by_default() -> None:
    route = respx.post("https://api.openai.com/v1/chat/completions").mock(
        return_value=httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})
    )
    provider = OpenAIProvider(model="m", api_key="k")
    await provider.chat([Message.user("json please")], json_mode=True)
    body = json.loads(route.calls.last.request.content)
    assert body["response_format"] == {"type": "json_object"}
    assert "temperature" not in body


@respx.mock
async def test_mistral_and_ollama_use_their_endpoints() -> None:
    m = respx.post("https://api.mistral.ai/v1/chat/completions").mock(
        return_value=httpx.Response(200, json={"choices": [{"message": {"content": "hi"}}]})
    )
    o = respx.post("http://localhost:11434/v1/chat/completions").mock(
        return_value=httpx.Response(200, json={"choices": [{"message": {"content": "hey"}}]})
    )
    assert (await MistralProvider(model="x", api_key="k").chat([Message.user("a")])).content == "hi"
    assert (await OllamaProvider(model="llama").chat([Message.user("a")])).content == "hey"
    assert "max_tokens" in json.loads(m.calls.last.request.content)
    assert "authorization" not in o.calls.last.request.headers


@respx.mock
async def test_malformed_tool_arguments_are_preserved() -> None:
    respx.post("https://api.openai.com/v1/chat/completions").mock(
        return_value=httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"tool_calls": [{"id": "1", "function": {"name": "t", "arguments": "{not json"}}]}}
                ]
            },
        )
    )
    response = await OpenAIProvider(model="m", api_key="k").chat([Message.user("x")])
    assert response.tool_calls[0].arguments == {"_raw": "{not json"}


# ----------------------------------------------------------------------------- Anthropic
@respx.mock
async def test_anthropic_payload_merges_turns_and_parses_tool_use() -> None:
    route = respx.post("https://api.anthropic.com/v1/messages").mock(
        return_value=httpx.Response(
            200,
            json={
                "model": "claude-test",
                "stop_reason": "tool_use",
                "content": [
                    {"type": "text", "text": "Let me score that."},
                    {
                        "type": "tool_use",
                        "id": "tu_1",
                        "name": "score_subject_lines",
                        "input": {"subjects": ["B"]},
                    },
                ],
                "usage": {"input_tokens": 30, "output_tokens": 9},
            },
        )
    )
    provider = AnthropicProvider(model="claude-test", api_key="ak")
    response = await provider.chat(CONVO, tools=[TOOL])
    req = route.calls.last.request
    body = json.loads(req.content)
    assert req.headers["x-api-key"] == "ak"
    assert req.headers["anthropic-version"] == "2023-06-01"
    assert body["system"] == "You are Amplora."
    assert [m["role"] for m in body["messages"]] == ["user", "assistant", "user"]
    assert body["messages"][2]["content"][0]["type"] == "tool_result"
    assert body["tools"][0]["input_schema"]["required"] == ["subjects"]
    assert response.content == "Let me score that."
    assert response.tool_calls[0].id == "tu_1"
    assert response.usage.input_tokens == 30


@respx.mock
async def test_anthropic_json_mode_adds_instruction() -> None:
    route = respx.post("https://api.anthropic.com/v1/messages").mock(
        return_value=httpx.Response(200, json={"content": [{"type": "text", "text": "{}"}]})
    )
    await AnthropicProvider(model="c", api_key="k").chat([Message.user("x")], json_mode=True)
    assert "valid JSON" in json.loads(route.calls.last.request.content)["system"]


# ----------------------------------------------------------------------------- Gemini
@respx.mock
async def test_gemini_payload_sanitises_schema_and_parses_function_call() -> None:
    route = respx.post("https://generativelanguage.googleapis.com/v1beta/models/gemini-test:generateContent").mock(
        return_value=httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "functionCall": {
                                        "name": "score_subject_lines",
                                        "args": {"subjects": ["C"]},
                                    }
                                }
                            ]
                        },
                        "finishReason": "STOP",
                    }
                ],
                "usageMetadata": {"promptTokenCount": 40, "candidatesTokenCount": 7},
            },
        )
    )
    schema_tool = ToolSpec(
        name="t",
        description="d",
        parameters={
            "type": "object",
            "additionalProperties": False,
            "properties": {"note": {"anyOf": [{"type": "string"}, {"type": "null"}], "default": None}},
        },
    )
    provider = GeminiProvider(model="gemini-test", api_key="gk")
    response = await provider.chat(CONVO, tools=[schema_tool])
    req = route.calls.last.request
    body = json.loads(req.content)
    assert req.headers["x-goog-api-key"] == "gk"
    assert body["systemInstruction"]["parts"][0]["text"] == "You are Amplora."
    assert [c["role"] for c in body["contents"]] == ["user", "model", "user"]
    assert "functionResponse" in body["contents"][2]["parts"][0]
    params = body["tools"][0]["functionDeclarations"][0]["parameters"]
    assert "additionalProperties" not in params
    assert params["properties"]["note"] == {"type": "string", "nullable": True}
    assert "temperature" not in body["generationConfig"]
    assert response.tool_calls[0].arguments == {"subjects": ["C"]}
    assert response.usage.output_tokens == 7


# ----------------------------------------------------------------------------- errors
@pytest.mark.parametrize(
    ("status", "exc"),
    [
        (401, AuthenticationError),
        (403, AuthenticationError),
        (400, InvalidRequestError),
        (404, InvalidRequestError),
    ],
)
@respx.mock
async def test_non_retryable_errors_map_to_types(status: int, exc: type[Exception]) -> None:
    route = respx.post("https://api.openai.com/v1/chat/completions").mock(
        return_value=httpx.Response(status, json={"error": {"message": "nope"}})
    )
    with pytest.raises(exc, match="nope"):
        await OpenAIProvider(model="m", api_key="k", max_retries=3).chat([Message.user("x")])
    assert route.call_count == 1


@respx.mock
async def test_rate_limit_is_retried_honouring_retry_after() -> None:
    route = respx.post("https://api.openai.com/v1/chat/completions").mock(
        side_effect=[
            httpx.Response(429, headers={"retry-after": "0"}, json={"error": {"message": "slow down"}}),
            httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]}),
        ]
    )
    response = await OpenAIProvider(model="m", api_key="k", max_retries=2).chat([Message.user("x")])
    assert response.content == "ok"
    assert route.call_count == 2


@respx.mock
async def test_retries_exhausted_raise_rate_limit() -> None:
    respx.post("https://api.openai.com/v1/chat/completions").mock(
        return_value=httpx.Response(429, headers={"retry-after": "0"}, json={"error": {"message": "x"}})
    )
    with pytest.raises(RateLimitError):
        await OpenAIProvider(model="m", api_key="k", max_retries=1).chat([Message.user("x")])
