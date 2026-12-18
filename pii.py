"""Personal data redaction applied before text leaves the machine for an LLM provider."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_PATTERNS: dict[str, re.Pattern[str]] = {
    "EMAIL": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "CARD": re.compile(r"\b(?:\d[ -]?){13,19}\b"),
    "UK_NI": re.compile(r"\b[A-CEGHJ-PR-TW-Z]{2}\s?\d{2}\s?\d{2}\s?\d{2}\s?[A-D]\b", re.I),
    "IBAN": re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){3,7}\b"),
    "PHONE": re.compile(r"(?<!\w)(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{2,5}\)?[\s.-]?)\d{3,4}[\s.-]?\d{3,4}\b"),
    "IP": re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"),
}


def _luhn_ok(digits: str) -> bool:
    total, parity = 0, len(digits) % 2
    for i, ch in enumerate(digits):
        d = int(ch)
        if i % 2 == parity:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


@dataclass
class RedactionResult:
    text: str
    counts: dict[str, int] = field(default_factory=dict)

    @property
    def redacted(self) -> bool:
        return bool(self.counts)


def redact(text: str) -> RedactionResult:
    """Replace emails, phone numbers, payment cards, NI numbers, IBANs and IPs.

    Card candidates must pass the Luhn checksum, which avoids clobbering order numbers.
    """
    counts: dict[str, int] = {}

    def make_sub(label: str):  # type: ignore[no-untyped-def]
        def _sub(match: re.Match[str]) -> str:
            raw = match.group(0)
            if label == "CARD":
                digits = re.sub(r"\D", "", raw)
                if not (13 <= len(digits) <= 19 and _luhn_ok(digits)):
                    return raw
            if label == "PHONE":
                digits = re.sub(r"\D", "", raw)
                bare = raw.strip().isdigit()
                if len(digits) < 9 or len(digits) > 15 or (bare and not raw.startswith("0")):
                    return raw  # an order or reference number, not a phone number
            counts[label] = counts.get(label, 0) + 1
            return f"[{label}]"

        return _sub

    for label in ("EMAIL", "CARD", "IBAN", "UK_NI", "IP", "PHONE"):
        text = _PATTERNS[label].sub(make_sub(label), text)
    return RedactionResult(text=text, counts=counts)
