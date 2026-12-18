"""Tool definitions and the registry the agent plans over.

A *tool* is an async function ``(ctx, params) -> BaseModel | dict`` whose parameters are
a pydantic model. The model's JSON Schema becomes the function signature the LLM sees,
and incoming arguments are validated against it before the function runs.
"""

from __future__ import annotations

import inspect
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from amplora.core.context import AgentContext
from amplora.exceptions import ToolNotFoundError
from amplora.llm.base import ToolSpec
from amplora.llm.schema import model_schema

ToolFunc = Callable[[AgentContext, Any], Awaitable[Any] | Any]

CATEGORIES = (
    "strategy",
    "seo",
    "content",
    "social",
    "email",
    "ads",
    "analytics",
    "experiments",
    "research",
    "audience",
    "cro",
    "community",
    "reporting",
    "publishing",
)


class ToolResult(BaseModel):
    ok: bool
    tool: str
    data: Any = None
    error: str | None = None
    duration_ms: int = 0
    approval_required: bool = False
    action_id: str | None = None
    artifact_id: str | None = None


@dataclass
class Tool:
    name: str
    description: str
    category: str
    input_model: type[BaseModel]
    func: ToolFunc
    side_effect: bool = False
    uses_llm: bool = False
    examples: list[dict[str, Any]] = field(default_factory=list)

    def spec(self) -> ToolSpec:
        return ToolSpec(name=self.name, description=self.description, parameters=model_schema(self.input_model))

    def describe(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "category": self.category,
            "side_effect": self.side_effect,
            "uses_llm": self.uses_llm,
            "parameters": model_schema(self.input_model),
            "examples": self.examples,
        }

    async def invoke(self, ctx: AgentContext, arguments: dict[str, Any]) -> ToolResult:
        started = time.perf_counter()
        try:
            params = self.input_model.model_validate(arguments)
        except ValidationError as exc:
            return ToolResult(
                ok=False,
                tool=self.name,
                error="invalid arguments: " + _summarise_validation(exc),
                duration_ms=_ms(started),
            )
        try:
            outcome = self.func(ctx, params)
            if inspect.isawaitable(outcome):
                outcome = await outcome
        except Exception as exc:  # tools must never crash the agent loop
            return ToolResult(
                ok=False,
                tool=self.name,
                error=f"{exc.__class__.__name__}: {exc}",
                duration_ms=_ms(started),
            )
        data = outcome.model_dump(mode="json") if isinstance(outcome, BaseModel) else outcome
        artifact_id = data.pop("_artifact_id", None) if isinstance(data, dict) else None
        return ToolResult(ok=True, tool=self.name, data=data, duration_ms=_ms(started), artifact_id=artifact_id)


def _ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


def _summarise_validation(exc: ValidationError) -> str:
    parts = []
    for err in exc.errors()[:5]:
        loc = ".".join(str(p) for p in err["loc"]) or "input"
        parts.append(f"{loc}: {err['msg']}")
    return "; ".join(parts)


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> Tool:
        if tool.name in self._tools:
            raise ValueError(f"duplicate tool name '{tool.name}'")
        if tool.category not in CATEGORIES:
            raise ValueError(f"unknown category '{tool.category}' for tool '{tool.name}'")
        self._tools[tool.name] = tool
        return tool

    def get(self, name: str) -> Tool:
        try:
            return self._tools[name]
        except KeyError as exc:
            raise ToolNotFoundError(f"no tool named '{name}'") from exc

    def __contains__(self, name: object) -> bool:
        return name in self._tools

    def __len__(self) -> int:
        return len(self._tools)

    def all(self, categories: set[str] | None = None) -> list[Tool]:
        tools = sorted(self._tools.values(), key=lambda t: (CATEGORIES.index(t.category), t.name))
        if categories:
            tools = [t for t in tools if t.category in categories]
        return tools

    def specs(self, categories: set[str] | None = None) -> list[ToolSpec]:
        return [t.spec() for t in self.all(categories)]


# ---------------------------------------------------------------------------- decorator
_PENDING: list[Tool] = []


def skill(
    name: str,
    *,
    category: str,
    description: str,
    side_effect: bool = False,
    uses_llm: bool = False,
    examples: list[dict[str, Any]] | None = None,
) -> Callable[[ToolFunc], ToolFunc]:
    """Declare a function as an agent tool. Collected by :func:`default_registry`."""

    def decorator(func: ToolFunc) -> ToolFunc:
        hints = inspect.get_annotations(func, eval_str=True)
        params = list(inspect.signature(func).parameters)
        if len(params) != 2:
            raise TypeError(f"skill '{name}' must take (ctx, params)")
        input_model = hints.get(params[1])
        if not (isinstance(input_model, type) and issubclass(input_model, BaseModel)):
            raise TypeError(f"skill '{name}' params must be annotated with a pydantic model")
        _PENDING.append(
            Tool(
                name=name,
                description=description,
                category=category,
                input_model=input_model,
                func=func,
                side_effect=side_effect,
                uses_llm=uses_llm,
                examples=examples or [],
            )
        )
        return func

    return decorator


def default_registry() -> ToolRegistry:
    """Import every skill module and return a registry with all their tools."""
    import amplora.skills  # noqa: F401  (registers tools via @skill)

    registry = ToolRegistry()
    for tool in _PENDING:
        registry.register(tool)
    return registry


class EmptyParams(BaseModel):
    """For tools that take no arguments."""

    model_config = {"extra": "ignore"}

    note: str | None = Field(default=None, description="Optional free-text note.")
