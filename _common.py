"""Shared helpers and reference data for skills."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

SocialPlatform = Literal["linkedin", "x", "facebook", "instagram", "tiktok", "threads", "youtube"]


@dataclass(frozen=True)
class PlatformSpec:
    label: str
    max_chars: int
    ideal_chars: tuple[int, int]
    hashtags: tuple[int, int]
    best_times: tuple[str, ...]  # local time slots that are sensible defaults
    best_days: tuple[int, ...]  # 0 = Monday
    formats: tuple[str, ...]


# Defaults are conservative starting points; tune them with your own analytics.
PLATFORMS: dict[str, PlatformSpec] = {
    "linkedin": PlatformSpec(
        "LinkedIn",
        3000,
        (150, 1300),
        (0, 3),
        ("08:30", "12:00", "17:30"),
        (1, 2, 3),
        ("text", "document carousel", "image", "short video", "poll"),
    ),
    "x": PlatformSpec(
        "X",
        280,
        (70, 240),
        (0, 2),
        ("09:00", "12:30", "18:00"),
        (0, 1, 2, 3, 4),
        ("text", "thread", "image", "short video"),
    ),
    "facebook": PlatformSpec(
        "Facebook",
        63206,
        (40, 400),
        (0, 2),
        ("09:00", "13:00", "19:00"),
        (1, 2, 3, 4),
        ("image", "video", "link", "event"),
    ),
    "instagram": PlatformSpec(
        "Instagram",
        2200,
        (125, 600),
        (3, 5),
        ("11:00", "14:00", "19:30"),
        (0, 2, 4, 5),
        ("reel", "carousel", "single image", "story"),
    ),
    "tiktok": PlatformSpec(
        "TikTok",
        4000,
        (50, 300),
        (2, 5),
        ("12:00", "18:00", "21:00"),
        (1, 3, 4, 5),
        ("short video", "photo carousel", "live"),
    ),
    "threads": PlatformSpec(
        "Threads",
        500,
        (60, 400),
        (0, 1),
        ("09:00", "13:00", "20:00"),
        (0, 2, 4),
        ("text", "image"),
    ),
    "youtube": PlatformSpec(
        "YouTube",
        5000,
        (200, 1500),
        (0, 3),
        ("15:00", "18:00"),
        (3, 4, 5),
        ("long video", "short"),
    ),
}

# Patterns shared by page analysers.
CTA_PATTERN = re.compile(
    r"\b(?:get started|start (?:free|trial|now)|sign up|book (?:a )?demo|try|buy|subscribe|"
    r"contact (?:us|sales)|request|download|join|shop|apply|register|enrol|enroll|get a quote)\b",
    re.I,
)
PRICE_PATTERN = re.compile(r"(?:£|\$|€)\s?\d[\d,]*(?:\.\d{2})?(?:\s?/\s?(?:mo|month|yr|year|user))?", re.I)
TRUST_PATTERN = re.compile(
    r"\b(?:testimonial|case stud(?:y|ies)|trusted by|customers?|reviews?|rated|award|"
    r"certified|iso\s?27001|soc\s?2|gdpr|money[- ]back|guarantee)\b",
    re.I,
)

# Character limits for paid formats.
GOOGLE_RSA = {
    "headline": 30,
    "description": 90,
    "path": 15,
    "max_headlines": 15,
    "max_descriptions": 4,
}
META_AD = {"primary_text": 125, "headline": 40, "description": 30}
EMAIL = {"subject_ideal": (30, 50), "preheader_ideal": (40, 100)}
SEO = {"title": (30, 60), "meta_description": (70, 155)}


def attr(tag: Any, name: str) -> str:
    """Read an HTML attribute from a BeautifulSoup tag as a plain string ('' when absent)."""
    if tag is None:
        return ""
    value = tag.get(name)
    if value is None:
        return ""
    if isinstance(value, list):
        return " ".join(str(v) for v in value)
    return str(value)


def slugify(text: str, max_len: int = 80) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:max_len].rstrip("-") or "item"


def clip(text: str, limit: int) -> str:
    """Trim ``text`` to ``limit`` characters on a word boundary, never mid-word."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(",;:-")
    return cut or text[:limit]


def normalise_hashtag(tag: str) -> str:
    words = re.findall(r"[A-Za-z0-9]+", tag)
    if not words:
        return ""
    return "#" + "".join(w if w[:1].isupper() else w.capitalize() for w in words)


class TabularInput(BaseModel):
    """Accepts data as rows, CSV text or a CSV file path; skills call :meth:`records`."""

    rows: list[dict[str, Any]] | None = Field(default=None, description="Rows as objects.")
    csv_text: str | None = Field(default=None, description="Raw CSV text with a header row.")
    csv_path: str | None = Field(default=None, description="Path to a local CSV file.")

    @model_validator(mode="after")
    def _one_source(self) -> TabularInput:
        if not (self.rows or self.csv_text or self.csv_path):
            raise ValueError("provide rows, csv_text or csv_path")
        return self

    def records(self) -> list[dict[str, Any]]:
        if self.rows:
            return [dict(r) for r in self.rows]
        text = self.csv_text
        if text is None and self.csv_path:
            text = Path(self.csv_path).read_text(encoding="utf-8-sig")
        reader = csv.DictReader(io.StringIO(text or ""))
        return [{(k or "").strip(): v for k, v in row.items()} for row in reader]


def to_float(value: Any, default: float = 0.0) -> float:
    if value is None or value == "":
        return default
    if isinstance(value, int | float):
        return float(value)
    cleaned = re.sub(r"[£$€,%\s]", "", str(value))
    try:
        return float(cleaned)
    except ValueError:
        return default


def safe_div(a: float, b: float) -> float | None:
    return a / b if b else None


def rnd(value: float | None, digits: int = 4) -> float | None:
    return None if value is None else round(value, digits)
