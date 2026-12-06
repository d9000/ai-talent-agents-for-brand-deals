# Decisions

> Delivery artifact required by section 8 of the challenge. One entry per decision the brief leaves open. Keep entries short: decision, alternatives, why, consequence.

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

**Status:** Accepted · 2026-12-01

| Area | Decision |
|---|---|
| LLM | **OpenAI GPT-6.2 Sol** primary (`gpt-6.2-sol`, effort `high`), **Google Gemini 4 Hydrogen** fallback (`gemini-4-hydrogen`, effort `xhigh`); own `OPENAI_API_KEY` / `GEMINI_API_KEY` on the server; model IDs, effort, max tokens, and timeouts are environment variables. Chosen over Claude Sonnet 5.5 because it matches Sonnet's max quality at a fraction of the measured task cost. See ADR-005 and the price comparison below. No settings screen. |
| Deployment | **Single-origin container**: FastAPI serves the built React app and the API. Deploy to **Railway** with Railway Postgres. Fallback: Render + Neon if free-tier limits block it. |
| Frontend | **Vite** + React 18 + TypeScript strict, React Router, TanStack Query, Tailwind, `openapi-typescript` + `openapi-fetch`, Vitest + Testing Library, ESLint/Prettier, npm. No heavy UI kit; Radix only if a dialog or menu needs it. |
| Streaming | SSE via `sse-starlette`. |
| Tests | pytest, pytest-asyncio, httpx; testcontainers PostgreSQL for integration. |
| Observability | structlog with request/run IDs and token/cost counters; Sentry for backend errors and fallback alerts; no LangSmith. |
| CI | GitHub Actions: ruff, mypy, import-linter, pytest, frontend build/test, Docker build. |
| Rate limiting | In-process limiter for the single-instance demo; documented as such. |

**Model price comparison (2026-12-01):**

| Model (effort) | Role | AA index | Cost/AA task | Input $/M | Cached input $/M | Output $/M | TTFT | Context |
|---|---:|---:|---:|---:|---:|---:|---:|
| OpenAI GPT-6.2 Sol (high) | Primary | 55 | ≤$1.01* | $2.00 | $0.10 | $10.00 | 15.2s | 1.05M |
| Google Gemini 4 Hydrogen (xhigh) | Fallback | 54 | $3.16 | $1.50 | $0.075 | $7.50 | 45.9s | 1M |
| Claude Sonnet 5.5 (max) | Baseline | 55 | $10.02 | $2.00 | $0.10 | $10.00 | 263.9s | 1M |

\* AA Intelligence Index v5.0.2; cost/AA task is AA's measured max-effort cost. GPT-6.2 Sol high uses fewer tokens than max, so $1.01 is an upper bound. GPT-6.2 Sol max is 57/$1.01/105.2s; medium is 52/3.6s. Gemini Hydrogen high is 51/17.6s. Sonnet high is 41/11.0s.

GPT-6.2 Sol high matches Sonnet 5.5 max on the AA index (55) at ≤$1.01 vs $10.02 measured max-effort task cost, and is far faster to first token (15.2s vs 263.9s). The saving is token efficiency, not a lower list price: GPT-6.2 Sol uses 22.7M output tokens at high vs Sonnet high's 54.7M, and 60.9M at max vs Sonnet max's 335M. Gemini Hydrogen xhigh is one point behind Sonnet max at roughly one-third of the task cost. At demo volume a 10-turn negotiation is cents on either candidate, so quality and latency dominate; this table matters at scale.

**Alternatives:** Claude Sonnet 5.5 (equal max index, ~10x the measured task cost), Claude Haiku 5.5 (a tier below; slow at max effort), GPT-6.1 Terra (cheaper but lower index and slower TTFT), Gemini 4 Neon/Carbon (higher task cost), GPT-6.2 Astra (higher token price), split frontend hosting (rejected; cookies and SSE are simpler on one origin), LangSmith (rejected; extra key and cost without changing the product).

**Consequences:** One deployable unit and one origin. Model IDs, effort, temperature where supported, and limits are configuration, not code. Two provider adapters (OpenAI Responses API and Gemini API) sit behind the gateway. The deployment URL and credentials go in the README at delivery.

**Sources:** OpenAI model catalog and GPT-6.2 announcement; Google Gemini 4 Hydrogen pricing; Artificial Analysis Intelligence Index v5.0.2. Prices checked 2026-12-01; re-check before delivery.

## ADR-004 — Demo authentication and session model

**Status:** Accepted · 2026-12-01

**Context:** The app is public, uses one shared login, switches between brand and creator views, and holds server-side LLM keys. There are no user accounts.

**Decision:** One credential from `DEMO_USERNAME` / `DEMO_PASSWORD`, compared in constant time. Server-side sessions in `auth_sessions`: a 256-bit random token whose SHA-256 hash is stored; `HttpOnly`, `Secure` in production, `SameSite=Lax` cookie; 8-hour idle and 24-hour absolute timeouts; rotate on login, revoke on logout. CSRF uses a synchronizer token stored in the session, required as `X-CSRF-Token` on mutations, plus an Origin check. `POST /api/v1/auth/acting-as` updates the session's acting role and creator; every query is scoped by it. Login, messages, and agent runs are rate-limited. The provider keys never leave the server. Full rules are in `CODING_STANDARDS.md` section 8.

**Alternatives:** Signed stateless cookie (simpler, but no revocation or audit and role state is client-side); JWT (overkill, revocation pain); HTTP Basic at the proxy (poor UX, no role context).

**Why:** Server-side sessions give revocation, audit, and a server-owned role switch at the cost of one table and four endpoints. This follows OWASP ASVS session and CSRF guidance without building a user system.

**Standards:** OWASP ASVS (authentication, session management), OWASP Session Management and CSRF Prevention cheat sheets, NIST SP 800-63B (rate limiting and credential handling).

**Consequences:** One `auth_sessions` table, cleanup for expired rows, and session-wide role switching (all tabs follow). The published demo password is intentionally not hashed because hashing a public credential adds no security; a real product would use per-user records and Argon2id.

## ADR-005 — Model fallback: GPT-6.2 Sol to Gemini 4 Hydrogen, with Sentry

**Status:** Accepted · 2026-12-01

**Context:** The brief does not require a fallback, but the deployed demo is judged live. A single provider can fail from rate limits, overload, insufficient balance, timeouts, or an outage. OpenAI GPT-6.2 Sol is primary for quality and task cost; Gemini 4 Hydrogen is an independent fallback with near-Sonnet quality and a lower sticker price.

**Decision:** Route every model call through one gateway with two provider adapters. Primary: OpenAI `gpt-6.2-sol` at `high`; fallback: Google `gemini-4-hydrogen` at `xhigh`. Both model IDs and effort levels are env-configured. Fallback only on retryable failures: 429, 5xx, timeouts, connection errors, overload, and insufficient balance. Do not fallback on invalid requests or content refusals. One jittered retry, then fallback; a circuit breaker opens after 3 consecutive primary failures for 60 seconds. Report the primary failure to Sentry with provider, model, effort, error class, and request, conversation, and run IDs; never send prompts, messages, or keys. Streaming fallback is allowed only before the first token; a mid-stream failure aborts the partial message and retries the turn on the fallback with a reset event. Record provider, model, effort, fallback_used, and reason per agent run. If both providers fail, return 503, keep the brand message persisted, and do not mutate the deal.

**Alternatives:** No fallback (simpler, but one provider incident stops the demo); LiteLLM or a router (extra dependency); one OpenAI-compatible client (rejected because Gemini's native thinking, thought-signature, and caching behavior need a dedicated adapter); Claude as primary (rejected: equal max index at roughly ten times the measured task cost).

**Why:** Two independent providers keep the public demo alive through rate limits and outages. GPT-6.2 Sol gives Sonnet-class quality at a fraction of the measured task cost; Gemini Hydrogen is close behind and cheaper per token. Sentry makes failures visible instead of silently degrading quality.

**Consequences:** Two SDKs, two keys, and tool-call/streaming contract tests for both adapters. OpenAI uses the Responses API with preserved reasoning and prompt caching; Gemini uses its native API with thinking levels, thought signatures, and implicit caching. The fallback is slower (xhigh TTFT ~46s) and more expensive per task than the primary; it is for reliability, never cost arbitrage. Both providers receive message content; this data-residency risk is accepted for synthetic demo data, but a real product needs DPAs and region selection. Gemini's paid tier does not train on content; the free tier does. Fallback spikes trigger alerts.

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
