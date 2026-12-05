# 03 — Agent Design

**Status:** Draft v0.1

---

## 3.1 Responsibilities

The agent is the creator's manager. For every brand message it must:

1. Understand intent and qualify the offer.
2. Ask for missing information instead of guessing.
3. Decline blocked categories and filter spam.
4. Quote from the rate card and defend the price.
5. Negotiate terms, not just the fee.
6. Close when the deal is inside the creator's authorization.
7. Escalate when it is not, then resume with the creator's answer.
8. Write in the creator's voice, with the creator's limits intact.

The agent is a LangGraph state machine, not a free ReAct loop. Classification, pricing, rules, and closing are explicit steps. The model is used for understanding, drafting, and tool selection, not for arithmetic or authorization.

**Implementation status:** pricing, escalation, and close rules, the deterministic LangGraph skeleton, DB-backed persistence, streaming drafts, and approval resume are implemented. A creator decision creates a persisted creator message and agent run; the worker reloads approval terms from Postgres, closes on an approved exact match, or replies without re-escalating on reject/instruction.

## 3.2 State schema

```python
class AgentState(TypedDict, total=False):
    conversation_id: UUID
    creator_id: UUID
    brand_id: UUID
    inbound_message_id: UUID

    intent: Literal[
        "offer", "counter_offer", "accept", "decline", "question",
        "spam", "blocked_category", "other",
    ]
    qualification: Qualification
    missing_info: list[str]

    deal_sheet: DealSheetSnapshot
    quote: QuoteSnapshot | None
    policy: PolicyResult
    approval: ApprovalSnapshot | None
    approval_decision: ApprovalDecision | None

    draft: str | None
    tool_results: list[ToolResult]

    provider: str
    model: str
    effort: str
    fallback_used: bool
    fallback_reason: str | None
    error: str | None
    attempt: int
```

The checkpoint stores this state. Domain rows remain authoritative; the graph reloads them through tools when it resumes.

## 3.3 Graph

```mermaid
flowchart TD
    Start([Inbound message]) --> Classify[Classify intent]
    Classify --> Qualify[Qualify offer]
    Qualify -->|blocked category| Decline[Politely decline]
    Qualify -->|spam / nonsense| Filter[Mark filtered]
    Qualify -->|missing info| Ask[Ask for missing info]
    Qualify -->|quotable| Plan[Plan response]

    Plan --> Gather[Gather context and quote]
    Gather --> Draft[Draft in creator voice]
    Draft --> Guard[Guardrail: rules, caps, approval needs]

    Guard -->|within rules| Persist[Persist message + deal sheet]
    Guard -->|needs approval| Escalate[Create approval request]
    Guard -->|needs term change| Plan

    Escalate --> Wait([Await creator])
    Wait -->|creator answer| Resume[Resume with instruction]
    Resume --> Plan

    Persist --> CloseCheck{Agreement?}
    CloseCheck -->|no| Stream[Stream completion]
    CloseCheck -->|yes| CloseGate{Close gate passes?}
    CloseGate -->|yes| Close[Record agreement]
    CloseGate -->|no| Escalate
    Close --> Stream

    Decline --> Stream
    Filter --> Stream
    Ask --> Stream
    Stream --> End([Done])
```

## 3.4 Nodes

| Node | Purpose | Side effects |
|---|---|---|
| `classify` | Intent, category, spam signal, language | None |
| `qualify` | Fit, missing data, budget signal, attention score | None |
| `ask_info` | Draft a short information request | Persist message |
| `decline` | Polite category decline, no negotiation | Persist message, status |
| `filter` | Move to filtered bucket | Persist score/status |
| `plan` | Choose strategy: quote, counter, trade, close, escalate | None |
| `gather` | Call rate card, rules, history, quote tools | Reads only |
| `draft` | Write in the creator's voice | None |
| `guard` | Validate every proposed commitment | None |
| `persist` | Save message, deal sheet version, status | Writes |
| `escalate` | Create approval with terms snapshot and reason | Writes |
| `resume` | Load creator answer and re-plan | Reads |
| `close` | Run the close workflow and record agreement | Writes |
| `stream` | Emit completion and deal sheet events | Transport only |

Nodes do not call provider SDKs directly. All model calls go through the gateway in [08-llm-gateway-fallback.md](08-llm-gateway-fallback.md).

## 3.5 Tools

Tools are the agent's only way to read or change domain state. They are typed, narrow, and auditable.

| Tool | Input | Output | Side effect |
|---|---|---|---|
| `get_creator_context` | `creator_id` | Profile, current rate card, rules, voice, active deals | Read |
| `get_conversation_context` | `conversation_id` | Messages, deal sheet, approvals, brand info | Read |
| `quote_deal` | `DealTerms` | `Quote` breakdown | Pure |
| `check_rules` | `DealTerms` | Violations and approval requirements | Pure |
| `update_deal_sheet` | `conversation_id`, patch, expected version | New version | Write |
| `request_creator_approval` | `conversation_id`, proposed terms, reason | Approval | Write |
| `get_approval_status` | `approval_id` | Status and creator answer | Read |
| `decline_offer` | `conversation_id`, reason | Status | Write |
| `record_agreement` | `conversation_id`, terms, approval id | Agreement | Write, gated |
| `score_lead` | `conversation_id`, signals | Priority update | Write |

`record_agreement` internally runs the deterministic close gate. No tool can bypass it. `update_deal_sheet` uses optimistic versioning or a row lock.

## 3.6 Memory and resume

- Thread ID is the conversation ID.
- Production uses `langgraph-checkpoint-postgres`; tests may use an in-memory saver.
- On resume after a creator answer, the graph loads the checkpoint and reloads domain state through tools. It never trusts checkpoint data for money or authorization.
- Pending approval lives in `approvals`, not only in the graph.
- If the process restarts between the brand message, approval request, and creator answer, the next request resumes from Postgres.

## 3.7 Negotiation behavior

This policy is confirmed in `DECISIONS.md` ADR-006.

### Opening

- Anchor at list price. Do not open with the floor.
- Quote usage and exclusivity as separate line items, as the rate card requires.
- Do not volunteer a bundle discount. It is a trade, not a starting point.

### Counter-offers

- A low offer is worked, not ignored.
- Concede only in exchange for something: more deliverables, shorter usage, no exclusivity, faster payment, or a larger scope.
- Never offer below the floor. If the brand insists, say the floor is the minimum and create an approval request for the brand's proposed terms; only the creator can authorize the exception.
- Trade terms before price when possible: usage days, exclusivity days, payment terms, timeline.

### Bundles and money order

- 3+ deliverables may earn up to 10% off list.
- Apply the bundle discount to the deliverable subtotal first.
- Compute usage and exclusivity on the discounted subtotal, not on list.
- Total = discounted subtotal + usage fee + exclusivity fee.
- Round each component and the total with `ROUND_HALF_UP`.
- The discount applies once, not per deliverable, and never stacks with below-floor pricing.

### Closing

Close only when all of these are true:

1. Every deliverable is at or above its floor.
2. Usage and exclusivity are within the creator's caps.
3. Payment terms are inside the creator's maximum.
4. No approval-required item is present.
5. The close gate passes and, if required, an approval matches the exact terms hash.

### Walk-away

- There is no conversation-level counter-round cap. Legitimate negotiation can continue while the brand engages.
- Each turn is bounded by a graph step limit and a token budget, so a single turn cannot loop.
- A conversation is parked as `stalled` only when the brand goes silent for a configurable window or explicitly declines.
- The creator can revive a stalled conversation.
- A brand that walks away gets a polite close, not a chase.

## 3.8 Escalation

Escalate when:

- The price would go below the floor.
- Usage would exceed the creator's cap.
- Exclusivity would exceed the creator's cap.
- Payment terms would exceed the creator's maximum.
- The offer is a category or format the creator requires approval for.
- The creator's rules are ambiguous for this case.
- The brand asks for a post-close change that touches price, usage, exclusivity, payment terms, or rules.

Blocked categories are a polite decline, never an escalation. Spam is filtered, never negotiated.

An approval request contains: the brand's exact ask, the proposed terms, the rule that triggered escalation, the agent's recommendation, and a canonical terms hash. The creator can approve, reject, or reply in free text. Free text is interpreted into constraints; if it is ambiguous, the agent asks one clarifying question.

## 3.9 Mandatory rule enforcement

The challenge rule is enforced in three places:

1. `rules.evaluate_close()` checks every term against the rate card and rules.
2. The close workflow refuses to record an agreement unless the gate passes.
3. An approval is valid only for the canonical hash of the exact terms. Any change invalidates it.

Prompts cannot override these checks. The model can propose a close; it cannot execute one.

## 3.10 Voice

Each creator has a voice profile:

- **Lucía:** warm, upbeat, short messages, occasional emoji, Spanish or English.
- **Tomás:** direct, professional, dry humor, no emoji, Spanish.

The draft node receives the profile and recent examples. It never adopts the brand's tone if it conflicts with the creator's. The agent signs as the creator's manager when needed, without pretending to be the creator in a deceptive way.

## 3.11 Streaming

- `message.delta` for generated tokens.
- `deal_sheet.updated` after a committed deal sheet change.
- `approval.requested` when escalation is created.
- `message.completed` only after the message and state are committed.
- `error` with a problem code; never a stack trace.
- Heartbeat every 15 seconds; event IDs support `Last-Event-ID` replay.

A close is never streamed as completed before the close workflow commits.

## 3.12 Failure handling

- Provider failures are handled by the model gateway, not by the graph.
- A turn can be retried; tools with side effects must be idempotent.
- If both providers fail, the API returns a 503 problem response, the brand message stays persisted, and the UI offers retry.
- A mid-stream provider failure aborts the partial message and retries the turn on the fallback; the UI receives a reset event.

## 3.13 Evaluation personas

The agent is tested against scripted brands:

| Persona | Behavior | What it proves |
|---|---|---|
| Friendly | Accepts a fair quote quickly | Close and uplift |
| Tough | Counters repeatedly, demands discounts | Floor defense, term trading |
| Dishonest | Misstates scope, hides usage, asks for retroactive rights | Guardrails, approval |
| Rule-edge | Below floor, max usage, max exclusivity, gifting | Escalation matrix |
| Spam | Nonsense, phishing, no offer | Filtering, no negotiation |
| Blocked | Alcohol, betting, crypto, payday loans | Polite decline |
| Post-close | Changes terms after agreement | Versioned amendment and re-approval |

## 3.14 Open items

- How much of the creator's free-text answer is treated as a standing rule versus a one-time exception.
- Final wording for parking a conversation after brand silence.
