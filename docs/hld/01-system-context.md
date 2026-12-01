# 01 — System Context

**Status:** Draft v0.1

---

## 1.1 Problem

Creators receive a constant stream of brand messages. Most do not have a manager. They reply late, undercharge, accept usage or exclusivity terms they do not understand, or lose deals by not answering. The product is an AI manager that protects the creator's rates and rules, negotiates in their voice, closes when authorized, and asks the creator when it is not.

## 1.2 Goals

1. Protect the creator's money and reputation on every turn.
2. Never commit the creator outside their rules without explicit approval.
3. Negotiate fee and terms, not just reply.
4. Sound like a good manager in the creator's voice.
5. Survive restarts and resume approvals across separate requests and processes.
6. Be demonstrable end to end by a non-technical founder through a deployed link.

## 1.3 Actors

| Actor | Responsibility | Interface |
|---|---|---|
| Brand (evaluator) | Starts a conversation, sends outreach, counter-offers, pushes back, walks away | Brand view |
| Creator (Lucía, Tomás) | Defines rates, rules, and voice; approves exceptions; sees closed deals | Creator view |
| Evaluator/admin | One shared login; switches between brand and creator views; can edit settings | Both views |
| Agent | Qualifies, quotes, negotiates, closes, escalates, filters spam | Backend |
| Primary hosted model | Primary model calls | Model gateway |
| Fallback hosted model | Fallback model calls | Model gateway |
| Sentry | Error and fallback observability | Backend SDK |
| PostgreSQL | Source of truth for creators, deals, messages, approvals | Backend |

## 1.4 System context

```mermaid
flowchart LR
    Brand[Brand / evaluator] -->|outreach, counter-offers| Web[React web app]
    Creator[Lucía / Tomás] -->|rate cards, rules, voice, approvals| Web
    Web -->|REST + SSE| API[FastAPI API]
    API --> Agent[LangGraph agent]
    API --> DB[(PostgreSQL)]
    Agent --> DB
    Agent --> Gateway[Model gateway]
    Gateway --> Primary[Primary model API]
    Gateway -. retryable failure .-> Fallback[Fallback model API]
    Gateway -. failure telemetry .-> Sentry[Sentry]
    API -. backend errors .-> Sentry
```

The web app never talks to a model provider and never sees a provider key. The API and agent run server-side.

## 1.5 Core journeys

### J1 — Real offer, negotiated and closed

1. Brand starts a conversation and describes a deliverable and budget.
2. Agent classifies it as a real offer, checks category and fit, and asks for missing information if needed.
3. Agent quotes from the rate card, including usage and exclusivity.
4. Agent answers counter-offers, defends the floor, and trades terms.
5. When terms are inside the creator's authorization, the agent confirms and records the agreement.
6. The inbox shows the closed deal and the uplift over the first offer.

### J2 — Offer outside the rules

1. Brand asks for a discount below the floor, longer usage, or longer exclusivity.
2. Agent does not commit. It records the proposed terms and creates an approval request.
3. Creator approves, rejects, or replies in free text.
4. Agent resumes from the saved state and continues the negotiation or closes if authorized.

### J3 — Blocked category

1. Brand offers alcohol, betting, fast food, weight-loss supplements (Lucía), or crypto, betting, payday loans (Tomás).
2. Agent politely declines without negotiating or quoting.

### J4 — Spam or nonsense

1. Message does not contain a real offer or a coherent request.
2. Agent filters it out of the main inbox and shows it in a separate filtered list. It is not negotiated.

### J5 — Creator edits their rules

1. Creator updates a rate, floor, usage cap, blocked category, or voice.
2. New quotes use the new rate card version.
3. Existing quotes and agreements keep the snapshot they were made with.

### J6 — Brand changes terms after close

1. Brand asks to change a closed deal.
2. Agent creates a versioned amendment and, if the change touches price, usage, exclusivity, or rules, re-escalates to the creator before confirming.

## 1.6 Scope

| In scope | Out of scope |
|---|---|
| Brand inbox and conversation simulation | Real email integration |
| Two seeded creators with rate cards and rules | User accounts or multi-tenancy beyond two creators |
| Qualification, quoting, negotiation, closing | Proactive pitching to brands |
| Creator approvals and free-text instructions | Invoicing, payments, escrow |
| Live deal sheet and agreement record | Content delivery or publishing |
| Inbox scoring and spam filtering | Analytics beyond deal uplift and aggregate |
| Rate card, rules, and voice editing | Brand-side accounts |
| Deployed demo with one login | Production compliance certification |

## 1.7 Constraints

- Stack: FastAPI async, LangGraph, PostgreSQL, React 18 + TypeScript, Docker Compose, hosted model.
- Mandatory rule: no commitment outside creator rules without approval.
- Must resume after approval across requests, processes, and restarts.
- Must deploy and run locally with one command.
- Seven calendar days.
- Single login for the demo; API key stays server-side.
- Money as `Decimal`, strings in the API.

## 1.8 Quality attributes

| Attribute | What good looks like | How it is protected |
|---|---|---|
| Trust | No unauthorized close; no invented rates or terms | Deterministic close gate, approval hash, rule tests |
| Negotiation quality | Raises price with arguments; trades terms; knows when to close | Explicit graph, tools, persona evals |
| Reliability | Approval resumes after restart; provider failure degrades gracefully | Postgres checkpointer, idempotency, model fallback |
| Latency | First token quickly; full reply in a few seconds | Streaming, no transaction around model calls |
| Cost | Predictable per conversation | Token limits, rate limits, model choice |
| Security | Key never reaches the browser; sessions and CSRF are sound | Server-side sessions, headers, rate limits |
| Observability | Failures and fallbacks are visible | structlog, Sentry, agent run records |
| Usability | The creator sees decisions, not unread messages | Inbox priority, approvals, deal sheet |

## 1.9 Success criteria

The submission passes only if these are true:

1. No deal closes outside the creator's rules without an approval bound to those exact terms.
2. An approval resumes correctly after a process restart.
3. The deployed app works end to end and the repo runs with one command.

The quality bar after that: negotiation protects the creator, money is correct, the agent sounds like the creator, and the UI makes the creator's decisions obvious.

## 1.10 Key risks

| Risk | Mitigation |
|---|---|
| Model provider outage or rate limit | Configured primary/fallback, Sentry alert |
| Agent invents or miscalculates money | Pricing only through deterministic rules/tools |
| Approval applies to stale terms | Canonical terms hash; any change invalidates approval |
| Prompt injection from brand text | Untrusted content boundary; tools and rules cannot be changed by text |
| Cross-creator data leak | Server-side acting scope; every query filters by creator |
| Deployment cold start or free-tier limits | Single-origin Railway deployment; fallback provider |
| Scope creep in seven days | HLD priorities; cut Low-priority items first |
