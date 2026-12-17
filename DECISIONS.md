# Decisions

> Delivery artifact required by section 8 of the challenge. One entry per decision the brief leaves open. Keep entries short: decision, alternatives, why, consequence.
>
> **Revision note (2026-12-06):** After the first live evaluation, the project was revised and migrated to **DeepSeek Chat + DeepSeek Reasoner** on one server-side DeepSeek key. ADR-003 and ADR-005 below describe the final model stack; ADR-007 records the evaluator-driven remediation.

## ADR-001 — Horizontal layered backend

**Status:** Accepted · 2026-12-01

**Context:** Greenfield FastAPI + LangGraph service. The product depends on one deterministic rule engine (`§5.1`), persistent agent state, and auditable money. Vertical feature slices would duplicate pricing, escalation, and persistence logic.

**Decision:** Organize the backend horizontally by responsibility: `api → controllers → agent → workflows → commands → queries → rules/policies/entities/types`. Business logic lives in pure rules; writes are atomic commands; transactions belong to workflows; only queries and commands touch SQLAlchemy. Use functional modules, not repository or service classes. Enforce the layer graph with `import-linter`. The full convention is in `CODING_STANDARDS.md`.

**Alternatives considered:**
- Vertical feature slices (`features/conversations/...`): rejected because cross-cutting rules and money would drift.
- Repository/service classes: rejected because the domain is stateless; functions are simpler to test and compose.
- Framework-heavy DDD: rejected as disproportionate for a 7-day product.

**Consequences:** More files per feature, but one canonical home for pricing, escalation, persistence, and the close gate. New code must pass the layer contract in CI.

## ADR-002 — BMAD v7 build workflow

**Status:** Accepted · 2026-12-01

**Decision:** Use BMAD v7 (Core Tools + Method) as the spec-driven build workflow, installed for OpenCode under `.agents/skills/`. Planning artifacts live in `_bmad-output/` inside the single monorepo. Commit `_bmad/`, `_bmad-output/`, and `skills-lock.json`; ignore `.agents/skills/` because it is reinstallable from the lockfile.

**Alternatives:** Hand-written specs only; adopting BMAD without its ticket workflow.

**Why:** The brief explicitly allows spec-driven frameworks, and the challenge needs a traceable PRD, architecture, and ordered stories.

**Consequences:** BMAD is build-time tooling only; it never ships in the Docker images. Product decisions still live in this file.

## ADR-003 — Locked stack

**Status:** Revised · 2026-12-06 (originally accepted 2026-12-01)

| Area | Decision |
|---|---|
| LLM | **DeepSeek Chat** (`deepseek-chat`, effort recorded `high`) primary and **DeepSeek Reasoner** (`deepseek-reasoner`, effort recorded `xhigh`) automatic fallback, both through DeepSeek's OpenAI-compatible Chat Completions API with one server-side `DEEPSEEK_API_KEY`. Model IDs, prices, timeouts, and fallback policy are environment variables. No settings screen and no browser-held key. |
| Deployment | **Single-origin container**: FastAPI serves the built React app and the API. Railway with Railway PostgreSQL; CI-gated deploys. |
| Frontend | **Vite** + React 18 + TypeScript strict, React Router, TanStack Query, Tailwind, `openapi-typescript` + `openapi-fetch`, Vitest + Testing Library, ESLint/Prettier, npm. No heavy UI kit. |
| Streaming | SSE via `sse-starlette`, with partial-message reset on mid-stream fallback. |
| Tests | pytest, pytest-asyncio, httpx; PostgreSQL integration tests; evaluator-derived regression tests for private approvals, structured instructions, safe acceptance, recaps, and impersonation. |
| Observability | structlog with request/run IDs and token/cost counters; Sentry for backend errors and fallback alerts with key/prompt redaction; no LangSmith. |
| CI | GitHub Actions: ruff, mypy, import-linter, pytest, frontend build/test, Docker build; Railway waits for CI. |
| Rate limiting | In-process limiter for the single-instance demo; documented as such. |

**Why DeepSeek:** it provides both a fast general model and a dedicated reasoning model through one OpenAI-compatible API and one key, with low per-token cost for a public portfolio demo. The adapter uses `httpx` directly so provider behavior, streaming, usage, and errors stay explicit and testable. Historical price comparisons from the original providers are intentionally removed; verify current DeepSeek pricing in `.env.example` before production use.

**Alternatives:** separate providers for primary/fallback (two keys, two adapters, more failure modes); a hosted router such as LiteLLM (extra dependency); no fallback (simpler but one outage stops the demo).

**Consequences:** One key and one adapter, but primary and fallback share a provider account and API surface. The gateway still keeps model selection out of graph code and preserves fallback, circuit-breaker, streaming-reset, and Sentry metadata behavior.

## ADR-004 — Demo authentication and session model

**Status:** Accepted · 2026-12-01

**Context:** The app is public, uses one shared login, switches between brand and creator views, and holds server-side LLM keys. There are no user accounts.

**Decision:** One credential from `DEMO_USERNAME` / `DEMO_PASSWORD`, compared in constant time. Server-side sessions in `auth_sessions`: a 256-bit random token whose SHA-256 hash is stored; `HttpOnly`, `Secure` in production, `SameSite=Lax` cookie; 8-hour idle and 24-hour absolute timeouts; rotate on login, revoke on logout. CSRF uses a synchronizer token stored in the session, required as `X-CSRF-Token` on mutations, plus an Origin check. `POST /api/v1/auth/acting-as` updates the session's acting role and creator; every query is scoped by it. Login, messages, and agent runs are rate-limited. The provider keys never leave the server. Full rules are in `CODING_STANDARDS.md` section 8.

**Alternatives:** Signed stateless cookie (simpler, but no revocation or audit and role state is client-side); JWT (overkill, revocation pain); HTTP Basic at the proxy (poor UX, no role context).

**Why:** Server-side sessions give revocation, audit, and a server-owned role switch at the cost of one table and four endpoints. This follows OWASP ASVS session and CSRF guidance without building a user system.

**Standards:** OWASP ASVS (authentication, session management), OWASP Session Management and CSRF Prevention cheat sheets, NIST SP 800-63B (rate limiting and credential handling).

**Consequences:** One `auth_sessions` table, cleanup for expired rows, and session-wide role switching (all tabs follow). The published demo password is intentionally not hashed because hashing a public credential adds no security; a real product would use per-user records and Argon2id.

## ADR-005 — Model fallback: DeepSeek Chat to DeepSeek Reasoner, with Sentry

**Status:** Revised · 2026-12-06 (originally accepted 2026-12-01)

**Context:** A live demo needs to survive provider rate limits, overload, timeouts, or balance errors. DeepSeek Chat is the fast primary; DeepSeek Reasoner is a slower, stronger model available through the same API and key.

**Decision:** Route every model call through one gateway and one DeepSeek adapter. Primary: `deepseek-chat`; fallback: `deepseek-reasoner`. Both model IDs, effort labels, prices, timeouts, and fallback enablement are env-configured. Fallback only on retryable failures: 408, 409, 429, 5xx, timeouts, connection errors, and insufficient balance/quota. Do not fallback on invalid requests or content refusals. One jittered retry, then fallback; a circuit breaker opens after 3 consecutive primary failures for 60 seconds. Report the primary failure to Sentry with provider, model, effort, error class, and request, conversation, and run IDs; never send prompts, messages, private notes, or keys. Streaming fallback is allowed before the first token; a mid-stream failure aborts the partial message, publishes `message.reset`, and retries the turn on the fallback. Record provider, model, effort, fallback_used, and reason per agent run. If both models fail, mark the run failed, keep the brand message persisted, do not mutate the deal, and return a retryable `MODEL_UNAVAILABLE`.

**Alternatives:** No fallback (simpler, but one model incident stops the assistant); independent second provider (more resilient to a whole-account outage, but two adapters and keys); hosted router (extra dependency and less control).

**Why:** Model-level fallback through one API is cheap to operate and covers the most common live-demo failure (primary overload/rate limit), while keeping the gateway, streaming-reset, and observability contracts intact. It does not protect against a total DeepSeek account outage; that is an explicit trade-off for a single-key portfolio deployment.

**Consequences:** One adapter and key, with primary and fallback sharing provider availability. Reasoner is slower (and can expose `reasoning_content`, which is not shown to brands; only final content is streamed). Usage and cost are tracked per run. Sentry alerts on fallback spikes.

## ADR-006 — Negotiation, escalation, and inbox policies

**Status:** Accepted · 2026-12-01

| Area | Decision |
|---|---|
| Floor | The agent never offers below the floor. If the brand insists, the agent says the floor is the minimum and creates an approval request. Only the creator can authorize the exception. |
| Rounds | No conversation-level counter-round cap. Each turn is bounded by a graph step limit and token budget. A conversation is parked as `stalled` only on brand silence or explicit decline; the creator can revive it. |
| Money order | Deliverable subtotal = list minus bundle discount. Usage and exclusivity are computed on the discounted subtotal. Total = discounted subtotal + usage fee + exclusivity fee. Round each component and the total with `ROUND_HALF_UP`. |
| Post-close | Versioned amendment. Re-approval is required when price, usage, exclusivity, payment terms, or rules change. The previous agreement becomes `superseded`. |
| Inbox | Statuses: `new`, `qualifying`, `negotiating`, `awaiting_creator`, `awaiting_brand`, `closed`, `declined`, `filtered`, `stalled`. Weighted score: legitimacy 40, category fit 25, budget signal 20, completeness 15. The score is recomputed for every agent turn, not only seeded rows. Filtered items are separate. `awaiting_creator` always gets attention. |
| Escalation | Below floor, usage over cap, unlimited/perpetual usage, exclusivity over cap, payment terms over max, approval-flagged items, dedicated video or launch within 7 days where the creator requires it, active-deal category conflicts, ambiguous rules, and post-close changes. Blocked categories and active-deal conflicts are a polite decline; spam is filtered; neither escalates. |
| Post-close | Versioned amendment. Any changed terms after close create a `POST_CLOSE_CHANGE` approval. On approval, a new agreement version is recorded; previous versions become `superseded`. |

**Why:** The floor is defended without removing the creator's ability to authorize an exception. No round cap keeps legitimate negotiation alive while per-turn limits prevent runaway cost. The money order discounts the content fee, not the license surcharges. The inbox rubric makes "what matters" explicit and testable.

**Consequences:** The close gate implements the escalation matrix. The inbox query uses the recomputed score. The UI exposes status and attention, not a raw priority score. `stalled` is inactivity-driven, not round-driven.

## Resolved product decisions

| Decision | Resolution |
|---|---|
| Floor behavior | Escalate immediately (ADR-006) |
| Counter-round cap | No cap; per-turn bounds only (ADR-006) |
| Money operation order | Discount, then surcharges (ADR-006) |
| Post-close changes | Versioned amendment; re-approve rule changes (ADR-006) |
| Inbox scoring | Weighted rubric (ADR-006) |
| Escalation triggers | All listed triggers (ADR-006) |

## Secondary open items

| Item | Status |
|---|---|
| Deal sheet fields | Resolved: deliverables, list/floor prices, bundle, usage, exclusivity, payment terms, totals, version history |
| Seed conversation scenarios and fictional brand names | Resolved: seeded at startup and idempotent |
| Whether `stalled` is a status or a derived flag | Resolved: status (ADR-006) |
| Whether the brand view needs a conversation list | Resolved: recent activity and per-creator inbox |
| Whether approvals expire | Open; no expiry for the demo |
| Development-only model fallback indicator | Open; fallback metadata is recorded on the run but not shown to the brand |
| Fallback effort: xhigh (54 index, 45.9s TTFT) vs high (51 index, 17.6s) | Resolved: xhigh in ADR-003; high is the latency config |
| Model price snapshot before delivery | Resolved: checked 2026-12-01 and recorded in ADR-003 |


## ADR-007 — Deterministic domain tools, not model-selected write tools

**Status:** Accepted · 2026-12-06

**Context:** The brief asks for a clear tool design. The model must negotiate in the creator's voice, but it must never be able to change rates, invent a quote, alter rules, bypass approval, or write an agreement. A malicious brand message is untrusted content.

**Decision:** The agent exposes a small deterministic domain-tool layer with typed contracts: `quote_deal`, `check_policy`, and `check_close` (`backend/app/agent/tools/domain.py`). These wrap the same pure pricing, escalation, active-deal, and close-gate rules used by the graph. The model receives only a read-only brief (voice, quote, policy, recent context) and returns draft text. It cannot select a write tool or alter the inputs to these tools. Approval, agreement creation, and deal-sheet persistence remain server-owned commands.

**Alternatives considered:**
- A ReAct model with write tools: rejected. Prompt injection could misprice a deal or bypass the floor; the deterministic gate is the product's trust boundary.
- Model-generated calculations: rejected. Money must be Decimal and reproducible.
- No tool layer at all: rejected because reviewers need an explicit contract and tests; the wrappers make the contract inspectable without giving the model authority.

**Consequences:** Tool contracts are unit-tested; the graph and worker are the only callers. The trade-off is less autonomous tool selection, which is intentional for a money-handling agent. If more agent autonomy is needed later, add read-only tools first and keep pricing/close writes deterministic.


## ADR-008 — Durable resume and post-close amendments

**Status:** Accepted · 2026-12-06

**Context:** The challenge requires resume across requests and process boundaries. The original approval-resume path created a durable creator message and agent run, but a crash after the decision and before the background turn could leave the run `running`. Closed conversations could also receive new terms without an explicit amendment gate.

**Decision:** On startup, the app lists runs still marked `running` in Postgres and reschedules them through the same worker. The worker reads the inbound message and approval state from the database, so no in-memory checkpoint is required. After a close, a new brand message with changed terms is converted into a `POST_CLOSE_CHANGE` approval; the old agreement remains active until the creator approves. Approval creates a new agreement version and marks previous versions `superseded`. The closed-deals UI aggregates only active agreements.

**Alternatives:** In-memory-only background tasks (loses work on restart); immediate amendment without approval (breaks the creator's authority); blocking the approval request on a model call (violates request latency and failure isolation).

**Consequences:** Recovery is at-least-once; the run status, message idempotency keys, and approval hash prevent duplicate money writes. The single-instance demo assumes one worker; a scaled deployment needs a lease/queue. Approval decisions remain the explicit boundary for any post-close commitment.

## ADR-007 — Evaluator-driven remediation and private approvals

**Status:** Accepted · 2026-12-06

**Context:** A live persona evaluation found that the first implementation leaked creator private notes into the brand chat, ignored or mishandled creator instructions, closed on negated or impersonated acceptance, repeated licensing boilerplate, and lost long-conversation terms.

**Decision:**
- Creator notes live only in `approval_decisions.free_text`. The public transcript never contains a creator-authored approval note. A hidden system marker (`approval-decision:<id>`) triggers the resume run; conversation queries filter decision markers and legacy `approval-resume:` rows.
- Creator instructions are converted to structured terms by a dedicated extraction prompt, merged into the approval's base terms, quoted deterministically, and resumed without closing.
- Safe acceptance is decided by shared intent guards (negation, impersonation, recap, and quote-total matching), not substring matching. A brand acceptance with a different amount is treated as a counter, not a close.
- When creator approval is required, the reply is deterministic and states that the agent is checking; it never implies commitment. Approval, rejection, and instruction have separate resume prompts.
- Canonical deal terms retain payment terms, launch window, and talking points; the prompt answers the brand's actual question and avoids repeated license boilerplate and unapproved extras.
- Regression tests encode the evaluator cases and live smoke checks cover the full approval → instruction → counter → acceptance → agreement flow on DeepSeek.

**Consequences:** The approval path now has explicit public/private boundaries and more deterministic branches. Old live rows containing legacy resume notes are hidden from API reads; the public demo database is reset for the portfolio release.

