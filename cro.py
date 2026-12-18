"""Conversion rate optimisation: landing page audits."""

from __future__ import annotations

import re
from typing import Any, Literal

from bs4 import BeautifulSoup
from pydantic import BaseModel, Field, model_validator

from amplora.core.context import AgentContext
from amplora.core.tools import skill
from amplora.skills._common import CTA_PATTERN, TRUST_PATTERN, attr


class CroCheck(BaseModel):
    id: str
    label: str
    status: Literal["pass", "warn", "fail"]
    detail: str
    impact: Literal["low", "medium", "high"]
    recommendation: str | None = None


class LandingPageParams(BaseModel):
    url: str | None = None
    html: str | None = None
    primary_goal: str = Field(default="lead", description="e.g. lead, purchase, signup, booking.")

    @model_validator(mode="after")
    def _need_source(self) -> LandingPageParams:
        if not (self.url or self.html):
            raise ValueError("provide url or html")
        return self


def audit_landing_page_html(html: str) -> dict[str, Any]:
    raw = html
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["style", "noscript"]):
        tag.extract()
    scripts = soup.find_all("script")
    for tag in scripts:
        tag.extract()
    checks: list[CroCheck] = []

    def add(cid: str, label: str, ok: bool | None, detail: str, impact: str, rec: str) -> None:
        status: Literal["pass", "warn", "fail"] = "pass" if ok else ("warn" if ok is None else "fail")
        checks.append(
            CroCheck(
                id=cid,
                label=label,
                status=status,
                detail=detail,
                impact=impact,
                recommendation=None if ok else rec,
            )
        )

    blocks = soup.find_all(["h1", "h2", "h3", "p", "a", "button", "form", "img", "li"])
    first_screen = blocks[:15]
    h1 = soup.find("h1")
    headline = h1.get_text(" ", strip=True) if h1 else ""
    add(
        "headline",
        "Clear headline",
        bool(headline) and len(headline.split()) <= 14,
        headline or "No H1.",
        "high",
        "State the outcome in under 14 words.",
    )

    ctas = [el for el in soup.find_all(["a", "button"]) if CTA_PATTERN.search(el.get_text(" ", strip=True))]
    cta_above = any(el in first_screen for el in ctas)
    add(
        "cta_present",
        "Call to action",
        bool(ctas),
        f"{len(ctas)} CTA element(s).",
        "high",
        "Add a prominent, specific CTA button.",
    )
    add(
        "cta_above_fold",
        "CTA near the top",
        cta_above,
        "Checked the first screen of content.",
        "high",
        "Place the primary CTA in the hero section.",
    )
    distinct = {el.get_text(" ", strip=True).lower() for el in ctas}
    add(
        "cta_focus",
        "Focused CTA",
        True if len(distinct) <= 3 else None,
        f"{len(distinct)} distinct CTA labels.",
        "medium",
        "Reduce competing calls to action to one primary and one secondary.",
    )

    forms = soup.find_all("form")
    fields = [
        i
        for f in forms
        for i in f.find_all(["input", "select", "textarea"])
        if attr(i, "type") not in {"hidden", "submit", "button"}
    ]
    if forms:
        add(
            "form_length",
            "Form length",
            True if len(fields) <= 5 else (None if len(fields) <= 8 else False),
            f"{len(fields)} visible fields.",
            "high",
            "Ask only for what you need now; 3 to 5 fields convert best.",
        )
        unlabeled = [i for i in fields if not (i.get("aria-label") or i.get("placeholder") or i.get("id"))]
        add(
            "form_labels",
            "Labelled fields",
            not unlabeled,
            f"{len(unlabeled)} unlabelled.",
            "medium",
            "Label every field for accessibility and clarity.",
        )

    text = soup.get_text(" ", strip=True)
    trust = sorted({m.group(0).lower() for m in TRUST_PATTERN.finditer(text)})
    add(
        "social_proof",
        "Social proof and trust",
        True if len(trust) >= 2 else (None if trust else False),
        ", ".join(trust) or "None found.",
        "high",
        "Add testimonials, logos, review ratings or security badges near the CTA.",
    )

    viewport = soup.find("meta", attrs={"name": "viewport"})
    add(
        "mobile",
        "Mobile ready",
        bool(viewport),
        "viewport meta checked.",
        "high",
        "Add a responsive viewport and test on mobile.",
    )

    images = soup.find_all("img")
    lazy = [i for i in images if attr(i, "loading") == "lazy"]
    add(
        "image_weight",
        "Image loading",
        True if len(images) <= 12 or lazy else None,
        f"{len(images)} images, {len(lazy)} lazy loaded.",
        "medium",
        "Lazy-load below-the-fold images and serve modern formats.",
    )
    add(
        "script_weight",
        "Third-party scripts",
        True if len(scripts) <= 15 else None,
        f"{len(scripts)} scripts.",
        "medium",
        "Audit and defer non-essential scripts for speed.",
    )

    words = len(text.split())
    add(
        "copy_length",
        "Copy depth",
        True if 150 <= words <= 2500 else None,
        f"{words} words.",
        "low",
        "Match copy length to decision complexity; answer key objections.",
    )
    faq = bool(re.search(r"\b(?:faq|frequently asked|questions)\b", text, re.I))
    add(
        "objections",
        "Objection handling (FAQ)",
        True if faq else None,
        "FAQ found." if faq else "No FAQ.",
        "medium",
        "Answer the top five objections near the CTA.",
    )
    nav = soup.find("nav")
    nav_links = len(nav.find_all("a")) if nav is not None else 0
    add(
        "distractions",
        "Navigation distractions",
        True if nav_links <= 6 else None,
        f"{nav_links} nav links.",
        "low",
        "Trim navigation on paid landing pages to reduce leakage.",
    )

    weights = {"high": 3, "medium": 2, "low": 1}
    total = sum(weights[c.impact] for c in checks)
    earned = sum(weights[c.impact] * (1 if c.status == "pass" else 0.5 if c.status == "warn" else 0) for c in checks)
    score = round(100 * earned / total) if total else 0
    priorities = sorted(
        (c for c in checks if c.status != "pass"),
        key=lambda c: (-weights[c.impact], c.status != "fail"),
    )
    return {
        "score": score,
        "headline": headline,
        "checks": [c.model_dump() for c in checks],
        "priorities": [c.recommendation for c in priorities if c.recommendation][:8],
        "uses_tracking": any(k in raw for k in ("googletagmanager", "gtag(", "fbq(")),
    }


@skill(
    "audit_landing_page",
    category="cro",
    description=(
        "Audit a landing page for conversion: headline clarity, CTA placement and focus, form "
        "friction, social proof, mobile readiness, page weight, objection handling and distractions."
    ),
)
async def audit_landing_page(ctx: AgentContext, params: LandingPageParams) -> dict[str, Any]:
    html = params.html or await ctx.fetch_html(params.url or "")
    result = audit_landing_page_html(html)
    result["url"] = params.url
    result["primary_goal"] = params.primary_goal
    result["_artifact_id"] = ctx.save("cro_audit", f"Landing page audit: {params.url or 'HTML'}", result)
    return result
