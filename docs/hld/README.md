# High-Level Design — AI Talent Agent for Brand Deals

**Status:** Final revision v0.2 · 2026-12-06

> **Revision note:** These HLD pages were written during the initial build. The final implementation uses **DeepSeek Chat (`deepseek-chat`)** as primary and **DeepSeek Reasoner (`deepseek-reasoner`)** as fallback through one server-side `DEEPSEEK_API_KEY`; see `docs/hld/08-llm-gateway-fallback.md`, `DECISIONS.md` ADR-003/005/007, and the README. Where older pages still describe two providers or two keys, the final DeepSeek stack and ADR-007 win.

**Owner:** Daniel

**Sources of truth:** the challenge brief, `DECISIONS.md` (product and stack decisions), and `CODING_STANDARDS.md` (backend conventions). Where this document and those disagree, those win; this document explains the shape.

---

## What this is

A high-level design for an AI agent that represents content creators in brand negotiations. The creator sets rates, rules, and voice once. The agent handles the inbox, qualifies offers, negotiates fee and terms, closes within the creator's authorization, and escalates everything else.

Two creators are seeded: Lucía Ferraro (fitness and wellness) and Tomás Ibarra (tech and gaming). The evaluator plays the brand in a chat UI and can switch to each creator's view.

This HLD covers the full solution: system context, architecture, agent, data, API, frontend, security, model gateway, deployment, and testing. The six product policies are resolved in `DECISIONS.md` ADR-006 and summarized in [11-open-decisions.md](11-open-decisions.md); only secondary items remain open.

---

## Architecture at a glance

- **Frontend:** React 18 + TypeScript SPA built with Vite, served from the same origin as the API.
- **Backend:** async FastAPI, horizontal layers, Pydantic boundaries, SQLAlchemy 2 + asyncpg + Alembic.
- **Agent:** LangGraph explicit state machine with a Postgres checkpointer; tools call deterministic domain layers.
- **Data:** PostgreSQL is the product source of truth; LangGraph checkpoints are agent memory only.
- **Models:** DeepSeek primary, DeepSeek Reasoner fallback, through one gateway; failures reported to Sentry.
- **Safety:** a deterministic close gate enforces the challenge's mandatory rule; approvals bind to a canonical terms hash.
- **Runtime:** one Docker Compose command locally; one single-origin container plus Postgres on Railway in production.

---

## Document map

| # | Document | Covers |
|---|---|---|
| 00 | This README | Index, conventions, reading order |
| 01 | [System context](01-system-context.md) | Goals, actors, scope, journeys, quality attributes |
| 02 | [Architecture](02-architecture.md) | Containers, components, flows, state ownership, NFRs |
| 03 | [Agent design](03-agent-design.md) | LangGraph state, nodes, tools, negotiation, guardrails, resume |
| 04 | [Data model](04-data-model.md) | ERD, tables, deal sheet, money, seed, constraints |
| 05 | [API contracts](05-api-contracts.md) | REST, SSE, auth, errors, idempotency, OpenAPI |
| 06 | [Frontend design](06-frontend-design.md) | Screens, states, streaming, creator view, accessibility |
| 07 | [Security and auth](07-security-auth.md) | Threat model, sessions, CSRF, secrets, prompt injection |
| 08 | [LLM gateway and fallback](08-llm-gateway-fallback.md) | DeepSeek to DeepSeek Reasoner fallback, retries, circuit breaker, Sentry |
| 09 | [Deployment and operations](09-deployment-operations.md) | Compose, Railway, env vars, runbook, cost controls |
| 10 | [Testing and evaluation](10-testing-evaluation.md) | Test pyramid, must-have gates, personas, acceptance |
| 11 | [Open decisions](11-open-decisions.md) | Product decisions and proposed defaults |

---

## Reading order

1. Start with 01 and 02 for the product and system shape.
2. Read 03 and 08 together: the agent is only as trustworthy as its guardrails and its failure handling.
3. Read 04 and 05 before writing backend code.
4. Read 06 and 07 before building the UI and the login.
5. Use 10 as the delivery checklist.
6. Resolve 11 interactively; each answer is recorded in `DECISIONS.md`.

---

## Conventions

- **Confirmed** means the decision is recorded in `DECISIONS.md`.
- **Proposed** means this HLD recommends it but the product answer is still open.
- Money is always a decimal string in API examples (`"1200.00"`), never a JSON number.
- Diagrams use Mermaid and render on GitHub.
- The word "creator" means one of the two seeded talent profiles. "Brand" means the evaluator playing a brand in a conversation.

---

## Non-goals

Proactive pitching, invoicing, payments, escrow, content delivery, multi-tenant user accounts, and real email integration are out of scope, per the brief.
