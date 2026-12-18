"""Long-term memory with dependency-free BM25 retrieval.

Notes (brand facts, campaign learnings, what worked last quarter) are stored in the
database and ranked with Okapi BM25 at query time. This keeps Amplora self-contained;
swap in a vector store by implementing the same ``remember``/``recall`` interface.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

from amplora.storage.repository import Repository

_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = {
    "the",
    "a",
    "an",
    "and",
    "or",
    "of",
    "to",
    "in",
    "on",
    "for",
    "is",
    "are",
    "was",
    "with",
    "that",
    "this",
    "it",
    "as",
    "at",
    "by",
    "be",
    "we",
    "our",
    "you",
    "your",
}


def stem(token: str) -> str:
    """Light suffix stripping so 'webinars' matches 'webinar' and 'running' matches 'run'."""
    for suffix, min_len in (("ies", 5), ("ing", 6), ("es", 5), ("ed", 5), ("s", 4)):
        if token.endswith(suffix) and len(token) >= min_len:
            base = token[: -len(suffix)] + ("y" if suffix == "ies" else "")
            if suffix == "ing" and len(base) > 2 and base[-1] == base[-2]:
                base = base[:-1]
            return base
    return token


def tokenize(text: str) -> list[str]:
    return [stem(t) for t in _TOKEN.findall(text.lower()) if t not in _STOP and len(t) > 1]


@dataclass(frozen=True)
class Recall:
    id: str
    text: str
    score: float
    tags: tuple[str, ...]


class BM25:
    def __init__(self, documents: list[list[str]], k1: float = 1.5, b: float = 0.75) -> None:
        self.docs = documents
        self.k1 = k1
        self.b = b
        self.n = len(documents)
        self.avgdl = (sum(len(d) for d in documents) / self.n) if self.n else 0.0
        df: Counter[str] = Counter()
        for doc in documents:
            df.update(set(doc))
        self.idf = {t: math.log(1 + (self.n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.tf = [Counter(d) for d in documents]

    def score(self, query: list[str], index: int) -> float:
        tf = self.tf[index]
        dl = len(self.docs[index]) or 1
        total = 0.0
        for term in query:
            if term not in tf:
                continue
            freq = tf[term]
            denom = freq + self.k1 * (1 - self.b + self.b * dl / (self.avgdl or 1))
            total += self.idf.get(term, 0.0) * freq * (self.k1 + 1) / denom
        return total


class MemoryStore:
    def __init__(self, repo: Repository, namespace: str = "default") -> None:
        self.repo = repo
        self.namespace = namespace

    def remember(self, text: str, tags: list[str] | None = None) -> str:
        return self.repo.add_memory(text.strip(), namespace=self.namespace, tags=tags)

    def recall(self, query: str, k: int = 5, min_score: float = 0.1) -> list[Recall]:
        rows = self.repo.list_memories(self.namespace)
        if not rows:
            return []
        index = BM25([tokenize(r["text"]) for r in rows])
        q = tokenize(query)
        scored = [
            Recall(id=r["id"], text=r["text"], score=index.score(q, i), tags=tuple(r["tags"] or ()))
            for i, r in enumerate(rows)
        ]
        hits = [s for s in scored if s.score >= min_score]
        return sorted(hits, key=lambda r: r.score, reverse=True)[:k]

    def context_block(self, query: str, k: int = 4) -> str:
        hits = self.recall(query, k=k)
        if not hits:
            return ""
        return "Relevant notes from memory:\n" + "\n".join(f"* {h.text}" for h in hits)
