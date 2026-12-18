# Contributing to Amplora

Thank you for helping improve Amplora. This guide covers the development workflow and the
standards every change is held to.

## Development setup

```bash
git clone https://github.com/YOUR_USERNAME/amplora.git
cd amplora
python -m venv .venv && source .venv/bin/activate
make dev          # editable install with dev tools and pre-commit hooks
make check        # ruff, mypy and the full test suite
```

Everything runs offline with the deterministic `mock` provider, so no API keys are needed
for development or CI.

## Project layout

| Path | Purpose |
|---|---|
| `src/amplora/llm/` | Provider adapters, router, structured output, mock provider |
| `src/amplora/core/` | Agent loop, tool registry, context, memory, brand kit, runtime |
| `src/amplora/skills/` | Marketing skills, one module per discipline |
| `src/amplora/guardrails/` | Compliance, readability and PII redaction |
| `src/amplora/integrations/` | Platform connectors (dry-run by default) |
| `src/amplora/api/`, `cli/`, `web/` | REST API, command line and dashboard |
| `tests/` | Pytest suite (HTTP mocked with respx) |
| `scripts/` | Sample data, demo server, README asset rendering |

## Adding a skill

1. Pick the module for the discipline in `src/amplora/skills/` (or create one and import it
   in `skills/__init__.py`).
2. Define a pydantic params model. Field descriptions become the JSON Schema the LLM sees,
   so make them precise.
3. Decorate an async function `(ctx, params)` with `@skill(...)`, choosing a category from
   `core/tools.py::CATEGORIES`. Set `uses_llm=True` if it calls `ctx.generate` or
   `ctx.write`, and `side_effect=True` if it publishes, sends or schedules anything.
4. Put deterministic logic in a pure function and test it directly; keep the skill thin.
5. Never let an LLM invent numbers. Compute metrics in Python and use the model for language.
6. Add tests and run `make check`.

## Adding an LLM provider

Subclass `LLMProvider`, implement `chat()` by converting the neutral `Message`, `ToolSpec`
and `LLMResponse` types, register the class in `llm/factory.py`, add settings to
`config.py` and `.env.example`, and add respx tests for the wire format and error mapping.

## Standards

* Typed code: `mypy` must pass with `disallow_untyped_defs`.
* `ruff check` and `ruff format --check` must pass.
* Tests must not touch the network; mock HTTP with `respx`.
* Side effects stay behind the approval gate and dry-run mode. No exceptions.
* The README follows a house style with no hyphens, dashes or emoji. The CI job
  `python scripts/check_readme.py` enforces it.

## Commit messages

Use the imperative mood and keep the subject under 72 characters, for example
`Add TikTok ads export` or `Fix Gemini nullable schema conversion`.
