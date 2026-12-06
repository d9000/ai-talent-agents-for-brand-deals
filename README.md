# AI Talent Agent for Brand Deals

An AI manager for content creators: it handles brand outreach, qualifies offers, negotiates fee and terms, closes inside the creator's rules, and escalates everything else for approval.

The app is implemented end to end: deterministic negotiation rules, approval-gated closing, live agent streaming with provider fallback, role-scoped product APIs, and the brand/creator UI. Approval decisions resume the agent from persisted state in a separate request. The remaining delivery item is the public deployment URL.

## Quickstart

```bash
cp .env.example .env
docker compose up --build
```

Open <http://localhost:8000>. Fill `OPENAI_API_KEY` and `GEMINI_API_KEY` in `.env` before starting if you want live agent replies.

Postgres is exposed on `localhost:5433` to avoid colliding with a local Postgres on 5432; `.env.example` uses that port.

The demo login is `demo` / `change-me`. Sign in through the app; API sessions are cookie-based.

## Local development

### Backend

```bash
docker compose up -d db
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Vite runs on <http://localhost:5173> and proxies `/api`, `/healthz`, and `/readyz` to the backend.

## API

Base path: `/api/v1`.

- `POST /auth/login` sets the session cookie and returns the CSRF token.
- Mutations require `X-CSRF-Token` from login or `GET /auth/me`.
- Implemented: auth and role switching, creators, rate cards/rules/voice, conversations and messages, deal-sheet reads, approvals and decisions, agreements, and the SSE heartbeat.
- Agent runs execute in a background worker through the provider gateway; set both API keys for live replies. SSE streams token deltas, message completion, deal-sheet, approval, and error events. Without keys the agent publishes a model-unavailable error.

## Health and metadata

| Endpoint | Purpose |
|---|---|
| `GET /healthz` | Process liveness |
| `GET /readyz` | Database readiness |
| `GET /api/v1/system/info` | App name, version, environment |

## Configuration

Every environment variable is listed in [`.env.example`](.env.example). The important groups:

Environment variables are read only through `backend/app/config.py`. Model IDs and effort levels are configuration, not code.

| Variable | Required | Purpose |
|---|---|---|
| `APP_ENV` | yes | `development`, `test`, or `production` |
| `APP_ORIGIN` | yes | Public origin for CSRF, cookies, and the single-origin app |
| `APP_VERSION` | yes | Health/version and Sentry release |
| `PORT` | yes | Uvicorn port |
| `LOG_LEVEL` | yes | `INFO` in production |
| `DATABASE_URL` | yes | PostgreSQL URL; `postgres://` and `postgresql://` are normalized to asyncpg |
| `DEMO_USERNAME` | yes | Demo login |
| `DEMO_PASSWORD` | yes | Demo password; published in this README |
| `OPENAI_API_KEY` | primary | OpenAI server-side key |
| `OPENAI_BASE_URL` | no | OpenAI API base |
| `LLM_PRIMARY_PROVIDER` | yes | `openai` |
| `LLM_PRIMARY_MODEL` | yes | `gpt-6.2-sol` |
| `LLM_PRIMARY_EFFORT` | yes | `high` |
| `GEMINI_API_KEY` | fallback | Google server-side key |
| `GEMINI_BASE_URL` | no | Gemini API base |
| `LLM_FALLBACK_PROVIDER` | yes | `google` |
| `LLM_FALLBACK_MODEL` | yes | `gemini-4-hydrogen` |
| `LLM_FALLBACK_EFFORT` | yes | `xhigh` |
| `LLM_FALLBACK_ENABLED` | yes | `true` in production |
| `LLM_TEMPERATURE` | no | Omit for reasoning models |
| `LLM_MAX_OUTPUT_TOKENS` | yes | Per-call output cap |
| `LLM_PRIMARY_TIMEOUT_SECONDS` | yes | Primary total timeout |
| `LLM_FALLBACK_TIMEOUT_SECONDS` | yes | Fallback total timeout |
| `LLM_PRIMARY_TTFT_TIMEOUT_SECONDS` | yes | Primary first-token timeout |
| `LLM_FALLBACK_TTFT_TIMEOUT_SECONDS` | yes | Fallback first-token timeout |
| `LLM_PRIMARY_RETRIES` | yes | Retries before fallback |
| `LLM_PRIMARY_INPUT_PRICE` | no | Primary input $/1M tokens |
| `LLM_PRIMARY_CACHED_INPUT_PRICE` | no | Primary cached input $/1M tokens |
| `LLM_PRIMARY_OUTPUT_PRICE` | no | Primary output $/1M tokens |
| `LLM_FALLBACK_INPUT_PRICE` | no | Fallback input $/1M tokens |
| `LLM_FALLBACK_CACHED_INPUT_PRICE` | no | Fallback cached input $/1M tokens |
| `LLM_FALLBACK_OUTPUT_PRICE` | no | Fallback output $/1M tokens |
| `LLM_CIRCUIT_FAILURES` | yes | Failures before circuit opens |
| `LLM_CIRCUIT_COOLDOWN_SECONDS` | yes | Circuit cooldown |
| `SENTRY_DSN` | no | Empty disables Sentry |
| `SENTRY_ENVIRONMENT` | yes | Sentry environment |
| `SENTRY_TRACES_SAMPLE_RATE` | no | Sentry trace sample |
| `SESSION_IDLE_MINUTES` | yes | Idle session timeout |
| `SESSION_ABSOLUTE_HOURS` | yes | Absolute session timeout |
| `SESSION_TOUCH_SECONDS` | yes | Active-session refresh interval |
| `MAX_MESSAGE_CHARS` | yes | Inbound message cap, default 4000 |
| `SEED_ON_STARTUP` | yes | Run idempotent seed on startup |
| `RUN_MIGRATIONS_ON_STARTUP` | yes | Run Alembic before Uvicorn |
| `FRONTEND_DIST_DIR` | no | Override the built frontend path |

`.env.example` contains the same names with safe placeholders.

## Model choice

The app uses OpenAI GPT-6.2 Sol as the primary model and Google Gemini 4 Hydrogen as the fallback. Both model IDs and reasoning effort levels are environment-configured. The decision and price comparison are recorded in [`DECISIONS.md`](DECISIONS.md) ADR-003 and ADR-005.

## Repository layout

```text
backend/
  app/
    api/            # routers and dependency injection
    controllers/    # anemic request handlers
    schemas/        # Pydantic boundary models
    queries/        # async SQLAlchemy reads
    db/             # session, models, Alembic migrations
    middleware/     # request IDs
    lib/            # logging, Sentry, problem responses
    types/          # Result and domain errors
  tests/
frontend/
  src/              # React shell
docs/hld/           # system context, architecture, agent, data, API, UI, security
```

## Quality gates

```bash
cd backend
uv run ruff format --check .
uv run ruff check .
uv run mypy app
uv run lint-imports
uv run pytest --cov=app --cov-report=term-missing

cd ../frontend
npm run lint
npm run format:check
npm run build
```

## Deployment

Live demo: <https://web-production-b2b35b41.up.railway.app> · login `demo` / `change-me`.

The Railway service runs the single-origin Docker image with Railway Postgres. The configured primary is OpenAI GPT-6.2 Sol and the fallback is Gemini 4 Hydrogen. Both are live: the deployed app has been verified on GPT-6.2 Sol with automatic fallback available. Migrations and seed run from the container entrypoint.

### GitHub status

The Railway `web` service is connected to `d9000/ai-talent-agents-for-brand-deals` on `main`. Railway **Wait for CI** is enabled, so pushes deploy only after the GitHub Actions workflow succeeds.

### Manual Railway deployment

`railway.json` builds the single-origin Docker image and checks `/readyz`. Create one web service from this repository and one PostgreSQL service, then set:

- `DATABASE_URL=${{Postgres.DATABASE_URL}}` (the app normalizes Railway's `postgres://` URL)
- `APP_ENV=production`
- `APP_ORIGIN=https://<public-domain>`
- `OPENAI_API_KEY`, `GEMINI_API_KEY`, and the model settings from `.env.example`
- `RUN_MIGRATIONS_ON_STARTUP=true`, `SEED_ON_STARTUP=true`

Enable Railway's **Wait for CI** setting on the service so it deploys only after the GitHub Actions workflow passes. The app serves the SPA and API from the same origin; no separate frontend service is needed.

## Status

| Area | Status |
|---|---|
| Runtime and health checks | Done |
| Single-origin Docker build | Done |
| PostgreSQL readiness | Done |
| Architecture contracts (gateway, SSE, agent) | Done |
| Domain schema and migrations | Done |
| Idempotent seed (creators, rate cards, conversations) | Done |
| Agent rules and deterministic LangGraph core | Done |
| HTTP API contracts (auth, creators, conversations, approvals) | Done |
| Brand and creator UI | Done |
| Provider gateway, retry/fallback, circuit breaker, agent worker, SSE | Done (live keys required) |
| Idempotency-key replay | Done |
| Security controls (sessions, CSRF, headers, limits, audit logs) | Done |
| Approval decision resumes the agent from persisted state | Done |
| Deployment URL | https://web-production-b2b35b41.up.railway.app |
