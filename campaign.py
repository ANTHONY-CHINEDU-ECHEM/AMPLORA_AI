"""Campaign autopilot: from a one-paragraph brief to a complete, multi-channel plan.

``plan_campaign`` chains strategy (LLM), budget optimisation, calendar scheduling, UTM
tracking and asset generation (social, email, search) into one auditable plan.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field

from amplora.core.context import AgentContext
from amplora.core.tools import skill
from amplora.skills._common import PLATFORMS
from amplora.skills.ads import (
    BudgetParams,
    ChannelAssumption,
    SearchAdParams,
    allocate_budget_greedy,
    build_utm,
    write_search_ads,
)
from amplora.skills.email import EmailParams, write_email_campaign
from amplora.skills.social import (
    CalendarParams,
    SocialParams,
    build_calendar,
    next_monday,
    write_social_posts,
)

Objective = Literal["awareness", "traffic", "leads", "sales", "signups", "event", "retention", "app_installs"]


class ChannelRole(BaseModel):
    channel: str = Field(description="e.g. Google Search, Meta, LinkedIn, Email, SEO, Instagram.")
    paid: bool
    role: str
    funnel_stage: Literal["awareness", "consideration", "conversion", "retention"]
    estimated_cpa: float | None = Field(
        default=None, ge=0, description="Planning assumption for paid channels; label as estimate."
    )


class Phase(BaseModel):
    name: str
    start_week: int = Field(ge=1)
    end_week: int = Field(ge=1)
    focus: str


class KpiTarget(BaseModel):
    metric: str
    target: str
    rationale: str


class CampaignStrategy(BaseModel):
    campaign_name: str
    big_idea: str
    key_message: str
    proof_points: list[str]
    audience_summary: str
    smart_objectives: list[str] = Field(min_length=1)
    channels: list[ChannelRole] = Field(min_length=2)
    phases: list[Phase] = Field(min_length=1)
    kpis: list[KpiTarget] = Field(min_length=2)
    risks: list[str]


class CampaignBrief(BaseModel):
    name: str | None = None
    objective: Objective = "leads"
    product: str = Field(description="What is being promoted.")
    audience: str | None = None
    budget: float = Field(default=5000, ge=0)
    currency: str = Field(default="GBP", min_length=3, max_length=3)
    start_date: date | None = None
    weeks: int = Field(default=6, ge=1, le=26)
    channels: list[str] = Field(default_factory=list, description="Preferred channels, optional.")
    landing_page: str = "https://example.com"
    generate_assets: bool = Field(default=True, description="Also draft posts, email and ads.")


_SOCIAL_KEYS = {
    "linkedin": "linkedin",
    "x": "x",
    "twitter": "x",
    "facebook": "facebook",
    "instagram": "instagram",
    "tiktok": "tiktok",
    "threads": "threads",
    "youtube": "youtube",
}


def _social_platforms(channels: list[ChannelRole]) -> list[str]:
    found: list[str] = []
    for c in channels:
        for key, platform in _SOCIAL_KEYS.items():
            if key in c.channel.lower() and platform not in found and platform in PLATFORMS:
                found.append(platform)
    return found or ["linkedin", "instagram"]


@skill(
    "plan_campaign",
    category="strategy",
    uses_llm=True,
    description=(
        "Campaign autopilot. Turn a brief into a full plan: big idea, SMART objectives, channel "
        "roles, optimised budget split, phased timeline, KPI targets, social calendar, UTM links "
        "and first drafts of social posts, email and search ads, all compliance-checked."
    ),
    examples=[
        {
            "product": "Online data analytics bootcamp",
            "objective": "signups",
            "budget": 8000,
            "weeks": 6,
            "audience": "UK career changers aged 25 to 40",
        }
    ],
)
async def plan_campaign(ctx: AgentContext, params: CampaignBrief) -> dict[str, Any]:
    start = params.start_date or next_monday()
    strategy = await ctx.generate(
        f"Product: {params.product}\nObjective: {params.objective}\n"
        f"Audience: {params.audience or ctx.brand.audience}\n"
        f"Budget: {params.budget:,.0f} {params.currency} over {params.weeks} weeks from {start}\n"
        f"Preferred channels: {', '.join(params.channels) or 'recommend the best mix'}\n"
        "Design an integrated campaign. Include organic and paid channels, give each paid "
        "channel a realistic CPA planning estimate, and make objectives SMART.",
        CampaignStrategy,
        role="campaign strategist",
        max_tokens=4096,
    )
    name = params.name or strategy.campaign_name

    # 1. Budget: optimise across paid channels with CPA assumptions.
    paid = [c for c in strategy.channels if c.paid and c.estimated_cpa]
    budget_plan: dict[str, Any] | None = None
    if paid and params.budget > 0:
        saturation = max(params.budget / max(len(paid), 1), 1.0)
        # Reserve a small test-and-learn floor so every paid channel gathers signal.
        floor = round(0.10 * params.budget / len(paid), 2)
        budget_plan = allocate_budget_greedy(
            BudgetParams(
                total_budget=params.budget,
                channels=[
                    ChannelAssumption(
                        channel=c.channel,
                        cpa=float(c.estimated_cpa or 1),
                        saturation_spend=saturation,
                        min_spend=floor,
                    )
                    for c in paid
                ],
            )
        )

    # 2. Calendar for organic social.
    platforms = _social_platforms(strategy.channels)
    calendar = build_calendar(
        CalendarParams(
            topic=strategy.key_message[:80],
            start_date=start,
            weeks=params.weeks,
            platforms=platforms,
            pillars=["Educate", "Proof", "Promote", "Community"],
        )
    )

    # 3. Tracking links.
    campaign_slug = name
    utm = [
        {
            "channel": c.channel,
            "url": build_utm(
                params.landing_page,
                source=c.channel.split()[0],
                medium="paid" if c.paid else "organic",
                campaign=campaign_slug,
            ),
        }
        for c in strategy.channels
    ]

    # 4. Assets.
    assets: dict[str, Any] = {}
    if params.generate_assets:
        assets["social"] = await write_social_posts(
            ctx,
            SocialParams(
                topic=f"{params.product}: {strategy.key_message}",
                platforms=platforms[:3],
                variants_per_platform=1,
                link=params.landing_page,
            ),
        )
        assets["email"] = await write_email_campaign(
            ctx,
            EmailParams(
                goal=f"{params.objective} for {params.product}",
                audience=params.audience,
                offer=strategy.key_message,
                cta_url=params.landing_page,
                email_type="promotion" if params.objective in {"sales", "leads", "signups"} else "announcement",
            ),
        )
        if any("search" in c.channel.lower() or "google" in c.channel.lower() for c in strategy.channels):
            assets["search_ads"] = await write_search_ads(
                ctx,
                SearchAdParams(
                    product=params.product,
                    landing_page=params.landing_page,
                    usp=strategy.proof_points[:4],
                    campaign=name,
                ),
            )

    end = start + timedelta(weeks=params.weeks) - timedelta(days=1)
    plan = {
        "name": name,
        "objective": params.objective,
        "product": params.product,
        "dates": {"start": start.isoformat(), "end": end.isoformat(), "weeks": params.weeks},
        "budget": {"total": params.budget, "currency": params.currency, "plan": budget_plan},
        "strategy": strategy.model_dump(),
        "calendar": {
            "platforms": platforms,
            "total_posts": len(calendar),
            "entries": [e.model_dump(mode="json") for e in calendar],
        },
        "tracking": utm,
        "assets": {k: {kk: vv for kk, vv in v.items() if kk != "_artifact_id"} for k, v in assets.items()},
        "next_steps": [
            "Review and approve the strategy and budget split.",
            "Edit the drafted assets, then queue publishing actions for approval.",
            "Set up conversion tracking with the UTM links before launch.",
            "Review performance weekly with analyse_campaign_performance and reallocate.",
        ],
    }
    campaign_id = ctx.repo.save_campaign(name=name, objective=params.objective, budget=params.budget, plan=plan)
    plan["campaign_id"] = campaign_id
    plan["_artifact_id"] = ctx.save("campaign_plan", name, plan, campaign_id=campaign_id)
    return plan
