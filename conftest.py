"""Shared fixtures. Every test runs offline against an isolated data directory."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from amplora.config import Settings, reset_settings_cache
from amplora.core.brand import BrandKit
from amplora.core.context import AgentContext
from amplora.core.runtime import Amplora

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


@pytest.fixture(autouse=True)
def _isolate_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    for key in list(__import__("os").environ):
        if key.startswith("AMPLORA_"):
            monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("AMPLORA_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.chdir(tmp_path)
    reset_settings_cache()
    yield
    reset_settings_cache()


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(data_dir=tmp_path / "data", provider="mock", allow_web_fetch=False)


@pytest.fixture
def brand() -> BrandKit:
    return BrandKit.load(EXAMPLES / "brand.yaml")


@pytest.fixture
async def amp(settings: Settings, brand: BrandKit) -> AsyncIterator[Amplora]:
    runtime = Amplora(settings, brand=brand)
    yield runtime
    await runtime.aclose()


@pytest.fixture
async def amp_factory(settings: Settings) -> AsyncIterator[Callable[..., Amplora]]:
    """Build runtimes with setting overrides; every one is closed after the test."""
    created: list[Amplora] = []

    def make(**overrides: Any) -> Amplora:
        runtime = Amplora(settings.model_copy(update=overrides))
        created.append(runtime)
        return runtime

    yield make
    for runtime in created:
        await runtime.aclose()


@pytest.fixture
def ctx(amp: Amplora) -> AgentContext:
    return amp.context()


@pytest.fixture
def client(settings: Settings, brand: BrandKit) -> Iterator[TestClient]:
    from amplora.api.app import create_app

    runtime = Amplora(settings, brand=brand)
    with TestClient(create_app(runtime)) as test_client:
        yield test_client


@pytest.fixture
def sample_csv() -> Path:
    return EXAMPLES / "sample_campaign_data.csv"


@pytest.fixture
def sample_html() -> str:
    return (EXAMPLES / "sample_page.html").read_text(encoding="utf-8")
