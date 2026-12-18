"""Build providers from :class:`~amplora.config.Settings`."""

from __future__ import annotations

from typing import Any

from amplora.config import Settings
from amplora.exceptions import ConfigurationError
from amplora.llm.anthropic import AnthropicProvider
from amplora.llm.base import LLMProvider
from amplora.llm.gemini import GeminiProvider
from amplora.llm.mock import MockProvider
from amplora.llm.openai import (
    MistralProvider,
    OllamaProvider,
    OpenAICompatibleProvider,
    OpenAIProvider,
)
from amplora.llm.router import LLMRouter

PROVIDER_CLASSES: dict[str, type[LLMProvider]] = {
    "mock": MockProvider,
    "openai": OpenAIProvider,
    "anthropic": AnthropicProvider,
    "gemini": GeminiProvider,
    "mistral": MistralProvider,
    "ollama": OllamaProvider,
    "openai_compatible": OpenAICompatibleProvider,
}


def _secret(value: Any) -> str | None:
    return value.get_secret_value() if value is not None else None


def provider_options(name: str, settings: Settings) -> dict[str, Any]:
    """Constructor keyword arguments for provider ``name``."""
    common: dict[str, Any] = {
        "timeout": settings.request_timeout,
        "max_retries": settings.max_retries,
        "default_max_tokens": settings.max_tokens,
        "default_temperature": settings.temperature,
    }
    match name:
        case "mock":
            return common
        case "openai":
            return {
                **common,
                "model": settings.openai_model,
                "api_key": _secret(settings.openai_api_key),
                "base_url": settings.openai_base_url,
            }
        case "anthropic":
            return {
                **common,
                "model": settings.anthropic_model,
                "api_key": _secret(settings.anthropic_api_key),
                "base_url": settings.anthropic_base_url,
                "api_version": settings.anthropic_version,
            }
        case "gemini":
            return {
                **common,
                "model": settings.gemini_model,
                "api_key": _secret(settings.gemini_api_key),
                "base_url": settings.gemini_base_url,
            }
        case "mistral":
            return {
                **common,
                "model": settings.mistral_model,
                "api_key": _secret(settings.mistral_api_key),
                "base_url": settings.mistral_base_url,
            }
        case "ollama":
            return {**common, "model": settings.ollama_model, "base_url": settings.ollama_base_url}
        case "openai_compatible":
            return {
                **common,
                "model": settings.openai_compatible_model,
                "api_key": _secret(settings.openai_compatible_api_key),
                "base_url": settings.openai_compatible_base_url,
            }
    raise ConfigurationError(f"unknown provider '{name}'")


def provider_status(settings: Settings) -> list[dict[str, Any]]:
    """Report, for every supported provider, whether it is ready to use."""
    rows: list[dict[str, Any]] = []
    for name in PROVIDER_CLASSES:
        opts = provider_options(name, settings)
        problems = _validate(name, opts)
        rows.append(
            {
                "name": name,
                "model": opts.get("model", "amplora-mock-1"),
                "ready": not problems,
                "issues": problems,
                "active": name in settings.provider_chain(),
            }
        )
    return rows


def _validate(name: str, opts: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    if name in {"openai", "anthropic", "gemini", "mistral"} and not opts.get("api_key"):
        problems.append(f"set AMPLORA_{name.upper()}_API_KEY")
    if name == "openai_compatible":
        if not opts.get("base_url"):
            problems.append("set AMPLORA_OPENAI_COMPATIBLE_BASE_URL")
        if not opts.get("model"):
            problems.append("set AMPLORA_OPENAI_COMPATIBLE_MODEL")
    return problems


def build_provider(name: str, settings: Settings) -> LLMProvider:
    if name not in PROVIDER_CLASSES:
        raise ConfigurationError(f"unknown provider '{name}'. Choose one of: {', '.join(PROVIDER_CLASSES)}")
    opts = provider_options(name, settings)
    problems = _validate(name, opts)
    if problems:
        raise ConfigurationError(f"provider '{name}' is not configured: {'; '.join(problems)}")
    return PROVIDER_CLASSES[name](**opts)


def build_llm(settings: Settings, override: str | None = None) -> LLMRouter:
    """Router over the configured chain (or a single ``override`` provider)."""
    chain = [override] if override else settings.provider_chain()
    return LLMRouter([build_provider(name, settings) for name in chain])
