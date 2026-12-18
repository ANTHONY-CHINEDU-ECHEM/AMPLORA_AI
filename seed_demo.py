"""Populate a data directory with realistic demo activity (offline, mock provider).

Usage: python scripts/seed_demo.py [DATA_DIR]
Then:  AMPLORA_DATA_DIR=DATA_DIR amplora serve
"""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import yaml

from amplora.config import Settings
from amplora.core.runtime import Amplora

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples"


def demo_runtime(data_dir: Path) -> Amplora:
    """Runtime backed by the scripted demo provider (realistic fixture copy)."""
    sys.path.insert(0, str(Path(__file__).parent))
    from demo_provider import DemoProvider

    settings = Settings(data_dir=data_dir, brand_file=EX / "brand.yaml", provider="mock")
    return Amplora(settings, llm=DemoProvider())


async def seed(data_dir: Path) -> None:
    amp = demo_runtime(data_dir)
    try:
        brief = yaml.safe_load((EX / "campaign_brief.yaml").read_text())
        await amp.invoke("plan_campaign", brief)
        for goal in (
            "Write a blog post about how career changers can build a data analytics portfolio",
            "Write Instagram and LinkedIn posts announcing the spring cohort",
            "Draft Google search ads for our data analytics bootcamp",
            "Score these subject lines: Spring cohort is open, 5 portfolio projects hiring managers love",
            "Publish on LinkedIn: applications for the spring cohort are now open",
        ):
            await amp.run(goal)
        await amp.invoke(
            "seo_audit_page",
            {"html": (EX / "sample_page.html").read_text(), "keyword": "data analytics bootcamp"},
        )
        await amp.invoke("analyse_campaign_performance", {"csv_path": str(EX / "sample_campaign_data.csv")})
        await amp.invoke("allocate_budget", json.loads((EX / "params" / "allocate_budget.json").read_text()))
        for channel, hours, text in (
            (
                "linkedin",
                20,
                "Applications for the spring cohort are open. Learn SQL, Python and Power BI live.",
            ),
            (
                "x",
                44,
                "Five portfolio projects hiring managers actually read. Thread coming tomorrow.",
            ),
            (
                "facebook",
                68,
                "Join our free taster evening and meet the mentors behind the bootcamp.",
            ),
        ):
            queued = await amp.invoke(
                "schedule_social_post",
                {
                    "channel": channel,
                    "text": text,
                    "publish_at": (datetime.now(UTC) + timedelta(hours=hours)).isoformat(),
                },
            )
            if queued.action_id:
                await amp.approve(queued.action_id)  # approved posts land in the schedule
        await amp.invoke(
            "send_email_campaign",
            {
                "subject": "Spring cohort: applications are open",
                "preheader": "Live, mentor-led data analytics in twelve weeks",
                "html": "<p>Applications for the spring cohort are now open.</p><p>Unsubscribe</p>",
            },
        )
        amp.memory.remember(
            "Evening webinars convert about twice as well as lunchtime ones for our audience.",
            ["webinar", "learning"],
        )
        amp.memory.remember(
            "LinkedIn conversion tag broke on 23 and 24 November; exclude those days.",
            ["analytics"],
        )
        print("Seeded:", amp.repo.stats())
    finally:
        await amp.aclose()


if __name__ == "__main__":
    asyncio.run(seed(Path(sys.argv[1] if len(sys.argv) > 1 else ".amplora_demo")))
