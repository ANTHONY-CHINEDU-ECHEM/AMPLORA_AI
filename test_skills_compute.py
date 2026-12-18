"""Deterministic skills: numbers are checked against known values and invariants."""

from __future__ import annotations

import math
from datetime import date

import pytest

from amplora.skills._common import TabularInput, clip, normalise_hashtag, slugify
from amplora.skills.ads import (
    BudgetParams,
    ChannelAssumption,
    SearchAdDraft,
    allocate_budget_greedy,
    build_utm,
    enforce_rsa,
)
from amplora.skills.analytics import (
    FunnelStage,
    Journey,
    analyse_funnel,
    forecast,
    markov_attribution,
    performance_report,
    rule_based_attribution,
)
from amplora.skills.audience import rfm_segment
from amplora.skills.community import Mention, analyse_mentions, label, sentiment
from amplora.skills.cro import audit_landing_page_html
from amplora.skills.email import score_subject
from amplora.skills.experiments import (
    AbTestParams,
    SampleSizeParams,
    Variant,
    evaluate_test,
    sample_size,
    srm_check,
)
from amplora.skills.research import analyse_page
from amplora.skills.seo import audit_html, build_schema, cluster_keywords
from amplora.skills.social import CalendarParams, build_calendar, to_ics


# ----------------------------------------------------------------------------- helpers
def test_clip_never_breaks_words() -> None:
    assert clip("The quick brown fox jumps", 12) == "The quick"
    assert clip("short", 30) == "short"
    assert len(clip("x" * 50, 10)) == 10


def test_slug_and_hashtag() -> None:
    assert slugify("Spring Sale: 20% Off!") == "spring-sale-20-off"
    assert normalise_hashtag("data analytics") == "#DataAnalytics"
    assert normalise_hashtag("#") == ""


def test_tabular_input_requires_a_source() -> None:
    with pytest.raises(ValueError):
        TabularInput()
    assert TabularInput(csv_text="a,b\n1,2\n").records() == [{"a": "1", "b": "2"}]


# ----------------------------------------------------------------------------- experiments
def test_sample_size_matches_textbook_value() -> None:
    result = sample_size(SampleSizeParams(baseline_rate=0.10, minimum_detectable_effect=0.02, relative=False))
    assert result["per_variant"] == 3841  # classic two-proportion result for 10% -> 12%


def test_sample_size_duration() -> None:
    result = sample_size(SampleSizeParams(baseline_rate=0.05, minimum_detectable_effect=0.10, daily_visitors=2000))
    assert result["recommended_days"] % 7 == 0
    assert result["recommended_days"] >= 14


def test_ab_test_detects_winner() -> None:
    params = AbTestParams(
        control=Variant(name="A", visitors=10000, conversions=420),
        treatments=[Variant(name="B", visitors=10050, conversions=495)],
    )
    result = evaluate_test(params)
    r = result["results"][0]
    assert r["significant"] is True
    assert r["p_value"] == pytest.approx(0.0139, abs=0.001)
    assert r["ci_absolute"][0] > 0
    assert r["probability_to_beat_control"] > 0.98
    assert result["verdict"].startswith("B beats A")


def test_ab_test_bonferroni_and_no_difference() -> None:
    params = AbTestParams(
        control=Variant(name="A", visitors=5000, conversions=250),
        treatments=[
            Variant(name="B", visitors=5000, conversions=255),
            Variant(name="C", visitors=5000, conversions=248),
        ],
    )
    result = evaluate_test(params)
    assert result["adjusted_alpha"] == pytest.approx(0.025)
    assert "No statistically significant" in result["verdict"]


def test_srm_flags_broken_split() -> None:
    assert srm_check(
        [
            Variant(name="A", visitors=10000, conversions=1),
            Variant(name="B", visitors=11000, conversions=1),
        ]
    )["mismatch"]
    assert not srm_check(
        [
            Variant(name="A", visitors=10000, conversions=1),
            Variant(name="B", visitors=10040, conversions=1),
        ]
    )["mismatch"]


def test_variant_validation() -> None:
    with pytest.raises(ValueError):
        Variant(name="A", visitors=10, conversions=11)


# ----------------------------------------------------------------------------- budget
def test_budget_allocation_respects_constraints_and_sums() -> None:
    params = BudgetParams(
        total_budget=10000,
        channels=[
            ChannelAssumption(channel="Search", cpa=40, saturation_spend=5000),
            ChannelAssumption(channel="Meta", cpa=55, saturation_spend=4000),
            ChannelAssumption(channel="LinkedIn", cpa=120, saturation_spend=3000, min_spend=1000),
            ChannelAssumption(channel="TikTok", cpa=60, saturation_spend=2000, max_spend=800),
        ],
    )
    result = allocate_budget_greedy(params)
    spend = {r["channel"]: r["spend"] for r in result["allocation"]}
    assert sum(spend.values()) == pytest.approx(10000, abs=0.5)
    assert spend["LinkedIn"] >= 1000 - 1e-6
    assert spend["TikTok"] <= 800 + 1e-6
    assert spend["Search"] > spend["Meta"]
    # optimality: marginal CPAs of unconstrained channels should be roughly equal
    marg = {r["channel"]: r["marginal_cpa"] for r in result["allocation"]}
    assert marg["Search"] == pytest.approx(marg["Meta"], rel=0.05)


def test_budget_infeasible_minimums_rejected() -> None:
    with pytest.raises(ValueError, match="exceed"):
        BudgetParams(
            total_budget=100,
            channels=[ChannelAssumption(channel="A", cpa=1, saturation_spend=10, min_spend=200)],
        )


def test_utm_builder_preserves_query_and_normalises() -> None:
    url = build_utm(
        "https://x.com/p?ref=1",
        source="LinkedIn",
        medium="Paid Social",
        campaign="Spring Launch",
        content="Video A",
    )
    assert "ref=1" in url
    assert "utm_source=linkedin" in url
    assert "utm_medium=paid_social" in url
    assert "utm_campaign=spring_launch" in url
    assert "utm_content=video_a" in url


def test_rsa_limits_and_dedup() -> None:
    draft = SearchAdDraft(
        headlines=["Data Analytics Bootcamp"] * 2
        + [f"Headline number {i} that is much too long to fit" for i in range(10)],
        descriptions=["d" * 120, "Second description"],
        keywords_exact=["data course"],
        keywords_phrase=["learn data"],
        negative_keywords=["free"],
        sitelinks=["A very long sitelink title text"],
        callouts=["Live"],
    )
    out = enforce_rsa(draft)
    assert all(h["chars"] <= 30 for h in out["headlines"])
    assert all(d["chars"] <= 90 for d in out["descriptions"])
    assert len({h["text"] for h in out["headlines"]}) == len(out["headlines"])
    assert out["keywords"]["exact"] == ["[data course]"]
    assert out["keywords"]["phrase"] == ['"learn data"']


# ----------------------------------------------------------------------------- analytics
def test_performance_report_on_sample(sample_csv) -> None:  # type: ignore[no-untyped-def]
    report = performance_report(TabularInput(csv_path=str(sample_csv)).records())
    o = report["overall"]
    assert report["rows"] == 140
    assert o["cpa"] == pytest.approx(o["spend"] / o["conversions"], rel=1e-3)
    assert o["roas"] == pytest.approx(o["revenue"] / o["spend"], abs=0.01)
    channels = {c["channel"] for c in report["by_channel"]}
    assert channels == {"Google Search", "Meta", "LinkedIn", "Email", "TikTok"}
    assert sum(c["spend_share"] for c in report["by_channel"]) == pytest.approx(1.0, abs=0.01)
    kinds = {(a["channel"], a["metric"], a["direction"]) for a in report["anomalies"]}
    assert ("Meta", "spend", "spike") in kinds
    assert ("LinkedIn", "conversions", "drop") in kinds
    assert any("LinkedIn" in i for i in report["insights"])


def test_performance_report_handles_alias_columns() -> None:
    rows = [
        {
            "Source": "Ads",
            "Cost": "£1,000",
            "Impr.": "10000",
            "Clicks": "200",
            "Leads": "20",
            "Sales": "3000",
        }
    ]
    o = performance_report(rows)["overall"]
    assert o["spend"] == 1000 and o["conversions"] == 20 and o["cpa"] == 50 and o["ctr"] == 0.02


def test_rule_based_attribution_conserves_value() -> None:
    journeys = [
        Journey(path=["A", "B", "C"], value=100),
        Journey(path=["B"], value=50),
        Journey(path=["A"], converted=False),
    ]
    models = rule_based_attribution(journeys)
    for name, credit in models.items():
        assert sum(credit.values()) == pytest.approx(150), name
    assert models["first_touch"]["A"] == 100
    assert models["position_based"]["B"] == pytest.approx(20 + 50)


def test_markov_attribution() -> None:
    journeys = [
        Journey(path=["Search", "Email"], value=100),
        Journey(path=["Social"], converted=False),
        Journey(path=["Social", "Search"], value=100),
        Journey(path=["Search"], converted=False),
    ]
    result = markov_attribution(journeys)
    assert 0 < result["base_conversion_probability"] <= 1
    assert sum(result["credit"].values()) == pytest.approx(200)
    assert result["removal_effects"]["Search"] == pytest.approx(1.0)


def test_funnel() -> None:
    result = analyse_funnel(
        [
            FunnelStage(name="Visit", count=10000),
            FunnelStage(name="Lead", count=500),
            FunnelStage(name="Sale", count=100),
        ],
        value=200,
    )
    assert result["overall_conversion"] == 0.01
    assert result["biggest_leak"]["from"] == "Visit"
    assert result["value_of_10pct_lift_at_leak"] == 2000


def test_forecast_recovers_linear_trend() -> None:
    values = [10 + 2 * i for i in range(20)]
    result = forecast(values, horizon=3)
    assert result["slope_per_period"] == pytest.approx(2.0)
    assert result["r_squared"] == pytest.approx(1.0)
    assert result["forecast"][0]["forecast"] == pytest.approx(50.0)


def test_forecast_with_seasonality() -> None:
    weekly = [5, 5, 5, 5, 5, 1, 1]
    values = [v + i * 0.1 for i, v in enumerate(weekly * 4)]
    result = forecast(values, horizon=7, season_length=7)
    assert "seasonality" in result["method"]
    points = [p["forecast"] for p in result["forecast"]]
    assert points[5] < points[0]
    assert all(p["lower"] <= p["forecast"] <= p["upper"] for p in result["forecast"])


# ----------------------------------------------------------------------------- audience
def test_rfm_segments() -> None:
    rows = []
    for i in range(50):
        rows.append(
            {
                "customer_id": f"c{i}",
                "order_date": f"2026-11-{(i % 28) + 1:02d}",
                "amount": str(10 + i),
            }
        )
        if i % 5 == 0:
            rows.append({"customer_id": f"c{i}", "order_date": "2026-11-30", "amount": "100"})
    rows.append({"customer_id": "", "order_date": "x", "amount": "1"})
    result = rfm_segment(
        rows,
        customer="customer_id",
        date_field="order_date",
        value_field="amount",
        as_of=date(2026, 12, 1),
    )
    assert result["customers"] == 50
    assert result["skipped_rows"] == 1
    assert sum(s["customers"] for s in result["segments"]) == 50
    assert all(s["recommended_action"] for s in result["segments"])


# ----------------------------------------------------------------------------- SEO
def test_seo_audit_on_sample_page(sample_html: str) -> None:
    audit = audit_html(sample_html, url="https://kestrel.example/analytics", keyword="data analytics bootcamp")
    checks = {c.id: c.status for c in audit.checks}
    assert checks["title"] == "pass"
    assert checks["viewport"] == "fail"
    assert checks["img_alt"] == "fail"
    assert checks["heading_hierarchy"] == "fail"  # h1 -> h3
    assert checks["anchor_text"] == "fail"
    assert checks["canonical"] == "pass"
    assert 0 < audit.score < 80
    assert audit.grade in {"C", "D", "F"}


DESCRIPTION = (
    "Payroll software built for UK charities: accurate pay runs, gift aid friendly reporting and expert "
    "support. Book a demo today."
)


def test_seo_audit_good_page_scores_high() -> None:
    body = " ".join(["Payroll software helps charities pay staff accurately every month."] * 50)
    html = f"""<html lang="en"><head><title>Payroll software for UK charities | Example</title>
    <meta name="description" content="{DESCRIPTION}">
    <meta name="viewport" content="width=device-width"><link rel="canonical" href="https://ex.com/payroll-software">
    <meta property="og:title" content="x"><meta property="og:description" content="x">
    <meta property="og:image" content="x">
    <script type="application/ld+json">{{}}</script></head><body><h1>Payroll software for charities</h1><p>{body}</p>
    <a href="/pricing">Pricing</a><a href="/demo">Book a demo</a><img src="a.png" alt="dashboard"></body></html>"""
    audit = audit_html(html, url="https://ex.com/payroll-software", keyword="payroll software")
    assert audit.score >= 85, [c for c in audit.checks if c.status != "pass"]


def test_keyword_clustering() -> None:
    clusters = cluster_keywords(
        [
            "payroll software",
            "payroll software for charities",
            "best payroll software",
            "charity accounting",
            "accounting for charities",
            "hr software",
        ]
    )
    sizes = sorted((c["size"] for c in clusters), reverse=True)
    assert sum(sizes) == 6
    assert sizes[0] >= 3


def test_schema_builders() -> None:
    faq = build_schema("FAQPage", {"faqs": [{"q": "Is it live?", "a": "Yes."}]})
    assert faq["mainEntity"][0]["acceptedAnswer"]["text"] == "Yes."
    product = build_schema("Product", {"name": "Bootcamp", "price": 2950, "brand": "Kestrel"})
    assert product["offers"]["priceCurrency"] == "GBP"
    assert product["brand"]["name"] == "Kestrel"


# ----------------------------------------------------------------------------- social / email / research / cro
def test_calendar_is_deterministic_and_aligned() -> None:
    params = CalendarParams(
        topic="Launch",
        start_date=date(2027, 1, 6),
        weeks=2,
        platforms=["linkedin", "x"],
        posts_per_week={"x": 2},
        pillars=["A", "B"],
    )
    entries = build_calendar(params)
    assert len(entries) == 2 * (3 + 2)
    assert min(e.date for e in entries) >= date(2027, 1, 4)  # aligned to Monday
    assert [e.pillar for e in entries[:4]] == ["A", "B", "A", "B"]
    assert build_calendar(params) == entries
    ics = to_ics(entries, "Test")
    assert ics.count("BEGIN:VEVENT") == len(entries)
    assert ics.startswith("BEGIN:VCALENDAR") and "\r\n" in ics


def test_subject_scoring_ranks_sensibly() -> None:
    good = score_subject("5 portfolio projects hiring managers love")
    spammy = score_subject("FREE!!! ACT NOW, CLICK HERE")
    deceptive = score_subject("RE: your invoice")
    assert good.score > spammy.score
    assert deceptive.score < good.score
    assert any("Spam" in f for f in spammy.flags)


def test_sentiment_lexicon() -> None:
    assert label(sentiment("I love it, really great support")) == "positive"
    assert label(sentiment("terrible, slow and buggy")) == "negative"
    assert label(sentiment("it is not good")) == "negative"
    result = analyse_mentions(
        [
            Mention(text="love the mentors"),
            Mention(text="slow refund, very disappointed"),
            Mention(text="ok"),
        ]
    )
    assert result["distribution"] == {"positive": 1, "neutral": 1, "negative": 1}
    assert math.isclose(result["net_sentiment"], 0.0)


def test_competitor_page_facts(sample_html: str) -> None:
    facts = analyse_page(
        sample_html.replace(
            "</body>",
            "<p>From £2,950 per course</p><script src='https://www.googletagmanager.com/gtm.js'></script></body>",
        )
    )
    assert "Apply now" in facts["calls_to_action"]
    assert facts["prices_mentioned"] == ["£2,950"]
    assert "Google Tag Manager" in facts["technology"]
    assert facts["forms"] == 1


def test_landing_page_audit(sample_html: str) -> None:
    result = audit_landing_page_html(sample_html)
    checks = {c["id"]: c["status"] for c in result["checks"]}
    assert checks["cta_present"] == "pass"
    assert checks["mobile"] == "fail"
    assert 0 < result["score"] < 100
    assert result["priorities"]
