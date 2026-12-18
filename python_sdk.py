"""Use Amplora as a Python library.

Run with:  python examples/python_sdk.py
Works offline with the default mock provider; set AMPLORA_PROVIDER for a real model.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from amplora import Amplora
from amplora.config import get_settings

HERE = Path(__file__).parent


async def main() -> None:
    settings = get_settings().model_copy(update={"brand_file": HERE / "brand.yaml"})
    amp = Amplora.from_settings(settings)
    try:
        # 1. Direct, deterministic skill: optimise a media budget.
        budget = await amp.invoke(
            "allocate_budget", json.loads((HERE / "params" / "allocate_budget.json").read_text())
        )
        for row in budget.data["allocation"]:
            print(f"{row['channel']:<15} £{row['spend']:>9,.2f}  {row['share_pct']:>5}%")

        # 2. Statistics: is the pricing test a winner?
        test = await amp.invoke("ab_test_significance", json.loads((HERE / "params" / "ab_test.json").read_text()))
        print("\n" + test.data["verdict"])

        # 3. Autonomous run: the agent picks skills itself.
        run = await amp.run("Write three LinkedIn posts announcing our spring analytics cohort")
        print(f"\nAgent used: {[s.tool for s in run.steps]}\n{run.final_answer}")
    finally:
        await amp.aclose()


if __name__ == "__main__":
    asyncio.run(main())
