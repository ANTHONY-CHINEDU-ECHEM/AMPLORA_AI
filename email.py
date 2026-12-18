"""Email marketing: campaigns, subject line scoring and lifecycle sequences."""

from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Any, Literal

from jinja2 import Environment, FileSystemLoader, select_autoescape
from pydantic import BaseModel, Field

from amplora.core.context import AgentContext
from amplora.core.tools import skill
from amplora.skills._common import EMAIL, clip

_templates = Environment(
    loader=FileSystemLoader(Path(__file__).resolve().parent.parent / "templates"),
    autoescape=select_autoescape(["html", "j2"]),
    trim_blocks=True,
    lstrip_blocks=True,
)

_SPAM_PHRASES = (
    "free",
    "act now",
    "limited time",
    "click here",
    "buy now",
    "winner",
    "guarantee",
    "risk free",
    "urgent",
    "100%",
    "cash",
    "cheap",
    "no cost",
    "earn",
    "$$$",
    "!!!",
)
_POWER_WORDS = (
    "new",
    "how",
    "why",
    "you",
    "your",
    "guide",
    "inside",
    "quick",
    "simple",
    "proven",
    "today",
    "finally",
    "introducing",
    "secret",
    "mistakes",
    "ideas",
    "checklist",
)

# ============================================================================ subject scoring


class SubjectScore(BaseModel):
    subject: str
    score: int = Field(ge=0, le=100)
    length: int
    words: int
    flags: list[str]
    strengths: list[str]


def score_subject(subject: str, *, brand_uses_emoji: bool = False) -> SubjectScore:
    """Heuristic subject line score (0 to 100) based on deliverability and open-rate practice."""
    s = subject.strip()
    lower = s.lower()
    length = len(s)
    words = len(s.split())
    score = 70
    flags: list[str] = []
    strengths: list[str] = []
    lo, hi = EMAIL["subject_ideal"]
    if lo <= length <= hi:
        score += 10
        strengths.append(f"Length {length} is in the {lo} to {hi} sweet spot.")
    elif length > 70:
        score -= 15
        flags.append("Likely truncated on mobile (over 70 characters).")
    elif length < 20:
        score -= 8
        flags.append("Very short; may lack context.")
    else:
        score -= 3
    spam = [p for p in _SPAM_PHRASES if p in lower]
    if spam:
        score -= 6 * len(spam)
        flags.append("Spam-filter triggers: " + ", ".join(spam))
    letters = [c for c in s if c.isalpha()]
    if letters and sum(c.isupper() for c in letters) / len(letters) > 0.5:
        score -= 15
        flags.append("Mostly capitals reads as shouting.")
    if s.count("!") > 1:
        score -= 8
        flags.append("Multiple exclamation marks.")
    if re.search(r"\d", s):
        score += 4
        strengths.append("Specific number adds concreteness.")
    if "?" in s:
        score += 3
        strengths.append("Question invites curiosity.")
    if re.search(r"\{\{?\s*(first_?name|name)\s*\}?\}|\*\|FNAME\|\*", s, re.I):
        score += 5
        strengths.append("Personalisation token.")
    if any(re.search(rf"\b{w}\b", lower) for w in _POWER_WORDS):
        score += 4
        strengths.append("Uses a proven engagement word.")
    has_emoji = bool(re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", s))
    if has_emoji and not brand_uses_emoji:
        score -= 5
        flags.append("Emoji is off-brand.")
    if lower.startswith(("re:", "fwd:", "fw:")):
        score -= 25
        flags.append("Fake reply or forward prefix is deceptive.")
    return SubjectScore(
        subject=s,
        score=max(0, min(100, score)),
        length=length,
        words=words,
        flags=flags,
        strengths=strengths,
    )


class SubjectParams(BaseModel):
    subjects: list[str] = Field(min_length=1, max_length=50)


@skill(
    "score_subject_lines",
    category="email",
    description="Score and rank email subject lines for length, spam risk, clarity, personalisation and curiosity.",
)
async def score_subject_lines(ctx: AgentContext, params: SubjectParams) -> dict[str, Any]:
    scored = [score_subject(s, brand_uses_emoji=ctx.brand.voice.use_emoji) for s in params.subjects]
    scored.sort(key=lambda r: r.score, reverse=True)
    return {"ranked": [s.model_dump() for s in scored], "winner": scored[0].subject}


# ============================================================================ campaign


class EmailDraft(BaseModel):
    subject_lines: list[str] = Field(min_length=3, max_length=6)
    preheader: str
    headline: str
    body_markdown: str
    cta_text: str
    cta_url: str
    ps_line: str | None = None


class EmailParams(BaseModel):
    goal: str = Field(description="What the email should achieve, e.g. 'register for webinar'.")
    audience: str | None = None
    offer: str | None = None
    cta_url: str = "https://example.com"
    email_type: Literal[
        "newsletter", "promotion", "announcement", "event", "nurture", "re-engagement", "onboarding"
    ] = "promotion"


def render_email_html(draft: EmailDraft, *, brand: str, address: str | None) -> str:
    """Render a responsive, accessible, table-based HTML email with a compliant footer."""
    blocks: list[dict[str, Any]] = []
    for raw in re.split(r"\n{2,}", draft.body_markdown.strip()):
        block = raw.strip()
        if not block:
            continue
        if block.startswith("#"):
            blocks.append({"heading": True, "text": block.lstrip("# ")})
        else:
            text = html.escape(block).replace("\n", "<br>")
            blocks.append({"heading": False, "html": re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)})
    return _templates.get_template("email.html.j2").render(
        brand=brand,
        address=address,
        blocks=blocks,
        headline=draft.headline,
        preheader=draft.preheader,
        cta_text=draft.cta_text,
        cta_url=draft.cta_url,
        ps_line=draft.ps_line,
    )


@skill(
    "write_email_campaign",
    category="email",
    uses_llm=True,
    description=(
        "Write a marketing email: subject line options (scored), preheader, body, CTA and a "
        "responsive HTML version with an unsubscribe-compliant footer."
    ),
)
async def write_email_campaign(ctx: AgentContext, params: EmailParams) -> dict[str, Any]:
    draft = await ctx.generate(
        f"Email type: {params.email_type}\nGoal: {params.goal}\nOffer: {params.offer or 'none'}\n"
        f"Audience: {params.audience or ctx.brand.audience}\nCTA URL: {params.cta_url}\n"
        f"Write 4 subject lines ({EMAIL['subject_ideal'][0]} to {EMAIL['subject_ideal'][1]} chars), "
        "a preheader that complements (not repeats) the subject, and a scannable body under "
        "200 words with one primary call to action.",
        EmailDraft,
        role="email marketing specialist",
    )
    draft.cta_url = params.cta_url
    draft.preheader = clip(draft.preheader, EMAIL["preheader_ideal"][1])
    scored = sorted(
        (score_subject(s, brand_uses_emoji=ctx.brand.voice.use_emoji) for s in draft.subject_lines),
        key=lambda r: r.score,
        reverse=True,
    )
    html_body = render_email_html(draft, brand=ctx.brand.name, address=ctx.brand.compliance.company_address)
    text_for_check = f"{draft.body_markdown}\nUnsubscribe\n{ctx.brand.compliance.company_address or ''}"
    data = {
        **draft.model_dump(),
        "recommended_subject": scored[0].subject,
        "subject_scores": [s.model_dump() for s in scored],
        "html": html_body,
        "compliance": ctx.compliance.check(text_for_check, "email").model_dump(mode="json"),
    }
    data["_artifact_id"] = ctx.save("email", draft.headline, data)
    return data


# ============================================================================ sequence


class SequenceEmail(BaseModel):
    step: int = Field(ge=1)
    send_after_days: int = Field(ge=0, le=90)
    trigger_or_condition: str
    subject: str
    purpose: str
    key_message: str
    cta: str


class EmailSequence(BaseModel):
    name: str
    goal: str
    exit_criteria: str
    emails: list[SequenceEmail] = Field(min_length=2, max_length=12)
    success_metrics: list[str]


class SequenceParams(BaseModel):
    sequence_type: Literal[
        "welcome",
        "lead nurture",
        "abandoned cart",
        "post-purchase",
        "win-back",
        "trial conversion",
        "event follow-up",
    ]
    product: str | None = None
    length: int = Field(default=5, ge=2, le=12)


@skill(
    "design_email_sequence",
    category="email",
    uses_llm=True,
    description=(
        "Design an automated lifecycle email sequence (welcome, nurture, cart recovery, win-back, trial) "
        "with timing, triggers and metrics."
    ),
)
async def design_email_sequence(ctx: AgentContext, params: SequenceParams) -> dict[str, Any]:
    seq = await ctx.generate(
        f"Design a {params.length}-email {params.sequence_type} sequence for "
        f"{params.product or ctx.brand.name}. Include branching conditions where they help, "
        "clear exit criteria and measurable success metrics.",
        EmailSequence,
        role="lifecycle marketing strategist",
    )
    seq.emails.sort(key=lambda e: (e.send_after_days, e.step))
    for i, e in enumerate(seq.emails, start=1):
        e.step = i
    data = seq.model_dump()
    data["_artifact_id"] = ctx.save("email_sequence", seq.name, data)
    return data
