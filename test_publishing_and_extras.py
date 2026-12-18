"""Publishing skills, Markdown conversion, exports and remaining skill paths."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from amplora.core.runtime import Amplora
from amplora.logging import JsonFormatter, configure_logging, get_logger
from amplora.skills.publishing import markdown_to_html

ORDERS = Path(__file__).resolve().parents[1] / "examples" / "sample_orders.csv"


@pytest.fixture
async def live_amp(amp_factory: Callable[..., Amplora]) -> Amplora:
    return amp_factory(auto_approve=True)


def test_markdown_to_html_subset() -> None:
    html = markdown_to_html(
        "# Title\n\nSome **bold** and *italic* with [a link](https://x.example).\n\n"
        "* one\n* two\n\n1. first\n2. second\n\n<script>alert(1)</script>"
    )
    assert "<h1>Title</h1>" in html
    assert "<strong>bold</strong>" in html and "<em>italic</em>" in html
    assert '<a href="https://x.example">a link</a>' in html
    assert html.count("<li>") == 4 and "<ul>" in html and "<ol>" in html
    assert "<script>" not in html and "&lt;script&gt;" in html


async def test_publish_blog_post_dry_run(live_amp: Amplora) -> None:
    result = await live_amp.invoke(
        "publish_blog_post", {"title": "Hello", "body_markdown": "# Hello\n\n" + "Plain helpful words. " * 5}
    )
    assert result.ok, result.error
    request = result.data["requests"][0]
    assert request["url"].endswith("/wp-json/wp/v2/posts")
    assert request["body"]["status"] == "draft"
    assert request["body"]["slug"] == "hello"


async def test_send_email_campaign_requires_unsubscribe(live_amp: Amplora) -> None:
    blocked = await live_amp.invoke(
        "send_email_campaign", {"subject": "Hi there", "html": "<p>Buy our course now please</p>"}
    )
    assert not blocked.ok and "unsubscribe" in (blocked.error or "").lower()
    ok = await live_amp.invoke(
        "send_email_campaign", {"subject": "Hi there", "html": "<p>Spring cohort open.</p><a>Unsubscribe</a>"}
    )
    assert ok.ok and ok.data["status"] == "dry_run"


async def test_publish_rejects_over_limit(live_amp: Amplora) -> None:
    result = await live_amp.invoke("publish_social_post", {"channel": "x", "text": "x" * 300})
    assert not result.ok and "allows 280" in (result.error or "")


async def test_notify_and_remember(live_amp: Amplora) -> None:
    assert (await live_amp.invoke("notify_team", {"message": "Report ready"})).data["status"] == "dry_run"
    saved = await live_amp.invoke("remember_insight", {"note": "Tuesday sends beat Friday sends", "tags": ["email"]})
    assert saved.data["saved"]
    assert live_amp.memory.recall("friday sends")


async def test_calendar_with_copy_and_ics_export(amp: Amplora) -> None:
    calendar = await amp.invoke(
        "build_content_calendar", {"topic": "Spring cohort", "weeks": 1, "platforms": ["x"], "generate_copy": True}
    )
    assert calendar.ok and calendar.data["total_posts"] == 5
    export = await amp.invoke("export_calendar_ics", {"entries": calendar.data["entries"]})
    assert export.ok
    with open(export.data["path"], encoding="utf-8") as fh:
        assert fh.read().count("VEVENT") == 10


async def test_competitor_page_with_positioning(amp: Amplora, sample_html: str) -> None:
    result = await amp.invoke("analyse_competitor_page", {"html": sample_html, "summarise": True})
    assert result.ok and "positioning" in result.data
    assert (await amp.invoke("analyse_competitor_page", {})).ok is False


async def test_keyword_tools_and_schema(amp: Amplora) -> None:
    clusters = await amp.invoke(
        "seo_cluster_keywords", {"keywords": ["crm software", "best crm software", "email tool"]}
    )
    assert clusters.ok and clusters.data["clusters"]
    schema = await amp.invoke(
        "seo_schema_markup", {"type": "LocalBusiness", "data": {"name": "Cafe", "address": {"streetAddress": "1 St"}}}
    )
    assert '"@type": "LocalBusiness"' in schema.data["html"]
    org = await amp.invoke(
        "seo_schema_markup", {"type": "BreadcrumbList", "data": {"items": [{"name": "Home", "url": "https://x"}]}}
    )
    assert org.data["json_ld"]["itemListElement"][0]["position"] == 1


async def test_seo_audit_and_landing_page_from_html(amp: Amplora, sample_html: str) -> None:
    seo = await amp.invoke("seo_audit_page", {"html": sample_html, "keyword": "data analytics"})
    cro = await amp.invoke("audit_landing_page", {"html": sample_html})
    assert seo.ok and seo.artifact_id and cro.ok and cro.artifact_id


async def test_rfm_and_sentiment_skills(amp: Amplora) -> None:
    orders = ORDERS
    rfm = await amp.invoke("segment_customers_rfm", {"csv_path": str(orders), "as_of": "2026-12-01"})
    assert rfm.ok and rfm.data["customers"] == 400
    sentiment = await amp.invoke("analyse_sentiment", {"mentions": [{"text": "great"}, {"text": "awful"}]})
    assert sentiment.data["distribution"]["negative"] == 1


async def test_performance_analysis_with_narrative(amp: Amplora, sample_csv: Path) -> None:
    result = await amp.invoke("analyse_campaign_performance", {"csv_path": str(sample_csv), "narrative": True})
    assert result.ok and result.data["narrative"]


def test_json_log_formatter() -> None:
    import logging

    record = logging.makeLogRecord({"name": "amplora.test", "msg": "hello %s", "args": ("world",), "levelname": "INFO"})
    record.provider = "mock"
    line = JsonFormatter().format(record)
    assert '"message": "hello world"' in line and '"provider": "mock"' in line
    configure_logging("INFO", json_logs=True)
    assert get_logger("x").name == "amplora.x"
