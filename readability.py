"""Readability metrics implemented from first principles (no external NLP models)."""

from __future__ import annotations

import re
from dataclasses import dataclass

_WORD = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n{2,}")
_VOWEL_GROUPS = re.compile(r"[aeiouy]+")
_PASSIVE = re.compile(r"\b(?:am|is|are|was|were|be|been|being)\s+(?:\w+ly\s+)?(\w+(?:ed|en))\b", re.IGNORECASE)


def count_syllables(word: str) -> int:
    """Heuristic English syllable count, accurate enough for readability scoring."""
    w = word.lower().strip("'")
    if not w:
        return 0
    if len(w) <= 3:
        return 1
    w = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", w)
    w = re.sub(r"^y", "", w)
    return max(1, len(_VOWEL_GROUPS.findall(w)))


def split_sentences(text: str) -> list[str]:
    cleaned = re.sub(r"[#*_>`]+", " ", text)
    return [s.strip() for s in _SENTENCE_SPLIT.split(cleaned) if _WORD.search(s)]


def words(text: str) -> list[str]:
    return _WORD.findall(text)


@dataclass(frozen=True)
class ReadabilityReport:
    words: int
    sentences: int
    avg_sentence_words: float
    avg_syllables_per_word: float
    flesch_reading_ease: float
    flesch_kincaid_grade: float
    long_sentences: int
    passive_voice_hits: int

    @property
    def label(self) -> str:
        score = self.flesch_reading_ease
        if score >= 80:
            return "very easy"
        if score >= 60:
            return "plain English"
        if score >= 50:
            return "fairly difficult"
        if score >= 30:
            return "difficult"
        return "very difficult"


def analyse(text: str, *, long_sentence_words: int = 25) -> ReadabilityReport:
    tokens = words(text)
    sentences = split_sentences(text) or ([text] if tokens else [])
    n_words = len(tokens)
    n_sent = max(1, len(sentences))
    if n_words == 0:
        return ReadabilityReport(0, 0, 0.0, 0.0, 0.0, 0.0, 0, 0)
    syllables = sum(count_syllables(t) for t in tokens)
    wps = n_words / n_sent
    spw = syllables / n_words
    ease = 206.835 - 1.015 * wps - 84.6 * spw
    grade = 0.39 * wps + 11.8 * spw - 15.59
    long_count = sum(1 for s in sentences if len(words(s)) > long_sentence_words)
    return ReadabilityReport(
        words=n_words,
        sentences=len(sentences),
        avg_sentence_words=round(wps, 1),
        avg_syllables_per_word=round(spw, 2),
        flesch_reading_ease=round(max(0.0, min(100.0, ease)), 1),
        flesch_kincaid_grade=round(max(0.0, grade), 1),
        long_sentences=long_count,
        passive_voice_hits=len(_PASSIVE.findall(text)),
    )
