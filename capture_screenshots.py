"""Capture dashboard screenshots for the README with Playwright.

Usage:
    python scripts/seed_demo.py .amplora_demo
    AMPLORA_DATA_DIR=.amplora_demo AMPLORA_BRAND_FILE=examples/brand.yaml amplora serve --port 8765
    python scripts/capture_screenshots.py http://127.0.0.1:8765
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "assets"
CHROME = os.environ.get("CHROME_PATH", "/usr/bin/google-chrome")


def shot(page: Page, name: str, *, full: bool = False, clip_height: int | None = None) -> None:
    path = OUT / f"{name}.png"
    if clip_height:
        page.screenshot(path=str(path), clip={"x": 0, "y": 0, "width": 1440, "height": clip_height})
    else:
        page.screenshot(path=str(path), full_page=full)
    print("saved", path.relative_to(ROOT))


def main(base: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME if Path(CHROME).exists() else None)
        page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=2)

        page.goto(f"{base}/#/overview")
        page.wait_for_selector(".stat")
        shot(page, "dashboard_overview")

        page.goto(f"{base}/#/agent")
        page.wait_for_selector("#goal")
        page.fill(
            "#goal",
            "Plan a six week launch campaign for our data analytics bootcamp with a budget split",
        )
        page.click("#go")
        page.wait_for_selector("#answer .card", timeout=60000)
        page.wait_for_timeout(400)
        shot(page, "dashboard_agent", full=True)

        page.goto(f"{base}/#/campaigns")
        page.wait_for_selector("[data-c]")
        page.locator("[data-c]").last.click()  # the seeded Spring Cohort Launch
        page.wait_for_selector("#plan .card")
        page.wait_for_timeout(300)
        page.evaluate("document.querySelector('#plan').scrollIntoView()")
        page.wait_for_timeout(200)
        page.screenshot(path=str(OUT / "dashboard_campaign.png"), full_page=False)
        print("saved docs/assets/dashboard_campaign.png")

        page.goto(f"{base}/#/analytics")
        page.wait_for_selector("#sample")
        page.click("#sample")
        page.wait_for_selector("#report .stat")
        page.wait_for_timeout(300)
        shot(page, "dashboard_analytics", clip_height=1250)

        page.goto(f"{base}/#/studio")
        page.wait_for_selector("[data-skill]")
        page.click("[data-skill='seo_audit_page']")
        html = (ROOT / "examples" / "sample_page.html").read_text(encoding="utf-8")
        page.fill("#f-html", html)
        page.fill("#f-keyword", "data analytics bootcamp")
        page.fill("#f-url", "")
        page.click("#run-skill")
        page.wait_for_selector("#skill-out .card")
        page.wait_for_timeout(300)
        page.locator("#skill-out .card").screenshot(path=str(OUT / "dashboard_studio.png"))
        print("saved docs/assets/dashboard_studio.png")

        page.goto(f"{base}/#/approvals")
        page.wait_for_selector(".post-card, .empty")
        shot(page, "dashboard_approvals")
        browser.close()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765")
