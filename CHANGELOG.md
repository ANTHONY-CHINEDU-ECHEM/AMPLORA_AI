# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-12-18

### Added

* Agent loop with tool calling, streamed events, step budget and persisted traces.
* Provider-agnostic LLM layer: OpenAI, Anthropic, Google Gemini, Mistral, Ollama, any
  OpenAI-compatible gateway and a deterministic offline mock, with retries, back-off and
  fallback routing.
* Structured output with schema validation and automatic repair.
* 45 marketing skills across strategy, SEO, content, social, email, paid media, analytics,
  experimentation, audience research, CRO, community, reporting and publishing.
* Campaign autopilot (`plan_campaign`) chaining strategy, budget optimisation, calendar,
  UTM tracking and asset drafts.
* Guardrails: advertising compliance rules, brand voice checks, readability metrics and
  PII redaction.
* Human approval gate and dry-run connectors for WordPress, Mailchimp, LinkedIn, X,
  Facebook Pages, Slack and generic webhooks; Google Ads Editor and Meta Ads CSV exports.
* Long-term memory with BM25 retrieval.
* Typer CLI, FastAPI REST API with Server-Sent Events, and a dependency-free web dashboard.
* Docker image, Compose file, CI workflow, release workflow and full documentation.
