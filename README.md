# AI Talent Agent for Brand Deals

An AI talent manager for content creators. It handles inbound brand deals, qualifies the brand, negotiates fee and usage terms, closes only inside the creator's rules, escalates exceptions for creator approval, and resumes the conversation from the creator's decision.

The project is a complete, deployed product surface: a deterministic negotiation core, DeepSeek-powered drafting and extraction, an approval-gated close, private creator decision workflow, live token streaming, provider fallback, role-scoped APIs, and a brand/creator React UI.

**Live demo:** <https://web-production-b2b35b41.up.railway.app> · login `demo` / `change-me`

> The demo uses the submitter's DeepSeek key stored only in server-side environment variables. No API key is exposed to the browser. The demo database is for portfolio use; treat it as public and do not send confidential information.

## Why this project is interesting

- **Rules compute, the model communicates.** Prices, fees, policy checks, close decisions, term hashes, and agreement records are deterministic. DeepSeek Chat handles term extraction and drafting; DeepSeek Reasoner is the automatic fallback.
- **Approval is a private channel.** Creator notes never enter the brand transcript. A hidden resume marker triggers the agent; the brand API filters decision and legacy resume rows. Approvals, rejections, and instructions resume the agent from persisted state in a separate request.
- **Instructions become structured terms.** A creator can answer `Counter at $1,000 for the Reel. Do not accept $800.` The worker extracts the proposed change, merges it with the approval's terms, produces a new quote, and never exposes the private note.
- **Closing is guarded.** Brand messages cannot close the deal when acceptance is negated (`We can't accept…`), when the sender impersonates the creator, when the message asks for a recap, or when the stated amount does not match the current quote. A closed agreement uses the exact terms from the accepted quote.
- **Long conversations keep canonical state.** Payment terms, go-live window, and talking points are carried in the deal sheet and recap prompt rather than being lost in recent-message truncation.
- **Operational hardening.** Single-origin Docker image, CI-gated Railway deployment, CSRF/session security, rate limits, audit logs, Sentry redaction, token streaming over SSE, circuit breakers, idempotent replay, and restart recovery.

## Evaluation-driven revision

The first submission was reviewed in a live persona test. The feedback identified concrete failures, all of which are addressed in this revision with regression tests and live smoke runs:

| Finding | Revision |
|---|---|
| Creator answers were ignored or still produced “checking”; only rejection worked | Structured instruction extraction and merging; approve/reject/instruct each have explicit prompt and resume behavior |
| Creator private notes appeared in the brand chat | Decision notes live only in `approval_decisions.free_text`; public transcript rows are hidden and legacy resume rows are filtered |
| “We can't accept $1,200” and creator impersonation closed deals; recap requests misrouted | Shared intent guards for negated acceptance, impersonation, recap, and amount matching against the current quote |
| Recorded agreement could differ from the accepted quote | Acceptance uses the current quoted deal-sheet terms; cash/usage totals must match |
| Long conversations lost payment, go-live, and talking points | Canonical deal terms retain payment terms, launch window, and talking points; recap prompts use them |
| Licensing sentence repeated in nearly every reply; unapproved extras promised | Prompt rewritten to answer the actual question, mention usage/licenses only when relevant, and never promise tagging, draft review, or extras not in the quote |
| Flow felt disjointed | Private decision queue, cleaner brand transcript, explicit approval-resume states, and a deterministic “checking” reply only while approval is actually pending |

Full details: [`docs/evals/`](docs/evals/) and [`DECISIONS.md`](DECISIONS.md).

## Model stack

- **Primary:** `deepseek-chat` via DeepSeek's DeepSeek-compatible `/chat/completions` API.
- **Fallback:** `deepseek-reasoner`, enabled automatically after provider failure/circuit open.
- **One key:** `DEEPSEEK_API_KEY`; base URL and model IDs are configuration.
- Both models support streaming and usage accounting. Prompts and model IDs are environment-configured in `.env.example`.

The historical architecture records are kept in [`docs/hld/`](docs/hld/). Some earlier ADRs describe the original provider choice; ADR-003 and the model stack above reflect the final DeepSeek implementation.

## Product walkthrough

1. Sign in and open **Brand desk**.
2. Start a conversation with Lucía or Tomás. A below-floor offer creates a pending approval; the agent replies that it is checking with the creator.
3. Switch to the **creator view** for that creator. Open approvals, inspect the proposed terms and reason, then approve, reject, or send an instruction.
4. Switch back to the brand. The brand sees only the creator's outcome in the negotiation; private notes never appear. Approval confirms the exact terms; instruction presents a revised counter without closing; rejection keeps the quote open.
5. If the brand accepts the current quoted total, the conversation closes and the agreement is recorded. Ask for a recap at any time to see canonical payment, go-live, and talking-point terms.
6. Open **Closed deals** to inspect final terms and uplift.

## Local run

```bash
cp .env.example .env
# Put DEEPSEEK_API_KEY in .env; never commit it.
docker compose up --build
```

Open <http://localhost:8000>. The single command starts the API, PostgreSQL with seed data, and the built frontend. Demo login: `demo` / `change-me`. Postgres is exposed on `localhost:5433`.

### Local development

```bash
docker compose up -d db
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

```bash
cd frontend
npm install
npm run dev
```

Vite runs on <http://localhost:5173> and proxies `/api`, `/healthz`, and `/readyz` to the backend.

## API overview

Base path: `/api/v1`.

- `POST /auth/login` sets the session cookie and returns a CSRF token.
- Mutations require `X-CSRF-Token` from login or `GET /auth/me`.
- Resources: auth and acting role, creators, rate cards/rules/voice, conversations and messages, live deal sheets, approvals and decisions, agreements, post-close amendments, idempotency replay, system info.
- `GET /conversations/{id}/events` streams token deltas, message lifecycle, deal-sheet, approval, status, and error events.
- Agent runs execute in a background worker. Runs left in progress are recovered from PostgreSQL after a restart.

| Endpoint | Purpose |
|---|---|
| `GET /healthz` | Process liveness |
| `GET /readyz` | Database readiness |
| `GET /api/v1/system/info` | App name, version, environment |

## Configuration

All configuration is read in `backend/app/config.py`; `.env.example` lists every variable with safe defaults.

| Variable | Required | Purpose |
|---|---|---|
| `APP_ENV` | yes | `development`, `test`, or `production` |
| `APP_ORIGIN` | yes | Public origin for CSRF, cookies, and the single-origin app |
| `APP_VERSION` | yes | Health/version and Sentry release |
| `PORT` | yes | Uvicorn port |
| `LOG_LEVEL` | yes | `INFO` in production |
| `DATABASE_URL` | yes | PostgreSQL URL; `postgres://` is normalized to asyncpg |
| `DEMO_USERNAME` | yes | Demo login |
| `DEMO_PASSWORD` | yes | Demo password |
| `DEEPSEEK_API_KEY` | yes | DeepSeek server-side key |
| `DEEPSEEK_BASE_URL` | no | DeepSeek API base, default `https://api.deepseek.com` |
| `LLM_PRIMARY_PROVIDER` | yes | `deepseek` |
| `LLM_PRIMARY_MODEL` | yes | `deepseek-chat` |
| `LLM_PRIMARY_EFFORT` | yes | Effort recorded for primary calls |
| `LLM_FALLBACK_PROVIDER` | yes | `deepseek` |
| `LLM_FALLBACK_MODEL` | yes | `deepseek-reasoner` |
| `LLM_FALLBACK_EFFORT` | yes | Effort recorded for fallback calls |
| `LLM_FALLBACK_ENABLED` | yes | Enable fallback after primary failure |
| `LLM_TEMPERATURE` | no | Omit for reasoning models |
| `LLM_MAX_OUTPUT_TOKENS` | yes | Per-call output cap |
| `LLM_PRIMARY_TIMEOUT_SECONDS` | yes | Primary total timeout |
| `LLM_FALLBACK_TIMEOUT_SECONDS` | yes | Fallback total timeout |
| `LLM_PRIMARY_TTFT_TIMEOUT_SECONDS` | yes | Primary first-token timeout |
| `LLM_FALLBACK_TTFT_TIMEOUT_SECONDS` | yes | Fallback first-token timeout |
| `LLM_PRIMARY_RETRIES` | yes | Retries before fallback |
| `LLM_*_INPUT_PRICE`, `LLM_*_CACHED_INPUT_PRICE`, `LLM_*_OUTPUT_PRICE` | no | USD per 1M tokens for cost accounting |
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

`.env` is gitignored. Never commit API keys. Change `.env`/Railway variables and restart to swap models or prices.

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

The Railway service runs the single-origin Docker image with Railway PostgreSQL. Migrations and seed run from the container entrypoint after the health check. Railway's **Wait for CI** setting is enabled, so the service deploys only after GitHub Actions passes.

Manual Railway setup:

- `DATABASE_URL=${{Postgres.DATABASE_URL}}`
- `APP_ENV=production`
- `APP_ORIGIN=https://<public-domain>`
- `DEEPSEEK_API_KEY=<server-side key>` plus model settings from `.env.example`
- `RUN_MIGRATIONS_ON_STARTUP=true`, `SEED_ON_STARTUP=true`

## Repository layout

```text
backend/
  app/
    agent/          # graph nodes, intent guards, extraction, prompts, worker, gateways
    api/            # routers and dependency injection
    commands/       # domain mutations
    controllers/    # request handlers
    queries/        # async SQLAlchemy reads
    db/             # session, models, Alembic migrations, seed
    rules/          # pricing, discount, escalation, close, terms, inbox scoring
    workflows/      # conversation and approval orchestration
  tests/            # unit, API, worker, approval resume, evaluator regressions
frontend/           # React + TypeScript single-origin SPA
docs/               # HLD, ADRs, evaluation notes
```

## License

MIT. See [`LICENSE`](LICENSE).
