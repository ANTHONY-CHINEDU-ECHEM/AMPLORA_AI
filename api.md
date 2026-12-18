# REST API

Start the server with `amplora serve` (or `docker compose up`). Interactive OpenAPI docs are
at `/docs` and ReDoc at `/redoc`. All routes below are prefixed with `/api/v1` and require
`X-API-Key` when `AMPLORA_API_KEY` is set. `GET /health` is always open.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness probe |
| GET | `/info` | Version, provider chain, safety switches, counters |
| GET | `/providers` | Readiness of every LLM provider |
| GET | `/integrations` | Connector status and mode |
| GET, PUT | `/brand` | Read or replace the brand kit |
| POST | `/agent/run` | Run the agent to completion |
| POST | `/agent/stream` | Run the agent and stream Server-Sent Events |
| GET | `/runs`, `/runs/{id}` | Run history and full traces |
| GET | `/skills`, `/skills/{name}` | Skill catalogue with JSON Schemas |
| POST | `/skills/{name}/invoke` | Run one skill directly |
| POST | `/analytics/upload` | Analyse an uploaded campaign CSV |
| POST | `/campaigns` | Campaign autopilot from a brief |
| GET | `/campaigns`, `/campaigns/{id}` | Saved campaign plans |
| GET | `/artifacts`, `/artifacts/{id}` | Saved work products (filter by `kind`) |
| GET | `/actions` | Publishing actions (filter by `status`) |
| POST | `/actions/{id}/approve` | Approve and execute |
| POST | `/actions/{id}/reject` | Reject with a reason |
| GET | `/schedule` | Scheduled posts |
| POST | `/schedule/run` | Publish posts that are due now |
| GET, POST | `/memory` | Search (`?q=`) or add long-term notes |

## Examples

Run the agent:

```bash
curl -s localhost:8000/api/v1/agent/run \
  -H 'Content-Type: application/json' \
  -d '{"goal": "Write three LinkedIn posts about our spring cohort"}'
```

Stream events:

```bash
curl -N localhost:8000/api/v1/agent/stream \
  -H 'Content-Type: application/json' \
  -d '{"goal": "Audit the SEO of https://example.com"}'
```

```
event: tool_call
data: {"type": "tool_call", "run_id": "…", "step": 1, "data": {"tool": "seo_audit_page", "arguments": {…}}}
```

Invoke a skill:

```bash
curl -s localhost:8000/api/v1/skills/ab_sample_size/invoke \
  -H 'Content-Type: application/json' \
  -d '{"arguments": {"baseline_rate": 0.04, "minimum_detectable_effect": 0.1, "daily_visitors": 3000}}'
```

## Errors

Errors return `{"error": "<ExceptionName>", "detail": "<message>"}`:

| Status | Meaning |
|---|---|
| 400 | Amplora rejected the operation (e.g. approving an action twice) |
| 401 | Missing or invalid `X-API-Key` |
| 404 | Unknown run, artifact, campaign, action or skill |
| 422 | Request validation failed |
| 502 | The LLM provider failed or rejected the request |

Skill invocations always return HTTP 200 with `ok: false` and an `error` when the skill
itself fails, so callers can treat skill errors as data.

## Headers

Every response carries `X-Request-ID` (echoed if you send one), `X-Response-Time-ms`,
`X-Content-Type-Options: nosniff` and `Referrer-Policy: same-origin`.
