"""Agent loop, approvals, scheduler, memory, LLM skills and connectors."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, ClassVar

import httpx
import pytest
import respx
from pydantic import SecretStr

from amplora.config import Settings
from amplora.core.agent import AgentEvent
from amplora.core.memory import BM25, tokenize
from amplora.core.runtime import Amplora
from amplora.core.tools import ToolRegistry, default_registry
from amplora.exceptions import AmploraError, IntegrationNotConfiguredError
from amplora.integrations.hub import IntegrationHub
from amplora.llm.base import LLMProvider, LLMResponse, Message, ToolCall, Usage


class Planner(LLMProvider):
    """Calls the given tools in order, then answers."""

    name: ClassVar[str] = "planner"

    def __init__(self, calls: list[tuple[str, dict[str, Any]]]) -> None:
        super().__init__(model="planner")
        self.calls = calls

    async def chat(self, messages: list[Message], **kwargs: Any) -> LLMResponse:
        done = sum(1 for m in messages if m.role.value == "tool")
        if kwargs.get("tools") and done < len(self.calls):
            name, args = self.calls[done]
            return LLMResponse(
                tool_calls=[ToolCall(id=f"c{done}", name=name, arguments=args)],
                usage=Usage(input_tokens=5, output_tokens=1),
                provider=self.name,
            )
        return LLMResponse(content="All done.", usage=Usage(input_tokens=5, output_tokens=3), provider=self.name)


# ----------------------------------------------------------------------------- registry
def test_registry_contains_every_skill() -> None:
    registry = default_registry()
    assert len(registry) == 45
    names = {t.name for t in registry.all()}
    assert {"plan_campaign", "seo_audit_page", "allocate_budget", "publish_social_post"} <= names
    side_effects = {t.name for t in registry.all() if t.side_effect}
    assert side_effects == {
        "publish_social_post",
        "schedule_social_post",
        "publish_blog_post",
        "send_email_campaign",
        "notify_team",
    }
    for tool in registry.all():
        spec = tool.spec()
        assert spec.parameters["type"] == "object"
        assert "$defs" not in str(spec.parameters)
        assert len(tool.description) > 20


def test_registry_rejects_duplicates() -> None:
    registry = default_registry()
    with pytest.raises(ValueError, match="duplicate"):
        registry.register(registry.get("allocate_budget"))
    assert "nope" not in registry
    assert isinstance(ToolRegistry(), ToolRegistry)


# ----------------------------------------------------------------------------- agent loop
async def test_agent_runs_tools_and_persists_trace(amp: Amplora) -> None:
    events: list[AgentEvent] = []
    llm = Planner(
        [
            ("score_subject_lines", {"subjects": ["Spring cohort is open", "FREE!!!"]}),
            ("ab_sample_size", {"baseline_rate": 0.1, "minimum_detectable_effect": 0.2}),
        ]
    )
    run = await amp.run("Score subject lines and size a test", llm=llm, on_event=events.append)
    assert run.status == "completed"
    assert run.final_answer == "All done."
    assert [s.tool for s in run.steps] == ["score_subject_lines", "ab_sample_size"]
    assert all(s.result.ok for s in run.steps)
    assert run.usage.input_tokens == 15
    types = [e.type for e in events]
    assert types[0] == "run_started" and types[-1] == "final"
    assert types.count("tool_result") == 2
    stored = amp.repo.get_run(run.id)
    assert stored["status"] == "completed" and len(stored["steps"]) == 2


async def test_agent_reports_tool_errors_without_crashing(amp: Amplora) -> None:
    llm = Planner([("ab_sample_size", {"baseline_rate": 5}), ("does_not_exist", {})])
    run = await amp.run("Break things", llm=llm)
    assert run.status == "completed"
    assert run.steps[0].result.ok is False and "invalid arguments" in (run.steps[0].result.error or "")
    assert "no tool named" in (run.steps[1].result.error or "")


async def test_agent_step_limit(amp: Amplora) -> None:
    llm = Planner([("score_subject_lines", {"subjects": ["a b c"]})] * 10)
    run = await amp.run("Loop", llm=llm, max_steps=2)
    assert run.status == "max_steps"
    assert len(run.steps) == 2


async def test_agent_queues_publishing_for_approval(amp: Amplora) -> None:
    llm = Planner([("publish_social_post", {"channel": "linkedin", "text": "Applications are open."})])
    run = await amp.run("Publish this", llm=llm)
    assert run.pending_actions
    action = amp.repo.get_action(run.pending_actions[0])
    assert action["status"] == "pending"
    decided = await amp.approve(action["id"])
    assert decided["status"] == "executed"
    assert decided["result"]["data"]["status"] == "dry_run"
    with pytest.raises(AmploraError, match="already"):
        await amp.approve(action["id"])


async def test_reject_action(amp: Amplora) -> None:
    result = await amp.invoke("notify_team", {"message": "Weekly report ready"})
    assert result.approval_required
    rejected = amp.reject(result.action_id or "", "not now")
    assert rejected["status"] == "rejected"


async def test_auto_approve_executes_directly(amp_factory: Callable[..., Amplora]) -> None:
    amp = amp_factory(auto_approve=True)
    result = await amp.invoke("publish_social_post", {"channel": "x", "text": "Hello"})
    assert result.ok and not result.approval_required
    assert result.data["status"] == "dry_run"


async def test_compliance_guardrail_blocks_publishing(amp_factory: Callable[..., Amplora]) -> None:
    amp = amp_factory(auto_approve=True)
    result = await amp.invoke("publish_social_post", {"channel": "linkedin", "text": "Guaranteed returns!"})
    assert not result.ok and "compliance" in (result.error or "")


async def test_session_history_is_replayed(amp: Amplora) -> None:
    seen: list[int] = []

    class Counter(Planner):
        async def chat(self, messages: list[Message], **kwargs: Any) -> LLMResponse:
            seen.append(len(messages))
            return await super().chat(messages, **kwargs)

    await amp.run("First", session_id="s1", llm=Counter([]))
    await amp.run("Second", session_id="s1", llm=Counter([]))
    assert seen[1] == seen[0] + 2  # previous goal and answer were added


# ----------------------------------------------------------------------------- scheduler
async def test_scheduler_publishes_due_posts(amp_factory: Callable[..., Amplora]) -> None:
    amp = amp_factory(auto_approve=True)
    future = datetime.now(UTC) + timedelta(hours=1)
    result = await amp.invoke(
        "schedule_social_post", {"channel": "x", "text": "Soon", "publish_at": future.isoformat()}
    )
    assert result.ok
    assert await amp.publish_due_posts() == []
    outcomes = await amp.publish_due_posts(now=future + timedelta(minutes=1))
    assert outcomes[0]["status"] == "dry_run"
    assert amp.repo.list_scheduled()[0]["status"] == "dry_run"


async def test_schedule_rejects_past_time(amp_factory: Callable[..., Amplora]) -> None:
    amp = amp_factory(auto_approve=True)
    past = datetime.now(UTC) - timedelta(hours=1)
    result = await amp.invoke("schedule_social_post", {"channel": "x", "text": "Late", "publish_at": past.isoformat()})
    assert not result.ok


# ----------------------------------------------------------------------------- memory
def test_bm25_ranks_relevant_documents() -> None:
    docs = [
        tokenize(t)
        for t in [
            "webinars convert well in the evening",
            "linkedin tag broke",
            "evening email sends",
        ]
    ]
    index = BM25(docs)
    scores = [index.score(tokenize("evening webinars"), i) for i in range(3)]
    assert scores[0] > scores[2] > scores[1]


async def test_memory_recall_and_context(amp: Amplora) -> None:
    amp.memory.remember("Evening webinars convert twice as well as lunchtime ones.", ["webinar"])
    amp.memory.remember("Our brand colour is coral.")
    hits = amp.memory.recall("when should we run webinars")
    assert hits and "webinars" in hits[0].text
    assert "Relevant notes" in amp.memory.context_block("webinar timing")


# ----------------------------------------------------------------------------- LLM skills with the mock
LLM_SKILL_ARGS: dict[str, dict[str, Any]] = {
    "plan_campaign": {"product": "Analytics bootcamp", "budget": 6000, "weeks": 3},
    "write_blog_post": {"topic": "SQL for marketers"},
    "seo_keyword_research": {"seed": "payroll software"},
    "seo_content_brief": {"keyword": "payroll software"},
    "seo_meta_tags": {"page_topic": "payroll", "keyword": "payroll software"},
    "generate_content_ideas": {"topic": "cyber security"},
    "rewrite_content": {"text": "Our product is very good and helps teams.", "max_chars": 30},
    "repurpose_content": {"source_text": "Data skills matter. " * 10},
    "write_social_posts": {"topic": "Spring cohort", "platforms": ["x", "linkedin"]},
    "suggest_hashtags": {"topic": "remote work"},
    "write_email_campaign": {"goal": "book a taster"},
    "design_email_sequence": {"sequence_type": "welcome"},
    "write_search_ads": {"product": "bootcamp"},
    "write_social_ads": {"product": "bootcamp", "export": True},
    "design_experiment": {"asset": "pricing page", "problem": "low conversion"},
    "competitor_swot": {"subject": "Kestrel"},
    "build_personas": {"product": "bootcamp"},
    "reply_to_review": {"review": "Rude and slow support", "rating": 1},
}


@pytest.mark.parametrize("name", sorted(LLM_SKILL_ARGS))
async def test_llm_skills_run_offline(amp: Amplora, name: str) -> None:
    result = await amp.invoke(name, LLM_SKILL_ARGS[name])
    assert result.ok, result.error


async def test_campaign_plan_is_coherent(amp: Amplora) -> None:
    result = await amp.invoke("plan_campaign", LLM_SKILL_ARGS["plan_campaign"])
    plan = result.data
    assert plan["campaign_id"] and amp.repo.get_campaign(plan["campaign_id"])["name"] == plan["name"]
    assert plan["calendar"]["total_posts"] > 0
    assert {"social", "email"} <= set(plan["assets"])
    if plan["budget"]["plan"]:
        assert plan["budget"]["plan"]["allocated"] == pytest.approx(6000, abs=1)


async def test_social_posts_respect_limits(amp: Amplora) -> None:
    result = await amp.invoke("write_social_posts", {"topic": "x " * 400, "platforms": ["x"]})
    assert all(p["char_count"] <= 280 for p in result.data["posts"])


async def test_rewrite_respects_max_chars(amp: Amplora) -> None:
    result = await amp.invoke("rewrite_content", LLM_SKILL_ARGS["rewrite_content"])
    assert len(result.data["text"]) <= 30


async def test_email_html_has_unsubscribe(amp: Amplora) -> None:
    result = await amp.invoke("write_email_campaign", {"goal": "book a taster"})
    assert "Unsubscribe" in result.data["html"]
    assert result.data["recommended_subject"] in result.data["subject_lines"]


async def test_report_files_written(amp: Amplora, sample_csv) -> None:  # type: ignore[no-untyped-def]
    result = await amp.invoke("generate_performance_report", {"csv_path": str(sample_csv), "narrative": True})
    assert result.ok, result.error
    with open(result.data["html_path"], encoding="utf-8") as fh:
        html = fh.read()
    assert "<svg" in html and "Channel performance" in html
    assert result.data["markdown"].startswith("# Marketing performance report")


async def test_export_search_ads_csv(amp: Amplora) -> None:
    result = await amp.invoke(
        "export_search_ads",
        {
            "campaign": "Search Core",
            "ad_group": "Bootcamp",
            "final_url": "https://x.example",
            "headlines": ["One", "Two", "Three"],
            "descriptions": ["Desc one", "Desc two"],
            "keywords": ["[data course]", '"learn sql"'],
        },
    )
    assert result.ok
    ads, kws = result.data["file_paths"]
    with open(ads, encoding="utf-8") as fh:
        assert "Headline 15" in fh.readline()
    with open(kws, encoding="utf-8") as fh:
        assert "data course" in fh.read()


async def test_web_fetch_disabled(amp: Amplora) -> None:
    result = await amp.invoke("seo_audit_page", {"url": "https://example.com"})
    assert not result.ok and "disabled" in (result.error or "")


# ----------------------------------------------------------------------------- connectors
async def test_connectors_dry_run_mask_secrets(settings: Settings) -> None:
    s = settings.model_copy(
        update={
            "linkedin_access_token": SecretStr("secret-token"),
            "linkedin_author_urn": "urn:li:organization:1",
        }
    )
    hub = IntegrationHub(s)
    receipt = await hub.publish_social("linkedin", "Hello")
    assert receipt.status == "dry_run"
    assert receipt.requests[0].headers["Authorization"] == "***"
    assert "secret-token" not in receipt.model_dump_json()
    mc = await hub.mailchimp.send_campaign(subject="S", preheader="P", html="<p>x</p>", send_now=True)
    assert [r.method for r in mc.requests] == ["POST", "PUT", "POST"]


@respx.mock
async def test_live_wordpress_publish(settings: Settings) -> None:
    s = settings.model_copy(
        update={
            "dry_run": False,
            "wordpress_url": "https://blog.example",
            "wordpress_username": "amp",
            "wordpress_app_password": SecretStr("pw"),
        }
    )
    route = respx.post("https://blog.example/wp-json/wp/v2/posts").mock(
        return_value=httpx.Response(201, json={"id": 42, "link": "https://blog.example/p/42", "status": "draft"})
    )
    receipt = await IntegrationHub(s).wordpress.publish_post(title="T", html="<p>x</p>")
    assert receipt.status == "sent" and receipt.external_id == "42"
    assert route.calls.last.request.headers["authorization"].startswith("Basic ")


async def test_live_mode_without_credentials_errors(settings: Settings) -> None:
    hub = IntegrationHub(settings.model_copy(update={"dry_run": False}))
    with pytest.raises(IntegrationNotConfiguredError):
        await hub.publish_social("x", "Hi")
    with pytest.raises(AmploraError):
        await hub.publish_social("myspace", "Hi")


def test_integration_status(settings: Settings) -> None:
    status = {row["name"]: row for row in IntegrationHub(settings).status()}
    assert status["google_ads_editor"]["configured"]  # export needs no credentials
    assert status["x"]["missing"] == ["AMPLORA_X_USER_ACCESS_TOKEN"]
    assert all(row["mode"] == "dry_run" for row in status.values())
