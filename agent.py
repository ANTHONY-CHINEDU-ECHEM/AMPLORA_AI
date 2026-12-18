"""Agent runs, including Server-Sent Events streaming."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from amplora.api.deps import get_amplora
from amplora.api.schemas import RunRequest
from amplora.core.agent import AgentEvent, AgentRun
from amplora.core.runtime import Amplora
from amplora.llm.factory import build_llm

router = APIRouter(tags=["agent"])


def _llm_for(amp: Amplora, body: RunRequest):  # type: ignore[no-untyped-def]
    return build_llm(amp.settings, override=body.provider) if body.provider else None


@router.post("/agent/run", response_model=AgentRun, summary="Run the agent to completion")
async def run_agent(body: RunRequest, amp: Amplora = Depends(get_amplora)) -> AgentRun:
    return await amp.run(
        body.goal,
        session_id=body.session_id,
        categories=set(body.categories) if body.categories else None,
        max_steps=body.max_steps,
        llm=_llm_for(amp, body),
    )


@router.post(
    "/agent/stream",
    summary="Run the agent and stream every step as Server-Sent Events",
    response_class=StreamingResponse,
)
async def stream_agent(body: RunRequest, amp: Amplora = Depends(get_amplora)) -> StreamingResponse:
    queue: asyncio.Queue[AgentEvent | None] = asyncio.Queue()

    async def on_event(event: AgentEvent) -> None:
        await queue.put(event)

    async def runner() -> None:
        try:
            await amp.run(
                body.goal,
                session_id=body.session_id,
                categories=set(body.categories) if body.categories else None,
                max_steps=body.max_steps,
                on_event=on_event,
                llm=_llm_for(amp, body),
            )
        finally:
            await queue.put(None)

    async def events() -> AsyncIterator[str]:
        task = asyncio.create_task(runner())
        try:
            while True:
                event = await queue.get()
                if event is None:
                    break
                payload: dict[str, Any] = event.model_dump(mode="json")
                yield f"event: {event.type}\ndata: {json.dumps(payload, default=str)}\n\n"
        finally:
            if not task.done():
                task.cancel()

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/runs", summary="Recent runs")
def list_runs(limit: int = 50, amp: Amplora = Depends(get_amplora)) -> list[dict[str, Any]]:
    return amp.repo.list_runs(limit=min(limit, 500))


@router.get("/runs/{run_id}", summary="A run with its full step trace")
def get_run(run_id: str, amp: Amplora = Depends(get_amplora)) -> dict[str, Any]:
    return amp.repo.get_run(run_id)
