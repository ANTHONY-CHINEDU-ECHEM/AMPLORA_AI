"""Skill catalogue and direct invocation."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, Form, UploadFile

from amplora.api.deps import get_amplora
from amplora.api.schemas import InvokeRequest
from amplora.core.runtime import Amplora
from amplora.core.tools import ToolResult
from amplora.skills._common import TabularInput
from amplora.skills.analytics import performance_report

router = APIRouter(tags=["skills"])


@router.get("/skills", summary="Every skill with its JSON Schema")
def list_skills(category: str | None = None, amp: Amplora = Depends(get_amplora)) -> list[dict[str, Any]]:
    return [t.describe() for t in amp.registry.all({category} if category else None)]


@router.get("/skills/{name}", summary="One skill")
def get_skill(name: str, amp: Amplora = Depends(get_amplora)) -> dict[str, Any]:
    return amp.registry.get(name).describe()


@router.post("/skills/{name}/invoke", response_model=ToolResult, summary="Run one skill directly")
async def invoke_skill(name: str, body: InvokeRequest, amp: Amplora = Depends(get_amplora)) -> ToolResult:
    return await amp.invoke(name, body.arguments)


@router.post("/analytics/upload", tags=["analytics"], summary="Analyse an uploaded campaign CSV")
async def upload_analytics(
    file: UploadFile = File(...),
    save: bool = Form(default=True),
    amp: Amplora = Depends(get_amplora),
) -> dict[str, Any]:
    raw = (await file.read()).decode("utf-8-sig", errors="replace")
    report = performance_report(TabularInput(csv_text=raw).records())
    if save:
        report["artifact_id"] = amp.repo.save_artifact(
            kind="performance_analysis", title=f"Upload: {file.filename}", content=report
        )
    return report
