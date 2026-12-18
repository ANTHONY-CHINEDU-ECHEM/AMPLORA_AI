"""Health, info, providers, integrations and brand endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from amplora.api.deps import get_amplora
from amplora.core.brand import BrandKit
from amplora.core.runtime import Amplora
from amplora.llm.factory import provider_status
from amplora.version import __version__

router = APIRouter()
health_router = APIRouter()


@health_router.get("/health", tags=["system"], summary="Liveness probe")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@router.get("/info", tags=["system"], summary="Runtime configuration and counters")
def info(amp: Amplora = Depends(get_amplora)) -> dict[str, Any]:
    return amp.info()


@router.get("/providers", tags=["system"], summary="LLM provider readiness")
def providers(amp: Amplora = Depends(get_amplora)) -> list[dict[str, Any]]:
    return provider_status(amp.settings)


@router.get("/integrations", tags=["system"], summary="Connector status and mode")
def integrations(amp: Amplora = Depends(get_amplora)) -> list[dict[str, Any]]:
    return amp.integrations.status()


@router.get("/brand", tags=["brand"], response_model=BrandKit, summary="Current brand kit")
def get_brand(amp: Amplora = Depends(get_amplora)) -> BrandKit:
    return amp.brand


@router.put("/brand", tags=["brand"], response_model=BrandKit, summary="Replace the brand kit")
def put_brand(brand: BrandKit, amp: Amplora = Depends(get_amplora)) -> BrandKit:
    amp.brand = brand
    if amp.settings.brand_file:
        brand.save(amp.settings.brand_file)
    return brand
