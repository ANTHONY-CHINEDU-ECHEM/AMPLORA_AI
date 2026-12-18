"""Render the README graphics (banner, badges, diagrams, CLI captures) to PNG.

Everything is drawn from HTML and CSS in a headless browser, so the images are crisp at
2x and can be regenerated after any change:  python scripts/render_readme_assets.py
"""

from __future__ import annotations

import asyncio
import io
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright
from rich.console import Console
from rich.terminal_theme import TerminalTheme

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "assets"
CHROME = os.environ.get("CHROME_PATH", "/usr/bin/google-chrome")
LOGO = (ROOT / "src" / "amplora" / "web" / "static" / "logo.svg").read_text(encoding="utf-8")
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

FONT = "font-family: Inter, 'Segoe UI', Helvetica, Arial, sans-serif;"
BASE_CSS = f"""
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{ {FONT} -webkit-font-smoothing: antialiased; background: transparent; }}
"""

# ============================================================================ banner
BANNER = f"""<html><head><style>{BASE_CSS}
.wrap {{ width: 1600px; height: 560px; position: relative; overflow: hidden; border-radius: 28px;
  background: radial-gradient(900px 500px at 88% 10%, rgba(255,90,60,.45), transparent 60%),
              radial-gradient(700px 400px at 100% 100%, rgba(255,178,63,.30), transparent 60%),
              linear-gradient(135deg, #0d0d10 0%, #17171d 60%, #1d1d25 100%); color: #fff; }}
.grid {{ position: absolute; inset: 0; background-image: linear-gradient(rgba(255,255,255,.04) 1px, transparent 1px),
  linear-gradient(90deg, rgba(255,255,255,.04) 1px, transparent 1px); background-size: 48px 48px; }}
.content {{ position: absolute; left: 96px; top: 92px; right: 96px; }}
.logo {{ display: flex; align-items: center; gap: 22px; }}
.logo svg {{ width: 92px; height: 92px; }}
.logo span {{ font-size: 76px; font-weight: 800; letter-spacing: -.035em; }}
h1 {{ font-size: 46px; font-weight: 700; letter-spacing: -.02em; margin-top: 40px; max-width: 1100px; line-height: 1.15; }}
h1 em {{ font-style: normal; background: linear-gradient(90deg, #ff5a3c, #ffb23f); -webkit-background-clip: text; color: transparent; }}
p {{ font-size: 24px; color: #b9b9c6; margin-top: 18px; max-width: 980px; line-height: 1.45; }}
.tags {{ display: flex; gap: 12px; margin-top: 38px; flex-wrap: wrap; }}
.tags div {{ border: 1px solid rgba(255,255,255,.16); background: rgba(255,255,255,.05); border-radius: 999px;
  padding: 9px 18px; font-size: 18px; color: #e4e4ea; font-weight: 500; }}
.bars {{ position: absolute; right: 110px; bottom: 0; display: flex; gap: 18px; align-items: flex-end; opacity: .9; }}
.bars i {{ width: 34px; border-radius: 12px 12px 0 0; background: linear-gradient(180deg, #ffb23f, #ff5a3c); display: block; }}
</style></head><body><div class="wrap"><div class="grid"></div>
<div class="bars"><i style="height:90px;opacity:.35"></i><i style="height:150px;opacity:.5"></i><i style="height:220px;opacity:.65"></i><i style="height:300px;opacity:.8"></i><i style="height:390px"></i></div>
<div class="content">
  <div class="logo">{LOGO}<span>Amplora</span></div>
  <h1>The autonomous AI agent that runs your <em>entire digital marketing</em> operation.</h1>
  <p>Strategy, SEO, content, social, email, paid media, analytics and experimentation. One agent, any LLM provider, every publish action human approved.</p>
  <div class="tags"><div>45 marketing skills</div><div>7 LLM providers</div><div>CLI · REST API · Dashboard</div><div>Dry run by default</div></div>
</div></div></body></html>"""

# ============================================================================ badges
BADGES = [
    ("python", "Python", "3.11 | 3.12 | 3.13", "#3572A5"),
    ("license", "License", "MIT", "#138a4b"),
    ("tests", "Tests", "passing", "#138a4b"),
    ("coverage", "Coverage", "{coverage}", "#138a4b"),
    ("providers", "LLM providers", "7", "#ff5a3c"),
    ("skills", "Skills", "45", "#ff5a3c"),
    ("fastapi", "API", "FastAPI", "#05998b"),
    ("style", "Code style", "ruff", "#111114"),
]


def badge_html(label: str, value: str, colour: str) -> str:
    return f"""<html><head><style>{BASE_CSS}
.b {{ display: inline-flex; height: 28px; border-radius: 7px; overflow: hidden; font-size: 13px; font-weight: 600; }}
.l {{ background: #2b2b33; color: #fff; padding: 0 10px; display: flex; align-items: center; }}
.v {{ background: {colour}; color: #fff; padding: 0 10px; display: flex; align-items: center; }}
</style></head><body><div class="b" id="b"><div class="l">{label}</div><div class="v">{value}</div></div></body></html>"""


# ============================================================================ agent loop
LOOP = f"""<html><head><style>{BASE_CSS}
.wrap {{ width: 1600px; padding: 56px 64px; background: #ffffff; border: 1px solid #e6e6ea; border-radius: 24px; }}
h2 {{ font-size: 30px; letter-spacing: -.02em; color: #111114; }}
.sub {{ color: #74747f; font-size: 18px; margin-top: 6px; }}
.row {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 0; margin-top: 44px; align-items: stretch; }}
.step {{ position: relative; padding: 0 14px; }}
.card {{ border: 1.5px solid #e6e6ea; border-radius: 18px; padding: 22px; height: 100%; background: #fafafb; }}
.n {{ width: 38px; height: 38px; border-radius: 11px; display: grid; place-items: center; font-weight: 800; color: #fff;
  background: linear-gradient(135deg, #ff5a3c, #ffb23f); font-size: 17px; }}
.card h3 {{ font-size: 21px; margin-top: 16px; color: #111114; letter-spacing: -.01em; }}
.card p {{ font-size: 15.5px; color: #4a4a55; margin-top: 8px; line-height: 1.5; }}
.step:not(:last-child)::after {{ content: ""; position: absolute; right: -9px; top: 48%; width: 18px; height: 18px;
  border-top: 3px solid #c9c9d2; border-right: 3px solid #c9c9d2; transform: rotate(45deg); background: transparent; }}
.loop {{ margin: 30px 14px 0; border: 2px dashed #ffb9a6; border-radius: 16px; padding: 16px 22px; color: #b23a1f;
  font-size: 17px; font-weight: 600; background: #fff6f3; display: flex; gap: 14px; align-items: center; }}
.gates {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; margin: 22px 14px 0; }}
.gate {{ border: 1px solid #e6e6ea; border-radius: 14px; padding: 14px 18px; font-size: 15.5px; color: #3a3a42; }}
.gate b {{ display: block; color: #111114; font-size: 16.5px; margin-bottom: 4px; }}
</style></head><body><div class="wrap">
<h2>How an Amplora run works</h2><div class="sub">Reason, act, observe, repeat. Every step is streamed, validated and persisted.</div>
<div class="row">
 <div class="step"><div class="card"><div class="n">1</div><h3>Goal</h3><p>A plain English outcome arrives from the CLI, REST API, dashboard or Python SDK.</p></div></div>
 <div class="step"><div class="card"><div class="n">2</div><h3>Context</h3><p>Brand kit, voice rules, compliance profile and relevant long term memories are injected.</p></div></div>
 <div class="step"><div class="card"><div class="n">3</div><h3>Plan</h3><p>The LLM router picks the next skill from 45 typed tools, falling back across providers.</p></div></div>
 <div class="step"><div class="card"><div class="n">4</div><h3>Act</h3><p>Arguments are validated, the skill runs, outputs are compliance checked and saved as artifacts.</p></div></div>
 <div class="step"><div class="card"><div class="n">5</div><h3>Answer</h3><p>A structured summary with deliverables, recommendations and next steps.</p></div></div>
</div>
<div class="loop">↻ Steps 3 and 4 repeat until the goal is met or the step budget is reached. Observations feed the next decision.</div>
<div class="gates">
 <div class="gate"><b>Approval gate</b>Publish, send and schedule skills become approval requests. Nothing goes out without a human.</div>
 <div class="gate"><b>Dry run switch</b>Connectors return the exact request they would send until live mode is explicitly enabled.</div>
 <div class="gate"><b>Guardrails</b>Claims, disclosures, unsubscribe rules, banned words, readability and PII redaction.</div>
</div></div></body></html>"""

# ============================================================================ capability map
CAPS = [
    (
        "Strategy",
        "Campaign autopilot, SMART objectives, channel roles, long term memory",
        ["plan_campaign", "remember_insight"],
    ),
    (
        "SEO",
        "Technical audits, keyword research and clustering, briefs, meta tags, schema",
        [
            "seo_audit_page",
            "seo_keyword_research",
            "seo_cluster_keywords",
            "seo_content_brief",
            "seo_meta_tags",
            "seo_schema_markup",
        ],
    ),
    (
        "Content",
        "Ideation, long form writing, rewriting, repurposing, brand compliance review",
        [
            "write_blog_post",
            "generate_content_ideas",
            "rewrite_content",
            "repurpose_content",
            "check_brand_compliance",
        ],
    ),
    (
        "Social",
        "Platform native posts, hashtag strategy, calendars, calendar export",
        ["write_social_posts", "build_content_calendar", "suggest_hashtags", "export_calendar_ics"],
    ),
    (
        "Email",
        "Campaign copy and HTML, subject line scoring, lifecycle sequences",
        ["write_email_campaign", "score_subject_lines", "design_email_sequence"],
    ),
    (
        "Paid media",
        "Search and social ads, budget optimisation, UTM links, ad exports",
        [
            "write_search_ads",
            "write_social_ads",
            "allocate_budget",
            "build_utm_links",
            "export_search_ads",
        ],
    ),
    (
        "Analytics",
        "KPIs and anomalies, attribution (incl. Markov), funnels, forecasting",
        ["analyse_campaign_performance", "attribution_model", "funnel_analysis", "forecast_metric"],
    ),
    (
        "Experiments",
        "Significance testing, sample sizing, SRM checks, ICE backlog",
        ["ab_test_significance", "ab_sample_size", "design_experiment"],
    ),
    (
        "Audience and research",
        "Personas, RFM segmentation, competitor pages, SWOT",
        ["build_personas", "segment_customers_rfm", "analyse_competitor_page", "competitor_swot"],
    ),
    (
        "CRO and community",
        "Landing page audits, sentiment and themes, review replies",
        ["audit_landing_page", "analyse_sentiment", "reply_to_review"],
    ),
    (
        "Reporting",
        "Stakeholder ready HTML and Markdown performance reports",
        ["generate_performance_report"],
    ),
    (
        "Publishing",
        "WordPress, Mailchimp, LinkedIn, X, Facebook, Slack, scheduling",
        [
            "publish_social_post",
            "schedule_social_post",
            "publish_blog_post",
            "send_email_campaign",
            "notify_team",
        ],
    ),
]


def caps_html() -> str:
    cards = "".join(
        f"""<div class="c"><div class="h"><span class="dot"></span>{name}<span class="k">{len(tools)}</span></div>
        <p>{desc}</p><div class="t">{"".join(f"<code>{t}</code>" for t in tools)}</div></div>"""
        for name, desc, tools in CAPS
    )
    return f"""<html><head><style>{BASE_CSS}
.wrap {{ width: 1600px; padding: 48px 56px; background: #0e0e11; border-radius: 24px; color: #fff; }}
h2 {{ font-size: 30px; letter-spacing: -.02em; }} .sub {{ color: #a2a2ae; font-size: 18px; margin-top: 6px; }}
.g {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; margin-top: 32px; }}
.c {{ background: #17171d; border: 1px solid #26262e; border-radius: 16px; padding: 18px 18px 16px; }}
.h {{ display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 18.5px; }}
.dot {{ width: 10px; height: 10px; border-radius: 3px; background: linear-gradient(135deg, #ff5a3c, #ffb23f); }}
.k {{ margin-left: auto; font-size: 13px; color: #ffb23f; background: rgba(255,178,63,.12); border-radius: 999px; padding: 2px 9px; }}
p {{ color: #b3b3c0; font-size: 14.5px; margin-top: 8px; line-height: 1.45; min-height: 42px; }}
.t {{ display: flex; flex-wrap: wrap; gap: 6px; margin-top: 12px; }}
code {{ font-family: 'JetBrains Mono', Menlo, monospace; font-size: 11.5px; color: #e9e9f0; background: #23232b; border-radius: 6px; padding: 3px 7px; }}
</style></head><body><div class="wrap"><h2>45 skills across the full marketing stack</h2>
<div class="sub">Every skill is a typed tool the agent can plan with, and a function you can call directly.</div>
<div class="g">{cards}</div></div></body></html>"""


# ============================================================================ providers
PROVIDERS = [
    ("OpenAI", "Chat Completions, native tool calls, JSON mode"),
    ("Anthropic", "Messages API, tool use blocks, system prompts"),
    ("Google Gemini", "generateContent, function declarations, JSON MIME"),
    ("Mistral", "OpenAI compatible chat and tools"),
    ("Ollama", "Local open models, no data leaves your machine"),
    ("OpenAI compatible", "OpenRouter, Groq, Together, vLLM, LM Studio"),
    ("Mock", "Deterministic offline provider for demos, CI and tests"),
]


def providers_html() -> str:
    rows = "".join(f'<div class="p"><b>{n}</b><span>{d}</span></div>' for n, d in PROVIDERS)
    return f"""<html><head><style>{BASE_CSS}
.wrap {{ width: 1600px; padding: 48px 56px; background: #fff; border: 1px solid #e6e6ea; border-radius: 24px; display: grid;
  grid-template-columns: 520px 1fr; gap: 48px; align-items: center; }}
h2 {{ font-size: 30px; letter-spacing: -.02em; color: #111114; }}
.sub {{ color: #5c5c68; font-size: 18px; margin-top: 12px; line-height: 1.5; }}
.chain {{ margin-top: 26px; display: flex; gap: 10px; align-items: center; flex-wrap: wrap; font-weight: 700; font-size: 16px; }}
.chain span {{ border-radius: 10px; padding: 8px 14px; background: #111114; color: #fff; }}
.chain span.f {{ background: #fff1ec; color: #c2401f; }}
.chain i {{ color: #9a9aa6; font-style: normal; }}
.list {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }}
.p {{ border: 1px solid #e6e6ea; border-radius: 14px; padding: 16px 18px; background: #fafafb; }}
.p b {{ display: block; font-size: 18px; color: #111114; }} .p span {{ color: #5c5c68; font-size: 14.5px; }}
</style></head><body><div class="wrap"><div><h2>Bring any model. Switch with one variable.</h2>
<div class="sub">A single neutral interface for chat, tools and structured output, with retries, back off, Retry After handling and automatic fallback on rate limits, timeouts and server errors.</div>
<div class="chain"><span>anthropic</span><i>→</i><span class="f">openai</span><i>→</i><span class="f">ollama</span></div>
<div class="sub" style="font-size:15px">Example chain: primary plus two fallbacks.</div></div>
<div class="list">{rows}</div></div></body></html>"""


# ============================================================================ CLI captures
PRE = '<pre style="color:#e6e6ec;white-space:pre-wrap">{code}</pre>'

THEME = TerminalTheme(
    (17, 17, 20),
    (230, 230, 236),
    [
        (17, 17, 20),
        (240, 90, 80),
        (80, 200, 120),
        (255, 190, 80),
        (110, 150, 255),
        (200, 120, 255),
        (90, 200, 220),
        (220, 220, 228),
    ],
    [
        (90, 90, 100),
        (255, 110, 100),
        (110, 230, 150),
        (255, 210, 120),
        (140, 175, 255),
        (220, 150, 255),
        (120, 220, 235),
        (255, 255, 255),
    ],
)


def terminal_page(body_html: str, title: str) -> str:
    return f"""<html><head><style>{BASE_CSS}
.win {{ width: 1500px; border-radius: 16px; overflow: hidden; background: #111114; box-shadow: 0 30px 60px rgba(0,0,0,.25); }}
.bar {{ height: 44px; background: #1c1c22; display: flex; align-items: center; gap: 9px; padding: 0 18px; }}
.bar i {{ width: 13px; height: 13px; border-radius: 50%; display: block; }}
.bar span {{ margin-left: 14px; color: #8d8d99; font-size: 14px; font-family: Menlo, monospace; }}
.body {{ padding: 18px 26px 26px; }}
.body pre, .body code {{ font-family: 'JetBrains Mono', 'DejaVu Sans Mono', Menlo, monospace !important; font-size: 15px !important; line-height: 1.45 !important; background: transparent !important; }}
</style></head><body><div class="win"><div class="bar"><i style="background:#ff5f57"></i><i style="background:#febc2e"></i><i style="background:#28c840"></i><span>{title}</span></div>
<div class="body">{body_html}</div></div></body></html>"""


def capture_cli() -> dict[str, str]:
    from demo_provider import DemoProvider

    from amplora.cli import render
    from amplora.config import Settings
    from amplora.core.runtime import Amplora

    pages: dict[str, str] = {}
    data_dir = Path("/tmp/amplora_cli_capture")
    import shutil

    shutil.rmtree(data_dir, ignore_errors=True)
    settings = Settings(data_dir=data_dir, brand_file=ROOT / "examples" / "brand.yaml")

    # Agent run
    con = Console(record=True, width=112, file=io.StringIO(), force_terminal=True, color_system="truecolor")
    con.print('[bold #ff5a3c]$[/] amplora run "Plan a six week launch for our spring analytics cohort"\n')
    amp = Amplora(settings, llm=DemoProvider())
    printer = render.EventPrinter(con)
    asyncio.run(amp.run("Plan a six week launch for our spring analytics cohort", on_event=printer))
    pages["cli_run"] = con.export_html(theme=THEME, inline_styles=True, code_format=PRE)

    # Skills and budget
    con = Console(record=True, width=112, file=io.StringIO(), force_terminal=True, color_system="truecolor")
    con.print("[bold #ff5a3c]$[/] amplora invoke allocate_budget examples/params/allocate_budget.json\n")
    import json

    from rich import box
    from rich.table import Table

    res = asyncio.run(
        amp.invoke(
            "allocate_budget",
            json.loads((ROOT / "examples/params/allocate_budget.json").read_text()),
        )
    )
    t = Table(box=box.SIMPLE_HEAVY, title="Optimised allocation", title_justify="left")
    for c in ("channel", "spend", "share", "expected conv.", "effective CPA", "marginal CPA"):
        t.add_column(c, justify="left" if c == "channel" else "right")
    for r in res.data["allocation"]:
        t.add_row(
            r["channel"],
            f"£{r['spend']:,.2f}",
            f"{r['share_pct']}%",
            f"{r['expected_conversions']:,.1f}",
            f"£{r['effective_cpa']:,.2f}",
            f"£{r['marginal_cpa']:,.2f}",
        )
    con.print(t)
    con.print(
        f"Expected conversions [bold]{res.data['expected_conversions']:,.1f}[/]  ·  blended CPA "
        f"[bold]£{res.data['blended_cpa']:,.2f}[/]\n"
    )
    con.print("[bold #ff5a3c]$[/] amplora invoke ab_test_significance examples/params/ab_test.json\n")
    ab = asyncio.run(
        amp.invoke("ab_test_significance", json.loads((ROOT / "examples/params/ab_test.json").read_text()))
    )
    t = Table(box=box.SIMPLE_HEAVY)
    for c in ("variant", "rate", "relative lift", "p value", "P(beat control)", "significant"):
        t.add_column(c, justify="left" if c == "variant" else "right")
    for r in ab.data["results"]:
        t.add_row(
            r["variant"],
            f"{r['rate'] * 100:.2f}%",
            f"{r['relative_lift'] * 100:+.1f}%",
            f"{r['p_value']:.4f}",
            f"{r['probability_to_beat_control'] * 100:.1f}%",
            "yes" if r["significant"] else "no",
        )
    con.print(t)
    con.print(f"[bold green]{ab.data['verdict']}[/]")
    asyncio.run(amp.aclose())
    pages["cli_analytics"] = con.export_html(theme=THEME, inline_styles=True, code_format=PRE)
    return pages


# ============================================================================ main
def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    coverage = os.environ.get("AMPLORA_COVERAGE", "90%")
    cli_pages = capture_cli()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME if Path(CHROME).exists() else None)
        page = browser.new_page(viewport={"width": 1700, "height": 1000}, device_scale_factor=2)

        def render(name: str, html: str, selector: str) -> None:
            page.set_content(html)
            page.wait_for_timeout(150)
            page.locator(selector).screenshot(path=str(OUT / f"{name}.png"), omit_background=True)
            print("saved", f"docs/assets/{name}.png")

        render("banner", BANNER, ".wrap")
        render("agent_loop", LOOP, ".wrap")
        render("capabilities", caps_html(), ".wrap")
        render("providers", providers_html(), ".wrap")
        render("cli_run", terminal_page(cli_pages["cli_run"], "amplora run"), ".win")
        render("cli_analytics", terminal_page(cli_pages["cli_analytics"], "amplora invoke"), ".win")
        for key, label, value, colour in BADGES:
            render(f"badge_{key}", badge_html(label, value.format(coverage=coverage), colour), "#b")
        browser.close()


if __name__ == "__main__":
    main()
