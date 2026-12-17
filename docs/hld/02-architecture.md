# 02 — Architecture

**Status:** Draft v0.1

---

## 2.1 Principles

1. **A modular monolith.** One FastAPI deployable, horizontally layered internally. No microservices for a seven-day product.
2. **Deterministic core, probabilistic edges.** Money, rules, authorization, and closing are deterministic Python. The model classifies, drafts, and chooses tools.
3. **Postgres is the product.** Domain tables are the source of truth. LangGraph checkpoints are agent memory only.
4. **Transactions stop at the model boundary.** Persist, commit, run the model, persist. Never hold a transaction across an LLM call.
5. **One origin.** The API serves the built SPA in production, so cookies, CSRF, and SSE are simple.
6. **Fail visibly.** Provider failures go to Sentry and fall back to the configured fallback model; nothing degrades silently.
7. **Every creator-owned query is scoped.** No cross-creator read path exists.

## 2.2 Container view

```mermaid
flowchart TB
    subgraph Browser
        SPA[React 18 SPA<br/>Vite + TypeScript]
    end

    subgraph Server["FastAPI application"]
        API[Routers + controllers]
        AUTH[Auth + sessions]
        WF[Workflows]
        CMD[Commands]
        QRY[Queries]
        RULES[Rules / policies]
        AGENT[LangGraph agent]
        GATE[Model gateway]
        SSE[SSE streamer]
    end

    DB[(PostgreSQL<br/>domain + checkpoints + sessions)]
    PRIMARY[Primary model API<br/>DeepSeek]
    FALLBACK[Fallback model API<br/>DeepSeek Reasoner]
    SENTRY[Sentry]

    SPA -->|REST /api/v1| API
    SPA -->|SSE| SSE
    API --> AUTH
    API --> WF
    API --> QRY
    API --> AGENT
    WF --> CMD
    WF --> QRY
    CMD --> QRY
    CMD --> RULES
    AGENT --> WF
    AGENT --> CMD
    AGENT --> QRY
    AGENT --> GATE
    GATE --> PRIMARY
    GATE -. retryable failure .-> FALLBACK
    GATE -. error event .-> SENTRY
    API --> DB
    WF --> DB
    CMD --> DB
    QRY --> DB
    AGENT --> DB
    SSE --> DB
```

## 2.3 Component responsibilities

| Component | Responsibility | Must not |
|---|---|---|
| React SPA | Brand view, inbox, conversation, deal sheet, creator view, login | Call providers; compute money |
| Routers | Declare endpoints and delegate | Contain business logic |
| Controllers | Parse, authorize, call one workflow/agent entry, map response | Execute SQL or pricing |
| Workflows | Orchestrate commands and queries; own commit/rollback | Call the model inside a transaction |
| Commands | One atomic write; validate through rules; flush only | Commit, call the model |
| Queries | Async reads, explicit selects, creator scoping | Make business decisions |
| Rules | Pricing, escalation, status transitions, close gate | Any I/O |
| Policies | Authorization predicates | Database access |
| Agent | Graph, nodes, tools, prompts, model calls | Bypass workflows or the close gate |
| Model gateway | Provider calls, retries, fallback, Sentry, telemetry | Business logic |
| SSE streamer | Event delivery, heartbeat, reconnect | Invent state |
| Postgres | Domain records, checkpoints, sessions, audit | Be bypassed by the UI |

The backend layering contract is defined in `CODING_STANDARDS.md` section 1 and enforced with `import-linter`.

The model gateway, SSE event, and agent runner contracts live in `app/agent/llm_gateway.py`, `app/lib/sse.py`, and `app/agent/runner.py`. The stub implementations are test doubles, not production providers.

## 2.4 Runtime topology

### Local

```mermaid
flowchart LR
    Dev[Browser] -->|localhost:5173| Vite[Vite dev server]
    Vite -->|proxy /api| API[FastAPI :8000]
    API --> DB[(Postgres :5432)]
    API --> Providers[Primary / fallback APIs]
```

`docker compose up` starts the database, the API, and the frontend. Migrations and seed run automatically on API startup or through a one-shot service. The local model keys come from `.env`.

### Production

```mermaid
flowchart LR
    User[Founder / evaluator] -->|HTTPS| Edge[Railway edge / TLS]
    Edge --> App[Single container<br/>FastAPI + built SPA]
    App --> PG[(Railway Postgres)]
    App --> Primary[Primary model API]
    App -. fallback .-> Fallback[Fallback model API]
    App -. errors .-> Sentry[Sentry]
```

One origin means no CORS configuration, cookies work with `SameSite=Lax`, and SSE needs no special cross-origin handling. The platform terminates TLS.

## 2.5 Inbound message sequence

```mermaid
sequenceDiagram
    autonumber
    participant B as Brand UI
    participant A as FastAPI
    participant W as Workflow
    participant P as PostgreSQL
    participant G as Agent graph
    participant M as Model gateway
    participant D as Primary model
    participant F as Fallback model

    B->>A: POST /api/v1/conversations/{id}/messages<br/>Idempotency-Key
    A->>W: ingest_inbound_message
    W->>P: insert message + agent_run (dedupe)
    W->>P: commit
    A-->>B: 202 + SSE stream URL
    B->>A: GET /api/v1/conversations/{id}/events
    A->>G: run turn (no open transaction)
    G->>M: ainvoke / astream
    M->>D: request
    D-->>M: tokens / tool calls
    M-->>G: stream
    G->>W: tool side effects via commands
    W->>P: persist + commit
    G-->>A: events
    A-->>B: message.delta
    A-->>B: deal_sheet.updated
    A-->>B: message.completed
    Note over M,F: On retryable primary failure,<br/>the gateway reports to Sentry and falls back to the configured fallback model<br/>before the first streamed token.
```

The SSE stream may open before the agent run or after the inbound message is accepted. The exact endpoint shape is in [05-api-contracts.md](05-api-contracts.md).

## 2.6 Creator approval resume

```mermaid
sequenceDiagram
    autonumber
    participant C as Creator UI
    participant A as FastAPI
    participant W as Workflow
    participant P as PostgreSQL
    participant G as Agent graph

    G->>W: create approval request (terms snapshot + hash)
    W->>P: persist approval + conversation status
    A-->>C: approval.requested
    C->>A: POST /approvals/{id}/decision
    A->>W: record decision (CSRF checked)
    W->>P: persist decision + commit
    A->>G: resume(thread_id)
    G->>P: load checkpoint + domain state
    G->>W: continue negotiation / close / decline
    W->>P: persist result + commit
```

The graph resumes in a new process if needed. No in-memory state is required.

## 2.7 State ownership

| State | Owner | Used by |
|---|---|---|
| Creator profile, rate cards, rules, voice | Domain tables | Queries, rules, prompts |
| Conversations, messages, statuses | Domain tables | UI, inbox, agent context |
| Deal sheet and versions | Domain tables | UI, agent tools, close gate |
| Approvals and decisions | Domain tables | Agent resume, UI |
| Agreements | Domain tables | Creator view, uplift, audit |
| Agent checkpoints | LangGraph Postgres checkpointer | Graph resume |
| Session and CSRF | `auth_sessions` | Auth middleware |
| Audit events | `audit_events` | Investigation, evidence |
| Model calls and fallbacks | `agent_runs` | Cost, latency, debugging |

If a checkpoint and a domain table disagree, the domain table wins. The agent reloads domain state through tools on resume.

## 2.8 Non-functional requirements

| Requirement | Target for the demo |
|---|---|
| First token | Under 5s p95 for routine/medium-effort turns; under 20s p95 for high-effort negotiation turns. Fallback may take longer; the UI shows a retry state. |
| Full reply | Under 15s p95 for routine turns; under 35s p95 for high-effort turns. |
| API availability | Best effort on a single Railway service; fallback model for provider incidents |
| Durability | Postgres persistence; checkpoint resume across restarts |
| Concurrency | At least 10 concurrent conversations for the demo |
| Max inbound message | 4,000 characters |
| Max agent rounds per turn | Bounded by graph design; no runaway loop |
| Cost visibility | Token and cost fields per agent run; rate limits |
| Security | Single login, server-side keys, no cross-creator reads |
| Observability | Structured logs; Sentry for exceptions and fallback events |

## 2.9 Stack

| Layer | Choice | Source |
|---|---|---|
| Frontend | React 18, TypeScript strict, Vite, React Router, TanStack Query, Tailwind | ADR-003 |
| API | FastAPI async, Pydantic v2, SSE via `sse-starlette` | Brief + ADR-003 |
| Agent | LangGraph, Postgres checkpointer | Brief |
| Models | Hosted LLM via the gateway; primary/fallback per ADR-003; provider adapters behind the gateway | ADR-003, ADR-005 |
| Persistence | PostgreSQL 16, SQLAlchemy 2 async, asyncpg, Alembic | Brief + ADR-003 |
| Auth | Server-side sessions, CSRF synchronizer token | ADR-004 |
| Errors | RFC 7807 problem responses | ADR-001 |
| Observability | structlog, Sentry | ADR-003, ADR-005 |
| Runtime | Docker Compose locally; single-origin container on Railway | ADR-003 |

## 2.10 Architecture decisions

- [ADR-001](../../DECISIONS.md) — horizontal layered backend.
- [ADR-002](../../DECISIONS.md) — BMAD build workflow.
- [ADR-003](../../DECISIONS.md) — locked stack and model choice.
- [ADR-004](../../DECISIONS.md) — demo authentication and sessions.
- [ADR-005](../../DECISIONS.md) — model fallback and Sentry.
