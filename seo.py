"""Search engine optimisation: technical audits, keyword research, briefs and schema."""

from __future__ import annotations

import itertools
import json
import re
from collections import Counter
from typing import Any, Literal
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from pydantic import BaseModel, Field, model_validator

from amplora.core.context import AgentContext
from amplora.core.tools import skill
from amplora.skills._common import SEO, attr, clip, slugify

# ============================================================================ audit


class SeoCheck(BaseModel):
    id: str
    label: str
    status: Literal["pass", "warn", "fail"]
    detail: str
    weight: int = Field(ge=1, le=10)
    recommendation: str | None = None


class SeoAudit(BaseModel):
    url: str | None
    score: int = Field(ge=0, le=100)
    grade: Literal["A", "B", "C", "D", "F"]
    word_count: int
    title: str | None
    meta_description: str | None
    h1: list[str]
    keyword: str | None
    keyword_density_pct: float | None
    checks: list[SeoCheck]
    top_terms: list[tuple[str, int]]

    @property
    def failures(self) -> list[SeoCheck]:
        return [c for c in self.checks if c.status == "fail"]


class SeoAuditParams(BaseModel):
    url: str | None = Field(default=None, description="Public URL to fetch and audit.")
    html: str | None = Field(default=None, description="Raw HTML to audit instead of a URL.")
    keyword: str | None = Field(default=None, description="Primary target keyword.")

    @model_validator(mode="after")
    def _need_source(self) -> SeoAuditParams:
        if not (self.url or self.html):
            raise ValueError("provide url or html")
        return self


_WORDS = re.compile(r"[A-Za-z][A-Za-z'\-]{1,}")
_STOP = frozenset(
    (
        "the a an and or of to in on for is are was were with that this it as at by be from your "
        "you our we can will not but have has more all its their they into about"
    ).split()
)


def audit_html(html: str, *, url: str | None = None, keyword: str | None = None) -> SeoAudit:
    """Run a deterministic on-page SEO audit. Pure function; no network access."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.extract()
    checks: list[SeoCheck] = []

    def add(cid: str, label: str, ok: bool | None, detail: str, weight: int, rec: str | None = None) -> None:
        status: Literal["pass", "warn", "fail"] = "pass" if ok else ("warn" if ok is None else "fail")
        checks.append(
            SeoCheck(
                id=cid,
                label=label,
                status=status,
                detail=detail,
                weight=weight,
                recommendation=None if ok else rec,
            )
        )

    title_tag = soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else None
    lo, hi = SEO["title"]
    if not title:
        add("title", "Title tag", False, "Missing <title>.", 10, "Add a unique, descriptive title.")
    else:
        in_range = lo <= len(title) <= hi
        add(
            "title",
            "Title tag",
            True if in_range else None,
            f"{len(title)} characters.",
            10,
            f"Aim for {lo} to {hi} characters.",
        )

    meta = soup.find("meta", attrs={"name": re.compile("^description$", re.I)})
    meta_desc = attr(meta, "content").strip() if meta else None
    lo, hi = SEO["meta_description"]
    if not meta_desc:
        add(
            "meta_description",
            "Meta description",
            False,
            "Missing.",
            7,
            "Write a compelling 70 to 155 character summary with a call to action.",
        )
    else:
        in_range = lo <= len(meta_desc) <= hi
        add(
            "meta_description",
            "Meta description",
            True if in_range else None,
            f"{len(meta_desc)} characters.",
            7,
            f"Aim for {lo} to {hi} characters.",
        )

    h1s = [h.get_text(" ", strip=True) for h in soup.find_all("h1")]
    add(
        "h1",
        "Single H1",
        len(h1s) == 1,
        f"{len(h1s)} H1 heading(s) found.",
        8,
        "Use exactly one H1 that states the page topic.",
    )

    levels = [int(h.name[1]) for h in soup.find_all(re.compile(r"^h[1-6]$"))]
    skipped = any(b - a > 1 for a, b in itertools.pairwise(levels))
    add(
        "heading_hierarchy",
        "Heading hierarchy",
        not skipped,
        "Heading levels are sequential." if not skipped else "A heading level is skipped.",
        3,
        "Do not jump from H2 to H4; keep the outline sequential.",
    )

    body = soup.body or soup
    text = body.get_text(" ", strip=True)
    tokens = [w.lower() for w in _WORDS.findall(text)]
    word_count = len(tokens)
    add(
        "word_count",
        "Content depth",
        True if word_count >= 300 else (None if word_count >= 150 else False),
        f"{word_count} words.",
        6,
        "Thin content ranks poorly; cover the topic in depth (300+ words).",
    )

    density: float | None = None
    if keyword:
        kw = keyword.lower().strip()
        kw_tokens = kw.split()
        hits = sum(1 for i in range(len(tokens) - len(kw_tokens) + 1) if tokens[i : i + len(kw_tokens)] == kw_tokens)
        density = round(100 * hits * len(kw_tokens) / word_count, 2) if word_count else 0.0
        add(
            "kw_title",
            "Keyword in title",
            bool(title and kw in title.lower()),
            "Present." if title and kw in title.lower() else "Absent.",
            8,
            "Place the primary keyword near the start of the title.",
        )
        add(
            "kw_h1",
            "Keyword in H1",
            any(kw in h.lower() for h in h1s),
            "Checked H1 headings.",
            6,
            "Include the primary keyword in the H1.",
        )
        first = " ".join(tokens[:100])
        add(
            "kw_intro",
            "Keyword in first 100 words",
            kw in first,
            "Checked opening paragraph.",
            4,
            "Mention the keyword early so readers and crawlers see relevance.",
        )
        add(
            "kw_meta",
            "Keyword in meta description",
            bool(meta_desc and kw in meta_desc.lower()),
            "Checked meta description.",
            3,
            "Include the keyword naturally in the meta description.",
        )
        if url:
            slug_ok = slugify(kw) in urlparse(url).path.lower()
            add(
                "kw_url",
                "Keyword in URL",
                slug_ok if slug_ok else None,
                urlparse(url).path or "/",
                2,
                "Use a short, readable slug that contains the keyword.",
            )
        ok_density = 0.5 <= density <= 2.5
        add(
            "kw_density",
            "Keyword density",
            True if ok_density else None,
            f"{density}%.",
            3,
            "Target 0.5% to 2.5%; write for readers, not for crawlers.",
        )

    images = soup.find_all("img")
    missing_alt = [i for i in images if not attr(i, "alt").strip()]
    add(
        "img_alt",
        "Image alt text",
        not missing_alt,
        f"{len(missing_alt)} of {len(images)} images lack alt text.",
        5,
        "Describe each meaningful image in its alt attribute.",
    )

    canonical = soup.find("link", rel=lambda v: v and "canonical" in v)
    add(
        "canonical",
        "Canonical URL",
        True if canonical else None,
        "Present." if canonical else "Not set.",
        3,
        "Add a self-referencing canonical link.",
    )

    robots = soup.find("meta", attrs={"name": re.compile("^robots$", re.I)})
    noindex = bool(robots and "noindex" in attr(robots, "content").lower())
    add(
        "indexable",
        "Indexable",
        not noindex,
        "noindex set." if noindex else "Indexable.",
        9,
        "Remove noindex if this page should rank.",
    )

    viewport = soup.find("meta", attrs={"name": "viewport"})
    add(
        "viewport",
        "Mobile viewport",
        bool(viewport),
        "Present." if viewport else "Missing.",
        6,
        'Add <meta name="viewport" content="width=device-width, initial-scale=1">.',
    )

    html_tag = soup.find("html")
    add(
        "lang",
        "Language attribute",
        bool(html_tag and html_tag.get("lang")),
        "Checked <html lang>.",
        2,
        'Declare the page language, e.g. lang="en-GB".',
    )

    og = {attr(m, "property") for m in soup.find_all("meta", property=re.compile("^og:"))}
    og_needed = {"og:title", "og:description", "og:image"}
    add(
        "open_graph",
        "Open Graph tags",
        og_needed <= og,
        f"Found: {', '.join(sorted(og)) or 'none'}.",
        3,
        "Add og:title, og:description and og:image for rich link previews.",
    )

    schema_blocks = BeautifulSoup(html, "html.parser").find_all("script", type="application/ld+json")
    add(
        "structured_data",
        "Structured data",
        True if schema_blocks else None,
        f"{len(schema_blocks)} JSON-LD block(s).",
        4,
        "Add JSON-LD (Organization, Article, Product or FAQPage) for rich results.",
    )

    links = soup.find_all("a", href=True)
    host = urlparse(url).netloc if url else ""
    internal = [a for a in links if attr(a, "href").startswith("/") or (host and host in attr(a, "href"))]
    vague = [a for a in links if a.get_text(strip=True).lower() in {"click here", "here", "read more", "more"}]
    add(
        "internal_links",
        "Internal links",
        True if len(internal) >= 2 else None,
        f"{len(internal)} internal of {len(links)} links.",
        3,
        "Link to at least two related pages to spread authority.",
    )
    add(
        "anchor_text",
        "Descriptive anchor text",
        not vague,
        f"{len(vague)} vague anchors.",
        2,
        "Replace 'click here' with descriptive anchor text.",
    )
    if url:
        add(
            "https",
            "HTTPS",
            url.startswith("https://"),
            urlparse(url).scheme,
            5,
            "Serve over HTTPS.",
        )

    total = sum(c.weight for c in checks)
    earned = sum(c.weight * (1.0 if c.status == "pass" else 0.5 if c.status == "warn" else 0.0) for c in checks)
    score = round(100 * earned / total) if total else 0
    grade: Literal["A", "B", "C", "D", "F"] = (
        "A" if score >= 90 else "B" if score >= 80 else "C" if score >= 65 else "D" if score >= 50 else "F"
    )
    terms = Counter(t for t in tokens if t not in _STOP and len(t) > 3).most_common(10)
    return SeoAudit(
        url=url,
        score=score,
        grade=grade,
        word_count=word_count,
        title=title,
        meta_description=meta_desc,
        h1=h1s,
        keyword=keyword,
        keyword_density_pct=density,
        checks=checks,
        top_terms=terms,
    )


@skill(
    "seo_audit_page",
    category="seo",
    description=(
        "Run a technical and on-page SEO audit of a URL or HTML: titles, meta, headings, "
        "keyword placement, images, canonical, indexability, Open Graph and structured data."
    ),
    examples=[{"url": "https://example.com/pricing", "keyword": "project management software"}],
)
async def seo_audit_page(ctx: AgentContext, params: SeoAuditParams) -> dict[str, Any]:
    html = params.html or await ctx.fetch_html(params.url or "")
    audit = audit_html(html, url=params.url, keyword=params.keyword)
    data = audit.model_dump(mode="json")
    data["_artifact_id"] = ctx.save("seo_audit", f"SEO audit: {params.url or 'HTML input'}", data)
    return data


# ============================================================================ keywords


class KeywordIdea(BaseModel):
    keyword: str
    intent: Literal["informational", "commercial", "transactional", "navigational"]
    funnel_stage: Literal["awareness", "consideration", "decision"]
    estimated_difficulty: Literal["low", "medium", "high"] = Field(
        description="Qualitative estimate; confirm with a keyword tool before committing budget."
    )
    content_type: str = Field(description="Best format, e.g. guide, comparison, landing page.")
    rationale: str


class KeywordResearch(BaseModel):
    seed: str
    ideas: list[KeywordIdea] = Field(min_length=3)
    questions: list[str] = Field(description="Questions people ask (for FAQ and AI answers).")


class KeywordResearchParams(BaseModel):
    seed: str = Field(description="Seed topic or product, e.g. 'payroll software for charities'.")
    audience: str | None = None
    market: str = Field(default="United Kingdom")
    count: int = Field(default=20, ge=5, le=60)


@skill(
    "seo_keyword_research",
    category="seo",
    uses_llm=True,
    description=(
        "Generate a keyword universe for a topic with search intent, funnel stage, qualitative "
        "difficulty and best content format, then cluster it into topic groups."
    ),
)
async def seo_keyword_research(ctx: AgentContext, params: KeywordResearchParams) -> dict[str, Any]:
    research = await ctx.generate(
        f"Topic: {params.seed}\nMarket: {params.market}\n"
        f"Audience: {params.audience or ctx.brand.audience or 'not specified'}\n"
        f"Produce {params.count} keyword ideas across the funnel, mixing head and long-tail "
        "terms, plus 8 real questions searchers ask. Difficulty is a qualitative estimate.",
        KeywordResearch,
        role="SEO strategist",
    )
    clusters = cluster_keywords([i.keyword for i in research.ideas])
    data = {**research.model_dump(mode="json"), "clusters": clusters}
    data["_artifact_id"] = ctx.save("keyword_research", f"Keywords: {params.seed}", data)
    return data


def cluster_keywords(keywords: list[str], threshold: float = 0.34) -> list[dict[str, Any]]:
    """Greedy Jaccard clustering on stemmed tokens. Deterministic and dependency free."""

    def stem(word: str) -> str:
        for suffix in ("ing", "ers", "er", "es", "s"):
            if len(word) > len(suffix) + 2 and word.endswith(suffix):
                return word[: -len(suffix)]
        return word

    def toks(k: str) -> set[str]:
        return {stem(t) for t in re.findall(r"[a-z0-9]+", k.lower()) if t not in _STOP}

    clusters: list[dict[str, Any]] = []
    for kw in sorted(dict.fromkeys(keywords), key=len):
        t = toks(kw)
        best, best_score = None, 0.0
        for c in clusters:
            union = t | c["_tokens"]
            score = len(t & c["_tokens"]) / len(union) if union else 0.0
            if score > best_score:
                best, best_score = c, score
        if best is not None and best_score >= threshold:
            best["keywords"].append(kw)
            best["_tokens"] |= t
        else:
            clusters.append({"pillar": kw, "keywords": [kw], "_tokens": set(t)})
    for c in clusters:
        c.pop("_tokens")
        c["size"] = len(c["keywords"])
    return sorted(clusters, key=lambda c: c["size"], reverse=True)


class ClusterParams(BaseModel):
    keywords: list[str] = Field(min_length=2)
    threshold: float = Field(default=0.34, ge=0.05, le=0.95)


@skill(
    "seo_cluster_keywords",
    category="seo",
    description="Group a keyword list into topic clusters (pillar plus supporting terms).",
)
async def seo_cluster_keywords(ctx: AgentContext, params: ClusterParams) -> dict[str, Any]:
    return {"clusters": cluster_keywords(params.keywords, params.threshold)}


# ============================================================================ content brief


class BriefSection(BaseModel):
    heading: str
    points: list[str]


class ContentBrief(BaseModel):
    target_keyword: str
    secondary_keywords: list[str]
    search_intent: str
    working_title: str
    meta_title: str
    meta_description: str
    target_word_count: int = Field(ge=300, le=6000)
    outline: list[BriefSection] = Field(min_length=3)
    faq: list[str]
    entities_to_cover: list[str]
    internal_link_ideas: list[str]
    call_to_action: str


class BriefParams(BaseModel):
    keyword: str
    audience: str | None = None
    competitor_urls: list[str] = Field(default_factory=list)


@skill(
    "seo_content_brief",
    category="seo",
    uses_llm=True,
    description=(
        "Create an SEO content brief for a keyword: intent, outline, FAQs, entities, internal "
        "links, meta title and description sized to search result limits."
    ),
)
async def seo_content_brief(ctx: AgentContext, params: BriefParams) -> dict[str, Any]:
    brief = await ctx.generate(
        f"Keyword: {params.keyword}\nAudience: {params.audience or ctx.brand.audience}\n"
        f"Competitor pages to beat: {', '.join(params.competitor_urls) or 'none supplied'}\n"
        "Write a brief that would let a writer produce the most helpful page on the topic, "
        "optimised for classic search and AI answer engines.",
        ContentBrief,
        role="SEO content strategist",
    )
    brief.meta_title = clip(brief.meta_title, SEO["title"][1])
    brief.meta_description = clip(brief.meta_description, SEO["meta_description"][1])
    data = brief.model_dump(mode="json")
    data["_artifact_id"] = ctx.save("content_brief", f"Brief: {params.keyword}", data)
    return data


# ============================================================================ meta + schema


class MetaVariant(BaseModel):
    title: str
    description: str


class MetaSet(BaseModel):
    variants: list[MetaVariant] = Field(min_length=2, max_length=5)


class MetaParams(BaseModel):
    page_topic: str
    keyword: str
    page_summary: str = ""


@skill(
    "seo_meta_tags",
    category="seo",
    uses_llm=True,
    description="Write title tag and meta description variants that fit search result limits.",
)
async def seo_meta_tags(ctx: AgentContext, params: MetaParams) -> dict[str, Any]:
    meta = await ctx.generate(
        f"Topic: {params.page_topic}\nKeyword: {params.keyword}\nSummary: {params.page_summary}\n"
        f"Write 3 variants. Titles up to {SEO['title'][1]} characters, descriptions up to "
        f"{SEO['meta_description'][1]} characters, each with a clear benefit.",
        MetaSet,
        role="SEO copywriter",
    )
    variants = []
    for v in meta.variants:
        title = clip(v.title, SEO["title"][1])
        desc = clip(v.description, SEO["meta_description"][1])
        variants.append(
            {
                "title": title,
                "title_chars": len(title),
                "description": desc,
                "description_chars": len(desc),
            }
        )
    return {"variants": variants}


SchemaType = Literal["Organization", "Article", "FAQPage", "Product", "LocalBusiness", "BreadcrumbList"]


class SchemaParams(BaseModel):
    type: SchemaType
    data: dict[str, Any] = Field(
        description="Fields for the schema, e.g. name, url, logo, headline, faqs [{q,a}], price."
    )


def build_schema(kind: str, d: dict[str, Any]) -> dict[str, Any]:
    """Build schema.org JSON-LD for common page types."""
    base: dict[str, Any] = {"@context": "https://schema.org", "@type": kind}
    if kind == "Organization":
        base |= {k: d[k] for k in ("name", "url", "logo", "description") if k in d}
        if d.get("same_as"):
            base["sameAs"] = d["same_as"]
    elif kind == "Article":
        base |= {
            "headline": clip(str(d.get("headline", "")), 110),
            "description": d.get("description", ""),
            "datePublished": d.get("date_published"),
            "author": {"@type": "Person", "name": d.get("author", "")},
            "publisher": {"@type": "Organization", "name": d.get("publisher", "")},
        }
        if d.get("image"):
            base["image"] = d["image"]
    elif kind == "FAQPage":
        base["mainEntity"] = [
            {
                "@type": "Question",
                "name": f.get("q", ""),
                "acceptedAnswer": {"@type": "Answer", "text": f.get("a", "")},
            }
            for f in d.get("faqs", [])
        ]
    elif kind == "Product":
        base |= {"name": d.get("name", ""), "description": d.get("description", "")}
        if d.get("image"):
            base["image"] = d["image"]
        if d.get("brand"):
            base["brand"] = {"@type": "Brand", "name": d["brand"]}
        if d.get("price") is not None:
            base["offers"] = {
                "@type": "Offer",
                "price": str(d["price"]),
                "priceCurrency": d.get("currency", "GBP"),
                "availability": "https://schema.org/" + d.get("availability", "InStock"),
                "url": d.get("url"),
            }
    elif kind == "LocalBusiness":
        base |= {k: d[k] for k in ("name", "url", "telephone", "image", "priceRange") if k in d}
        if d.get("address"):
            base["address"] = {"@type": "PostalAddress", **d["address"]}
        if d.get("opening_hours"):
            base["openingHours"] = d["opening_hours"]
    elif kind == "BreadcrumbList":
        base["itemListElement"] = [
            {"@type": "ListItem", "position": i + 1, "name": c.get("name"), "item": c.get("url")}
            for i, c in enumerate(d.get("items", []))
        ]
    return {k: v for k, v in base.items() if v not in (None, "", [])}


@skill(
    "seo_schema_markup",
    category="seo",
    description=(
        "Generate valid schema.org JSON-LD (Organization, Article, FAQPage, Product, LocalBusiness, BreadcrumbList)."
    ),
)
async def seo_schema_markup(ctx: AgentContext, params: SchemaParams) -> dict[str, Any]:
    schema = build_schema(params.type, params.data)
    snippet = f'<script type="application/ld+json">\n{json.dumps(schema, indent=2)}\n</script>'
    return {"json_ld": schema, "html": snippet}
