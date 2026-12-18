"""Request and response models for the REST API."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from amplora.config import ProviderName


class RunRequest(BaseModel):
    goal: str = Field(min_length=3, max_length=8000, examples=["Plan a LinkedIn launch campaign"])
    session_id: str | None = Field(default=None, max_length=64)
    categories: list[str] | None = Field(default=None, description="Restrict tools to categories.")
    max_steps: int | None = Field(default=None, ge=1, le=50)
    provider: ProviderName | None = Field(default=None, description="Override the provider chain.")


class InvokeRequest(BaseModel):
    arguments: dict[str, Any] = Field(default_factory=dict)


class RejectRequest(BaseModel):
    reason: str = ""


class MemoryRequest(BaseModel):
    text: str = Field(min_length=3, max_length=2000)
    tags: list[str] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    error: str
    detail: str
