"""The :class:`Amplora` facade: one object wiring settings, LLMs, storage and tools.

The CLI, the REST API and Python users all go through this class, so behaviour is
identical everywhere.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from amplora.config import Settings, get_settings
from amplora.core.agent import Agent, AgentRun, EventHandler
from amplora.core.brand import BrandKit
from amplora.core.context import AgentContext
from amplora.core.memory import MemoryStore
from amplora.core.tools import ToolRegistry, ToolResult, default_registry
from amplora.exceptions import AmploraError
from amplora.integrations.hub import IntegrationHub
from amplora.llm.base import LLMProvider, Message
from amplora.llm.factory import build_llm
from amplora.logging import configure_logging, get_logger
from amplora.storage.repository import Repository

log = get_logger("runtime")


class Amplora:
    def __init__(
        self,
        settings: Settings,
        *,
        llm: LLMProvider | None = None,
        brand: BrandKit | None = None,
        repo: Repository | None = None,
        registry: ToolRegistry | None = None,
        integrations: IntegrationHub | None = None,
    ) -> None:
        self.settings = settings
        settings.ensure_dirs()
        self.llm = llm or build_llm(settings)
        self.brand = brand or BrandKit.load(settings.brand_file)
        self.repo = repo or Repository(settings.resolved_database_url)
        self.registry = registry or default_registry()
        self.integrations = integrations or IntegrationHub(settings)
        self.memory = MemoryStore(self.repo)

    @classmethod
    def from_settings(cls, settings: Settings | None = None, **overrides: Any) -> Amplora:
        settings = settings or get_settings()
        configure_logging(settings.log_level, settings.log_json)
        return cls(settings, **overrides)

    # ------------------------------------------------------------------ context
    def context(self, llm: LLMProvider | None = None) -> AgentContext:
        return AgentContext(
            settings=self.settings,
            llm=llm or self.llm,
            brand=self.brand,
            repo=self.repo,
            integrations=self.integrations,
            memory=self.memory,
        )

    # ------------------------------------------------------------------ agent
    async def run(
        self,
        goal: str,
        *,
        session_id: str | None = None,
        categories: set[str] | None = None,
        max_steps: int | None = None,
        on_event: EventHandler | None = None,
        llm: LLMProvider | None = None,
    ) -> AgentRun:
        history: list[Message] = []
        if session_id:
            for past in self.repo.session_history(session_id):
                history.append(Message.user(past["goal"]))
                if past["final_answer"]:
                    history.append(Message.assistant(past["final_answer"]))
        agent = Agent(
            self.context(llm),
            self.registry,
            max_steps=max_steps,
            categories=categories,
            on_event=on_event,
        )
        return await agent.run(goal, history=history, session_id=session_id)

    # ------------------------------------------------------------------ direct skills
    async def invoke(self, tool_name: str, arguments: dict[str, Any]) -> ToolResult:
        """Run one skill directly, bypassing the planner.

        Publishing skills still respect the approval gate unless ``auto_approve`` is on.
        """
        tool = self.registry.get(tool_name)
        ctx = self.context()
        if tool.side_effect and not self.settings.auto_approve:
            validated = tool.input_model.model_validate(arguments).model_dump(mode="json")
            action_id = self.repo.create_action(
                tool=tool.name,
                arguments=validated,
                summary=f"Direct request: {tool.name}",
                run_id=None,
            )
            return ToolResult(
                ok=True,
                tool=tool.name,
                approval_required=True,
                action_id=action_id,
                data={"status": "pending_approval", "action_id": action_id},
            )
        return await tool.invoke(ctx, arguments)

    async def approve(self, action_id: str) -> dict[str, Any]:
        action = self.repo.get_action(action_id)
        if action["status"] != "pending":
            raise AmploraError(f"action {action_id} is already {action['status']}")
        tool = self.registry.get(action["tool"])
        result = await tool.invoke(self.context(), action["arguments"])
        status = "executed" if result.ok else "failed"
        return self.repo.decide_action(action_id, status=status, result=result.model_dump(mode="json"))

    def reject(self, action_id: str, reason: str = "") -> dict[str, Any]:
        action = self.repo.get_action(action_id)
        if action["status"] != "pending":
            raise AmploraError(f"action {action_id} is already {action['status']}")
        return self.repo.decide_action(action_id, status="rejected", result={"reason": reason})

    # ------------------------------------------------------------------ scheduler
    async def publish_due_posts(self, now: datetime | None = None) -> list[dict[str, Any]]:
        """Publish every scheduled post whose time has come. Returns a summary per post."""
        now = now or datetime.now(UTC)
        outcomes: list[dict[str, Any]] = []
        for post in self.repo.due_posts(now):
            try:
                receipt = await self.integrations.publish_social(post["channel"], post["content"])
            except AmploraError as exc:
                self.repo.mark_post(post["id"], status="failed", receipt={"error": str(exc)})
                outcomes.append({"id": post["id"], "status": "failed", "error": str(exc)})
                continue
            status = "published" if receipt.status == "sent" else "dry_run"
            self.repo.mark_post(post["id"], status=status, receipt=receipt.model_dump(mode="json"))
            outcomes.append({"id": post["id"], "status": status, "channel": post["channel"]})
        if outcomes:
            log.info("scheduler published posts", extra={"count": len(outcomes)})
        return outcomes

    # ------------------------------------------------------------------ info
    def info(self) -> dict[str, Any]:
        from amplora.version import __version__

        return {
            "name": "Amplora",
            "version": __version__,
            "provider_chain": self.settings.provider_chain(),
            "dry_run": self.settings.dry_run,
            "auto_approve": self.settings.auto_approve,
            "skills": len(self.registry),
            "brand": self.brand.name,
            "stats": self.repo.stats(),
        }

    async def aclose(self) -> None:
        await self.llm.aclose()
        self.repo.close()
