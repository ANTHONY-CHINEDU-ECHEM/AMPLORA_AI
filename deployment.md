# Deployment

## Docker

```bash
cp .env.example .env        # add provider keys
docker compose up -d --build
open http://localhost:8000
```

The image is multi-stage, runs as an unprivileged user, stores data in the `/data` volume,
logs JSON lines and exposes a health check on `/health`.

Local models: `docker compose --profile local-llm up -d`, then set
`AMPLORA_PROVIDER=ollama` and `AMPLORA_OLLAMA_BASE_URL=http://ollama:11434/v1`.

## Production checklist

* Set `AMPLORA_API_KEY` and put the service behind HTTPS (a reverse proxy or your platform's
  load balancer).
* Restrict `AMPLORA_CORS_ORIGINS` to your dashboard origin.
* Use a managed database with `AMPLORA_DATABASE_URL`, e.g.
  `postgresql+psycopg://user:pass@host/amplora` (install the driver in the image).
* Configure a fallback provider chain for resilience.
* Keep `AMPLORA_AUTO_APPROVE=false`. Turn off dry run only after reviewing receipts.
* Enable the scheduler on exactly one instance (`AMPLORA_SCHEDULER_ENABLED=true`).
* Ship JSON logs (`AMPLORA_LOG_JSON=true`) to your log platform.

## Without Docker

```bash
pip install .
amplora serve --host 0.0.0.0 --port 8000
```

For multiple workers use Uvicorn directly with the factory:

```bash
uvicorn amplora.api.app:app_factory --factory --host 0.0.0.0 --port 8000 --workers 4
```

## Scheduled automation

The `amplora` CLI works well from cron or CI. For example, a weekly report every Monday:

```cron
0 8 * * 1  cd /srv/amplora && amplora analyse exports/last_week.csv --report
```
