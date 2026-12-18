"""Content marketing: ideation, long-form writing, rewriting, repurposing and review."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from amplora.core.context import AgentContext
from amplora.core.tools import skill
from amplora.guardrails.compliance import Channel
from amplora.guardrails.readability import analyse
from amplora.skills._common import SEO, clip, slugify

# ============================================================================ ideas


class ContentIdea(BaseModel):
    title: str
    format: Literal[
        "blog post",
        "guide",
        "case study",
        "checklist",
        "video",
        "webinar",
        "infographic",
        "newsletter",
        "podcast",
        "carousel",
        "report",
        "template",
    ]
    pillar: str
    funnel_stage: Literal["awareness", "consideration", "decision", "retention"]
    angle: str
    primary_keyword: str
    effort: Literal["low", "medium", "high"]


class IdeaBank(BaseModel):
    ideas: list[ContentIdea] = Field(min_length=3)


class IdeasParams(BaseModel):
    topic: str
    pillars: list[str] = Field(default_factory=list, description="Content pillars to cover.")
    count: int = Field(default=12, ge=3, le=40)


@skill(
    "generate_content_ideas",
    category="content",
    uses_llm=True,
    description="Brainstorm a prioritised bank of content ideas across pillars, formats and funnel stages.",
)
async def generate_content_ideas(ctx: AgentContext, params: IdeasParams) -> dict[str, Any]:
    bank = await ctx.generate(
        f"Topic: {params.topic}\nPillars: {', '.join(params.pillars) or 'choose 3 to 4'}\n"
        f"Generate {params.count} ideas. Favour angles competitors are unlikely to cover and "
        "balance quick wins with flagship pieces.",
        IdeaBank,
        role="content strategist",
    )
    effort_rank = {"low": 0, "medium": 1, "high": 2}
    ideas = sorted(bank.ideas, key=lambda i: (effort_rank[i.effort], i.funnel_stage))
    return {"ideas": [i.model_dump() for i in ideas]}


# ============================================================================ blog


class BlogPost(BaseModel):
    title: str
    slug: str
    meta_title: str
    meta_description: str
    excerpt: str
    body_markdown: str = Field(description="The full article in Markdown, using H2 and H3 headings.")
    key_takeaways: list[str]
    call_to_action: str
    suggested_images: list[str] = Field(description="Image ideas with alt text.")


class BlogParams(BaseModel):
    topic: str
    keyword: str | None = None
    audience: str | None = None
    word_count: int = Field(default=1200, ge=300, le=4000)
    outline: list[str] = Field(default_factory=list, description="Optional headings to follow.")
    tone: str | None = Field(default=None, description="Override the brand tone for this piece.")


@skill(
    "write_blog_post",
    category="content",
    uses_llm=True,
    description=(
        "Write a complete, SEO-ready blog article in Markdown with meta tags, excerpt, key "
        "takeaways and image ideas, then check readability and compliance."
    ),
)
async def write_blog_post(ctx: AgentContext, params: BlogParams) -> dict[str, Any]:
    post = await ctx.generate(
        f"Topic: {params.topic}\nPrimary keyword: {params.keyword or params.topic}\n"
        f"Audience: {params.audience or ctx.brand.audience}\nLength: about {params.word_count} words\n"
        f"Tone: {params.tone or ', '.join(ctx.brand.voice.tone)}\n"
        f"Outline to follow: {'; '.join(params.outline) or 'choose the best structure'}\n"
        "Use short paragraphs, concrete examples and a clear call to action. Do not invent "
        "statistics; where a number would help, describe what to measure instead.",
        BlogPost,
        role="senior content writer",
        max_tokens=max(2048, params.word_count * 2),
    )
    post.slug = slugify(post.slug or post.title)
    post.meta_title = clip(post.meta_title, SEO["title"][1])
    post.meta_description = clip(post.meta_description, SEO["meta_description"][1])
    report = ctx.compliance.check(post.body_markdown, "blog")
    readability = analyse(post.body_markdown)
    data = {
        **post.model_dump(),
        "word_count": readability.words,
        "reading_time_minutes": max(1, round(readability.words / 230)),
        "readability": {
            "flesch_reading_ease": readability.flesch_reading_ease,
            "grade": readability.flesch_kincaid_grade,
            "label": readability.label,
        },
        "compliance": report.model_dump(mode="json"),
    }
    data["_artifact_id"] = ctx.save("blog_post", post.title, data)
    return data


# ============================================================================ rewrite


class Rewrite(BaseModel):
    text: str
    changes: list[str] = Field(description="What changed and why.")


class RewriteParams(BaseModel):
    text: str = Field(min_length=10)
    goal: Literal[
        "shorten",
        "expand",
        "simplify",
        "more persuasive",
        "more formal",
        "more casual",
        "fix grammar",
        "localise to british english",
        "localise to american english",
    ] = "simplify"
    channel: Channel = "generic"
    max_chars: int | None = Field(default=None, ge=20)


@skill(
    "rewrite_content",
    category="content",
    uses_llm=True,
    description=(
        "Rewrite copy to a goal (shorten, simplify, persuade, change formality, localise) and report what changed."
    ),
)
async def rewrite_content(ctx: AgentContext, params: RewriteParams) -> dict[str, Any]:
    limit = f"Hard limit: {params.max_chars} characters." if params.max_chars else ""
    result = await ctx.generate(
        f"Rewrite the text below. Goal: {params.goal}. Channel: {params.channel}. {limit}\n"
        f"Keep the meaning and every factual claim.\n\nTEXT:\n{params.text}",
        Rewrite,
        role="copy editor",
    )
    text = clip(result.text, params.max_chars) if params.max_chars else result.text
    before, after = analyse(params.text), analyse(text)
    return {
        "text": text,
        "changes": result.changes,
        "chars_before": len(params.text),
        "chars_after": len(text),
        "reading_ease_before": before.flesch_reading_ease,
        "reading_ease_after": after.flesch_reading_ease,
        "compliance": ctx.compliance.check(text, params.channel).model_dump(mode="json"),
    }


# ============================================================================ repurpose


class RepurposedPack(BaseModel):
    linkedin_post: str
    x_thread: list[str] = Field(min_length=3, max_length=10)
    instagram_caption: str
    newsletter_blurb: str
    short_video_script: str
    quote_cards: list[str] = Field(min_length=2, max_length=6)


class RepurposeParams(BaseModel):
    source_text: str = Field(min_length=100, description="Long-form source such as a blog post.")
    source_url: str | None = None


@skill(
    "repurpose_content",
    category="content",
    uses_llm=True,
    description=(
        "Turn one long-form asset into a LinkedIn post, X thread, Instagram caption, newsletter blurb, "
        "video script and quote cards."
    ),
)
async def repurpose_content(ctx: AgentContext, params: RepurposeParams) -> dict[str, Any]:
    pack = await ctx.generate(
        "Repurpose the source for each channel, respecting native style and length. "
        f"Link: {params.source_url or 'none'}.\n\nSOURCE:\n{params.source_text[:12000]}",
        RepurposedPack,
        role="content repurposing specialist",
    )
    pack.x_thread = [clip(tweet, 280) for tweet in pack.x_thread]
    data = pack.model_dump()
    data["_artifact_id"] = ctx.save("content_pack", "Repurposed content pack", data)
    return data


# ============================================================================ review


class ReviewParams(BaseModel):
    text: str = Field(min_length=1)
    channel: Channel = "generic"
    sponsored: bool = Field(default=False, description="True if this is paid or gifted content.")


@skill(
    "check_brand_compliance",
    category="content",
    description=(
        "Check copy against advertising compliance rules, brand voice (banned words, emoji, "
        "tone), channel requirements and readability. Returns a scored report."
    ),
)
async def check_brand_compliance(ctx: AgentContext, params: ReviewParams) -> dict[str, Any]:
    report = ctx.compliance.check(params.text, params.channel, sponsored=params.sponsored)
    reading = analyse(params.text)
    return {
        **report.model_dump(mode="json"),
        "readability": {
            "flesch_reading_ease": reading.flesch_reading_ease,
            "grade": reading.flesch_kincaid_grade,
            "avg_sentence_words": reading.avg_sentence_words,
            "long_sentences": reading.long_sentences,
            "passive_voice_hits": reading.passive_voice_hits,
            "label": reading.label,
        },
    }
