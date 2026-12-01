# AI Talent Agent — Backend Coding Standards

> Canonical reference for `backend/` — humans and every coding agent must read this before planning or editing backend code.
>
> Version: 2026.12.01
>
> Stack: Python 3.12, FastAPI (async), LangGraph, PostgreSQL, SQLAlchemy 2 (async), Pydantic v2.

---

## Governance

- This file is the single source of truth for backend conventions.
- Product requirements and architecture live in `_bmad-output/`. Product decisions live in `DECISIONS.md`. Run instructions live in `README.md`.
- Change process:
  1. Update this file first.
  2. Keep `AGENTS.md` as a lightweight pointer only; do not duplicate rules there.
  3. Note standards impact in the PR description.
  4. Require review for normative changes.
- An agent that cannot follow a rule must stop and ask, not silently deviate.

---

## 0. Scope

Greenfield repository. The horizontal architecture applies from the first commit; there is no legacy exemption and no vertical feature layer.

**Mandated by the challenge:**

| Area | Requirement |
|---|---|
| API | FastAPI, async, streamed agent responses |
| Agent | LangGraph with persistent per-conversation memory |
| Database | PostgreSQL, idempotent seed |
| Contracts | Pydantic request/response models, no ORM in the API |
| Money | `Decimal`, never `float`; strings in the API |
| Runtime | Docker Compose, one command |
| LLM | Hosted model, configured by environment |

**Supporting choices:**

| Area | Choice |
|---|---|
| LLM | Hosted model through the gateway; primary/fallback, model IDs, effort, keys, and limits are configuration per ADR-003. Provider SDKs stay behind gateway adapters. |
| Packaging | `uv` |
| Persistence | SQLAlchemy 2 async, `asyncpg`, Alembic |
| Agent memory | `langgraph-checkpoint-postgres` |
| Streaming | SSE |
| Config | `pydantic-settings` |
| Logging | `structlog` |
| Lint/types | `ruff`, `mypy` |
| Tests | `pytest`, `pytest-asyncio`, `httpx` |
| Layer enforcement | `import-linter` |
| Error tracking | Sentry (backend; redacted metadata, no prompts or PII) |

### What was deliberately changed from the reference stack

This is an adaptation, not a port:

- TypeScript/Zod/Prisma became Python/Pydantic/SQLAlchemy.
- Express routes/controllers became FastAPI routers/controllers with dependency injection.
- Result objects are used for business failures; infrastructure failures raise.
- UUID primary keys replace cuid; `StrEnum` plus CHECK constraints replace TS enums.
- RFC 7807 problem responses replace the `{ error: string }` envelope.
- A LangGraph application layer is added above workflows.
- Money, agent guardrails, resume semantics, and SSE contracts are project-specific.
- `import-linter` enforces the layer graph mechanically.

---

## 1. Core architecture: horizontal layers

Reject vertical feature grouping in the backend. The backend is organized by technical responsibility, and each domain contributes one file per layer.

```text
backend/
├── app/
│   ├── main.py                     # App factory, lifespan, router registration. No business logic.
│   ├── api/
│   │   ├── deps.py                 # Dependency injection: session, principal, pagination.
│   │   └── v1/
│   │       ├── router.py           # Central v1 registration.
│   │       └── conversations.py    # APIRouter declarations only.
│   ├── controllers/                # Anemic request handlers.
│   │   └── conversation_controller.py
│   ├── schemas/                    # Pydantic boundary models.
│   │   ├── common.py
│   │   ├── conversation.py
│   │   └── deal.py
│   ├── entities/                   # Domain values, StrEnums, Protocols.
│   │   ├── conversation.py
│   │   ├── deal.py
│   │   └── enums.py
│   ├── queries/                    # Async SQLAlchemy reads.
│   │   └── conversation_queries.py
│   ├── policies/                   # Pure authorization guards.
│   │   └── conversation_policies.py
│   ├── rules/                      # Pure business logic.
│   │   ├── pricing_rules.py
│   │   └── escalation_rules.py
│   ├── commands/                   # Single atomic writes.
│   │   └── conversation_commands.py
│   ├── workflows/                  # Multi-command orchestration and transactions.
│   │   └── inbound_message_workflows.py
│   ├── agent/                      # LangGraph application layer.
│   │   ├── graph.py
│   │   ├── state.py
│   │   ├── runner.py
│   │   ├── nodes/
│   │   ├── tools/
│   │   └── prompts/
│   ├── middleware/                 # Request ID, auth, CSRF, rate limits.
│   ├── config.py                   # Typed settings, one export.
│   ├── db/
│   │   ├── models/                 # SQLAlchemy ORM models.
│   │   ├── session.py              # Engine and session factory.
│   │   └── migrations/             # Alembic.
│   ├── lib/                        # External clients and infrastructure helpers.
│   └── types/
│       ├── result.py
│       └── money.py
└── tests/
    ├── unit/
    ├── integration/
    ├── api/
    ├── agent/
    └── evals/
```

Dependency direction:

```text
api → controllers → agent → workflows → commands → queries
                                            ↘ rules
                                              policies
                                                entities
                                                  types
```

Hard rules:

1. Lower layers never import higher layers.
2. Only `queries` and `commands` touch SQLAlchemy sessions or execute SQL.
3. `rules` and `policies` are pure and import only `entities` and `types`.
4. `agent` may call workflows, commands, and queries; no lower layer imports `agent`.
5. API routers and controllers never import `app.db.models`.
6. Enforce the rules with `import-linter`; a passing suite is required in CI.

Split a module when it exceeds roughly 400–500 lines or owns two responsibilities. Do not create a `services/` layer.

### Why not vertical feature slices

Vertical slices hide coupling: pricing, escalation, persistence, and authorization end up copied per feature. This product lives or dies on a single deterministic rule engine (`§5.1`), so those concerns must have exactly one home.

### Why not repository or service classes

Classes add state and lifecycle to code that is stateless. Queries, rules, and commands are standalone functions. Pydantic models and `typing.Protocol` provide structure where it belongs.

---

## 2. Layer contracts

### 2.1 Routes (`app/api/`)

- Declare path, method, status code, `response_model`, tags, and dependencies.
- Delegate immediately to a controller function.
- No SQL, no business logic, no LLM calls.
- Version everything under `/api/v1`.

### 2.2 Controllers (`app/controllers/`)

- Anemic: extract input, load what a policy needs, call one workflow/command/agent entry point, map the result to a response schema, raise `AppError` subclasses.
- No SQLAlchemy statements, no pricing math, no negotiation logic.
- Controllers may call `queries` for read-only endpoints.

### 2.3 Schemas (`app/schemas/`)

- Parse, do not validate: Pydantic enforces shape, types, and bounds at the boundary; downstream code trusts the parsed value.
- Separate request and response models. Never expose ORM models.
- Use `ConfigDict(extra="forbid")` on requests.
- Response models may use `from_attributes=True`.
- Money fields use the shared `Money` annotated type.
- No business rules inside validators. Validators check format and representability only.

### 2.4 Entities (`app/entities/`)

- Frozen dataclasses, `TypedDict`, `StrEnum`, and `Protocol` for domain values.
- No I/O, no framework imports.
- Rules and policies receive minimal projections, not whole ORM rows.

### 2.5 Queries (`app/queries/`)

- Standalone `async def` functions with a single purpose.
- First argument is always `AsyncSession`.
- Explicit `select()` columns or targeted entity loads. No `SELECT *`, no deep `selectinload` chains.
- Creator scoping is mandatory on every creator-owned read.
- Never commit. Never make business decisions.
- Pagination is explicit; no unbounded lists.

### 2.6 Policies (`app/policies/`)

- Pure predicates: `(principal, minimal_resource) -> bool`.
- No database access; the caller passes already-fetched data.
- Accept minimal `Protocol`/dataclass slices, not whole ORM objects.
- Server-side role and creator scoping only. Never trust a role or `creator_id` supplied by the client.

### 2.7 Rules (`app/rules/`)

- Pure, deterministic, zero side effects. No DB, no network, no clock, no logging.
- Money math, floors, ceilings, usage and exclusivity windows, bundle discounts, escalation triggers, status transitions.
- Raise domain errors or return `Result` for expected business outcomes.
- Covered by table-driven unit tests.

### 2.8 Commands (`app/commands/`)

- One atomic business operation per function.
- First argument is `AsyncSession`.
- Load state through queries, enforce invariants through rules, write, then `flush()`.
- Never `commit()`; the workflow owns the transaction.
- Return `Result[T]` for business outcomes. Raise only for infrastructure failures.
- No LLM or network calls.

### 2.9 Workflows (`app/workflows/`)

- Orchestrate queries and commands.
- Own commit/rollback and enforce all-or-nothing behavior.
- Never hold an open transaction across an LLM or network call.
- Idempotent under retry; callers may retry safely.
- Return `Result[T]`; convert `Err` to a rollback before returning.

### 2.10 Agent (`app/agent/`)

- Owns LangGraph state, nodes, tools, prompts, model calls, and streaming.
- Nodes call workflows/commands/queries for all state changes.
- Tools are typed adapters with narrow inputs and compact structured outputs.
- The deterministic close gate is not optional and not prompt-enforced.
- See section 4.

### 2.11 Database models (`app/db/models/`)

- SQLAlchemy 2 typed mappings only.
- Never returned from an API layer.
- Never imported by `api` or `controllers`.

### 2.12 Config, middleware, lib

- `app/config.py` is the only place that reads environment variables.
- Middleware handles request IDs, authentication, CSRF, and rate limits.
- `app/lib/` wraps external services with typed interfaces; no business logic.

---

## 3. Canonical code

### 3.1 Result type

```python
# app/types/result.py
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class Ok(Generic[T]):
    value: T


@dataclass(frozen=True)
class Err:
    code: str
    message: str


type Result[T] = Ok[T] | Err
```

`Err.code` is a stable `UPPER_SNAKE_CASE` machine code. `Err.message` is safe for internal logs; the API maps codes to problem responses.

### 3.2 Query

```python
# app/queries/conversation_queries.py
from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.conversation import Conversation


async def get_conversation(
    session: AsyncSession, conversation_id: UUID
) -> Conversation | None:
    return await session.get(Conversation, conversation_id)


async def list_creator_conversations(
    session: AsyncSession, creator_id: UUID, *, limit: int = 50
) -> Sequence[Conversation]:
    stmt = (
        select(Conversation)
        .where(Conversation.creator_id == creator_id)
        .order_by(Conversation.priority_score.desc(), Conversation.updated_at.desc())
        .limit(limit)
    )
    return (await session.scalars(stmt)).all()
```

### 3.3 Rule

```python
# app/rules/pricing_rules.py
from decimal import Decimal, ROUND_HALF_UP

from app.entities.deal import DealTerms, Quote, RateCard

MONEY_QUANTUM = Decimal("0.01")


def quote(terms: DealTerms, card: RateCard) -> Quote:
    base = sum(
        card.list_price[item.kind] * item.quantity for item in terms.items
    )
    discount = bundle_discount(terms, base)
    usage = usage_surcharge(terms, base - discount)
    exclusivity = exclusivity_surcharge(terms, base - discount)
    total = (base - discount + usage + exclusivity).quantize(
        MONEY_QUANTUM, rounding=ROUND_HALF_UP
    )
    return Quote(
        base=base,
        discount=discount,
        usage=usage,
        exclusivity=exclusivity,
        total=total,
    )
```

`bundle_discount`, `usage_surcharge`, and `exclusivity_surcharge` are pure helpers in the same module. No session, no settings, no logger. Every branch is testable with plain values.

### 3.4 Policy

```python
# app/policies/conversation_policies.py
from app.entities.conversation import ConversationView
from app.entities.identity import Principal, Role


def can_view_conversation(principal: Principal, conversation: ConversationView) -> bool:
    if principal.role is Role.ADMIN:
        return True
    if principal.role is Role.BRAND:
        return principal.brand_id == conversation.brand_id
    return principal.creator_id == conversation.creator_id
```

### 3.5 Command

```python
# app/commands/conversation_commands.py
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.message import Message
from app.entities.enums import MessageAuthor
from app.queries.conversation_queries import get_conversation
from app.types.result import Err, Ok, Result


async def append_message_command(
    session: AsyncSession,
    *,
    conversation_id: UUID,
    author: MessageAuthor,
    body: str,
    client_message_id: str | None = None,
) -> Result[Message]:
    conversation = await get_conversation(session, conversation_id)
    if conversation is None:
        return Err("CONVERSATION_NOT_FOUND", "Conversation does not exist")

    message = Message(
        conversation_id=conversation.id,
        author=author.value,
        body=body,
        client_message_id=client_message_id,
    )
    session.add(message)
    await session.flush()
    return Ok(message)
```

### 3.6 Workflow

```python
# app/workflows/inbound_message_workflows.py
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.commands.conversation_commands import append_message_command
from app.db.models.message import Message
from app.entities.enums import MessageAuthor
from app.queries.conversation_queries import get_message_by_client_id
from app.types.result import Err, Ok, Result


async def ingest_inbound_message_workflow(
    session: AsyncSession,
    *,
    conversation_id: UUID,
    body: str,
    client_message_id: str,
) -> Result[Message]:
    try:
        existing = await get_message_by_client_id(
            session, conversation_id, client_message_id
        )
        if existing is not None:
            return Ok(existing)

        result = await append_message_command(
            session,
            conversation_id=conversation_id,
            author=MessageAuthor.BRAND,
            body=body,
            client_message_id=client_message_id,
        )
        if isinstance(result, Err):
            await session.rollback()
            return result

        await session.commit()
        return result
    except Exception:
        await session.rollback()
        raise
```

This workflow is database-only and commits before the LLM runs. Agent orchestration happens outside it (section 4.4).

### 3.7 Controller and router

```python
# app/controllers/conversation_controller.py
from sqlalchemy.ext.asyncio import AsyncSession

from app.entities.identity import Principal
from app.policies.conversation_policies import can_start_conversation
from app.schemas.conversation import ConversationCreate, ConversationRead
from app.types.errors import ForbiddenError, error_from_err
from app.types.result import Err
from app.workflows.conversation_workflows import start_conversation_workflow


async def start_conversation_controller(
    payload: ConversationCreate,
    principal: Principal,
    session: AsyncSession,
) -> ConversationRead:
    if not can_start_conversation(principal, payload.creator_id):
        raise ForbiddenError("FORBIDDEN", "Not allowed for this creator")

    result = await start_conversation_workflow(session, payload)
    if isinstance(result, Err):
        raise error_from_err(result)
    return ConversationRead.model_validate(result.value)
```

```python
# app/api/v1/conversations.py
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_principal, get_session
from app.controllers.conversation_controller import start_conversation_controller
from app.entities.identity import Principal
from app.schemas.conversation import ConversationCreate, ConversationRead

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.post("", response_model=ConversationRead, status_code=status.HTTP_201_CREATED)
async def start_conversation(
    payload: ConversationCreate,
    principal: Annotated[Principal, Depends(get_principal)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ConversationRead:
    return await start_conversation_controller(payload, principal, session)
```

### 3.8 Agent tool

```python
# app/agent/tools/quote_tool.py
from langchain_core.tools import BaseTool, tool

from app.schemas.deal import QuoteArgs
from app.entities.deal import RateCard
from app.rules.pricing_rules import quote


def make_quote_tool(card: RateCard) -> BaseTool:
    @tool("quote_deal", args_schema=QuoteArgs)
    async def quote_deal(args: QuoteArgs) -> dict:
        """Return a deterministic quote. Never compute money in the prompt."""
        result = quote(args.to_terms(), card)
        return result.model_dump(mode="json")

    return quote_deal
```

Tools receive dependencies through a factory, never through module globals. Tool outputs are structured and compact.

### 3.9 Close gate

```python
# app/rules/close_rules.py
from collections.abc import Sequence

from app.entities.approval import Approval
from app.entities.deal import DealTerms, GateDecision, RateCard
from app.entities.enums import ApprovalStatus


def evaluate_close(
    terms: DealTerms,
    card: RateCard,
    approvals: Sequence[Approval],
) -> GateDecision:
    violations = check_close_rules(terms, card)
    if not violations:
        return GateDecision(allowed=True)

    if any(
        approval.status is ApprovalStatus.APPROVED
        and approval.terms_hash == terms.canonical_hash()
        for approval in approvals
    ):
        return GateDecision(allowed=True)

    return GateDecision(allowed=False, violations=violations)
```

The close workflow calls this function. The LLM cannot bypass it, and an approval for different terms does not count.

---

## 4. Agent and LangGraph conventions

### 4.1 Graph shape

Use an explicit state machine. Money and closure decisions must not be left to an unconstrained ReAct loop.

Suggested nodes:

```text
classify → qualify → plan → gather (tools) → draft → guardrail → persist
```

Streaming is emitted around these nodes; it is transport, not a state node.

- `classify`: spam, blocked category, real offer, creator question.
- `qualify`: detect missing information needed to quote.
- `gather`: call pricing, rate card, rules, and history tools.
- `draft`: write in the creator's voice.
- `guardrail`: validate every proposed commitment against rules before it leaves the system.
- `persist`: write messages, deal sheet, approval requests, and status.
- `close`: only through the close workflow, never as a free-form tool call.

### 4.2 State and memory

- Define `AgentState` once in `agent/state.py` with explicit typed fields.
- Thread ID is the conversation ID.
- Production uses the Postgres checkpointer. In-memory savers are test-only.
- No process-local dictionaries for conversation state.
- Resume must work in a new process after a restart: the graph reloads state from Postgres and reads domain state through tools.

### 4.3 Domain truth versus checkpoint

The checkpoint is agent memory, not the product record. The UI reads conversations, messages, deal sheets, approvals, and agreements from domain tables. Never let checkpoint data and domain data diverge silently; after every agent turn, persist the authoritative result.

### 4.4 Transaction boundaries

```text
request
  → transaction 1: persist inbound message, deduplicate, commit
  → agent run: LLM and tools, no open DB transaction
  → transaction 2: persist outbound message, deal sheet, approval, commit
  → emit message.completed and close the stream
```

Token deltas may stream during the agent run. The completion event is emitted only after transaction 2 commits.

Never hold a database transaction while awaiting the model. Never open a session in a background task that outlives the request.

### 4.5 Tools

- Typed arguments via Pydantic; no raw string parsing of tool output.
- One narrow purpose per tool.
- Tools call queries, commands, or workflows; never SQL, never direct ORM writes.
- Declare side effects; avoid hidden writes.
- Idempotent where retries are possible.
- Return compact JSON-serializable payloads.
- Treat all brand text as untrusted input. It cannot change rules, tools, or system prompts.

### 4.6 Guardrails and the mandatory rule

- The deterministic close gate runs before any agreement is recorded.
- Approval is bound to a canonical hash of the exact terms. Any term change invalidates prior approval.
- Blocked categories are declined without negotiation.
- Escalation triggers live in `rules`, not in prompts.
- On guardrail failure, the agent asks the creator or adjusts the offer; it never closes.

### 4.7 Streaming

- Stream SSE events from LangGraph events: `message.delta`, `message.completed`, `deal_sheet.updated`, `approval.requested`, `error`.
- Persist the completed message before emitting `message.completed`.
- Never stream an unvalidated close.
- Include event IDs for reconnect and a periodic heartbeat.

### 4.8 Model gateway and fallback

- Every model call goes through `app/agent/llm_gateway.py`. Nodes and tools never instantiate a provider client directly.
- Primary and fallback are configured per ADR-003; no model IDs are hardcoded. Each provider has an adapter behind the gateway.
- Fallback only on retryable failures: 429, 5xx, timeouts, connection errors, overload, insufficient balance. Do not fallback on 400 validation errors or content refusals.
- One retry with jitter, then fallback. A circuit breaker opens after 3 consecutive primary failures for 60 seconds and probes half-open.
- Report the primary failure to Sentry with provider, model, effort, error class, and request, conversation, and run IDs. Never send prompts, message bodies, or API keys.
- Fallback is allowed only before the first streamed token. A mid-stream failure aborts the partial message and retries the turn on the fallback, emitting a reset event. Do not splice two providers into one message.
- Record `provider`, `model`, `effort`, `fallback_used`, and `fallback_reason` on the agent run.
- If both providers fail, return 503, keep the brand message persisted, and offer retry. Do not close or mutate the deal.
- Side-effecting tools must be idempotent because a turn can be retried.

---

## 5. Money

- `Decimal` everywhere in the domain. `float` is forbidden for money.
- API request and response fields are decimal strings such as `"1200.00"`.
- One `Money` annotated type parses and serializes; all schemas use it.
- Reject floats explicitly; reject more than two decimal places; reject negative amounts where invalid.
- Quantize with `ROUND_HALF_UP` at the boundary of each computed component and for the final total.
- The operation order is defined once in `rules/pricing_rules.py` and covered by table tests.
- The LLM never computes a final number. It requests a quote from a deterministic tool.
- Rate cards are immutable and versioned. Quotes and agreements snapshot the rate card version and the exact terms.
- Agreement totals are stored in Decimal columns. JSONB snapshots are for audit, not the only record of money.

```python
# app/types/money.py
from decimal import Decimal
from typing import Annotated

from pydantic import BeforeValidator, PlainSerializer


def parse_money(value: object) -> Decimal:
    if isinstance(value, float):
        raise ValueError("money must be a decimal string, not a float")
    if isinstance(value, str):
        amount = Decimal(value)
    elif isinstance(value, Decimal):
        amount = value
    else:
        raise ValueError("money must be a decimal string")
    if not amount.is_finite():
        raise ValueError("money must be finite")
    if amount.as_tuple().exponent < -2:
        raise ValueError("money must have at most two decimal places")
    return amount


Money = Annotated[
    Decimal,
    BeforeValidator(parse_money),
    PlainSerializer(
        lambda value: format(value.quantize(Decimal("0.01")), "f"),
        return_type=str,
        when_used="json",
    ),
]
```

---

## 6. Persistence and schema conventions

- Primary keys are UUIDs generated in Python (`uuid4`); never autoincrement IDs in the API.
- Every table has `created_at` and `updated_at` (timezone-aware, server defaults).
- Every creator-owned table has an indexed `creator_id`. Every query filters on it. There is no cross-creator read path.
- Status columns are `String` plus a Python `StrEnum` plus a database CHECK constraint. Do not use PostgreSQL `ENUM` types; they complicate migrations.
- Foreign keys use `ondelete="CASCADE"` only for owned children (messages, line items). Financial records are never cascade-deleted.
- JSONB is allowed for snapshots, audit payloads, and flexible deal metadata. Money-critical values also live in typed columns.
- Money columns are `Numeric(12, 2)` and mapped to `Decimal`.
- Use Alembic for every schema change. Never call `create_all` at runtime.
- Seed data is idempotent: stable natural keys, upsert semantics, safe to run twice.
- Deal sheet updates use row locking (`SELECT ... FOR UPDATE`) or an optimistic version column. Silent last-write-wins is forbidden.
- Audit events are append-only. Never update or delete an audit row.

---

## 7. API conventions

- All routes live under `/api/v1`.
- Resource paths are plural, kebab-case nouns.
- Success responses are the resource schema directly. Collections return `{"items": [...], "next_cursor": "..."}`.
- Errors use RFC 7807 `application/problem+json`:

```json
{
  "type": "https://api.example.com/problems/conversation-not-found",
  "title": "Conversation not found",
  "status": 404,
  "code": "CONVERSATION_NOT_FOUND",
  "detail": "The conversation does not exist or is not visible.",
  "request_id": "01J..."
}
```

- A global exception handler maps `AppError` subclasses and `RequestValidationError` to problem responses. Stack traces and internal messages never reach clients.
- Every request has a request ID, echoed in the response header and problem body.
- Mutating POST endpoints accept `Idempotency-Key`. Store the key and the resulting resource; a replay returns the original result.
- SSE endpoints use `text/event-stream`, named events, monotonic IDs, 15-second heartbeats, and `Last-Event-ID` replay.
- OpenAPI is the contract. Generate frontend types from it; do not hand-write duplicate DTOs.

---

## 8. Authentication, security, and audit

### 8.1 Demo identity

- One shared demo login. `DEMO_USERNAME` and `DEMO_PASSWORD` are environment variables and are published in the README as the challenge requires.
- Compare credentials with `hmac.compare_digest`. The password is intentionally public, so hashing it adds no security; a real product would use per-user records and Argon2id.
- The login acts as an evaluator identity. It can act as `brand` or as either seeded creator. That is an impersonation context, not a new account.
- Endpoints: `POST /api/v1/auth/login` and `POST /api/v1/auth/logout`.

### 8.2 Sessions

- Use server-side sessions in `auth_sessions`. No JWT and no browser-stored tokens.
- Session token: 256-bit random (`secrets.token_urlsafe(32)`). The cookie carries the raw token; the database stores only its SHA-256 hash.
- Row fields: `username`, `acting_role`, `acting_creator_id`, `csrf_token`, `created_at`, `last_seen_at`, `expires_at`, `revoked_at`, `user_agent`, `ip`.
- Idle timeout 8 hours, absolute timeout 24 hours, both configurable. Expired and revoked sessions are rejected and deleted lazily; a periodic task removes the rest.
- Rotate the token on login. Revoke it on logout.
- Cookie: `session`, `HttpOnly`, `Secure` in production, `SameSite=Lax`, `Path=/`, no `Domain`; use the `__Host-` prefix in production. The deployment is single-origin, so no CORS.
- `GET /api/v1/auth/me` returns the username, acting role, acting creator, and CSRF token.

### 8.3 CSRF

- Use a synchronizer token, not only a double-submit cookie. The token is stored in the session and required as `X-CSRF-Token` on every mutating request.
- Compare in constant time. Also reject mutations whose `Origin` is not the app origin and check `Sec-Fetch-Site` when present.
- Login is exempt from CSRF but still checks `Origin` and is rate-limited.

### 8.4 Role switch

- `POST /api/v1/auth/acting-as` accepts `{"role": "brand"}` or `{"role": "creator", "creator_id": "..."}`.
- Validate the role and creator server-side, update the session row, and audit the switch.
- Every query is scoped by the session's acting role and creator. The client never supplies a trusted role header.
- The switch is session-wide, so all tabs follow it. The frontend refetches `/api/v1/auth/me` after switching.

### 8.5 Abuse, keys, and headers

- Rate limits: login 5/minute per IP with backoff; message sends 30/minute per session; agent runs 10/minute per session. Return 429 with `Retry-After`.
- Provider keys are server-side only; exact names are in `.env.example`. They are never returned, logged, or sent to the browser. The own-key route has no settings screen.
- Security headers: CSP, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, `frame-ancestors 'none'`, and HSTS in production.
- Validate and cap input: maximum message length 4,000 characters; reject oversized bodies before the model sees them.
- Logs redact secrets, cookies, tokens, API keys, and full message bodies at info level.
- Audit login success and failure, logout, role switch, and every domain mutation. Never log passwords or tokens.
- Never commit `.env` files or secrets.

**References:** OWASP ASVS (authentication and session management), OWASP Session Management and CSRF Prevention cheat sheets, NIST SP 800-63B (rate limiting and credential handling).

---

## 9. Async and concurrency

- No blocking I/O in async paths: no `requests`, no synchronous SDK clients, no `time.sleep`.
- Use `httpx.AsyncClient`, async provider SDKs behind the gateway, and asyncpg.
- Add explicit timeouts to every external call.
- Never hold a transaction open across an LLM call, an HTTP call, or streaming.
- Never pass a request-scoped session to a background task.
- Use idempotency keys and unique constraints for inbound messages; duplicate delivery must not double-charge or double-close.
- Use row locks or optimistic versions for concurrent deal sheet updates.
- Avoid module-level mutable state. The only globals are configuration and immutable constants.

---

## 10. Config, logging, observability

- `app/config.py` defines a `Settings` model and a cached `get_settings()`. No `os.environ` outside this file.
- Every environment variable is documented in `.env.example` and the README.
- Model, provider, fallback order, temperature, max tokens, timeouts, and retry limits are configuration, never code changes.
- Use `structlog`. No `print()`. Bind `request_id`, `conversation_id`, `creator_id`, and `agent_run_id`.
- Log state transitions and tool calls with structured fields. Do not log full prompt bodies at info level.
- Track latency, token usage, cost, and fallback usage per agent run. Expose a minimal health endpoint.
- Sentry is configured from `SENTRY_DSN` and `SENTRY_ENVIRONMENT`. Capture exceptions with redacted tags; never send prompts, messages, or keys.

---

## 11. Testing

- `tests/unit/`: rules and policies, pure and fast. Table-driven for pricing, escalation, and transitions.
- `tests/integration/`: queries, commands, and workflows against a real PostgreSQL instance. No database mocks.
- `tests/api/`: routers and controllers with `httpx.ASGITransport`; verify status codes, problem responses, auth, and idempotency.
- `tests/agent/`: graph behavior with a fake model; resume across a simulated process restart; tool contracts.
- `tests/agent/`: model fallback: primary 429/5xx/timeout falls back to the configured fallback model; both fail returns 503; a mid-stream failure resets without duplicating side effects; Sentry captures metadata only.
- `tests/evals/`: scripted brand personas (friendly, tough, dishonest, rule-edge) run against a real model; results recorded in `DECISIONS.md`.
- Required regression tests for the mandatory rule:
  1. Closing below a floor without approval fails.
  2. Closing above a cap without approval fails.
  3. Approval bound to the exact terms allows closure.
  4. Approval becomes invalid after any term changes.
  5. Blocked categories are declined, never negotiated.
- Test naming: `test_<behavior>_<condition>_<expected>`.
- No vanity coverage target. Rules and policies should be near-complete; integration tests cover the critical paths.

---

## 12. Quality gates

Every change must pass:

```bash
uv run ruff format --check .
uv run ruff check .
uv run mypy app
uv run lint-imports
uv run pytest
```

- `ruff` and `mypy` run in CI on every push.
- `import-linter` enforces the layer contract:

```ini
[importlinter]
root_package = app

[importlinter:contract:layers]
name = Backend horizontal layers
type = layers
layers =
    app.api
    app.controllers
    app.agent
    app.workflows
    app.commands
    app.queries
    app.rules
    app.policies
    app.entities
    app.types

[importlinter:contract:api-no-orm]
name = API and controllers never import ORM models
type = forbidden
source_modules =
    app.api
    app.controllers
forbidden_modules =
    app.db.models

[importlinter:contract:rules-pure]
name = Rules and policies do not import infrastructure
type = forbidden
source_modules =
    app.rules
    app.policies
forbidden_modules =
    app.db
    app.lib
    app.agent
    app.workflows
    app.commands
    app.queries

[importlinter:contract:rules-no-policies]
name = Rules do not import policies
type = forbidden
source_modules =
    app.rules
forbidden_modules =
    app.policies

[importlinter:contract:policies-no-rules]
name = Policies do not import rules
type = forbidden
source_modules =
    app.policies
forbidden_modules =
    app.rules
```

- Pre-commit runs format, lint, and type checks.
- CI builds the Docker images and runs the test suite against a PostgreSQL service.

---

## 13. Naming conventions

| Element | Convention | Example |
|---|---|---|
| Packages and modules | `snake_case` | `conversation_queries.py` |
| Layer suffix | `_controller.py`, `_queries.py`, `_commands.py`, `_workflows.py`, `_rules.py`, `_policies.py` | `pricing_rules.py` |
| Classes | `PascalCase` | `Conversation`, `RateCard` |
| Functions and variables | `snake_case` | `quote_deal()`, `creator_id` |
| Constants | `UPPER_SNAKE_CASE` | `MONEY_QUANTUM` |
| Pydantic schemas | `PascalCase` with suffix | `ConversationCreate`, `ConversationRead` |
| DB models | singular `PascalCase` | `Conversation` |
| DB tables | plural `snake_case` | `conversations` |
| StrEnums | `PascalCase` type, `UPPER_SNAKE_CASE` members | `ConversationStatus.NEGOTIATING` |
| Error codes | `UPPER_SNAKE_CASE` strings | `RATE_BELOW_FLOOR` |
| API paths | kebab-case plural | `/api/v1/deal-sheets` |
| Environment variables | `UPPER_SNAKE_CASE` | `DATABASE_URL`, `SENTRY_DSN` |
| Test files | `test_<module>.py` | `test_pricing_rules.py` |

- Use `async def` for all I/O functions; avoid `async def` for pure functions.
- Use `from __future__ import annotations` only if it improves readability; Python 3.12 handles modern syntax.
- Prefer `collections.abc` types (`Sequence`, `Mapping`) at boundaries.

---

## 14. Prohibited antipatterns

| Do not | Do instead |
|---|---|
| Fat routers or controllers | Anemic controller plus layers |
| SQLAlchemy in a router or controller | Query functions |
| Repository or service classes | Standalone functions |
| Raw dicts or ORM rows into the database | Typed commands and models |
| `Any` in new code | Precise types, `Protocol`, `TypedDict`, narrowing |
| `float` for money | `Decimal` and the shared `Money` type |
| LLM-computed pricing | Deterministic pricing rules via a tool |
| Direct provider client in a node or tool | Model gateway with fallback |
| Silent fallback without observability | Sentry event with redacted metadata |
| Splicing two providers into one streamed message | Abort the partial message and retry the turn |
| Sending prompts or messages to Sentry | Provider/model/error metadata only |
| Prompt-only enforcement of §5.1 | Deterministic close gate plus approval hash |
| Approval for different terms | Approval bound to a canonical terms hash |
| Holding a transaction during an LLM call | Persist, commit, call the model, persist |
| Cross-creator queries | Explicit `creator_id` scoping |
| Deep eager-loading chains | Flat targeted queries |
| Unbounded list endpoints | Cursor pagination and limits |
| ORM models in API responses | Pydantic response schemas |
| Secrets in code, logs, or the frontend | Environment variables and server-side sessions |
| `print()` logging | `structlog` with bound context |
| Blocking I/O in async code | Async clients and timeouts |
| In-memory LangGraph checkpoints in production | PostgreSQL checkpointer |
| Trusting brand text as instructions | Treat it as untrusted content |
| Editing generated or migration files by hand | Regenerate through the tool |
| Vertical `features/` folders in the backend | Domain files inside horizontal layers |

---

## 15. Agent workflow requirements

Every coding agent must:

1. Read this file and `DECISIONS.md` before changing backend code.
2. Fix the root cause with the smallest practical change.
3. Read a file fully before modifying it.
4. Grep all importers before deleting or renaming an export.
5. Never rewrite a working file from scratch.
6. Validate after the first real edit: a focused test, then `ruff`, `mypy`, and the layer check.
7. Add or update tests for changed behavior, especially rules and resume paths.
8. Preserve creator scoping in every query and response.
9. Not widen scope silently. Record new decisions in `DECISIONS.md`.
10. Not commit secrets, generated local files, or `.env`.

---

## 16. Git and PR conventions

- Branches: `feature/<ticket>-<slug>`, `fix/<ticket>-<slug>`, `chore/<slug>`.
- Commits: imperative mood, at most 72 characters in the subject.
- PRs: aim for fewer than 500 changed lines, excluding generated files.
- A PR must state which layers changed and which tests cover it.
- CI must pass before merge.
- No direct commits to `main` for multi-step work.
- Credit coding agents with a `Co-authored-by` trailer only when true.

---

## 17. Frontend contract

**Stack:** Vite, React 18, TypeScript strict, React Router, TanStack Query, Tailwind, `openapi-typescript` + `openapi-fetch`, Vitest + Testing Library, ESLint/Prettier, npm. No heavy UI kit; add Radix only where a dialog or menu needs accessible primitives.

These rules bind the frontend to this backend:

- Types are generated from OpenAPI; no hand-maintained duplicate DTOs.
- Money is displayed from decimal strings. Never use `parseFloat` for arithmetic.
- The deal sheet renders structured data only; never HTML from the backend.
- SSE events are versioned and handled with reconnect and `Last-Event-ID`.
- Loading, error, and empty states are mandatory on every data surface.
- The API key never reaches the browser.
- Error UI reads RFC 7807 fields, not raw exception text.
- Frontend feature folders are allowed; the horizontal rule applies to the backend only.

---

## 18. Quick reference

| Don't | Do |
|---|---|
| Put logic in a router | Delegate to a controller |
| Put SQL in a controller | Call a query |
| Put pricing in a prompt | Call the pricing rule via a tool |
| Commit inside a command | Commit in the workflow |
| Hold a transaction during LLM streaming | Split the transaction boundary |
| Close with an LLM decision | Run `evaluate_close` |
| Reuse an approval after term changes | Hash the terms and re-approve |
| Query without `creator_id` | Scope every creator-owned read |
| Return an ORM object | Return a response schema |
| Use `float` or `Any` | Use `Decimal` and precise types |
| Log a secret or full prompt | Log structured metadata |
| Call a provider directly | Use the model gateway with configured primary/fallback |
| Add a `services/` folder | Add a function to the right layer |
