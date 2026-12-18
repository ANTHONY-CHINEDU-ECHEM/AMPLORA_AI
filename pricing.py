"""Optional cost estimation.

Vendor prices change often, so Amplora ships **no hard-coded prices**. Point
``AMPLORA_PRICING_FILE`` at a YAML file such as::

    # USD per one million tokens
    openai:gpt-6.2-sol: {input: 1.25, output: 10.0}
    anthropic:claude-sonnet-5-5: {input: 3.0, output: 15.0}

and every run reports an estimated cost. Without a file, costs are reported as ``None``.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel

from amplora.llm.base import Usage


class Price(BaseModel):
    input: float
    output: float


class PriceBook:
    def __init__(self, prices: dict[str, Price] | None = None) -> None:
        self.prices = prices or {}

    @classmethod
    def from_file(cls, path: Path | None) -> PriceBook:
        if path is None or not path.exists():
            return cls()
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return cls({key: Price.model_validate(value) for key, value in raw.items()})

    def estimate(self, provider: str, model: str, usage: Usage) -> float | None:
        if provider == "mock":
            return 0.0
        price = self.prices.get(f"{provider}:{model}")
        if price is None:
            return None
        cost = usage.input_tokens * price.input + usage.output_tokens * price.output
        return round(cost / 1_000_000, 6)
