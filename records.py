"""Artifacts, campaigns, approvals, schedule and memory."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from amplora.api.deps import get_amplora
from amplora.api.schemas import MemoryRequest, RejectRequest
from amplora.core.runtime import Amplora
from amplora.core.tools import ToolResult
from amplora.skills.campaign import CampaignBrief

router = APIRouter()


# ---------------------------------------------------------------- artifacts
@router.get("/artifacts", tags=["artifacts"], summary="Saved work products")
def list_artifacts(
    kind: str | None = None,
    campaign_id: str | None = None,
    limit: int = 100,
    amp: Amplora = Depends(get_amplora),
) -> list[dict[str, Any]]:
    return amp.repo.list_artifacts(kind=kind, campaign_id=campaign_id, limit=min(limit, 500))


@router.get("/artifacts/{artifact_id}", tags=["artifacts"])
def get_artifact(artifact_id: str, amp: Amplora = Depends(get_amplora)) -> dict[str, Any]:
    return amp.repo.get_artifact(artifact_id)


# ---------------------------------------------------------------- campaigns
@router.get("/campaigns", tags=["campaigns"])
def list_campaigns(amp: Amplora = Depends(get_amplora)) -> list[dict[str, Any]]:
    return amp.repo.list_campaigns()


@router.get("/campaigns/{campaign_id}", tags=["campaigns"])
def get_campaign(campaign_id: str, amp: Amplora = Depends(get_amplora)) -> dict[str, Any]:
    return amp.repo.get_campaign(campaign_id)


@router.post(
    "/campaigns",
    tags=["campaigns"],
    response_model=ToolResult,
    summary="Plan a full campaign from a brief (autopilot)",
)
async def create_campaign(brief: CampaignBrief, amp: Amplora = Depends(get_amplora)) -> ToolResult:
    return await amp.invoke("plan_campaign", brief.model_dump(mode="json"))


# ---------------------------------------------------------------- approvals
@router.get("/actions", tags=["approvals"], summary="Publishing actions and their status")
def list_actions(status: str | None = None, amp: Amplora = Depends(get_amplora)) -> list[dict[str, Any]]:
    return amp.repo.list_actions(status=status)


@router.post("/actions/{action_id}/approve", tags=["approvals"], summary="Approve and execute")
async def approve_action(action_id: str, amp: Amplora = Depends(get_amplora)) -> dict[str, Any]:
    return await amp.approve(action_id)


@router.post("/actions/{action_id}/reject", tags=["approvals"], summary="Reject an action")
def reject_action(action_id: str, body: RejectRequest, amp: Amplora = Depends(get_amplora)) -> dict[str, Any]:
    return amp.reject(action_id, body.reason)


# ---------------------------------------------------------------- schedule
@router.get("/schedule", tags=["schedule"], summary="Scheduled posts")
def list_schedule(status: str | None = None, amp: Amplora = Depends(get_amplora)) -> list[dict[str, Any]]:
    return amp.repo.list_scheduled(status=status)


@router.post("/schedule/run", tags=["schedule"], summary="Publish every post that is due now")
async def run_schedule(amp: Amplora = Depends(get_amplora)) -> list[dict[str, Any]]:
    return await amp.publish_due_posts()


# ---------------------------------------------------------------- memory
@router.post("/memory", tags=["memory"], summary="Store a durable note")
def add_memory(body: MemoryRequest, amp: Amplora = Depends(get_amplora)) -> dict[str, str]:
    return {"id": amp.memory.remember(body.text, body.tags)}


@router.get("/memory", tags=["memory"], summary="Search memory (BM25)")
def search_memory(q: str = "", k: int = 10, amp: Amplora = Depends(get_amplora)) -> list[dict[str, Any]]:
    if not q:
        return amp.repo.list_memories()[: max(1, min(k, 100))]
    return [
        {"id": r.id, "text": r.text, "score": round(r.score, 4), "tags": list(r.tags)}
        for r in amp.memory.recall(q, k=max(1, min(k, 50)))
    ]
