"""Rule-based marketing compliance and brand-safety checks.

The rules encode widely applied advertising principles (substantiation of claims,
no misleading urgency, disclosure of paid partnerships, e-mail identification and
unsubscribe requirements, extra care in regulated sectors). They flag risk for human
review; they are not legal advice and do not replace a compliance professional.
"""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

from amplora.core.brand import BrandKit
from amplora.guardrails.readability import analyse

Channel = Literal["generic", "blog", "social", "email", "ad", "sms", "landing_page"]


class Severity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    BLOCKER = "blocker"


class Issue(BaseModel):
    rule: str
    severity: Severity
    message: str
    excerpt: str | None = None
    suggestion: str | None = None


class ComplianceReport(BaseModel):
    channel: Channel
    passed: bool
    score: int = Field(ge=0, le=100, description="100 means no issues found.")
    issues: list[Issue] = Field(default_factory=list)
    reading_ease: float | None = None

    @property
    def blockers(self) -> list[Issue]:
        return [i for i in self.issues if i.severity is Severity.BLOCKER]


_ABSOLUTE_CLAIMS = re.compile(
    r"\b(?:the\s+best|best\s+in\s+the\s+(?:world|uk|market)|number\s+one|no\.?\s?1|#1|"
    r"world[- ]leading|unbeatable|guaranteed?|100%\s+(?:effective|safe|success)|never\s+fails|"
    r"cheapest|lowest\s+price(?:s)?\s+(?:anywhere|ever))\b",
    re.IGNORECASE,
)
_HEALTH_CLAIMS = re.compile(
    r"\b(?:cures?|heals?|treats?|prevents?\s+(?:disease|cancer|illness)|detox(?:es|ify)?|"
    r"clinically\s+proven|miracle|weight\s+loss\s+guaranteed|boosts?\s+immunity)\b",
    re.IGNORECASE,
)
_FINANCIAL_CLAIMS = re.compile(
    r"\b(?:risk[- ]free|guaranteed\s+(?:returns?|income|profit)|get\s+rich|double\s+your\s+money|"
    r"passive\s+income\s+guaranteed|can'?t\s+lose)\b",
    re.IGNORECASE,
)
_FALSE_URGENCY = re.compile(
    r"\b(?:act\s+now|last\s+chance|only\s+\d+\s+left|ends\s+tonight|today\s+only|"
    r"limited\s+time\s+only|hurry)\b",
    re.IGNORECASE,
)
_FREE = re.compile(r"\bfree\b", re.IGNORECASE)
_FREE_QUALIFIER = re.compile(r"\b(?:terms|t&cs?|conditions|no\s+card|cancel\s+anytime)\b", re.I)
_SPONSORED = re.compile(r"\b(?:sponsored|paid\s+partnership|gifted|in\s+partnership\s+with)\b", re.I)
_DISCLOSURE = re.compile(r"(?:#ad\b|\bad\b\s*[|:]|#advert|#sponsored|\badvertisement\b)", re.I)
_UNSUBSCRIBE = re.compile(r"\b(?:unsubscribe|opt[- ]out|manage\s+preferences)\b", re.I)
_SPAM_WORDS = re.compile(
    r"\b(?:click\s+here|winner|congratulations|cash\s+bonus|no\s+obligation|"
    r"100%\s+free|earn\s+\$|act\s+immediately|urgent)\b",
    re.IGNORECASE,
)
_SUPERLATIVE_EVIDENCE = re.compile(r"\b(?:according\s+to|source:|survey|study|\[\d+\]|\*)", re.I)

_SEVERITY_COST = {Severity.INFO: 2, Severity.WARNING: 8, Severity.BLOCKER: 25}


def _excerpt(text: str, match: re.Match[str], radius: int = 40) -> str:
    start = max(0, match.start() - radius)
    end = min(len(text), match.end() + radius)
    return ("…" if start else "") + text[start:end].strip() + ("…" if end < len(text) else "")


class ComplianceChecker:
    """Apply compliance, brand-safety and channel-hygiene rules to a piece of copy."""

    def __init__(self, brand: BrandKit | None = None) -> None:
        self.brand = brand or BrandKit()

    def check(self, text: str, channel: Channel = "generic", *, sponsored: bool = False) -> ComplianceReport:
        issues: list[Issue] = []
        sector = (self.brand.compliance.regulated_sector or "").lower()

        for m in _ABSOLUTE_CLAIMS.finditer(text):
            if not _SUPERLATIVE_EVIDENCE.search(text):
                issues.append(
                    Issue(
                        rule="unsubstantiated_claim",
                        severity=Severity.WARNING,
                        message=f"Absolute claim '{m.group(0)}' needs documentary evidence.",
                        excerpt=_excerpt(text, m),
                        suggestion="Qualify the claim or cite the evidence that supports it.",
                    )
                )
        for m in _HEALTH_CLAIMS.finditer(text):
            issues.append(
                Issue(
                    rule="health_claim",
                    severity=Severity.BLOCKER if sector == "health" else Severity.WARNING,
                    message=f"Health or medical claim '{m.group(0)}' is high risk.",
                    excerpt=_excerpt(text, m),
                    suggestion="Remove the claim unless it is authorised and evidenced.",
                )
            )
        for m in _FINANCIAL_CLAIMS.finditer(text):
            issues.append(
                Issue(
                    rule="financial_promise",
                    severity=Severity.BLOCKER,
                    message=f"Financial promise '{m.group(0)}' is misleading.",
                    excerpt=_excerpt(text, m),
                    suggestion="State risks clearly; never promise returns.",
                )
            )
        if sector == "finance" and not re.search(r"capital\s+(?:is\s+)?at\s+risk", text, re.I):
            issues.append(
                Issue(
                    rule="risk_warning_missing",
                    severity=Severity.BLOCKER,
                    message="Financial promotion has no risk warning.",
                    suggestion="Add a prominent risk warning, e.g. 'Capital at risk.'",
                )
            )
        for m in _FALSE_URGENCY.finditer(text):
            issues.append(
                Issue(
                    rule="pressure_urgency",
                    severity=Severity.INFO,
                    message=f"Urgency phrase '{m.group(0)}' must be genuine and time-bound.",
                    excerpt=_excerpt(text, m),
                    suggestion="Only use urgency that is true, and state the real end date.",
                )
            )
        if _FREE.search(text) and not _FREE_QUALIFIER.search(text):
            issues.append(
                Issue(
                    rule="free_without_terms",
                    severity=Severity.INFO,
                    message="'Free' offers should make any conditions clear.",
                    suggestion="Add a short qualifier such as 'No card needed' or link to terms.",
                )
            )
        if (sponsored or _SPONSORED.search(text)) and not _DISCLOSURE.search(text):
            issues.append(
                Issue(
                    rule="missing_ad_disclosure",
                    severity=Severity.BLOCKER,
                    message="Paid or gifted content must be clearly labelled as advertising.",
                    suggestion="Place '#ad' or 'Ad |' at the start of the post.",
                )
            )

        issues += self._brand_rules(text)
        issues += self._channel_rules(text, channel)

        for disclaimer in self.brand.compliance.required_disclaimers:
            if channel in {"ad", "email", "landing_page"} and disclaimer.lower() not in text.lower():
                issues.append(
                    Issue(
                        rule="required_disclaimer",
                        severity=Severity.WARNING,
                        message=f"Required disclaimer missing: '{disclaimer}'.",
                        suggestion="Append the brand's mandatory disclaimer.",
                    )
                )

        reading = analyse(text)
        reading_ease = reading.flesch_reading_ease if reading.words else None
        if channel in {"blog", "email", "landing_page"} and reading.words >= 60:
            target = self.brand.voice.reading_ease_target
            if reading.flesch_reading_ease < target:
                issues.append(
                    Issue(
                        rule="readability",
                        severity=Severity.INFO,
                        message=(f"Reading ease {reading.flesch_reading_ease} is below the brand target of {target}."),
                        suggestion="Shorten sentences and prefer everyday words.",
                    )
                )

        penalty = sum(_SEVERITY_COST[i.severity] for i in issues)
        score = max(0, 100 - penalty)
        passed = not any(i.severity is Severity.BLOCKER for i in issues)
        return ComplianceReport(channel=channel, passed=passed, score=score, issues=issues, reading_ease=reading_ease)

    # ------------------------------------------------------------------ helpers
    def _brand_rules(self, text: str) -> list[Issue]:
        issues: list[Issue] = []
        voice = self.brand.voice
        for word in voice.banned_words:
            for m in re.finditer(rf"\b{re.escape(word)}\b", text, re.IGNORECASE):
                issues.append(
                    Issue(
                        rule="banned_word",
                        severity=Severity.WARNING,
                        message=f"Brand-banned word '{m.group(0)}'.",
                        excerpt=_excerpt(text, m),
                    )
                )
        for avoid, prefer in voice.preferred_terms.items():
            if re.search(rf"\b{re.escape(avoid)}\b", text, re.IGNORECASE):
                issues.append(
                    Issue(
                        rule="preferred_term",
                        severity=Severity.INFO,
                        message=f"Use '{prefer}' instead of '{avoid}'.",
                    )
                )
        if not voice.use_emoji and re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", text):
            issues.append(
                Issue(
                    rule="emoji_off_brand",
                    severity=Severity.INFO,
                    message="Brand voice avoids emoji.",
                )
            )
        letters = [c for c in text if c.isalpha()]
        if len(letters) > 40 and sum(c.isupper() for c in letters) / len(letters) > 0.35:
            issues.append(Issue(rule="shouting", severity=Severity.WARNING, message="Excessive capitals."))
        if text.count("!") > 3:
            issues.append(
                Issue(
                    rule="exclamation",
                    severity=Severity.INFO,
                    message="Too many exclamation marks.",
                )
            )
        return issues

    def _channel_rules(self, text: str, channel: Channel) -> list[Issue]:
        issues: list[Issue] = []
        if channel == "email":
            if not _UNSUBSCRIBE.search(text):
                issues.append(
                    Issue(
                        rule="email_unsubscribe",
                        severity=Severity.BLOCKER,
                        message="Marketing email has no unsubscribe mechanism.",
                        suggestion="Add a one-click unsubscribe link to the footer.",
                    )
                )
            address = self.brand.compliance.company_address
            if address and address.split(",")[0].lower() not in text.lower():
                issues.append(
                    Issue(
                        rule="email_sender_identity",
                        severity=Severity.WARNING,
                        message="Email footer should identify the sender's postal address.",
                    )
                )
            spam = {m.group(0).lower() for m in _SPAM_WORDS.finditer(text)}
            if spam:
                issues.append(
                    Issue(
                        rule="spam_triggers",
                        severity=Severity.INFO,
                        message="Spam-filter trigger phrases: " + ", ".join(sorted(spam)),
                    )
                )
        if channel == "sms" and not re.search(r"\b(?:stop|opt[- ]out)\b", text, re.I):
            issues.append(
                Issue(
                    rule="sms_opt_out",
                    severity=Severity.BLOCKER,
                    message="Marketing SMS must include an opt-out, e.g. 'Reply STOP'.",
                )
            )
        return issues
