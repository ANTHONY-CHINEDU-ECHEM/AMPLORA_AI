"""Generate deterministic sample datasets used by examples, tests and the dashboard demo.

Usage: python scripts/generate_sample_data.py
"""

from __future__ import annotations

import csv
import random
import shutil
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
STATIC = ROOT / "src" / "amplora" / "web" / "static"

CHANNELS = {
    # channel: (campaign, daily impressions, ctr, cpc, cvr, aov)
    "Google Search": ("Search: Core", 9000, 0.052, 1.35, 0.061, 118.0),
    "Meta": ("Prospecting: Lookalike", 42000, 0.011, 0.62, 0.024, 86.0),
    "LinkedIn": ("ABM: HR leaders", 12000, 0.0065, 4.10, 0.038, 240.0),
    "Email": ("Newsletter", 15000, 0.031, 0.0, 0.052, 95.0),
    "TikTok": ("Awareness: Creators", 60000, 0.008, 0.28, 0.009, 64.0),
}


def campaign_rows(days: int = 28, start: date = date(2026, 11, 2), seed: int = 42) -> list[dict]:
    rng = random.Random(seed)
    rows = []
    for d in range(days):
        day = start + timedelta(days=d)
        weekend = day.weekday() >= 5
        for channel, (campaign, imp, ctr, cpc, cvr, aov) in CHANNELS.items():
            impressions = int(imp * rng.uniform(0.85, 1.15) * (0.78 if weekend else 1.0))
            clicks = int(impressions * ctr * rng.uniform(0.88, 1.12))
            spend = round(clicks * cpc * rng.uniform(0.92, 1.08), 2)
            conversions = round(clicks * cvr * rng.uniform(0.8, 1.2))
            if channel == "Meta" and d == 18:
                spend = round(spend * 3.4, 2)  # runaway bid: a spend spike anomaly
            if channel == "LinkedIn" and d in (21, 22):
                conversions = 0  # broken conversion tag
            revenue = round(conversions * aov * rng.uniform(0.9, 1.1), 2)
            rows.append(
                {
                    "date": day.isoformat(),
                    "channel": channel,
                    "campaign": campaign,
                    "impressions": impressions,
                    "clicks": clicks,
                    "spend": spend,
                    "conversions": conversions,
                    "revenue": revenue,
                }
            )
    return rows


def order_rows(customers: int = 400, seed: int = 7, as_of: date = date(2026, 12, 1)) -> list[dict]:
    rng = random.Random(seed)
    rows = []
    for c in range(1, customers + 1):
        orders = max(1, int(rng.expovariate(1 / 3)))
        loyalty = rng.random()
        for _ in range(orders):
            days_ago = int(rng.uniform(1, 60) if loyalty > 0.5 else rng.uniform(30, 420))
            rows.append(
                {
                    "customer_id": f"C{c:04d}",
                    "order_date": (as_of - timedelta(days=days_ago)).isoformat(),
                    "amount": round(rng.uniform(15, 180) * (1.6 if loyalty > 0.85 else 1.0), 2),
                }
            )
    return rows


def write(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {path.relative_to(ROOT)} ({len(rows)} rows)")


if __name__ == "__main__":
    write(EXAMPLES / "sample_campaign_data.csv", campaign_rows())
    write(EXAMPLES / "sample_orders.csv", order_rows())
    shutil.copyfile(EXAMPLES / "sample_campaign_data.csv", STATIC / "sample_campaign_data.csv")
    print("copied sample campaign data into the dashboard static folder")
