"""Community and reputation: sentiment analysis, theme mining and review responses."""

from __future__ import annotations

import itertools
import re
from collections import Counter
from typing import Any, Literal

from pydantic import BaseModel, Field

from amplora.core.context import AgentContext
from amplora.core.tools import skill

# Compact marketing-tuned lexicon. Scores range from -3 (very negative) to +3.
LEXICON: dict[str, float] = {
    "love": 3,
    "amazing": 3,
    "excellent": 3,
    "outstanding": 3,
    "fantastic": 3,
    "brilliant": 3,
    "great": 2,
    "good": 1.5,
    "helpful": 2,
    "easy": 1.5,
    "fast": 1.5,
    "recommend": 2,
    "friendly": 2,
    "reliable": 2,
    "happy": 2,
    "impressed": 2,
    "smooth": 1.5,
    "quick": 1,
    "value": 1,
    "worth": 1.5,
    "nice": 1,
    "clean": 1,
    "intuitive": 2,
    "responsive": 1.5,
    "bad": -2,
    "terrible": -3,
    "awful": -3,
    "horrible": -3,
    "worst": -3,
    "hate": -3,
    "slow": -1.5,
    "expensive": -1.5,
    "broken": -2.5,
    "bug": -1.5,
    "buggy": -2,
    "crash": -2.5,
    "rude": -2.5,
    "refund": -1.5,
    "disappointed": -2,
    "confusing": -1.5,
    "difficult": -1.5,
    "poor": -2,
    "waste": -2.5,
    "scam": -3,
    "never": -1,
    "late": -1.5,
    "missing": -1.5,
    "cancel": -1.5,
    "useless": -2.5,
    "problem": -1.5,
    "issue": -1,
    "unhappy": -2,
    "fault": -1.5,
}
_NEGATORS = {"not", "no", "never", "hardly", "isn't", "wasn't", "don't", "didn't", "can't", "won't"}
_INTENSIFIERS = {
    "very": 1.4,
    "really": 1.3,
    "extremely": 1.6,
    "so": 1.2,
    "super": 1.4,
    "incredibly": 1.5,
}
_STOP = frozenset(
    (
        "the a an and or but of to in on for is are was were with it this that i we you they my our "
        "your their at be been have has had do did so very really just not no"
    ).split()
)


def sentiment(text: str) -> float:
    """Lexicon score normalised to -1..1 with negation and intensifier handling."""
    tokens = re.findall(r"[a-z']+", text.lower())
    total, hits = 0.0, 0
    for i, tok in enumerate(tokens):
        if tok not in LEXICON:
            continue
        score = LEXICON[tok]
        window = tokens[max(0, i - 3) : i]
        if any(w in _NEGATORS for w in window):
            score *= -0.6
        for w in window:
            score *= _INTENSIFIERS.get(w, 1.0)
        total += score
        hits += 1
    if text.count("!") and total:
        total *= 1.1
    if not hits:
        return 0.0
    return max(-1.0, min(1.0, total / (3 * hits**0.85)))


def label(score: float) -> Literal["positive", "neutral", "negative"]:
    if score >= 0.15:
        return "positive"
    if score <= -0.15:
        return "negative"
    return "neutral"


class Mention(BaseModel):
    text: str
    source: str | None = None
    author: str | None = None


class SentimentParams(BaseModel):
    mentions: list[Mention] = Field(min_length=1)


def analyse_mentions(mentions: list[Mention]) -> dict[str, Any]:
    scored = []
    for m in mentions:
        s = sentiment(m.text)
        scored.append({**m.model_dump(), "score": round(s, 3), "label": label(s)})
    counts = Counter(r["label"] for r in scored)
    n = len(scored)

    def themes(rows: list[dict[str, Any]]) -> list[tuple[str, int]]:
        c: Counter[str] = Counter()
        for r in rows:
            words = [w for w in re.findall(r"[a-z]+", r["text"].lower()) if w not in _STOP and len(w) > 3]
            c.update(set(words))
            c.update({f"{a} {b}" for a, b in itertools.pairwise(words)})
        return [(t, k) for t, k in c.most_common(12) if k > 1][:8]

    positives = [r for r in scored if r["label"] == "positive"]
    negatives = [r for r in scored if r["label"] == "negative"]
    return {
        "mentions": n,
        "distribution": {k: counts.get(k, 0) for k in ("positive", "neutral", "negative")},
        "net_sentiment": round((counts.get("positive", 0) - counts.get("negative", 0)) / n, 4),
        "average_score": round(sum(r["score"] for r in scored) / n, 4),
        "praise_themes": themes(positives),
        "complaint_themes": themes(negatives),
        "most_negative": sorted(negatives, key=lambda r: r["score"])[:5],
        "most_positive": sorted(positives, key=lambda r: r["score"], reverse=True)[:5],
        "scored": scored,
    }


@skill(
    "analyse_sentiment",
    category="community",
    description=(
        "Score sentiment of social mentions, reviews or survey answers; return distribution, net "
        "sentiment, praise and complaint themes and the most urgent items."
    ),
)
async def analyse_sentiment(ctx: AgentContext, params: SentimentParams) -> dict[str, Any]:
    return analyse_mentions(params.mentions)


class ReviewReply(BaseModel):
    reply: str
    tone: str
    escalate: bool = Field(description="True if a human should follow up privately.")
    internal_note: str


class ReviewParams(BaseModel):
    review: str
    rating: int | None = Field(default=None, ge=1, le=5)
    platform: str = "Google"
    reviewer_name: str | None = None


@skill(
    "reply_to_review",
    category="community",
    uses_llm=True,
    description="Draft an on-brand public reply to a customer review, flagging whether it needs private escalation.",
)
async def reply_to_review(ctx: AgentContext, params: ReviewParams) -> dict[str, Any]:
    score = sentiment(params.review)
    reply = await ctx.generate(
        f"Platform: {params.platform}\nRating: {params.rating or 'unknown'}\n"
        f"Reviewer: {params.reviewer_name or 'the customer'}\nReview: {params.review}\n"
        "Write a short, human, specific public reply. Thank them, acknowledge specifics, and "
        "for complaints apologise without admitting legal liability and move the conversation "
        "to a private channel. Never offer compensation publicly.",
        ReviewReply,
        role="community manager",
    )
    data = reply.model_dump()
    data["review_sentiment"] = {"score": round(score, 3), "label": label(score)}
    if params.rating is not None and params.rating <= 2:
        data["escalate"] = True
    return data
