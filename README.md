# AI Talent Agent for Brand Deals

An AI manager for content creators: it handles brand outreach, qualifies offers, negotiates fee and terms, closes inside the creator's rules, and escalates everything else for approval.

This repository is at the **system-context scaffold** stage. The runtime, database wiring, single-origin frontend, health checks, and quality gates are in place. The domain model, authentication, model gateway, negotiation graph, and product screens are next.

## Quickstart

```bash
cp .env.example .env
docker compose up --build
```

Open <http://localhost:8000>. The app starts with empty model keys; fill `OPENAI_API_KEY` and `GEMINI_API_KEY` when the gateway is implemented.

Postgres is exposed on `localhost:5433` to avoid colliding with a local Postgres on 5432; `.env.example` uses that port.

The demo login is `demo` / `change-me` once authentication lands. Until then, the app exposes health and system metadata only.

## Local development

### Backend

```bash
docker compose up -d db
cd backend
uv sync
uv run uvicorn app.main:app --reload
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Vite runs on <http://localhost:5173> and proxies `/api`, `/healthz`, and `/readyz` to the backend.

## Health and metadata

| Endpoint | Purpose |
|---|---|
| `GET /healthz` | Process liveness |
| `GET /readyz` | Database readiness |
| `GET /api/v1/system/info` | App name, version, environment |

## Configuration

Every environment variable is listed in [`.env.example`](.env.example). The important groups:

- **Database:** `DATABASE_URL`
- **Demo login:** `DEMO_USERNAME`, `DEMO_PASSWORD`
- **Primary model:** `OPENAI_API_KEY`, `LLM_PRIMARY_*`
- **Fallback model:** `GEMINI_API_KEY`, `LLM_FALLBACK_*`
- **Observability:** `SENTRY_*`
- **Sessions and limits:** `SESSION_*`, `MAX_MESSAGE_CHARS`

Environment variables are read only through `backend/app/config.py`. Model IDs and effort levels are configuration, not code.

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
uv run pytest

cd ../frontend
npm run lint
npm run format:check
npm run build
```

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
| Demo authentication and sessions | Next |
| Provider gateway and streaming | Next |
| DB-backed agent tools, persistence, and approval resume | Next |
| Brand and creator workspaces | Next |
| Deployment URL | Pending |
