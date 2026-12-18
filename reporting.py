"""Reporting: polished HTML and Markdown performance reports."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape
from pydantic import Field

from amplora.core.context import AgentContext
from amplora.core.tools import skill
from amplora.skills._common import TabularInput
from amplora.skills.analytics import performance_report

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
_env = Environment(
    loader=FileSystemLoader(TEMPLATES),
    autoescape=select_autoescape(["html", "j2"]),
    trim_blocks=True,
)


def _fmt_money(value: float | None, currency: str) -> str:
    if value is None:
        return "n/a"
    symbol = {"GBP": "£", "USD": "$", "EUR": "€"}.get(currency, "")
    return f"{symbol}{value:,.2f}" if symbol else f"{value:,.2f} {currency}"


def _fmt_pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 100:.2f}%"


def bar_chart_svg(
    rows: list[dict[str, Any]],
    key: str,
    label_key: str = "channel",
    width: int = 640,
    bar_h: int = 26,
) -> str:
    """Minimal, accessible horizontal bar chart as inline SVG (no JavaScript)."""
    data = [(str(r[label_key]), float(r.get(key) or 0)) for r in rows][:10]
    if not data:
        return ""
    peak = max(v for _, v in data) or 1.0
    gap, left = 10, 150
    height = len(data) * (bar_h + gap) + gap
    parts = [
        f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" '
        f'aria-label="{key} by {label_key}" xmlns="http://www.w3.org/2000/svg">'
    ]
    for i, (name, value) in enumerate(data):
        y = gap + i * (bar_h + gap)
        w = (width - left - 90) * value / peak
        parts.append(
            f'<text x="{left - 10}" y="{y + bar_h * 0.68:.1f}" text-anchor="end" font-size="13" '
            f'fill="#3f3f46">{name[:20]}</text>'
            f'<rect x="{left}" y="{y}" width="{max(w, 1):.1f}" height="{bar_h}" rx="4" fill="#18181b"/>'
            f'<text x="{left + w + 8:.1f}" y="{y + bar_h * 0.68:.1f}" font-size="13" '
            f'fill="#3f3f46">{value:,.0f}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def render_report(
    report: dict[str, Any], *, title: str, currency: str, brand: str, narrative: str | None
) -> tuple[str, str]:
    template = _env.get_template("report.html.j2")
    html = template.render(
        title=title,
        brand=brand,
        generated=datetime.now(UTC).strftime("%d %B %Y, %H:%M UTC"),
        r=report,
        narrative=narrative,
        money=lambda v: _fmt_money(v, currency),
        pct=_fmt_pct,
        spend_chart=bar_chart_svg(report["by_channel"], "spend"),
        conv_chart=bar_chart_svg(report["by_channel"], "conversions"),
    )
    o = report["overall"]
    lines = [
        f"# {title}",
        "",
        f"*{brand}, generated {datetime.now(UTC):%d %B %Y}*",
        "",
        "## Headline KPIs",
        "",
        "| Spend | Conversions | CPA | ROAS | CTR | CVR |",
        "|---|---|---|---|---|---|",
        f"| {_fmt_money(o['spend'], currency)} | {o['conversions']:,.0f} | {_fmt_money(o['cpa'], currency)} "
        f"| {o['roas'] or 'n/a'} | {_fmt_pct(o['ctr'])} | {_fmt_pct(o['cvr'])} |",
        "",
    ]
    if narrative:
        lines += ["## Executive summary", "", narrative, ""]
    lines += ["## Insights", ""] + [f"* {i}" for i in report["insights"]] + [""]
    lines += [
        "## By channel",
        "",
        "| Channel | Spend | Conv. | CPA | ROAS |",
        "|---|---|---|---|---|",
    ]
    for c in report["by_channel"]:
        lines.append(
            f"| {c['channel']} | {_fmt_money(c['spend'], currency)} | {c['conversions']:,.0f} | "
            f"{_fmt_money(c['cpa'], currency)} | {c['roas'] or 'n/a'} |"
        )
    return html, "\n".join(lines) + "\n"


class ReportParams(TabularInput):
    title: str = "Marketing performance report"
    currency: str = Field(default="GBP", min_length=3, max_length=3)
    narrative: bool = True


@skill(
    "generate_performance_report",
    category="reporting",
    description=(
        "Generate a stakeholder-ready marketing performance report (HTML and Markdown) with "
        "KPI tiles, channel charts, insights, anomalies and an executive summary."
    ),
)
async def generate_performance_report(ctx: AgentContext, params: ReportParams) -> dict[str, Any]:
    report = performance_report(params.records())
    narrative = None
    if params.narrative:
        narrative = await ctx.write(
            "Write a concise executive summary (4 to 6 sentences) of this marketing "
            "performance. Use only these figures and do not invent any others.\n"
            f"Overall: {report['overall']}\nChannels: {report['by_channel'][:6]}\n"
            f"Insights: {report['insights']}\nAnomalies: {report['anomalies'][:5]}",
            role="head of marketing analytics",
        )
    html, markdown = render_report(
        report,
        title=params.title,
        currency=params.currency,
        brand=ctx.brand.name,
        narrative=narrative,
    )
    ctx.settings.export_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    html_path = ctx.settings.export_dir / f"report_{stamp}.html"
    md_path = ctx.settings.export_dir / f"report_{stamp}.md"
    html_path.write_text(html, encoding="utf-8")
    md_path.write_text(markdown, encoding="utf-8")
    data = {
        "title": params.title,
        "html_path": str(html_path),
        "markdown_path": str(md_path),
        "overall": report["overall"],
        "insights": report["insights"],
        "narrative": narrative,
        "markdown": markdown,
    }
    data["_artifact_id"] = ctx.save("report", params.title, {**data, "html": html})
    return data
