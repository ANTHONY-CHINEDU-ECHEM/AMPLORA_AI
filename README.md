<p align="center">
  <img width="3200" height="1120" alt="banner" src="https://github.com/user-attachments/assets/e8daf1b4-e572-40e9-b5ff-cb023c78c503" />
</p>

<p align="center">
  <img width="358" height="56" alt="badge_python" src="https://github.com/user-attachments/assets/e531668f-8373-4862-9173-df904aa49f21">
  <img width="226" height="56" alt="badge_license" src="https://github.com/user-attachments/assets/d7f769cc-aef3-418f-932f-659daaa790a8">
  <img width="248" height="56" alt="badge_tests" src="https://github.com/user-attachments/assets/8761a41c-324b-4d78-9048-a9bae076f4fe">
  <img width="262" height="56" alt="badge_coverage" src="https://github.com/user-attachments/assets/2d1678df-28a7-4242-a415-33ea6ecfcac5">
  <img width="276" height="56" alt="badge_providers" src="https://github.com/user-attachments/assets/e07fed6d-6ac4-4d2e-bca8-6013751dba1d">
  <img width="182" height="56" alt="badge_skills" src="https://github.com/user-attachments/assets/aed9297e-7754-44e7-80ae-07c6eef92bd7">
  <img width="220" height="56" alt="badge_fastapi" src="https://github.com/user-attachments/assets/680a39b2-8a89-4542-84a8-e45fb1656712">
  <img width="262" height="56" alt="badge_style" src="https://github.com/user-attachments/assets/626d4ad0-2113-41a2-b791-d08d92428e0e">
</p>

<p align="center">
  <b>Amplora is an autonomous AI agent that plans, creates, publishes, measures and optimises your entire digital marketing operation.</b><br>
  It works with any major LLM provider, keeps every number honest and never publishes without a human saying yes.
</p>

<p align="center">
  <a href="#overview">Overview</a> ·
  <a href="#features">Features</a> ·
  <a href="#dashboard">Dashboard</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#quickstart">Quickstart</a> ·
  <a href="#usage">Usage</a> ·
  <a href="#skills">Skills</a> ·
  <a href="#providers">Providers</a> ·
  <a href="#safety">Safety</a> ·
  <a href="#configuration">Configuration</a> ·
  <a href="#development">Development</a> ·
  <a href="#deployment">Deployment</a> ·
  <a href="#roadmap">Roadmap</a>
</p>

<br>

## Overview

Digital marketing is a chain of specialist jobs: strategy, research, SEO, content, social media, email, paid media, analytics, experimentation and reporting. Most AI tools help with one link of that chain. **Amplora runs the whole chain.**

Give Amplora a goal in plain English, such as *"Plan a six week launch for our spring cohort with a budget split"*. The agent reads your brand kit, recalls what worked before, chooses from **45 typed marketing skills**, executes them step by step, checks every output against advertising rules and your brand voice, saves the deliverables and returns a clear summary with next steps. Anything that would publish, send or schedule waits in an approval queue until a person approves it.

<table>
  <tr>
    <td width="33%" valign="top"><b>One agent, the full stack</b><br>Strategy, SEO, content, social, email, paid media, analytics, experiments, audience research, CRO, community management, reporting and publishing.</td>
    <td width="33%" valign="top"><b>Any model, no lock in</b><br>OpenAI, Anthropic, Google Gemini, Mistral, Ollama and any OpenAI compatible gateway, with automatic fallback when a provider fails.</td>
    <td width="33%" valign="top"><b>Safe by default</b><br>Human approval for every outbound action, dry run connectors, compliance checks, PII redaction and numbers that are computed rather than invented.</td>
  </tr>
  <tr>
    <td width="33%" valign="top"><b>Three interfaces</b><br>A rich command line, a REST API with live Server Sent Events and a polished web dashboard, all backed by the same runtime.</td>
    <td width="33%" valign="top"><b>Real analytics</b><br>KPIs, robust anomaly detection, Markov attribution, funnel analysis, forecasting, significance testing and budget optimisation implemented in Python.</td>
    <td width="33%" valign="top"><b>Runs offline</b><br>A deterministic mock provider lets the full system, the test suite and the demo run with no API keys at all.</td>
  </tr>
</table>

## Features

**Autonomous agent**

* Reason, act and observe loop with native tool calling across every supported provider
* Live event stream of each step, persisted traces, token accounting and configurable step budgets
* Conversation sessions, so follow up requests build on earlier runs
* Long term memory with BM25 retrieval of brand facts and campaign learnings
* Structured output with JSON Schema validation and automatic repair of invalid replies

**Campaign autopilot**

* Turns a short brief into a big idea, key message, SMART objectives, channel roles, phased timeline, KPI targets and risks
* Optimises the media budget across paid channels with diminishing returns response curves
* Schedules a multi week, multi platform content calendar and builds consistent UTM tracking links
* Drafts social posts, a responsive HTML email and Google search ads, all compliance checked

**Marketing skills**

* **SEO**: technical audits with weighted scoring, keyword research and clustering, content briefs, meta tags sized to search result limits, schema.org JSON LD
* **Content**: long form articles with readability scoring, rewriting to a goal, repurposing one asset into six formats, brand compliance review
* **Social**: platform native posts for LinkedIn, X, Facebook, Instagram, TikTok, Threads and YouTube with enforced limits, hashtag strategy and calendar export to any calendar app
* **Email**: campaign copy, scored subject lines, responsive HTML with a compliant footer, lifecycle sequences
* **Paid media**: Google responsive search ads with enforced limits, paid social variants, budget optimisation, UTM builder, Google Ads Editor and Meta Ads CSV exports
* **Analytics**: CTR, CPC, CPM, CVR, CPA, ROAS and AOV by channel and campaign, anomaly detection, attribution (first touch, last touch, linear, time decay, position based and Markov), funnels and forecasts
* **Experimentation**: A/B/n significance tests with Bonferroni correction, Bayesian probability to beat control, sample ratio mismatch checks, sample size and duration planning, ICE scored test backlogs
* **Audience and research**: personas, RFM customer segmentation, competitor page teardown with marketing technology detection, SWOT analysis
* **CRO and community**: landing page conversion audits, sentiment analysis with theme mining, on brand review replies with escalation
* **Reporting**: stakeholder ready HTML and Markdown reports with charts and an executive summary

## Dashboard

The dashboard ships inside the package, needs no build step and opens at `http://127.0.0.1:8000` after `amplora serve`.

<p align="center">
  <img width="2880" height="1800" alt="dashboard_overview" src="https://github.com/user-attachments/assets/2516693b-b9e8-4863-823b-4d73f82ebd65" />
</p>

<table>
  <tr>
    <td width="50%"><img width="2880" height="2118" alt="dashboard_agent" src="https://github.com/user-attachments/assets/3abec8d5-ef25-4bb2-a63e-36d4cae840d6"><br><sub><b>Agent console.</b> Give a goal and watch each tool call and result stream in.</sub></td>
    <td width="50%"><img width="2880" height="1800" alt="dashboard_campaign" src="https://github.com/user-attachments/assets/7be9b12a-6c9d-4415-b6a4-a88346e97b76"><br><sub><b>Campaign autopilot.</b> Strategy, budget split, KPI targets, channel roles and timeline.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img width="2880" height="1800" alt="dashboard_analytics" src="https://github.com/user-attachments/assets/97defeb7-5396-4eef-ab26-6b558c4eda3b"><br><sub><b>Analytics.</b> Upload a CSV for KPIs, insights, charts and anomalies.</sub></td>
    <td width="50%"><img width="2880" height="1800" alt="dashboard_approvals" src="https://github.com/user-attachments/assets/c06bfcec-dc0b-4456-8414-b277c1aeb41d"><br><sub><b>Approvals.</b> Every publish, send and schedule action waits for a decision.</sub></td>
  </tr>
</table>

<p align="center">
  <img width="1644" height="2598" alt="dashboard_studio" src="https://github.com/user-attachments/assets/94e566b9-03ec-4b8e-96c0-a9288d1536a9" ><br>
  <sub><b>Skill studio.</b> Forms are generated from each skill's schema. Shown here: an SEO audit of the sample landing page.</sub>
</p>

## Architecture

```mermaid
flowchart TB
    subgraph INTERFACES["Interfaces"]
        CLI["Command line<br/>Typer and Rich"]
        SDK["Python SDK"]
        API["REST API<br/>FastAPI and SSE"]
        WEB["Web dashboard"]
    end

    RUNTIME["Amplora runtime<br/>settings, brand kit, tool registry, repository"]
    DB[("Storage<br/>SQLite or any SQLAlchemy database<br/>runs, artifacts, campaigns, actions, memory")]

    subgraph CORE["Agent core"]
        MEMORY["Long term memory<br/>BM25 retrieval"]
        AGENT["Agent loop<br/>reason, act, observe"]
        CONTEXT["Agent context<br/>brand prompt, PII redaction, usage"]
    end

    SKILLS["Skills: 45 typed tools<br/>strategy · SEO · content · social · email · paid media<br/>analytics · experiments · audience · research · CRO<br/>community · reporting · publishing"]

    subgraph LLM["LLM layer"]
        ROUTER["LLM router<br/>retries, back off and fallback"]
        subgraph PROVIDERS["Providers"]
            P1["OpenAI"] ~~~ P5["Ollama"]
            P2["Anthropic"] ~~~ P6["OpenAI compatible"]
            P3["Google Gemini"] ~~~ P7["Offline mock"]
            P4["Mistral"]
        end
        ROUTER ==> PROVIDERS
    end

    subgraph GUARDRAILS["Guardrails"]
        COMPLIANCE["Compliance and<br/>brand voice checks"]
        APPROVAL["Human approval gate<br/>only approved actions pass"]
    end

    CHANNELS["Integrations, dry run by default<br/>WordPress · Mailchimp · LinkedIn · X · Facebook<br/>Slack · webhooks · Google Ads and Meta Ads exports"]

    WEB ==> API
    CLI ==> RUNTIME
    API ==> RUNTIME
    SDK ==> RUNTIME
    RUNTIME ==> AGENT
    RUNTIME ==> DB
    AGENT ==> SKILLS
    AGENT ==> ROUTER
    SKILLS ==> ROUTER
    SKILLS ==> COMPLIANCE
    COMPLIANCE ==> APPROVAL
    APPROVAL ==> CHANNELS

    classDef default fill:none,stroke:#808080
    style INTERFACES fill:none,stroke:#808080
    style CORE fill:none,stroke:#808080
    style LLM fill:none,stroke:#808080
    style PROVIDERS fill:none,stroke:#808080
    style GUARDRAILS fill:none,stroke:#808080
```

<p align="center">
  <img width="3200" height="1294" alt="agent_loop" src="https://github.com/user-attachments/assets/ce3df44f-57a2-4c8f-a0f0-3a3278de78d9">
</p>

**Layers at a glance**

* **Interfaces** never contain business logic. The CLI, API, dashboard and SDK all call the same `Amplora` runtime.
* **Agent core** runs the loop, validates tool arguments with pydantic, routes outbound actions to the approval gate and emits an event for every step.
* **Skills** are small async functions with a typed parameter model. One definition produces validation, the JSON Schema the model sees, the API documentation and the dashboard form.
* **LLM layer** converts neutral messages and tools to each vendor's wire format, retries with back off and falls back to the next provider on rate limits, timeouts and server errors.
* **Guardrails** check claims, disclosures, unsubscribe rules, banned words and readability, and redact personal data before any prompt leaves your machine.
* **Integrations** return the exact request they would send until you switch off dry run.

A deeper walk through is in [docs/architecture.md](docs/architecture.md).

## Quickstart

Amplora needs Python 3.11 or newer. Everything below works offline with the built in mock provider.

**1. Install**

```bash
git clone https://github.com/YOUR_USERNAME/amplora.git
cd amplora
make dev
```

`make dev` installs Amplora in editable mode with the development tools. Use `make install` for a plain install.

**2. Create your configuration**

```bash
amplora init
amplora doctor
```

This writes a documented `.env` and a sample `brand.yaml`, then checks providers, integrations, storage and safety switches.

**3. Try it**

```bash
amplora run "Write three LinkedIn posts announcing our spring analytics cohort"
amplora campaign examples/campaign_brief.yaml
amplora serve
```

**4. Connect a real model**

Add a key to `.env` and choose a provider. Optional fallbacks are tried in order.

```bash
AMPLORA_PROVIDER=anthropic
AMPLORA_ANTHROPIC_API_KEY=your_key
AMPLORA_FALLBACK_PROVIDERS=openai,ollama
AMPLORA_OPENAI_API_KEY=your_key
```

## Usage

### Command line

<p align="center">
  <img width="3000" height="1308" alt="cli_run" src="https://github.com/user-attachments/assets/56a5faca-11ec-485d-ab6a-1105ed4260c5">
</p>

<table>
  <tr><th align="left">Command</th><th align="left">What it does</th></tr>
  <tr><td><code>amplora run "GOAL"</code></td><td>Runs the agent with a live trace of every step</td></tr>
  <tr><td><code>amplora campaign BRIEF</code></td><td>Campaign autopilot from a YAML or JSON brief</td></tr>
  <tr><td><code>amplora invoke SKILL ARGS</code></td><td>Runs one skill directly and prints JSON</td></tr>
  <tr><td><code>amplora audit URL</code></td><td>SEO and conversion audit of a page or HTML file</td></tr>
  <tr><td><code>amplora analyse CSV</code></td><td>Performance analysis with insights and anomalies</td></tr>
  <tr><td><code>amplora skills</code></td><td>Lists every skill, optionally by category</td></tr>
  <tr><td><code>amplora describe SKILL</code></td><td>Shows a skill's parameters and an example</td></tr>
  <tr><td><code>amplora approvals</code></td><td>Lists actions waiting for approval</td></tr>
  <tr><td><code>amplora approve ID</code></td><td>Approves and executes an action</td></tr>
  <tr><td><code>amplora schedule</code></td><td>Shows scheduled posts</td></tr>
  <tr><td><code>amplora publish</code></td><td>Publishes posts that are due</td></tr>
  <tr><td><code>amplora serve</code></td><td>Starts the REST API and dashboard</td></tr>
  <tr><td><code>amplora doctor</code></td><td>Checks configuration end to end</td></tr>
</table>

Deterministic skills return precise, reproducible results:

<p align="center">
  <img width="3000" height="1134" alt="cli_analytics" src="https://github.com/user-attachments/assets/1128dc47-9cb4-4425-a53a-74dc910733e3">
</p>

The full command reference is in [docs/cli.md](docs/cli.md).

### Python

```python
import asyncio

from amplora import Amplora


async def main():
    amp = Amplora.from_settings()

    # Let the agent decide which skills to use.
    run = await amp.run("Plan a two week Instagram launch for our new vegan menu")
    print(run.final_answer)

    # Or call any skill directly with typed arguments.
    test = await amp.invoke(
        "ab_test_significance",
        {
            "control": {"name": "Current page", "visitors": 12480, "conversions": 499},
            "treatments": [{"name": "Annual plan first", "visitors": 12512, "conversions": 576}],
        },
    )
    print(test.data["verdict"])

    await amp.aclose()


asyncio.run(main())
```

A complete script is in [examples/python_sdk.py](examples/python_sdk.py).

### REST API

Interactive documentation is served at `/docs`. Every route is listed in [docs/api.md](docs/api.md).

```python
import httpx

base = "http://127.0.0.1:8000/api/v1"

run = httpx.post(f"{base}/agent/run", json={"goal": "Score these subject lines: Spring cohort is open"}).json()
print(run["final_answer"])

pending = httpx.get(f"{base}/actions", params={"status": "pending"}).json()
for action in pending:
    httpx.post(f"{base}/actions/{action['id']}/approve")
```

`POST /api/v1/agent/stream` returns the same run as Server Sent Events, one event per step.

## Skills

<p align="center">
  <img width="3200" height="1600" alt="capabilities" src="https://github.com/user-attachments/assets/37f1ffa9-8a7b-4357-8465-c1936763f13b">
</p>

<table>
  <tr><th align="left">Category</th><th align="left">Skills</th><th align="left">Engine</th></tr>
  <tr><td>Strategy</td><td><code>plan_campaign</code>, <code>remember_insight</code></td><td>AI and compute</td></tr>
  <tr><td>SEO</td><td><code>seo_audit_page</code>, <code>seo_keyword_research</code>, <code>seo_cluster_keywords</code>, <code>seo_content_brief</code>, <code>seo_meta_tags</code>, <code>seo_schema_markup</code></td><td>AI and compute</td></tr>
  <tr><td>Content</td><td><code>write_blog_post</code>, <code>generate_content_ideas</code>, <code>rewrite_content</code>, <code>repurpose_content</code>, <code>check_brand_compliance</code></td><td>AI and compute</td></tr>
  <tr><td>Social</td><td><code>write_social_posts</code>, <code>build_content_calendar</code>, <code>suggest_hashtags</code>, <code>export_calendar_ics</code></td><td>AI and compute</td></tr>
  <tr><td>Email</td><td><code>write_email_campaign</code>, <code>score_subject_lines</code>, <code>design_email_sequence</code></td><td>AI and compute</td></tr>
  <tr><td>Paid media</td><td><code>write_search_ads</code>, <code>write_social_ads</code>, <code>allocate_budget</code>, <code>build_utm_links</code>, <code>export_search_ads</code></td><td>AI and compute</td></tr>
  <tr><td>Analytics</td><td><code>analyse_campaign_performance</code>, <code>attribution_model</code>, <code>funnel_analysis</code>, <code>forecast_metric</code></td><td>Compute</td></tr>
  <tr><td>Experiments</td><td><code>ab_test_significance</code>, <code>ab_sample_size</code>, <code>design_experiment</code></td><td>Compute and AI</td></tr>
  <tr><td>Audience and research</td><td><code>build_personas</code>, <code>segment_customers_rfm</code>, <code>analyse_competitor_page</code>, <code>competitor_swot</code></td><td>AI and compute</td></tr>
  <tr><td>CRO and community</td><td><code>audit_landing_page</code>, <code>analyse_sentiment</code>, <code>reply_to_review</code></td><td>Compute and AI</td></tr>
  <tr><td>Reporting</td><td><code>generate_performance_report</code></td><td>Compute and AI</td></tr>
  <tr><td>Publishing</td><td><code>publish_social_post</code>, <code>schedule_social_post</code>, <code>publish_blog_post</code>, <code>send_email_campaign</code>, <code>notify_team</code></td><td>Approval required</td></tr>
</table>

Every parameter of every skill is documented in [docs/skills.md](docs/skills.md), which is generated from the code so it never drifts.

## Providers

<p align="center">
  <img width="3200" height="844" alt="providers" src="https://github.com/user-attachments/assets/4bf215e8-ddec-44f2-bc63-3dbb67a07603">
</p>

<table>
  <tr><th align="left">Provider</th><th align="left">Setting</th><th align="left">Highlights</th></tr>
  <tr><td>OpenAI</td><td><code>openai</code></td><td>Native tool calls and JSON mode</td></tr>
  <tr><td>Anthropic</td><td><code>anthropic</code></td><td>Tool use blocks with strict turn alternation handled for you</td></tr>
  <tr><td>Google Gemini</td><td><code>gemini</code></td><td>Function declarations with schemas converted to Gemini's dialect</td></tr>
  <tr><td>Mistral</td><td><code>mistral</code></td><td>OpenAI compatible chat and tools</td></tr>
  <tr><td>Ollama</td><td><code>ollama</code></td><td>Local open models, nothing leaves your machine</td></tr>
  <tr><td>OpenAI compatible</td><td><code>openai_compatible</code></td><td>OpenRouter, Groq, Together, vLLM, LM Studio</td></tr>
  <tr><td>Mock</td><td><code>mock</code></td><td>Deterministic and offline, the default for demos and CI</td></tr>
</table>

Model names are configurable per provider, so you can move to a new model the day it ships. Optional cost estimates come from a price book file you control. Details are in [docs/providers.md](docs/providers.md).

## Safety

Amplora is built to be trusted near real marketing channels.

* **Human approval.** Publishing, sending, scheduling and notifying are queued as approval requests with validated arguments. Nothing goes out until someone approves it in the dashboard, the CLI or the API.
* **Dry run connectors.** A second, independent switch. While `AMPLORA_DRY_RUN=true` connectors return the exact request they would send, with secrets masked, instead of calling the platform.
* **Compliance checks.** Unsubstantiated claims, health and financial promises, missing ad disclosures, missing unsubscribe links and sender addresses, SMS opt outs, banned words, required disclaimers and readability targets. Blocking issues stop publication at execution time.
* **PII redaction.** Email addresses, phone numbers, valid card numbers, IBANs, National Insurance numbers and IP addresses are removed before prompts reach any provider.
* **Honest numbers.** Metrics, budgets, statistics, attribution and forecasts are computed in Python. The model writes the words; it never invents the figures.
* **API protection.** Set `AMPLORA_API_KEY` to require a key on every API route, compared in constant time.

The full rule list is in [docs/guardrails.md](docs/guardrails.md). The checks flag risk for review and are not legal advice.

## Configuration

All settings are environment variables with the `AMPLORA_` prefix, also read from `.env`. The most important ones:

<table>
  <tr><th align="left">Variable</th><th align="left">Default</th><th align="left">Purpose</th></tr>
  <tr><td><code>AMPLORA_PROVIDER</code></td><td><code>mock</code></td><td>Primary LLM provider</td></tr>
  <tr><td><code>AMPLORA_FALLBACK_PROVIDERS</code></td><td>empty</td><td>Ordered fallback providers</td></tr>
  <tr><td><code>AMPLORA_BRAND_FILE</code></td><td>unset</td><td>Brand kit used in every prompt and compliance check</td></tr>
  <tr><td><code>AMPLORA_DRY_RUN</code></td><td><code>true</code></td><td>Describe outbound requests instead of sending them</td></tr>
  <tr><td><code>AMPLORA_AUTO_APPROVE</code></td><td><code>false</code></td><td>Execute publishing skills without human approval</td></tr>
  <tr><td><code>AMPLORA_REDACT_PII</code></td><td><code>true</code></td><td>Redact personal data before prompts are sent</td></tr>
  <tr><td><code>AMPLORA_AGENT_MAX_STEPS</code></td><td><code>10</code></td><td>Tool calling iterations per run</td></tr>
  <tr><td><code>AMPLORA_API_KEY</code></td><td>unset</td><td>Require an API key header on every API route</td></tr>
  <tr><td><code>AMPLORA_DATABASE_URL</code></td><td>SQLite</td><td>Any SQLAlchemy database URL</td></tr>
  <tr><td><code>AMPLORA_SCHEDULER_ENABLED</code></td><td><code>false</code></td><td>Publish due posts in the background</td></tr>
</table>

The brand kit teaches Amplora who you are and how you sound:

```yaml
name: Kestrel Data School
tagline: Job ready data skills in twelve weeks
audience: UK career changers aged 25 to 40 moving into data roles
value_propositions: [Live cohort teaching with industry mentors, Portfolio of reviewed projects]
voice:
  tone: [warm, expert, encouraging, plain spoken]
  banned_words: [guaranteed job, rockstar, ninja]
  preferred_terms: {students: learners, cheap: affordable}
  use_emoji: false
  spelling: British
compliance:
  regions: [UK]
  company_address: Kestrel Data School, 1 Example Street, Manchester, M1 1AA
```

Every variable is documented in [.env.example](.env.example) and [docs/configuration.md](docs/configuration.md). Connector setup is covered in [docs/integrations.md](docs/integrations.md).

## Development

```bash
make check      # ruff lint and format check, mypy, full test suite
make coverage   # tests with a coverage report
make format     # auto format and fix lint issues
make demo       # seeded demo dashboard on port 8765
```

<table>
  <tr><th align="left">Quality gate</th><th align="left">Status</th></tr>
  <tr><td>Test suite</td><td>157 tests, all offline, HTTP mocked with respx</td></tr>
  <tr><td>Coverage</td><td>90 percent of statements and branches</td></tr>
  <tr><td>Linting and formatting</td><td>ruff with a strict rule set</td></tr>
  <tr><td>Static typing</td><td>mypy with untyped definitions disallowed</td></tr>
  <tr><td>Continuous integration</td><td>Python 3.11, 3.12 and 3.13 on Linux, plus Windows and macOS, and a container smoke test</td></tr>
  <tr><td>README house style</td><td>No hyphens, dashes or emoji, enforced by <code>scripts/check_readme.py</code></td></tr>
</table>

**Project structure**

```text
amplora/
    src/amplora/
        llm/              provider adapters, router, structured output, mock provider
        core/             agent loop, tools, context, memory, brand kit, runtime
        skills/           fourteen skill modules, one per marketing discipline
        guardrails/       compliance, readability, PII redaction
        integrations/     connectors and ad exports, dry run by default
        storage/          SQLAlchemy models and repository
        api/              FastAPI application and routes
        cli/              Typer commands and Rich rendering
        web/static/       dashboard
        templates/        report and email templates
    tests/                pytest suite
    docs/                 guides, skill reference and README assets
    examples/             brand kit, campaign brief, sample data, parameter files
    scripts/              sample data, demo server, docs and image generation
```

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) first; adding a new skill takes one typed function and a test.

## Deployment

```bash
cp .env.example .env
docker compose up
```

The container image is multi stage, runs as an unprivileged user, stores data in a volume, writes JSON logs and exposes a health check. A local LLM profile starts Ollama alongside Amplora. Production guidance, including PostgreSQL, HTTPS and scheduler setup, is in [docs/deployment.md](docs/deployment.md).

## Roadmap

* Direct Google Ads and Meta Marketing API management after app review
* GA4 and Search Console data connectors for live analytics
* Image generation for social creative and ad variants
* Vector memory backend as an optional alternative to BM25
* Multi brand workspaces with role based access
* Scheduled autonomous reviews that reallocate budget weekly and report to Slack

## License

Released under the [MIT License](LICENSE). Copyright 2026 Anthony Chinedu Echem.

Security reports: see [SECURITY.md](SECURITY.md). Community standards: see [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

<p align="center"><sub>Built with care for marketers who want leverage without losing control.</sub></p>
