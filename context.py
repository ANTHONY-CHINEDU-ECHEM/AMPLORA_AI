"""The execution context handed to every skill.

Skills never build providers, sessions or HTTP clients themselves; everything comes from
:class:`AgentContext`. That keeps skills small, testable and provider-agnostic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import TYPE_CHECKING, Any, TypeVar

import httpx
from pydantic import BaseModel

from amplora.config import Settings
from amplora.core.brand import BrandKit
from amplora.core.memory import MemoryStore
from amplora.exceptions import AmploraError
from amplora.guardrails.compliance import ComplianceChecker
from amplora.guardrails.pii import redact
from amplora.llm.base import LLMProvider, Message, Usage
from amplora.llm.structured import generate_structured
from amplora.storage.repository import Repository

if TYPE_CHECKING:
    from amplora.integrations.hub import IntegrationHub

T = TypeVar("T", bound=BaseModel)

USER_AGENT = "AmploraBot/1.0 (+https://github.com/YOUR_USERNAME/amplora)"


@dataclass
class AgentContext:
    settings: Settings
    llm: LLMProvider
    brand: BrandKit
    repo: Repository
    integrations: IntegrationHub
    memory: MemoryStore
    run_id: str | None = None
    usage: Usage = field(default_factory=Usage)

    @property
    def compliance(self) -> ComplianceChecker:
        return ComplianceChecker(self.brand)

    # ------------------------------------------------------------------ prompting
    def system_prompt(self, role: str) -> str:
        return (
            f"You are Amplora, a senior digital marketing specialist acting as: {role}.\n"
            f"Today is {date.today().isoformat()}. Locale: {self.settings.locale}.\n"
            "Be specific, evidence-led and honest. Never invent statistics, quotes, reviews "
            "or customer names; where data is missing, say what should be measured instead.\n\n"
            f"{self.brand.prompt_block()}"
        )

    def _prepare(self, text: str) -> str:
        return redact(text).text if self.settings.redact_pii else text

    async def generate(
        self,
        prompt: str,
        output_model: type[T],
        *,
        role: str,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> T:
        """Structured generation with brand context, PII redaction and usage tracking."""
        messages = [Message.system(self.system_prompt(role)), Message.user(self._prepare(prompt))]
        value, usage = await generate_structured(
            self.llm,
            messages,
            output_model,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        self.usage = self.usage + usage
        return value

    async def write(self, prompt: str, *, role: str, max_tokens: int | None = None) -> str:
        """Free-form text generation."""
        messages = [Message.system(self.system_prompt(role)), Message.user(self._prepare(prompt))]
        response = await self.llm.chat(messages, max_tokens=max_tokens)
        self.usage = self.usage + response.usage
        return response.content.strip()

    # ------------------------------------------------------------------ web
    async def fetch_html(self, url: str) -> str:
        """Fetch a public page for audits. Respects ``AMPLORA_ALLOW_WEB_FETCH``."""
        if not self.settings.allow_web_fetch:
            raise AmploraError("web fetching is disabled (AMPLORA_ALLOW_WEB_FETCH=false)")
        if not url.startswith(("http://", "https://")):
            raise AmploraError("only http(s) URLs can be fetched")
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
            response = await client.get(url)
            response.raise_for_status()
            return response.text

    # ------------------------------------------------------------------ persistence
    def save(self, kind: str, title: str, content: dict[str, Any], **links: Any) -> str:
        return self.repo.save_artifact(kind=kind, title=title, content=content, run_id=self.run_id, **links)
