"""Social media: platform-native posts, hashtag strategy and content calendars."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from pydantic import BaseModel, Field, field_validator

from amplora.core.context import AgentContext
from amplora.core.tools import skill
from amplora.skills._common import PLATFORMS, SocialPlatform, clip, normalise_hashtag


def _platforms(*names: SocialPlatform) -> list[SocialPlatform]:
    return list(names)


# ============================================================================ posts


class SocialPost(BaseModel):
    platform: SocialPlatform
    text: str
    hashtags: list[str] = Field(default_factory=list)
    format: str = Field(description="e.g. text, carousel, reel, thread")
    visual_brief: str = Field(description="What the accompanying visual should show.")
    hook: str = Field(description="The opening line designed to stop the scroll.")


class SocialPostSet(BaseModel):
    posts: list[SocialPost] = Field(min_length=1)


class SocialParams(BaseModel):
    topic: str
    platforms: list[SocialPlatform] = Field(default_factory=lambda: _platforms("linkedin", "x", "instagram"))
    variants_per_platform: int = Field(default=2, ge=1, le=5)
    link: str | None = None
    campaign_hashtag: str | None = None


def fit_post(post: SocialPost, extra_tags: list[str]) -> dict[str, Any]:
    """Normalise hashtags to platform norms and enforce the character limit."""
    spec = PLATFORMS[post.platform]
    tags: list[str] = []
    for tag in [*extra_tags, *post.hashtags]:
        norm = normalise_hashtag(tag)
        if norm and norm.lower() not in {t.lower() for t in tags}:
            tags.append(norm)
    tags = tags[: spec.hashtags[1]]
    tag_line = " ".join(tags)
    budget = spec.max_chars - (len(tag_line) + 2 if tag_line else 0)
    body = clip(post.text, budget)
    full = f"{body}\n\n{tag_line}" if tag_line else body
    lo, hi = spec.ideal_chars
    return {
        **post.model_dump(),
        "text": full,
        "hashtags": tags,
        "char_count": len(full),
        "char_limit": spec.max_chars,
        "within_ideal_length": lo <= len(body) <= hi,
        "suggested_times": list(spec.best_times),
    }


@skill(
    "write_social_posts",
    category="social",
    uses_llm=True,
    description=(
        "Write platform-native social posts (LinkedIn, X, Facebook, Instagram, TikTok, Threads, "
        "YouTube) with hooks, hashtags, visual briefs, enforced limits and compliance checks."
    ),
)
async def write_social_posts(ctx: AgentContext, params: SocialParams) -> dict[str, Any]:
    specs = "\n".join(
        f"* {p}: up to {PLATFORMS[p].max_chars} chars, ideal {PLATFORMS[p].ideal_chars[0]} to "
        f"{PLATFORMS[p].ideal_chars[1]}, {PLATFORMS[p].hashtags[0]} to {PLATFORMS[p].hashtags[1]} "
        f"hashtags, formats: {', '.join(PLATFORMS[p].formats)}"
        for p in params.platforms
    )
    result = await ctx.generate(
        f"Topic: {params.topic}\nLink: {params.link or 'none'}\n"
        f"Write {params.variants_per_platform} distinct variant(s) for each platform.\n"
        f"Platform rules:\n{specs}\n"
        "Open with a strong hook, deliver one idea, end with a clear call to action.",
        SocialPostSet,
        role="social media manager",
    )
    extra = [params.campaign_hashtag] if params.campaign_hashtag else []
    extra += ctx.brand.default_hashtags
    posts = []
    for post in result.posts:
        if post.platform not in params.platforms:
            continue
        fitted = fit_post(post, extra)
        fitted["compliance"] = ctx.compliance.check(fitted["text"], "social").model_dump(mode="json")
        posts.append(fitted)
    data = {"topic": params.topic, "posts": posts}
    data["_artifact_id"] = ctx.save("social_posts", f"Social posts: {params.topic}", data)
    return data


# ============================================================================ calendar


class CalendarEntry(BaseModel):
    id: str
    date: date
    time: str
    weekday: str
    platform: SocialPlatform
    pillar: str
    format: str
    theme: str
    copy_text: str | None = None


class CalendarParams(BaseModel):
    topic: str = Field(description="Campaign or brand theme the calendar supports.")
    start_date: date | None = Field(default=None, description="Defaults to next Monday.")
    weeks: int = Field(default=4, ge=1, le=26)
    platforms: list[SocialPlatform] = Field(default_factory=lambda: _platforms("linkedin", "instagram", "x"))
    posts_per_week: dict[str, int] = Field(
        default_factory=dict, description="Override cadence per platform, e.g. {'x': 5}."
    )
    pillars: list[str] = Field(
        default_factory=lambda: ["Educate", "Inspire", "Proof", "Promote"],
        description="Content pillars to rotate through.",
    )
    generate_copy: bool = Field(default=False, description="Also draft copy for each slot.")

    @field_validator("pillars")
    @classmethod
    def _non_empty(cls, v: list[str]) -> list[str]:
        return v or ["General"]


_DEFAULT_CADENCE = {
    "linkedin": 3,
    "x": 5,
    "facebook": 3,
    "instagram": 4,
    "tiktok": 3,
    "threads": 3,
    "youtube": 1,
}
_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def next_monday(today: date | None = None) -> date:
    today = today or date.today()
    return today + timedelta(days=(7 - today.weekday()) % 7 or 7)


def build_calendar(params: CalendarParams) -> list[CalendarEntry]:
    """Deterministic schedule: platform-specific days and times, rotating pillars and formats."""
    start = params.start_date or next_monday()
    start = start - timedelta(days=start.weekday())  # align to Monday
    entries: list[CalendarEntry] = []
    for week in range(params.weeks):
        monday = start + timedelta(weeks=week)
        for platform in params.platforms:
            spec = PLATFORMS[platform]
            cadence = max(1, min(7, params.posts_per_week.get(platform, _DEFAULT_CADENCE[platform])))
            days = list(spec.best_days) + [d for d in range(7) if d not in spec.best_days]
            for i, weekday in enumerate(sorted(days[:cadence])):
                day = monday + timedelta(days=weekday)
                entries.append(
                    CalendarEntry(
                        id=uuid.uuid5(uuid.NAMESPACE_URL, f"{day}{platform}{i}").hex[:12],
                        date=day,
                        time=spec.best_times[(week + i) % len(spec.best_times)],
                        weekday=_WEEKDAYS[weekday],
                        platform=platform,
                        pillar="",
                        format=spec.formats[(week + i) % len(spec.formats)],
                        theme="",
                    )
                )
    entries.sort(key=lambda e: (e.date, e.time, e.platform))
    for n, entry in enumerate(entries):
        entry.pillar = params.pillars[n % len(params.pillars)]
        entry.theme = f"{entry.pillar}: {params.topic}"
    return entries


class SlotCopy(BaseModel):
    id: str
    copy_text: str


class SlotCopySet(BaseModel):
    items: list[SlotCopy]


@skill(
    "build_content_calendar",
    category="social",
    description=(
        "Build a multi-week, multi-platform social content calendar with platform-appropriate "
        "days and times, rotating pillars and formats; optionally draft copy for every slot."
    ),
)
async def build_content_calendar(ctx: AgentContext, params: CalendarParams) -> dict[str, Any]:
    entries = build_calendar(params)
    if params.generate_copy and entries:
        slots = "\n".join(f"{e.id} | {e.platform} | {e.format} | {e.theme}" for e in entries[:60])
        drafted = await ctx.generate(
            f"Topic: {params.topic}\nDraft a ready-to-post caption for each slot "
            f"(id | platform | format | theme). Respect platform length norms.\n{slots}",
            SlotCopySet,
            role="social media copywriter",
        )
        by_id = {item.id: item.copy_text for item in drafted.items}
        for e in entries:
            if e.id in by_id:
                e.copy_text = clip(by_id[e.id], PLATFORMS[e.platform].max_chars)
    summary: dict[str, int] = {}
    for e in entries:
        summary[e.platform] = summary.get(e.platform, 0) + 1
    data = {
        "topic": params.topic,
        "start_date": entries[0].date.isoformat() if entries else None,
        "weeks": params.weeks,
        "total_posts": len(entries),
        "posts_by_platform": summary,
        "entries": [e.model_dump(mode="json") for e in entries],
    }
    data["_artifact_id"] = ctx.save("content_calendar", f"Calendar: {params.topic}", data)
    return data


# ============================================================================ ICS export


class IcsParams(BaseModel):
    entries: list[CalendarEntry]
    calendar_name: str = "Amplora content calendar"
    duration_minutes: int = Field(default=30, ge=5, le=480)


def _ics_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def to_ics(entries: list[CalendarEntry], name: str, duration_minutes: int = 30) -> str:
    """Render entries as an RFC 5545 iCalendar document (floating local times)."""
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Amplora//Content Calendar//EN",
        "CALSCALE:GREGORIAN",
        f"X-WR-CALNAME:{_ics_escape(name)}",
    ]
    for e in entries:
        hh, mm = (int(x) for x in e.time.split(":"))
        begin = datetime(e.date.year, e.date.month, e.date.day, hh, mm)
        end = begin + timedelta(minutes=duration_minutes)
        description = e.copy_text or e.theme
        lines += [
            "BEGIN:VEVENT",
            f"UID:{e.id}@amplora",
            f"DTSTAMP:{stamp}",
            f"DTSTART:{begin.strftime('%Y%m%dT%H%M%S')}",
            f"DTEND:{end.strftime('%Y%m%dT%H%M%S')}",
            f"SUMMARY:{_ics_escape(f'[{PLATFORMS[e.platform].label}] {e.pillar} ({e.format})')}",
            f"DESCRIPTION:{_ics_escape(description)}",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


@skill(
    "export_calendar_ics",
    category="social",
    description="Export content calendar entries to an .ics file that opens in Google, Outlook or Apple Calendar.",
)
async def export_calendar_ics(ctx: AgentContext, params: IcsParams) -> dict[str, Any]:
    ics = to_ics(params.entries, params.calendar_name, params.duration_minutes)
    ctx.settings.export_dir.mkdir(parents=True, exist_ok=True)
    path = ctx.settings.export_dir / f"calendar_{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}.ics"
    path.write_text(ics, encoding="utf-8")
    return {"path": str(path), "events": len(params.entries)}


# ============================================================================ hashtags


class HashtagGroup(BaseModel):
    tier: str = Field(description="broad, niche or branded")
    hashtags: list[str]
    note: str


class HashtagPlan(BaseModel):
    groups: list[HashtagGroup] = Field(min_length=2)
    avoid: list[str] = Field(description="Tags to avoid (spammy, banned or off-brand).")


class HashtagParams(BaseModel):
    topic: str
    platform: SocialPlatform = "instagram"


@skill(
    "suggest_hashtags",
    category="social",
    uses_llm=True,
    description="Recommend a tiered hashtag set (broad, niche, branded) for a topic and platform.",
)
async def suggest_hashtags(ctx: AgentContext, params: HashtagParams) -> dict[str, Any]:
    plan = await ctx.generate(
        f"Topic: {params.topic}\nPlatform: {params.platform}\n"
        f"Recommend tiers of hashtags. Typical use on this platform is "
        f"{PLATFORMS[params.platform].hashtags[0]} to {PLATFORMS[params.platform].hashtags[1]} per post.",
        HashtagPlan,
        role="social media strategist",
    )
    for group in plan.groups:
        group.hashtags = [t for t in (normalise_hashtag(h) for h in group.hashtags) if t]
    return plan.model_dump()
