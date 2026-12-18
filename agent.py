"""The Amplora agent loop.

Reason, call tools, observe, repeat, then answer. Each iteration:

1. send the conversation plus the tool catalogue to the LLM router;
2. execute every requested tool (validating arguments first);
3. route side-effecting tools (publish, send, launch) through the approval gate;
4. append results and continue until the model answers or ``max_steps`` is reached.

Every step is emitted as an :class:`AgentEvent` so the CLI and the dashboard can stream
progress live, and the complete trace is persisted for audit.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from amplora.core.context import AgentContext
from amplora.core.tools import Tool, ToolRegistry, ToolResult
from amplora.exceptions import AmploraError, ToolNotFoundError
from amplora.llm.base import Message, ToolCall, Usage
from amplora.logging import get_logger

log = get_logger("agent")

EventType = Literal["run_started", "thinking", "tool_call", "tool_result", "final", "error"]
EventHandler = Callable[["AgentEvent"], Awaitable[None] | None]

MAX_TOOL_RESULT_CHARS = 12_000

AGENT_PROTOCOL = """\
Operating procedure:
1. Work out what the user ultimately needs and the smallest set of steps to deliver it.
2. Use tools for anything that needs data, analysis, generation at scale or an external
   action. Prefer one well-chosen tool call over many speculative ones.
3. Tools marked as publishing create approval requests; never claim something was
   published or sent unless a tool result confirms it.
4. Never fabricate metrics, prices, reviews, testimonials or quotes.
5. Finish with a concise, well-structured Markdown answer: what you produced, the key
   recommendations and clear next steps. Refer to saved artifacts by title."""


class AgentEvent(BaseModel):
    type: EventType
    run_id: str
    step: int = 0
    data: dict[str, Any] = Field(default_factory=dict)
    timestamp: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())


class AgentStep(BaseModel):
    index: int
    tool: str
    arguments: dict[str, Any]
    result: ToolResult


class AgentRun(BaseModel):
    id: str
    goal: str
    status: Literal["completed", "failed", "max_steps"]
    final_answer: str
    steps: list[AgentStep]
    usage: Usage
    provider: str
    pending_actions: list[str] = Field(default_factory=list)
    artifacts: list[str] = Field(default_factory=list)
    error: str | None = None


class Agent:
    def __init__(
        self,
        ctx: AgentContext,
        registry: ToolRegistry,
        *,
        max_steps: int | None = None,
        categories: set[str] | None = None,
        on_event: EventHandler | None = None,
    ) -> None:
        self.ctx = ctx
        self.registry = registry
        self.max_steps = max_steps or ctx.settings.agent_max_steps
        self.categories = categories
        self.on_event = on_event

    async def _emit(self, event: AgentEvent) -> None:
        if self.on_event is None:
            return
        outcome = self.on_event(event)
        if outcome is not None:
            await outcome

    def _system_prompt(self, goal: str) -> str:
        memory = self.ctx.memory.context_block(goal)
        parts = [
            self.ctx.system_prompt("autonomous marketing lead and orchestrator"),
            AGENT_PROTOCOL,
            f"Execution mode: {'DRY RUN (no live publishing)' if self.ctx.settings.dry_run else 'LIVE'}.",
        ]
        if memory:
            parts.append(memory)
        return "\n\n".join(parts)

    async def run(
        self,
        goal: str,
        *,
        history: list[Message] | None = None,
        session_id: str | None = None,
    ) -> AgentRun:
        provider = getattr(self.ctx.llm, "primary", self.ctx.llm).name
        run_id = self.ctx.repo.create_run(goal, provider=provider, session_id=session_id)
        self.ctx.run_id = run_id
        start_usage = self.ctx.usage
        messages: list[Message] = [
            Message.system(self._system_prompt(goal)),
            *(history or []),
            Message.user(goal),
        ]
        specs = self.registry.specs(self.categories)
        steps: list[AgentStep] = []
        pending: list[str] = []
        artifacts: list[str] = []
        status: Literal["completed", "failed", "max_steps"] = "max_steps"
        final_answer = ""
        error: str | None = None

        await self._emit(AgentEvent(type="run_started", run_id=run_id, data={"goal": goal}))
        try:
            for step_no in range(1, self.max_steps + 1):
                await self._emit(AgentEvent(type="thinking", run_id=run_id, step=step_no))
                response = await self.ctx.llm.chat(messages, tools=specs)
                self.ctx.usage = self.ctx.usage + response.usage

                if not response.tool_calls:
                    final_answer = response.content.strip()
                    status = "completed"
                    break

                messages.append(Message.assistant(response.content, response.tool_calls))
                for call in response.tool_calls:
                    await self._emit(
                        AgentEvent(
                            type="tool_call",
                            run_id=run_id,
                            step=step_no,
                            data={"tool": call.name, "arguments": call.arguments},
                        )
                    )
                    result = await self._execute(call)
                    steps.append(
                        AgentStep(
                            index=len(steps) + 1,
                            tool=call.name,
                            arguments=call.arguments,
                            result=result,
                        )
                    )
                    if result.action_id:
                        pending.append(result.action_id)
                    if result.artifact_id:
                        artifacts.append(result.artifact_id)
                    await self._emit(
                        AgentEvent(
                            type="tool_result",
                            run_id=run_id,
                            step=step_no,
                            data=result.model_dump(mode="json"),
                        )
                    )
                    messages.append(Message.tool(call_id=call.id, name=call.name, content=_serialise_result(result)))
            else:
                final_answer = await self._force_final(messages)
        except AmploraError as exc:
            status = "failed"
            error = str(exc)
            final_answer = f"The run stopped because of an error: {exc}"
            log.error("agent run failed", extra={"run_id": run_id, "error": error})
            await self._emit(AgentEvent(type="error", run_id=run_id, data={"error": error}))

        usage = Usage(
            input_tokens=self.ctx.usage.input_tokens - start_usage.input_tokens,
            output_tokens=self.ctx.usage.output_tokens - start_usage.output_tokens,
        )
        run = AgentRun(
            id=run_id,
            goal=goal,
            status=status,
            final_answer=final_answer,
            steps=steps,
            usage=usage,
            provider=getattr(self.ctx.llm, "last_provider", None) or provider,
            pending_actions=pending,
            artifacts=artifacts,
            error=error,
        )
        self.ctx.repo.finish_run(
            run_id,
            status=status,
            final_answer=final_answer,
            steps=[s.model_dump(mode="json") for s in steps],
            usage={**usage.model_dump(), "total_tokens": usage.total_tokens},
            error=error,
        )
        await self._emit(
            AgentEvent(
                type="final",
                run_id=run_id,
                data={"answer": final_answer, "status": status, "usage": usage.model_dump()},
            )
        )
        return run

    async def _execute(self, call: ToolCall) -> ToolResult:
        try:
            tool = self.registry.get(call.name)
        except ToolNotFoundError as exc:
            return ToolResult(ok=False, tool=call.name, error=str(exc))
        if tool.side_effect and not self.ctx.settings.auto_approve:
            return self._request_approval(tool, call.arguments)
        return await tool.invoke(self.ctx, call.arguments)

    def _request_approval(self, tool: Tool, arguments: dict[str, Any]) -> ToolResult:
        validated = tool.input_model.model_validate(arguments).model_dump(mode="json")
        summary = f"{tool.description.split('.')[0]}: " + json.dumps(validated)[:240]
        action_id = self.ctx.repo.create_action(
            tool=tool.name, arguments=validated, summary=summary, run_id=self.ctx.run_id
        )
        return ToolResult(
            ok=True,
            tool=tool.name,
            approval_required=True,
            action_id=action_id,
            data={
                "status": "pending_approval",
                "action_id": action_id,
                "message": "Queued for human approval. Nothing has been published yet.",
            },
        )

    async def _force_final(self, messages: list[Message]) -> str:
        messages.append(
            Message.user(
                "You have reached the step limit. Stop calling tools and give your best "
                "final answer now, noting anything left undone."
            )
        )
        response = await self.ctx.llm.chat(messages)
        self.ctx.usage = self.ctx.usage + response.usage
        return response.content.strip()


def _serialise_result(result: ToolResult) -> str:
    payload = result.model_dump(mode="json", exclude_none=True)
    text = json.dumps(payload, default=_json_default)
    if len(text) > MAX_TOOL_RESULT_CHARS:
        text = text[:MAX_TOOL_RESULT_CHARS] + '..."[truncated]"'
    return text


def _json_default(value: Any) -> Any:
    if isinstance(value, datetime | date):
        return value.isoformat()
    return str(value)
