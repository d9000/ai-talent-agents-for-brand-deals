# 11 — Open Decisions

**Status:** Living document · updated 2026-12-01

The six product decisions from the first interactive batch are resolved and recorded in `DECISIONS.md` ADR-006. The HLD sections below reflect the answers.

---

## 11.1 Resolved — Floor behavior

**Decision:** The agent never offers below the creator's floor. If the brand insists, it says the floor is the minimum and creates an approval request for the brand's proposed terms. Only the creator can authorize the exception.

**Why:** The agent defends the number; the creator retains the right to make an exception. This keeps the floor meaningful without making it a hard wall the creator cannot override.

**Affects:** `rules/close_rules.py`, `agent/nodes/guard.py`, approval reasons, persona evals.

---

## 11.2 Resolved — Negotiation rounds and walk-away

**Decision:** No conversation-level counter-round cap. Each turn is bounded by a graph step limit and token budget. A conversation is parked as `stalled` only when the brand goes silent for a configurable window or explicitly declines. The creator can revive it.

**Why:** Legitimate negotiations can take many rounds. Per-turn bounds prevent runaway cost without cutting a live deal short.

**Affects:** graph loop guard, `ConversationStatus`, rate limits, cost controls.

---

## 11.3 Resolved — Money operation order

**Decision:** Deliverable subtotal = list minus bundle discount. Usage and exclusivity are computed on the discounted subtotal. Total = discounted subtotal + usage fee + exclusivity fee. Each component and the total are quantized with `ROUND_HALF_UP`.

**Why:** The creator discounts the content fee, not the license surcharges. The order is deterministic and testable.

**Affects:** `rules/pricing_rules.py`, deal sheet totals, agreement snapshots, money tests.

---

## 11.4 Resolved — Post-close changes

**Decision:** Create a new agreement version. Re-approval is required when price, usage, exclusivity, payment terms, or rules change. Otherwise the agent may amend and record within the existing rules. The previous agreement becomes `superseded`.

**Why:** The audit chain stays intact, and the creator only sees changes that affect what they authorized.

**Affects:** agreements, approvals, guard node, creator closed-deals UI.

---

## 11.5 Resolved — Inbox scoring and statuses

**Decision:**

Statuses: `new`, `qualifying`, `negotiating`, `awaiting_creator`, `awaiting_brand`, `closed`, `declined`, `filtered`, `stalled`.

Score (0–100):

| Signal | Points |
|---|---|
| Legitimacy and specificity | 40 |
| Category and creator fit | 25 |
| Budget signal | 20 |
| Completeness and urgency | 15 |

Filtered items are separate. `awaiting_creator` always gets attention. `stalled` is inactivity-driven.

**Why:** A weighted rubric is explainable and testable. It keeps real offers above noise without asking the model to invent a ranking.

**Affects:** `rules/inbox_rules.py`, `conversations.priority_score`, inbox queries, UI tabs.

---

## 11.6 Resolved — Escalation matrix

**Decision:** Always create a creator approval for:

- Price below floor.
- Usage beyond max days.
- Exclusivity beyond max days.
- Payment terms beyond max.
- Approval-flagged category or format.
- Ambiguous rules.
- Post-close changes touching price, usage, exclusivity, payment terms, or rules.

Blocked categories are a polite decline. Spam is filtered. Neither escalates.

**Why:** Every path that could commit the creator outside their rules stops at the creator. Blocked categories are not a negotiation; they are a boundary.

**Affects:** `rules/escalation_rules.py`, approval reason codes, guard node, tests.

---

## 11.7 Secondary open items

These are smaller and can be settled during implementation:

| Item | Proposed default |
|---|---|
| Deal sheet field granularity | Sheet-level usage/exclusivity (assumed); totals on the sheet |
| Seed conversation set | 3–5 per creator across new, negotiating, awaiting creator, closed, filtered |
| `stalled` storage | Status (confirmed in ADR-006) |
| Brand view conversation list | Show the active thread plus the brand's recent conversations |
| Approval expiry | No automatic expiry for the demo; stale approvals are invalidated by terms hash |
| Fallback indicator | Development-only; production stays seamless |
| Fallback usage | Availability only, not a second opinion |
| Fallback effort | xhigh (54 index, 45.9s TTFT); high is the latency config |
| Model price snapshot | 2026-12-01; re-check before delivery |

Ask about any of these when they become blocking.

---

## 11.8 Next

The system-context scaffold, domain data model, deterministic agent core, and HTTP API contracts are in place: FastAPI, PostgreSQL schema and migrations, idempotent seed data, pricing/escalation/close rules, a LangGraph negotiation skeleton, demo auth with sessions/CSRF, and the creator/conversation/approval read-write API.

The next build order is:

1. Provider gateway and an agent event worker that persists drafts, approvals, and deal-sheet versions.
2. `Idempotency-Key` replay and the remaining SSE event types.
3. Design system and the brand/creator workspaces.
4. Deployment and persona evaluations.

Any new product decision is recorded in `DECISIONS.md` and reflected here.
