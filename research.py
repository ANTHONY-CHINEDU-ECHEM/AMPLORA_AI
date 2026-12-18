"""Market and competitor research."""

from __future__ import annotations

import re
from typing import Any

from bs4 import BeautifulSoup
from pydantic import BaseModel, Field, model_validator

from amplora.core.context import AgentContext
from amplora.core.tools import skill
from amplora.skills._common import CTA_PATTERN, PRICE_PATTERN, TRUST_PATTERN, attr

_TECH_HINTS = {
    "Google Tag Manager": "googletagmanager.com",
    "Google Analytics": "google-analytics.com",
    "Meta Pixel": "connect.facebook.net",
    "LinkedIn Insight": "snap.licdn.com",
    "HubSpot": "js.hs-scripts.com",
    "Hotjar": "static.hotjar.com",
    "Intercom": "widget.intercom.io",
    "Shopify": "cdn.shopify.com",
    "WordPress": "wp-content",
    "Webflow": "webflow",
    "Stripe": "js.stripe.com",
    "Segment": "cdn.segment.com",
}


def analyse_page(html: str, url: str | None = None) -> dict[str, Any]:
    raw = html
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.extract()
    text = soup.get_text(" ", strip=True)
    title = soup.title.get_text(strip=True) if soup.title else None
    meta = soup.find("meta", attrs={"name": re.compile("^description$", re.I)})
    headings = {level: [h.get_text(" ", strip=True) for h in soup.find_all(level)][:12] for level in ("h1", "h2", "h3")}
    ctas = sorted(
        {
            el.get_text(" ", strip=True)
            for el in soup.find_all(["a", "button"])
            if CTA_PATTERN.search(el.get_text(" ", strip=True) or "")
        }
    )[:15]
    return {
        "url": url,
        "title": title,
        "meta_description": attr(meta, "content").strip() if meta else None,
        "headings": headings,
        "word_count": len(text.split()),
        "calls_to_action": ctas,
        "prices_mentioned": sorted(set(PRICE_PATTERN.findall(text)))[:15],
        "trust_signals": sorted({m.group(0).lower() for m in TRUST_PATTERN.finditer(text)}),
        "technology": sorted(name for name, needle in _TECH_HINTS.items() if needle in raw),
        "forms": len(soup.find_all("form")),
        "images": len(soup.find_all("img")),
        "videos": len(soup.find_all(["video", "iframe"])),
    }


class CompetitorPageParams(BaseModel):
    url: str | None = None
    html: str | None = None
    summarise: bool = Field(default=True, description="Add an LLM read of positioning.")

    @model_validator(mode="after")
    def _need_source(self) -> CompetitorPageParams:
        if not (self.url or self.html):
            raise ValueError("provide url or html")
        return self


class PositioningRead(BaseModel):
    value_proposition: str
    target_audience: str
    key_messages: list[str]
    differentiators: list[str]
    weaknesses_or_gaps: list[str]
    opportunities_for_us: list[str]


@skill(
    "analyse_competitor_page",
    category="research",
    description=(
        "Analyse a competitor web page: messaging hierarchy, CTAs, pricing mentions, trust "
        "signals, marketing technology in use, plus an optional positioning read and our opportunities."
    ),
)
async def analyse_competitor_page(ctx: AgentContext, params: CompetitorPageParams) -> dict[str, Any]:
    html = params.html or await ctx.fetch_html(params.url or "")
    facts = analyse_page(html, params.url)
    if params.summarise:
        read = await ctx.generate(
            f"Read this competitor page extract and assess its positioning versus our brand. Facts: {facts}",
            PositioningRead,
            role="competitive intelligence analyst",
        )
        facts["positioning"] = read.model_dump()
    facts["_artifact_id"] = ctx.save("competitor_analysis", f"Competitor: {params.url or 'page'}", facts)
    return facts


class Swot(BaseModel):
    strengths: list[str] = Field(min_length=2)
    weaknesses: list[str] = Field(min_length=2)
    opportunities: list[str] = Field(min_length=2)
    threats: list[str] = Field(min_length=2)
    strategic_moves: list[str] = Field(description="Prioritised actions that follow from the SWOT.")


class SwotParams(BaseModel):
    subject: str = Field(description="Company, product or campaign to analyse.")
    competitors: list[str] = Field(default_factory=list)
    context: str = ""


@skill(
    "competitor_swot",
    category="research",
    uses_llm=True,
    description="Produce a SWOT analysis with prioritised strategic moves for a company, product or campaign.",
)
async def competitor_swot(ctx: AgentContext, params: SwotParams) -> dict[str, Any]:
    swot = await ctx.generate(
        f"Subject: {params.subject}\nCompetitors: {', '.join(params.competitors or ctx.brand.competitors)}\n"
        f"Context: {params.context}\nBe concrete; avoid generic statements.",
        Swot,
        role="marketing strategist",
    )
    data = swot.model_dump()
    data["_artifact_id"] = ctx.save("swot", f"SWOT: {params.subject}", data)
    return data
