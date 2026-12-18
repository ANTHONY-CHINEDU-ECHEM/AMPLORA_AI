# Configuration

All settings are environment variables prefixed with `AMPLORA_`, also read from a `.env`
file in the working directory. Empty values are ignored, so a copied `.env.example` is safe
to use as is. Lists accept comma-separated values or JSON arrays.

Run `amplora init` to create a starter `.env` and `brand.yaml`, then `amplora doctor` to
verify the result.

## General

| Variable | Default | Description |
|---|---|---|
| `AMPLORA_ENV` | `development` | `development`, `test` or `production` |
| `AMPLORA_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `AMPLORA_LOG_JSON` | `false` | One JSON object per log line (for log shippers) |
| `AMPLORA_DATA_DIR` | `.amplora` | Database, exports and reports |
| `AMPLORA_LOCALE` | `en-GB` | Passed to every prompt |
| `AMPLORA_BRAND_FILE` | unset | Path to a brand kit YAML file |

## LLM

| Variable | Default | Description |
|---|---|---|
| `AMPLORA_PROVIDER` | `mock` | Primary provider |
| `AMPLORA_FALLBACK_PROVIDERS` | empty | Ordered fallbacks |
| `AMPLORA_MAX_TOKENS` | `2048` | Default output budget per call |
| `AMPLORA_TEMPERATURE` | unset | Use the model default when unset |
| `AMPLORA_REQUEST_TIMEOUT` | `90` | Seconds per HTTP call |
| `AMPLORA_MAX_RETRIES` | `2` | Retries for retryable errors |
| `AMPLORA_PRICING_FILE` | unset | Optional price book for cost estimates |
| `AMPLORA_<PROVIDER>_API_KEY`, `_MODEL`, `_BASE_URL` | see `.env.example` | Per-provider settings |

## Agent safety

| Variable | Default | Description |
|---|---|---|
| `AMPLORA_AGENT_MAX_STEPS` | `10` | Tool-calling iterations per run |
| `AMPLORA_DRY_RUN` | `true` | Connectors describe requests instead of sending them |
| `AMPLORA_AUTO_APPROVE` | `false` | Execute publishing tools without human approval |
| `AMPLORA_REDACT_PII` | `true` | Redact personal data before it reaches a provider |
| `AMPLORA_ALLOW_WEB_FETCH` | `true` | Allow audits to fetch public URLs |

## API server

| Variable | Default | Description |
|---|---|---|
| `AMPLORA_API_KEY` | unset | Require `X-API-Key` on every `/api/v1` route |
| `AMPLORA_CORS_ORIGINS` | `http://localhost:8000` | Allowed browser origins |
| `AMPLORA_DATABASE_URL` | SQLite in data dir | Any SQLAlchemy URL, e.g. PostgreSQL |
| `AMPLORA_SCHEDULER_ENABLED` | `false` | Publish due posts in the background |
| `AMPLORA_SCHEDULER_INTERVAL_SECONDS` | `60` | Scheduler tick |

## Brand kit

The brand kit is injected into every prompt and drives the compliance checker. See
`examples/brand.yaml` for every field: identity, audience, value propositions, products,
competitors, voice (tone, do and don't lists, banned words, preferred terms, reading ease
target, emoji, spelling), compliance (regions, regulated sector, required disclaimers,
postal address for email footers), social handles and default hashtags.

It can also be edited in the dashboard (**Settings**) or with `PUT /api/v1/brand`.
