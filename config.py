"""Typed runtime configuration.

All settings are read from environment variables prefixed with ``AMPLORA_`` (and from a
``.env`` file in the working directory). See ``.env.example`` for a fully documented list.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

ProviderName = Literal["mock", "openai", "anthropic", "gemini", "mistral", "ollama", "openai_compatible"]

SUPPORTED_PROVIDERS: tuple[str, ...] = (
    "mock",
    "openai",
    "anthropic",
    "gemini",
    "mistral",
    "ollama",
    "openai_compatible",
)


class Settings(BaseSettings):
    """Amplora settings. Every field maps to an ``AMPLORA_<FIELD>`` environment variable."""

    model_config = SettingsConfigDict(
        env_prefix="AMPLORA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        env_ignore_empty=True,
        validate_default=True,
    )

    # ------------------------------------------------------------------ general
    env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_json: bool = False
    data_dir: Path = Path(".amplora")

    # ------------------------------------------------------------------ LLM routing
    provider: ProviderName = "mock"
    fallback_providers: Annotated[list[ProviderName], NoDecode] = Field(default_factory=list)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int = Field(default=2048, ge=64, le=64000)
    request_timeout: float = Field(default=90.0, gt=0)
    max_retries: int = Field(default=2, ge=0, le=8)
    pricing_file: Path | None = None

    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-6.2-sol"
    openai_base_url: str = "https://api.openai.com/v1"

    anthropic_api_key: SecretStr | None = None
    anthropic_model: str = "claude-sonnet-5-5"
    anthropic_base_url: str = "https://api.anthropic.com"
    anthropic_version: str = "2023-06-01"

    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.8-flash"
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"

    mistral_api_key: SecretStr | None = None
    mistral_model: str = "mistral-large-latest"
    mistral_base_url: str = "https://api.mistral.ai/v1"

    ollama_model: str = "llama3.2"
    ollama_base_url: str = "http://localhost:11434/v1"

    openai_compatible_api_key: SecretStr | None = None
    openai_compatible_model: str = ""
    openai_compatible_base_url: str = ""

    # ------------------------------------------------------------------ agent behaviour
    agent_max_steps: int = Field(default=10, ge=1, le=50)
    brand_file: Path | None = None
    dry_run: bool = True
    auto_approve: bool = False
    redact_pii: bool = True
    allow_web_fetch: bool = True
    locale: str = "en-GB"

    # ------------------------------------------------------------------ persistence / API
    database_url: str = ""
    api_key: SecretStr | None = None
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["http://localhost:8000"])
    scheduler_enabled: bool = False
    scheduler_interval_seconds: int = Field(default=60, ge=5)

    # ------------------------------------------------------------------ integrations
    wordpress_url: str | None = None
    wordpress_username: str | None = None
    wordpress_app_password: SecretStr | None = None

    mailchimp_api_key: SecretStr | None = None
    mailchimp_list_id: str | None = None
    mailchimp_from_name: str | None = None
    mailchimp_reply_to: str | None = None

    meta_page_id: str | None = None
    meta_page_access_token: SecretStr | None = None
    meta_graph_version: str = "v24.0"

    linkedin_access_token: SecretStr | None = None
    linkedin_author_urn: str | None = None
    linkedin_api_version: str = "202611"

    x_user_access_token: SecretStr | None = None

    slack_webhook_url: SecretStr | None = None
    generic_webhook_url: str | None = None

    # ------------------------------------------------------------------ validators
    @field_validator("fallback_providers", "cors_origins", mode="before")
    @classmethod
    def _split_csv(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("["):
                return json.loads(stripped)
            return [item.strip() for item in stripped.split(",") if item.strip()]
        return value

    # ------------------------------------------------------------------ helpers
    @property
    def resolved_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite:///{(self.data_dir / 'amplora.db').as_posix()}"

    @property
    def export_dir(self) -> Path:
        return self.data_dir / "exports"

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.export_dir.mkdir(parents=True, exist_ok=True)

    def provider_chain(self) -> list[str]:
        """Primary provider followed by unique fallbacks, in order."""
        chain: list[str] = [self.provider]
        for name in self.fallback_providers:
            if name not in chain:
                chain.append(name)
        return chain


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings instance (cached)."""
    return Settings()


def reset_settings_cache() -> None:
    """Clear the cached settings — used by tests and the CLI ``--env-file`` option."""
    get_settings.cache_clear()
