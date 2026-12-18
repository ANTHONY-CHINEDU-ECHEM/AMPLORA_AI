"""Paid media: search and social ad copy, budget optimisation, UTM tracking and exports."""

from __future__ import annotations

import math
from typing import Any, Literal
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from pydantic import BaseModel, Field, model_validator

from amplora.core.context import AgentContext
from amplora.core.tools import skill
from amplora.skills._common import GOOGLE_RSA, META_AD, clip, slugify

# ============================================================================ search ads


class SearchAdDraft(BaseModel):
    headlines: list[str] = Field(min_length=8, max_length=15)
    descriptions: list[str] = Field(min_length=2, max_length=4)
    path1: str = ""
    path2: str = ""
    keywords_exact: list[str]
    keywords_phrase: list[str]
    negative_keywords: list[str]
    sitelinks: list[str] = Field(description="Sitelink titles, max 25 characters each.")
    callouts: list[str] = Field(description="Callout extensions, max 25 characters each.")


class SearchAdParams(BaseModel):
    product: str
    landing_page: str = "https://example.com"
    keywords: list[str] = Field(default_factory=list, description="Seed keywords.")
    usp: list[str] = Field(default_factory=list, description="Unique selling points.")
    campaign: str = "Search: Core"
    ad_group: str = "Core terms"


def enforce_rsa(draft: SearchAdDraft) -> dict[str, Any]:
    """Apply Google responsive search ad limits and de-duplicate assets."""

    def uniq(items: list[str], limit: int, cap: int) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []
        for item in items:
            text = clip(item, limit)
            if text and text.lower() not in seen:
                seen.add(text.lower())
                out.append(text)
        return out[:cap]

    headlines = uniq(draft.headlines, GOOGLE_RSA["headline"], GOOGLE_RSA["max_headlines"])
    descriptions = uniq(draft.descriptions, GOOGLE_RSA["description"], GOOGLE_RSA["max_descriptions"])
    warnings = []
    if len(headlines) < 3:
        warnings.append("Google needs at least 3 unique headlines.")
    if len(descriptions) < 2:
        warnings.append("Google needs at least 2 unique descriptions.")
    if len(headlines) < 10:
        warnings.append("Supply 10 or more headlines to improve ad strength.")
    return {
        "headlines": [{"text": h, "chars": len(h)} for h in headlines],
        "descriptions": [{"text": d, "chars": len(d)} for d in descriptions],
        "path1": clip(slugify(draft.path1, 15), GOOGLE_RSA["path"]),
        "path2": clip(slugify(draft.path2, 15), GOOGLE_RSA["path"]),
        "keywords": {
            "exact": [f"[{k.strip('[]')}]" for k in draft.keywords_exact],
            "phrase": [f'"{k.strip(chr(34))}"' for k in draft.keywords_phrase],
            "negative": draft.negative_keywords,
        },
        "sitelinks": [clip(s, 25) for s in draft.sitelinks],
        "callouts": [clip(c, 25) for c in draft.callouts],
        "warnings": warnings,
    }


@skill(
    "write_search_ads",
    category="ads",
    uses_llm=True,
    description=(
        "Write Google responsive search ads with up to 15 headlines and 4 descriptions (limits "
        "enforced), exact and phrase keywords, negatives, sitelinks and callouts."
    ),
)
async def write_search_ads(ctx: AgentContext, params: SearchAdParams) -> dict[str, Any]:
    draft = await ctx.generate(
        f"Product: {params.product}\nLanding page: {params.landing_page}\n"
        f"Seed keywords: {', '.join(params.keywords) or 'derive them'}\n"
        f"USPs: {'; '.join(params.usp) or 'derive from the brand kit'}\n"
        f"Write 15 headlines (max {GOOGLE_RSA['headline']} chars) mixing keyword, benefit, "
        f"proof and CTA angles, and 4 descriptions (max {GOOGLE_RSA['description']} chars).",
        SearchAdDraft,
        role="paid search specialist",
    )
    ads = enforce_rsa(draft)
    issues = [
        ctx.compliance.check(h["text"], "ad").model_dump(mode="json") for h in ads["headlines"] + ads["descriptions"]
    ]
    flagged = [i for i in issues if i["issues"]]
    data = {
        "campaign": params.campaign,
        "ad_group": params.ad_group,
        "final_url": params.landing_page,
        **ads,
        "compliance_flags": flagged,
    }
    data["_artifact_id"] = ctx.save("search_ads", f"Search ads: {params.product}", data)
    return data


class ExportSearchParams(BaseModel):
    campaign: str
    ad_group: str
    final_url: str
    headlines: list[str] = Field(min_length=3, max_length=15)
    descriptions: list[str] = Field(min_length=2, max_length=4)
    keywords: list[str] = Field(default_factory=list)
    path1: str = ""
    path2: str = ""
    match_type: Literal["Exact", "Phrase", "Broad"] = "Phrase"


@skill(
    "export_search_ads",
    category="ads",
    description="Export responsive search ads and keywords as Google Ads Editor bulk-import CSV files.",
)
async def export_search_ads(ctx: AgentContext, params: ExportSearchParams) -> dict[str, Any]:
    receipt = ctx.integrations.google_ads.export_responsive_search_ad(
        campaign=params.campaign,
        ad_group=params.ad_group,
        final_url=params.final_url,
        headlines=params.headlines,
        descriptions=params.descriptions,
        keywords=[k.strip('[]"') for k in params.keywords],
        path1=params.path1,
        path2=params.path2,
        match_type=params.match_type,
    )
    return receipt.model_dump(mode="json")


# ============================================================================ social ads


class SocialAd(BaseModel):
    angle: Literal["pain", "benefit", "social proof", "offer", "curiosity", "objection"]
    primary_text: str
    headline: str
    description: str
    cta: Literal[
        "LEARN_MORE",
        "SIGN_UP",
        "SHOP_NOW",
        "BOOK_NOW",
        "DOWNLOAD",
        "GET_OFFER",
        "CONTACT_US",
        "SUBSCRIBE",
        "APPLY_NOW",
    ]
    creative_brief: str = Field(description="What the image or video should show.")
    audience_hint: str


class SocialAdSet(BaseModel):
    ads: list[SocialAd] = Field(min_length=2, max_length=10)


class SocialAdParams(BaseModel):
    product: str
    platform: Literal["meta", "linkedin", "tiktok"] = "meta"
    landing_page: str = "https://example.com"
    variants: int = Field(default=4, ge=2, le=10)
    campaign: str = "Prospecting"
    ad_set: str = "Broad interests"
    export: bool = Field(default=False, description="Also write a bulk-import CSV.")


@skill(
    "write_social_ads",
    category="ads",
    uses_llm=True,
    description=(
        "Write paid social ad variants (Meta, LinkedIn, TikTok) across distinct angles with creative "
        "briefs; optionally export a CSV."
    ),
)
async def write_social_ads(ctx: AgentContext, params: SocialAdParams) -> dict[str, Any]:
    result = await ctx.generate(
        f"Product: {params.product}\nPlatform: {params.platform}\nLanding page: {params.landing_page}\n"
        f"Write {params.variants} ads, each with a different angle. Primary text ideally under "
        f"{META_AD['primary_text']} chars, headline under {META_AD['headline']}, description under "
        f"{META_AD['description']}.",
        SocialAdSet,
        role="paid social specialist",
    )
    ads = []
    for i, ad in enumerate(result.ads, start=1):
        row = ad.model_dump()
        row["headline"] = clip(ad.headline, META_AD["headline"])
        row["description"] = clip(ad.description, META_AD["description"])
        row["primary_text_chars"] = len(ad.primary_text)
        row["primary_text_truncates"] = len(ad.primary_text) > META_AD["primary_text"]
        row["name"] = f"{params.campaign} | {ad.angle} | v{i}"
        row["url"] = params.landing_page
        row["compliance"] = ctx.compliance.check(ad.primary_text, "ad").model_dump(mode="json")
        ads.append(row)
    data: dict[str, Any] = {"platform": params.platform, "ads": ads}
    if params.export:
        receipt = ctx.integrations.meta_ads.export_ads(campaign=params.campaign, ad_set=params.ad_set, ads=ads)
        data["export"] = receipt.model_dump(mode="json")
    data["_artifact_id"] = ctx.save("social_ads", f"Social ads: {params.product}", data)
    return data


# ============================================================================ budget


class ChannelAssumption(BaseModel):
    channel: str
    cpa: float = Field(gt=0, description="Expected cost per acquisition at low spend.")
    saturation_spend: float = Field(gt=0, description="Spend level where returns have clearly started to diminish.")
    value_per_conversion: float | None = Field(default=None, ge=0)
    min_spend: float = Field(default=0, ge=0)
    max_spend: float | None = Field(default=None, ge=0)


class BudgetParams(BaseModel):
    total_budget: float = Field(gt=0)
    channels: list[ChannelAssumption] = Field(min_length=1)
    objective: Literal["conversions", "revenue"] = "conversions"
    step: float | None = Field(default=None, gt=0, description="Allocation increment.")

    @model_validator(mode="after")
    def _feasible(self) -> BudgetParams:
        floor = sum(c.min_spend for c in self.channels)
        if floor > self.total_budget:
            raise ValueError(f"minimum spends ({floor}) exceed the total budget")
        return self


def response_curve(spend: float, cpa: float, saturation: float) -> float:
    """Concave conversions curve: c(s) = k/cpa * ln(1 + s/k). Marginal CPA at zero is ``cpa``."""
    return (saturation / cpa) * math.log1p(spend / saturation)


def allocate_budget_greedy(params: BudgetParams) -> dict[str, Any]:
    """Greedy marginal-return allocation under min and max constraints.

    For a concave, separable objective greedy allocation in small increments converges on
    the optimum, which keeps the method transparent and explainable to stakeholders.
    """
    step = params.step or max(params.total_budget / 400, 0.01)
    spend = {c.channel: c.min_spend for c in params.channels}
    remaining = params.total_budget - sum(spend.values())
    by_name = {c.channel: c for c in params.channels}

    def value(c: ChannelAssumption, s: float) -> float:
        conv = response_curve(s, c.cpa, c.saturation_spend)
        if params.objective == "revenue":
            return conv * (c.value_per_conversion or 0.0)
        return conv

    while remaining > 1e-9:
        inc = min(step, remaining)
        best, best_gain = None, 0.0
        for c in params.channels:
            if c.max_spend is not None and spend[c.channel] + inc > c.max_spend + 1e-9:
                continue
            gain = value(c, spend[c.channel] + inc) - value(c, spend[c.channel])
            if gain > best_gain:
                best, best_gain = c.channel, gain
        if best is None:
            break
        spend[best] += inc
        remaining -= inc

    rows: list[dict[str, Any]] = []
    total_conv = total_rev = 0.0
    for name, s in spend.items():
        c = by_name[name]
        conv = response_curve(s, c.cpa, c.saturation_spend)
        rev = conv * (c.value_per_conversion or 0.0)
        marginal = (1 / c.cpa) / (1 + s / c.saturation_spend)
        total_conv += conv
        total_rev += rev
        rows.append(
            {
                "channel": name,
                "spend": round(s, 2),
                "share_pct": round(100 * s / params.total_budget, 1),
                "expected_conversions": round(conv, 1),
                "effective_cpa": round(s / conv, 2) if conv else None,
                "marginal_cpa": round(1 / marginal, 2),
                "expected_revenue": round(rev, 2) if c.value_per_conversion else None,
            }
        )
    rows.sort(key=lambda r: r["spend"], reverse=True)
    allocated = sum(spend.values())
    return {
        "objective": params.objective,
        "total_budget": params.total_budget,
        "allocated": round(allocated, 2),
        "unallocated": round(params.total_budget - allocated, 2),
        "expected_conversions": round(total_conv, 1),
        "blended_cpa": round(allocated / total_conv, 2) if total_conv else None,
        "expected_revenue": round(total_rev, 2) if total_rev else None,
        "expected_roas": round(total_rev / allocated, 2) if total_rev and allocated else None,
        "allocation": rows,
        "method": "Greedy marginal-return allocation on concave log response curves.",
        "caveat": "Outputs are only as good as the CPA and saturation assumptions; recalibrate weekly.",
    }


@skill(
    "allocate_budget",
    category="ads",
    description=(
        "Optimise a media budget across channels using diminishing-returns response curves, "
        "respecting minimum and maximum spends; returns spend, share, expected conversions, CPA and ROAS."
    ),
    examples=[
        {
            "total_budget": 10000,
            "channels": [
                {"channel": "Google Search", "cpa": 40, "saturation_spend": 5000},
                {"channel": "Meta", "cpa": 55, "saturation_spend": 4000},
                {"channel": "LinkedIn", "cpa": 120, "saturation_spend": 3000, "min_spend": 1000},
            ],
        }
    ],
)
async def allocate_budget(ctx: AgentContext, params: BudgetParams) -> dict[str, Any]:
    return allocate_budget_greedy(params)


# ============================================================================ UTM


class UtmLink(BaseModel):
    source: str
    medium: str
    content: str | None = None
    term: str | None = None


class UtmParams(BaseModel):
    base_url: str
    campaign: str
    links: list[UtmLink] = Field(min_length=1)


def build_utm(
    base_url: str,
    *,
    source: str,
    medium: str,
    campaign: str,
    content: str | None = None,
    term: str | None = None,
) -> str:
    """Append normalised UTM parameters, preserving any existing query string."""
    parsed = urlparse(base_url)
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))

    def norm(v: str) -> str:
        return slugify(v).replace("-", "_")

    query.update({"utm_source": norm(source), "utm_medium": norm(medium), "utm_campaign": norm(campaign)})
    if content:
        query["utm_content"] = norm(content)
    if term:
        query["utm_term"] = norm(term)
    return urlunparse(parsed._replace(query=urlencode(query)))


@skill(
    "build_utm_links",
    category="ads",
    description="Build consistently named UTM tracking links for every channel in a campaign.",
)
async def build_utm_links(ctx: AgentContext, params: UtmParams) -> dict[str, Any]:
    return {
        "links": [
            {
                "source": link.source,
                "medium": link.medium,
                "url": build_utm(
                    params.base_url,
                    source=link.source,
                    medium=link.medium,
                    campaign=params.campaign,
                    content=link.content,
                    term=link.term,
                ),
            }
            for link in params.links
        ]
    }
