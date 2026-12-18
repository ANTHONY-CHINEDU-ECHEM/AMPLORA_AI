"""The brand kit: everything the agent must know to sound like, and act for, a brand."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field, HttpUrl


class VoiceProfile(BaseModel):
    """How the brand writes."""

    tone: list[str] = Field(
        default_factory=lambda: ["clear", "confident", "helpful"],
        description="Adjectives describing the voice.",
    )
    do: list[str] = Field(default_factory=lambda: ["Use plain English", "Lead with benefits"])
    dont: list[str] = Field(default_factory=lambda: ["Use jargon", "Overpromise"])
    banned_words: list[str] = Field(default_factory=list)
    preferred_terms: dict[str, str] = Field(
        default_factory=dict, description="Map of discouraged term -> preferred term."
    )
    reading_ease_target: float = Field(
        default=60.0, ge=0, le=100, description="Minimum Flesch reading ease for body copy."
    )
    max_sentence_words: int = Field(default=25, ge=8, le=60)
    use_emoji: bool = False
    spelling: str = Field(default="British", description="British or American spelling.")


class Product(BaseModel):
    name: str
    description: str = ""
    price: str | None = None
    url: HttpUrl | None = None
    benefits: list[str] = Field(default_factory=list)


class ComplianceProfile(BaseModel):
    regions: list[str] = Field(default_factory=lambda: ["UK"])
    regulated_sector: str | None = Field(default=None, description="e.g. finance, health, alcohol, gambling.")
    required_disclaimers: list[str] = Field(default_factory=list)
    company_address: str | None = Field(default=None, description="Postal address required in marketing email footers.")


class BrandKit(BaseModel):
    name: str = "Your Brand"
    tagline: str = ""
    description: str = ""
    website: HttpUrl | None = None
    industry: str = ""
    audience: str = ""
    value_propositions: list[str] = Field(default_factory=list)
    products: list[Product] = Field(default_factory=list)
    competitors: list[str] = Field(default_factory=list)
    voice: VoiceProfile = Field(default_factory=VoiceProfile)
    compliance: ComplianceProfile = Field(default_factory=ComplianceProfile)
    social_handles: dict[str, str] = Field(default_factory=dict)
    default_hashtags: list[str] = Field(default_factory=list)

    @classmethod
    def load(cls, path: Path | str | None) -> BrandKit:
        """Load a YAML brand kit, or return a neutral default when ``path`` is empty."""
        if not path:
            return cls()
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        return cls.model_validate(data)

    def save(self, path: Path | str) -> None:
        Path(path).write_text(
            yaml.safe_dump(self.model_dump(mode="json"), sort_keys=False, allow_unicode=True),
            encoding="utf-8",
        )

    def prompt_block(self) -> str:
        """Compact brand briefing injected into every system prompt."""
        lines = [f"Brand: {self.name}"]
        if self.tagline:
            lines.append(f"Tagline: {self.tagline}")
        if self.description:
            lines.append(f"About: {self.description}")
        if self.industry:
            lines.append(f"Industry: {self.industry}")
        if self.audience:
            lines.append(f"Primary audience: {self.audience}")
        if self.website:
            lines.append(f"Website: {self.website}")
        if self.value_propositions:
            lines.append("Value propositions: " + "; ".join(self.value_propositions))
        if self.products:
            lines.append(
                "Products: " + "; ".join(f"{p.name}" + (f" ({p.price})" if p.price else "") for p in self.products)
            )
        if self.competitors:
            lines.append("Competitors: " + ", ".join(self.competitors))
        v = self.voice
        lines.append(
            f"Voice: {', '.join(v.tone)}. Do: {'; '.join(v.do)}. Don't: {'; '.join(v.dont)}. "
            f"Spelling: {v.spelling}. Emoji: {'allowed' if v.use_emoji else 'avoid'}."
        )
        if v.banned_words:
            lines.append("Never use: " + ", ".join(v.banned_words))
        c = self.compliance
        lines.append(f"Compliance regions: {', '.join(c.regions)}")
        if c.regulated_sector:
            lines.append(f"Regulated sector: {c.regulated_sector}; apply sector rules strictly.")
        if c.required_disclaimers:
            lines.append("Required disclaimers: " + " | ".join(c.required_disclaimers))
        return "\n".join(lines)
