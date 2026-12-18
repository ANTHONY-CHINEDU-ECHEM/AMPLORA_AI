"""Router fallback, structured output, schema utilities, factory and the mock provider."""

from __future__ import annotations

from typing import Any, ClassVar

import pytest
from pydantic import BaseModel, Field

from amplora.config import Settings
from amplora.exceptions import (
    AuthenticationError,
    ConfigurationError,
    ProviderUnavailableError,
    StructuredOutputError,
)
from amplora.llm.base import LLMProvider, LLMResponse, Message, ToolSpec, Usage
from amplora.llm.factory import build_llm, build_provider, provider_status
from amplora.llm.mock import MockProvider, extract_topic, rank_tools, synthesize
from amplora.llm.pricing import Price, PriceBook
from amplora.llm.router import LLMRouter
from amplora.llm.schema import inline_refs, model_schema, sanitize_for_gemini
from amplora.llm.structured import extract_json, generate_structured


class Scripted(LLMProvider):
    """Returns queued replies or raises queued exceptions."""

    name: ClassVar[str] = "scripted"

    def __init__(self, *outcomes: Any) -> None:
        super().__init__(model="scripted")
        self.outcomes = list(outcomes)
        self.calls = 0

    async def chat(self, messages: list[Message], **kwargs: Any) -> LLMResponse:
        self.calls += 1
        item = self.outcomes.pop(0)
        if isinstance(item, Exception):
            raise item
        return LLMResponse(content=item, usage=Usage(input_tokens=10, output_tokens=2), provider=self.name)


# ----------------------------------------------------------------------------- router
async def test_router_falls_back_on_retryable_error() -> None:
    first = Scripted(ProviderUnavailableError("down", provider="a"))
    second = Scripted("from second")
    router = LLMRouter([first, second])
    response = await router.chat([Message.user("hi")])
    assert response.content == "from second"
    assert router.last_provider == "scripted"
    assert router.usage_by_provider["scripted"].input_tokens == 10


async def test_router_does_not_hide_auth_errors() -> None:
    router = LLMRouter([Scripted(AuthenticationError("bad key")), Scripted("never")])
    with pytest.raises(AuthenticationError):
        await router.chat([Message.user("hi")])


async def test_router_optionally_fails_over_on_any_error() -> None:
    router = LLMRouter([Scripted(AuthenticationError("bad key")), Scripted("ok")], fail_over_on_any_error=True)
    assert (await router.chat([Message.user("hi")])).content == "ok"


def test_router_requires_providers() -> None:
    with pytest.raises(Exception, match="at least one"):
        LLMRouter([])


# ----------------------------------------------------------------------------- structured output
class Out(BaseModel):
    title: str
    score: int = Field(ge=0, le=10)


@pytest.mark.parametrize(
    "text",
    ['{"a": 1}', '```json\n{"a": 1}\n```', 'Sure! Here it is: {"a": 1} Hope that helps.'],
)
def test_extract_json_tolerates_wrappers(text: str) -> None:
    assert extract_json(text) == {"a": 1}


def test_extract_json_rejects_garbage() -> None:
    with pytest.raises(ValueError):
        extract_json("no json here")


async def test_structured_output_repairs_invalid_reply() -> None:
    llm = Scripted('{"title": "x", "score": 99}', '{"title": "Fixed", "score": 7}')
    value, usage = await generate_structured(llm, [Message.user("go")], Out)
    assert value == Out(title="Fixed", score=7)
    assert llm.calls == 2
    assert usage.input_tokens == 20


async def test_structured_output_gives_up() -> None:
    llm = Scripted("bad", "still bad", "nope")
    with pytest.raises(StructuredOutputError):
        await generate_structured(llm, [Message.user("go")], Out, max_attempts=3)


async def test_structured_output_with_mock_provider_validates() -> None:
    value, _ = await generate_structured(MockProvider(), [Message.user("Topic: payroll software")], Out)
    assert 0 <= value.score <= 10


# ----------------------------------------------------------------------------- schema utilities
class Inner(BaseModel):
    x: int


class Outer(BaseModel):
    inner: Inner
    items: list[Inner]
    note: str | None = None


def test_inline_refs_removes_defs() -> None:
    schema = inline_refs(Outer.model_json_schema())
    assert "$defs" not in schema
    assert schema["properties"]["inner"]["properties"]["x"]["type"] == "integer"
    assert schema["properties"]["items"]["items"]["properties"]["x"]["type"] == "integer"


def test_model_schema_is_flat_object() -> None:
    schema = model_schema(Outer)
    assert schema["type"] == "object"
    assert "title" not in schema


def test_sanitize_for_gemini() -> None:
    clean = sanitize_for_gemini(Outer.model_json_schema())
    assert clean["properties"]["note"] == {"type": "string", "nullable": True}
    assert "title" not in clean["properties"]["inner"]


# ----------------------------------------------------------------------------- mock provider
def test_extract_topic_prefers_explicit_line() -> None:
    assert extract_topic("Write something\nTopic: vegan bakery Leeds") == "vegan bakery Leeds"
    assert extract_topic("please write a post about remote work tools") == "post remote work tools"


def test_synthesize_respects_constraints() -> None:
    schema = {
        "type": "object",
        "properties": {
            "headline": {"type": "string", "maxLength": 20},
            "tags": {"type": "array", "items": {"type": "string"}, "minItems": 4},
            "level": {"enum": ["low", "high"]},
            "n": {"type": "integer", "minimum": 3, "maximum": 5},
            "weeks": {"type": "integer", "default": 6},
        },
    }
    value = synthesize(schema, "Topic: email marketing for high street dentists")
    assert len(value["headline"]) <= 20
    assert len(value["tags"]) == 4
    assert value["level"] == "high"  # mentioned in the context
    assert 3 <= value["n"] <= 5
    assert value["weeks"] == 6


def test_mock_is_deterministic() -> None:
    schema = {"type": "object", "properties": {"title": {"type": "string"}}}
    assert synthesize(schema, "Topic: x") == synthesize(schema, "Topic: x")


def test_rank_tools_avoids_publishing_unless_asked() -> None:
    tools = [
        ToolSpec(name="publish_blog_post", description="Publish a blog post", parameters={}),
        ToolSpec(name="write_blog_post", description="Write a blog post", parameters={}),
    ]
    assert rank_tools("Write a blog post about tea", tools)[0].name == "write_blog_post"
    assert rank_tools("Publish the blog post now", tools)[0].name == "publish_blog_post"


async def test_mock_calls_tool_then_summarises() -> None:
    mock = MockProvider()
    tool = ToolSpec(
        name="write_blog_post",
        description="Write a blog post",
        parameters={"type": "object", "properties": {"topic": {"type": "string"}}},
    )
    first = await mock.chat([Message.user("Write a blog post on tea")], tools=[tool])
    assert first.tool_calls[0].name == "write_blog_post"
    second = await mock.chat(
        [
            Message.user("Write a blog post on tea"),
            Message.assistant("", first.tool_calls),
            Message.tool(
                call_id=first.tool_calls[0].id,
                name="write_blog_post",
                content='{"ok": true, "data": {"title": "T"}}',
            ),
        ],
        tools=[tool],
    )
    assert not second.tool_calls
    assert "write_blog_post" in second.content


# ----------------------------------------------------------------------------- factory + pricing
def test_factory_validates_keys() -> None:
    s = Settings(provider="openai")
    with pytest.raises(ConfigurationError, match="OPENAI_API_KEY"):
        build_provider("openai", s)
    with pytest.raises(ConfigurationError, match="unknown provider"):
        build_provider("nope", s)


def test_factory_builds_chain_and_status() -> None:
    s = Settings(provider="anthropic", anthropic_api_key="k", fallback_providers=["ollama", "anthropic"])
    router = build_llm(s)
    assert [p.name for p in router.providers] == ["anthropic", "ollama"]
    status = {row["name"]: row for row in provider_status(s)}
    assert status["anthropic"]["ready"] and status["anthropic"]["active"]
    assert not status["gemini"]["ready"]
    assert status["mock"]["ready"]


def test_price_book() -> None:
    book = PriceBook({"openai:m": Price(input=2.0, output=8.0)})
    usage = Usage(input_tokens=1_000_000, output_tokens=500_000)
    assert book.estimate("openai", "m", usage) == 6.0
    assert book.estimate("openai", "other", usage) is None
    assert book.estimate("mock", "x", usage) == 0.0
