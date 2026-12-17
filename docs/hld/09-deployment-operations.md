# 09 — Deployment and Operations

**Status:** Draft v0.1

---

## 9.1 Environments

| Environment | Purpose | Runtime |
|---|---|---|
| Local | Development and demo rehearsal | Docker Compose, one command |
| Production | Evaluator and founder demo | Railway single-origin container + Railway Postgres |
| CI | Lint, typecheck, tests, image build | GitHub Actions |

No staging environment for the seven-day build; production is the demo. Changes are validated locally and in CI before deploy.

## 9.2 Local runtime

```text
docker compose up
```

Services:

```mermaid
flowchart LR
    User[Browser :8000] --> Web[web container<br/>FastAPI + built SPA]
    Web --> DB[(postgres:16)]
    Web --> Primary[Primary model API]
    Web -. fallback .-> Fallback[Fallback model API]
    Web -. errors .-> Sentry[Sentry]
```

- `web` builds the React app in a Node stage and copies the static files into the Python image. FastAPI serves `/api/v1` and the SPA fallback.
- `db` is PostgreSQL 16 with a named volume and a healthcheck.
- The API entrypoint waits for Postgres, runs `alembic upgrade head`, runs the idempotent seed, then starts Uvicorn.
- One command starts API, database, and UI. No separate frontend container in the default path.
- For frontend hot reload, run Vite locally and point it at `http://localhost:8000`; this is a developer convenience, not the required path.

Local prerequisites: Docker with Compose, Node 22+ for the frontend build, uv for backend tooling.

## 9.3 Production topology

```mermaid
flowchart LR
    Client[Browser] -->|HTTPS| Edge[Railway edge / TLS]
    Edge --> App[Railway web service<br/>single container]
    App --> PG[(Railway PostgreSQL)]
    App --> Primary[Primary model API]
    App -. fallback .-> Fallback[Fallback model API]
    App -. errors .-> Sentry[Sentry]
```

- One Railway web service built from the repository Dockerfile.
- One Railway PostgreSQL service.
- HTTPS and HSTS at the platform edge.
- One instance. SSE and the in-process circuit breaker assume a single instance.
- No CORS: the SPA is served by the same origin as the API.
- The deployment URL, login, and model used are written in the README at delivery.

## 9.4 Environment variables

| Variable | Required | Purpose |
|---|---|---|
| `APP_ENV` | yes | `development`, `production` |
| `APP_ORIGIN` | yes | Public origin for Origin checks and cookies |
| `APP_VERSION` | yes | Sentry release and health output |
| `PORT` | yes | Uvicorn port |
| `DATABASE_URL` | yes | PostgreSQL connection string |
| `DEMO_USERNAME` | yes | Demo login |
| `DEMO_PASSWORD` | yes | Demo password, published in README |
| `DEEPSEEK_API_KEY` | yes | Primary provider key |
| `DEEPSEEK_BASE_URL` | no | Primary API base URL |
| `LLM_PRIMARY_PROVIDER` | yes | `deepseek` |
| `LLM_PRIMARY_MODEL` | yes | `deepseek-chat` |
| `LLM_PRIMARY_EFFORT` | yes | `high` |
| `DEEPSEEK_API_KEY` | yes | Fallback provider key |
| `DEEPSEEK_BASE_URL` | no | Fallback API base URL |
| `LLM_FALLBACK_PROVIDER` | yes | `deepseek` |
| `LLM_FALLBACK_MODEL` | yes | `deepseek-reasoner` |
| `LLM_FALLBACK_EFFORT` | yes | `xhigh` |
| `LLM_FALLBACK_ENABLED` | yes | `true` in production |
| `LLM_TEMPERATURE` | no | Optional; omit for reasoning models |
| `LLM_MAX_OUTPUT_TOKENS` | yes | Per-call cap |
| `LLM_PRIMARY_TIMEOUT_SECONDS` | yes | Primary total timeout |
| `LLM_FALLBACK_TIMEOUT_SECONDS` | yes | Fallback total timeout |
| `LLM_PRIMARY_TTFT_TIMEOUT_SECONDS` | yes | Primary first-token timeout |
| `LLM_FALLBACK_TTFT_TIMEOUT_SECONDS` | yes | Fallback first-token timeout |
| `LLM_PRIMARY_RETRIES` | yes | Retries before fallback |
| `LLM_PRIMARY_INPUT_PRICE` | no | USD per 1M input tokens |
| `LLM_PRIMARY_CACHED_INPUT_PRICE` | no | USD per 1M cached input tokens |
| `LLM_PRIMARY_OUTPUT_PRICE` | no | USD per 1M output tokens |
| `LLM_FALLBACK_INPUT_PRICE` | no | USD per 1M input tokens |
| `LLM_FALLBACK_CACHED_INPUT_PRICE` | no | USD per 1M cached input tokens |
| `LLM_FALLBACK_OUTPUT_PRICE` | no | USD per 1M output tokens |
| `LLM_CIRCUIT_FAILURES` | yes | Failures before opening circuit |
| `LLM_CIRCUIT_COOLDOWN_SECONDS` | yes | Circuit cooldown |
| `SENTRY_DSN` | no | Empty disables Sentry |
| `SENTRY_ENVIRONMENT` | yes | `production` |
| `SENTRY_TRACES_SAMPLE_RATE` | no | Tracing sample rate |
| `SESSION_IDLE_MINUTES` | yes | Idle timeout |
| `SESSION_ABSOLUTE_HOURS` | yes | Absolute timeout |
| `SESSION_TOUCH_SECONDS` | yes | How often an active session refreshes `last_seen_at` |
| `MAX_MESSAGE_CHARS` | yes | Inbound cap, default 4000 |
| `LOG_LEVEL` | yes | `INFO` in production |
| `SEED_ON_STARTUP` | yes | `true` for the demo |
| `RUN_MIGRATIONS_ON_STARTUP` | yes | `true` for the demo |

`.env.example` contains every name with safe placeholders. `.env` is gitignored.

## 9.5 Migrations and seed

- Alembic is the only schema authority. No `create_all` at runtime.
- The container entrypoint runs `alembic upgrade head` before the app starts.
- The seed is idempotent and keyed by creator slug, rate card version, brand name, and seed conversation key.
- Running the seed twice does not duplicate creators, deals, or conversations.
- A production deploy can run the same entrypoint; migrations are forward-only.
- Destructive migrations are avoided during the demo. If one is unavoidable, take a snapshot first.

## 9.6 CI/CD

GitHub Actions on every push and pull request:

1. Backend: `ruff format --check`, `ruff check`, `mypy`, `lint-imports`, and `pytest --cov=app` against a PostgreSQL service. Coverage must stay above 90%; the build fails below the configured threshold.
2. Frontend: install, lint, typecheck, `vitest`, build.
3. Docker: build the production image.
4. On `main`: Railway deploys the image; the release runs migrations and seed.

No secrets in CI logs. Provider keys are not required for unit and integration tests; the model is faked. A separate optional workflow can run live persona evals with repository secrets, but it is not required for every push.

## 9.7 Observability

### Logs

- `structlog` JSON in production, console in development.
- Bind `request_id`, `conversation_id`, `creator_id`, `agent_run_id`.
- Log state transitions, tool names, provider/model, fallback, latency, token counts, and error codes.
- Never log prompts, full message bodies at info, keys, cookies, or CSRF tokens.

### Sentry

- Backend exceptions and model fallback events.
- Tags: environment, release, provider, model, error class, endpoint.
- Extras: conversation ID, agent run ID, retryable flag.
- Alerts: fallback rate above threshold, both-provider failure, error rate spike, DB connection failures.

### Health

- `GET /healthz`: process alive.
- `GET /readyz`: database reachable and migrations applied.
- Neither endpoint requires auth; neither returns secrets.

### Agent run records

`agent_runs` is the cost and reliability ledger: provider, model, fallback, tokens, cost, latency, status. A simple aggregate query powers a private debug view if needed.

## 9.8 Runbook

### Fallback spike

1. Check Sentry for the primary error class.
2. Confirm DeepSeek status and quota.
3. If the DeepSeek account is out of balance, top up or rotate `DEEPSEEK_API_KEY`; fallback to DeepSeek Reasoner requires the same account to be funded.
4. Watch latency and quality; the fallback is not the target model.

### Both providers fail

1. Sentry shows both error classes.
2. The API returns 503 and the brand message is persisted.
3. Check provider status, keys, and network egress.
4. Retry the conversation from the UI after the provider recovers.

### Database unavailable

1. `/readyz` fails; API returns 503.
2. Check Railway Postgres status and connection limits.
3. Restart the web service only after the database is healthy.
4. Sessions and agent checkpoints survive a restart.

### Migration failure

1. Stop the deploy.
2. Read the Alembic error; do not edit the migration by hand.
3. Restore the previous image if the schema is incompatible.
4. Fix forward with a new migration.

### Key rotation

1. Add the new key in Railway.
2. Redeploy.
3. Revoke the old key after a successful health check.
4. Never commit keys.

### Session issues

1. Clear the cookie and log in again.
2. Check server clock and session TTLs.
3. Expired sessions are deleted; a stuck session can be revoked in the database.

## 9.9 Cost controls

- Login, message, and agent-run rate limits.
- `LLM_MAX_OUTPUT_TOKENS` cap per call.
- Maximum agent rounds per turn.
- Per-run cost recorded; a daily aggregate can trigger a Sentry alert.
- Primary/fallback per ADR-003; the fallback is slower and more expensive per task, so it is never used for cost arbitrage. No unnecessary model calls in tools.
- The demo is protected by login, so strangers cannot burn credits.

## 9.10 Backups and rollback

- Railway Postgres snapshots for the demo.
- RPO: up to the last snapshot. RTO: redeploy the previous image and restore if needed.
- Rollback: redeploy the previous image; forward-only migrations mean a rollback must be schema-compatible.
- Export the seed and agreements before a risky change.

## 9.11 Open items

- Railway free-tier limits versus a small paid tier for demo reliability.
- Final public domain and whether to add a custom domain.
- Daily cost alert threshold.
- Whether to keep the app warm during the evaluation window.
