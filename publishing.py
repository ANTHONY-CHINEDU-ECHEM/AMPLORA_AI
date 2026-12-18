"""Publishing and outbound actions. Every tool here has ``side_effect=True``.

The agent cannot run these directly: each call becomes an approval request (unless
``AMPLORA_AUTO_APPROVE`` is enabled), and connectors stay in dry-run mode until
``AMPLORA_DRY_RUN=false``. Two independent safety switches protect live channels.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from amplora.core.context import AgentContext
from amplora.core.tools import skill
from amplora.exceptions import AmploraError
from amplora.skills._common import PLATFORMS, slugify

PublishChannel = Literal["linkedin", "x", "facebook"]


def _guard(ctx: AgentContext, text: str, channel: str) -> None:
    report = ctx.compliance.check(text, "email" if channel == "email" else "social")
    if not report.passed:
        reasons = "; ".join(i.message for i in report.blockers)
        raise AmploraError(f"blocked by compliance guardrail: {reasons}")


class PublishParams(BaseModel):
    channel: PublishChannel
    text: str = Field(min_length=1)
    link: str | None = None

    @field_validator("text")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


@skill(
    "publish_social_post",
    category="publishing",
    side_effect=True,
    description="Publish a post now to LinkedIn, X or a Facebook Page. Requires approval.",
)
async def publish_social_post(ctx: AgentContext, params: PublishParams) -> dict[str, Any]:
    limit = PLATFORMS[params.channel].max_chars
    if len(params.text) > limit:
        raise AmploraError(f"post is {len(params.text)} chars; {params.channel} allows {limit}")
    _guard(ctx, params.text, params.channel)
    receipt = await ctx.integrations.publish_social(params.channel, params.text, params.link)
    return receipt.model_dump(mode="json")


class ScheduleParams(BaseModel):
    channel: PublishChannel
    text: str = Field(min_length=1)
    publish_at: datetime = Field(description="ISO 8601 date and time; UTC if no offset given.")
    campaign_id: str | None = None


@skill(
    "schedule_social_post",
    category="publishing",
    side_effect=True,
    description="Schedule a social post for a future time; the scheduler publishes it when due. Requires approval.",
)
async def schedule_social_post(ctx: AgentContext, params: ScheduleParams) -> dict[str, Any]:
    when = params.publish_at if params.publish_at.tzinfo else params.publish_at.replace(tzinfo=UTC)
    if when <= datetime.now(UTC):
        raise AmploraError("publish_at must be in the future")
    _guard(ctx, params.text, params.channel)
    post_id = ctx.repo.schedule_post(
        channel=params.channel,
        content=params.text,
        scheduled_for=when,
        campaign_id=params.campaign_id,
    )
    return {"scheduled_post_id": post_id, "channel": params.channel, "publish_at": when.isoformat()}


class BlogPublishParams(BaseModel):
    title: str
    body_markdown: str = Field(min_length=50)
    excerpt: str = ""
    status: Literal["draft", "publish"] = "draft"


def markdown_to_html(md: str) -> str:
    """Small, safe Markdown subset converter (headings, lists, emphasis, links, paragraphs)."""
    import html as _html

    out: list[str] = []
    in_list: str | None = None
    for raw in md.splitlines():
        line = raw.rstrip()
        list_match = re.match(r"^\s*(?:([*-])|(\d+)\.)\s+(.*)$", line)
        tag = ("ul" if list_match.group(1) else "ol") if list_match else None
        if in_list and tag != in_list:
            out.append(f"</{in_list}>")
            in_list = None
        if not line.strip():
            continue
        text = _html.escape(list_match.group(3) if list_match else line.lstrip("# ").strip())
        text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
        text = re.sub(r"(?<!\*)\*(?!\*)(.+?)\*", r"<em>\1</em>", text)
        text = re.sub(r"\[(.+?)\]\((https?://[^\s)]+)\)", r'<a href="\2">\1</a>', text)
        if list_match:
            if not in_list:
                in_list = tag
                out.append(f"<{tag}>")
            out.append(f"<li>{text}</li>")
        elif line.startswith("#"):
            level = min(6, len(line) - len(line.lstrip("#")))
            out.append(f"<h{level}>{text}</h{level}>")
        else:
            out.append(f"<p>{text}</p>")
    if in_list:
        out.append(f"</{in_list}>")
    return "\n".join(out)


@skill(
    "publish_blog_post",
    category="publishing",
    side_effect=True,
    description="Publish (or save as draft) a Markdown blog post to WordPress. Requires approval.",
)
async def publish_blog_post(ctx: AgentContext, params: BlogPublishParams) -> dict[str, Any]:
    _guard(ctx, params.body_markdown, "blog")
    receipt = await ctx.integrations.wordpress.publish_post(
        title=params.title,
        html=markdown_to_html(params.body_markdown),
        excerpt=params.excerpt,
        status=params.status,
        slug=slugify(params.title),
    )
    return receipt.model_dump(mode="json")


class SendEmailParams(BaseModel):
    subject: str = Field(min_length=3, max_length=150)
    preheader: str = ""
    html: str = Field(min_length=20)
    send_now: bool = Field(default=False, description="False creates a draft campaign only.")


@skill(
    "send_email_campaign",
    category="publishing",
    side_effect=True,
    description="Create (and optionally send) an email campaign in Mailchimp. Requires approval.",
)
async def send_email_campaign(ctx: AgentContext, params: SendEmailParams) -> dict[str, Any]:
    _guard(ctx, re.sub(r"<[^>]+>", " ", params.html), "email")
    receipt = await ctx.integrations.mailchimp.send_campaign(
        subject=params.subject,
        preheader=params.preheader,
        html=params.html,
        send_now=params.send_now,
    )
    return receipt.model_dump(mode="json")


class NotifyParams(BaseModel):
    message: str = Field(min_length=1, max_length=3000)


@skill(
    "notify_team",
    category="publishing",
    side_effect=True,
    description="Send a message to the team's Slack channel (e.g. a report summary). Requires approval.",
)
async def notify_team(ctx: AgentContext, params: NotifyParams) -> dict[str, Any]:
    receipt = await ctx.integrations.slack.notify(text=params.message)
    return receipt.model_dump(mode="json")


class RememberParams(BaseModel):
    note: str = Field(min_length=3, max_length=2000, description="A durable learning or fact.")
    tags: list[str] = Field(default_factory=list)


@skill(
    "remember_insight",
    category="strategy",
    description="Save a durable learning (what worked, audience facts, brand decisions) to long-term memory.",
)
async def remember_insight(ctx: AgentContext, params: RememberParams) -> dict[str, Any]:
    memory_id = ctx.memory.remember(params.note, params.tags)
    return {"memory_id": memory_id, "saved": True}
