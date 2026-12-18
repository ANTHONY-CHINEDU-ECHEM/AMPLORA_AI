# Architecture

Amplora is a layered Python application. Every interface (CLI, REST API, dashboard, Python
SDK) talks to one runtime object, so behaviour is identical everywhere.

```
Interfaces      CLI (Typer) · REST API + SSE (FastAPI) · Dashboard (static SPA) · Python SDK
                                   │
Runtime         Amplora facade ─ settings · brand kit · repository · registry · integrations
                                   │
Agent core      Agent loop ─ AgentContext ─ ToolRegistry ─ MemoryStore (BM25)
                                   │
Skills          14 modules, 45 typed tools (strategy … publishing)
                 │                 │                      │
Guardrails      Compliance · readability · PII redaction  │
                 │                                        │
LLM layer       LLMRouter → OpenAI · Anthropic · Gemini · Mistral · Ollama · compatible · mock
                                                          │
Integrations    Connector hub (dry-run) → WordPress · Mailchimp · LinkedIn · X · Meta · Slack · webhooks · ad exports
Storage         SQLAlchemy → SQLite (default) or any SQLAlchemy URL
```

## Request lifecycle

1. **Goal in.** A goal arrives with an optional session ID, tool category filter, step
   budget or provider override.
2. **Context.** `Agent._system_prompt` combines the Amplora persona, today's date, the brand
   kit (`BrandKit.prompt_block`), the operating protocol, execution mode and the most
   relevant long-term memories (BM25 over stored notes).
3. **Plan.** The `LLMRouter` sends the conversation plus every tool's JSON Schema to the
   primary provider. Retryable failures (429, 5xx, timeouts) fall through to the next
   provider in `AMPLORA_FALLBACK_PROVIDERS`.
4. **Act.** Each requested tool call is validated against its pydantic model. Invalid
   arguments and tool exceptions become structured error results the model can recover from.
   Side-effecting tools are never executed directly unless `AMPLORA_AUTO_APPROVE=true`: they
   create an `ActionRecord` and return `pending_approval`.
5. **Observe.** Results are serialised (truncated at 12,000 characters) and appended as tool
   messages. Artifacts produced by skills are saved and linked to the run.
6. **Repeat or answer.** The loop ends when the model replies without tool calls or when the
   step budget is reached, in which case it is asked for a best-effort final answer.
7. **Persist.** The full trace, token usage, provider and final answer are stored in `runs`.

Every stage emits an `AgentEvent` (`run_started`, `thinking`, `tool_call`, `tool_result`,
`final`, `error`). The CLI renders them with Rich; the API streams them as Server-Sent Events.

## Key design decisions

| Decision | Rationale |
|---|---|
| Neutral message and tool types | Skills and the agent never touch vendor payloads; adding a provider is one adapter. |
| Pydantic models for every tool | One definition gives validation, JSON Schema for the LLM, API docs and dashboard forms. |
| Numbers computed in Python | Budget optimisation, statistics, attribution and KPIs are deterministic and testable; the LLM writes language, not figures. |
| Structured output with repair | JSON is validated against the schema and the validation error is fed back for up to three attempts. |
| Approval gate plus dry run | Two independent switches must both be opened before anything reaches a live channel. |
| Deterministic mock provider | The whole system (tests, CI, demos) runs offline and reproducibly. |
| SQLite by default | Zero setup; the repository layer accepts any SQLAlchemy URL for production databases. |
| Dependency-free dashboard | No build step; it ships inside the wheel and works offline. |

## Data model

| Table | Holds |
|---|---|
| `runs` | Goal, status, step trace, usage, provider, session, error |
| `artifacts` | Work products: blog posts, ads, emails, audits, plans, reports |
| `campaigns` | Campaign plans produced by the autopilot |
| `actions` | Side-effecting tool calls and their approval decisions and results |
| `scheduled_posts` | Approved posts waiting for the scheduler |
| `memories` | Long-term notes retrieved with BM25 |
