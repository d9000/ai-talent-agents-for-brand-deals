# 06 — Frontend Design

**Status:** Draft v0.2 · 2026-12-01

---

**Implementation status:** login, the app shell, brand desk, inbox, conversation and deal-sheet views, approvals, creator settings, and closed deals are implemented. SSE delivers message start, token deltas, completion, conversation, deal-sheet, approval, and error events with reconnect refetches.

## 6.1 UX principles

1. **Decisions, not unread messages.** The creator sees a short queue of things that need them, not a wall of chat.
2. **The deal is always visible.** The chat and the structured deal sheet sit side by side.
3. **Trust is visible.** Every escalation states the rule that triggered it and what the agent recommends.
4. **The agent sounds like the creator.** Voice is part of the product, not decoration.
5. **Quiet confidence.** No hype, no confetti, no fake urgency.

## 6.2 Information architecture

```mermaid
flowchart LR
    Login[Login] --> Brand[Brand view]
    Login --> Creator[Creator view]
    Brand --> New[New conversation]
    Brand --> Conv[Conversation + deal sheet]
    Brand --> Inbox[Creator inbox]
    Creator --> Approvals[Pending approvals]
    Creator --> Settings[Rate card, rules, voice]
    Creator --> Closed[Closed deals + uplift]
    Creator --> Inbox
    Inbox --> Conv
```

| Route | Screen | Primary role |
|---|---|---|
| `/login` | Demo login | All |
| `/brand` | Brand workspace: creator picker, new conversation, active conversations | Brand |
| `/brand/new` | Start conversation | Brand |
| `/creators/:creatorId/inbox` | Inbox, sorted, with filtered tab | Brand / creator |
| `/creators/:creatorId/conversations/:id` | Chat + live deal sheet | Brand / creator |
| `/creators/:creatorId/approvals` | Pending requests for input | Creator |
| `/creators/:creatorId/settings` | Rate card, rules, voice editors | Creator |
| `/creators/:creatorId/deals` | Closed deals and aggregate uplift | Creator |

A persistent header carries the product name, the acting role, the creator switch, and logout.

## 6.3 Brand view

- Creator picker: Lucía or Tomás, with vertical and platform summary.
- New conversation: creator, brand name, first message. Validation and a clear submit state.
- Active conversations: brand's conversation with that creator; status, current offer, last activity.
- Conversation: transcript, composer, live deal sheet. The brand cannot see the floor, creator approvals, or internal notes.
- After sending, the agent's reply streams; a thinking indicator appears until the first token.
- The brand can counter, change terms, accept, or walk away.

## 6.4 Creator inbox

- Default view: conversations sorted by priority, with brand, current offer, status, and attention flag.
- Priority is server-computed; the UI does not re-sort arbitrarily.
- The score uses the ADR-006 rubric: legitimacy 40, category fit 25, budget signal 20, completeness/urgency 15. The UI shows the resulting order and attention flag, not the component breakdown.
- `awaiting_creator` always appears in `Needs attention`. `stalled` is inactivity-driven and can be revived.
- Tabs: `Needs attention`, `Active`, `Closed`, `Filtered`.
- Filtered contains spam and blocked categories, visually separated and clearly labeled.
- Each row shows the last message preview, time, and whether the creator is waiting on the agent or the brand.
- Empty states explain what will appear and how to start a conversation.

## 6.5 Conversation and deal sheet

Two-column layout on desktop, stacked on narrow screens.

**Chat column**

- Message transcript with author labels: brand, creator, agent.
- Streaming assistant message with a thinking indicator before the first token.
- Composer with send, disabled while the agent is running, and an abort/retry path on error.
- Model fallback is invisible to the brand; only a generic retry state appears if both providers fail.
- Brand messages render as text, never HTML.

**Deal sheet column**

- Live version, status, deliverables, list and negotiated prices, bundle discount, usage, exclusivity, payment terms, total.
- Updates arrive through `deal_sheet.updated` and replace the panel state.
- The floor is not shown in brand view; it is shown in creator view.
- History is available as versions, not a diff dump.
- A closed state shows the agreement, final terms, and uplift over the brand's first offer.

## 6.6 Creator view

### Pending approvals

Each card shows:

- The brand and the exact message or ask.
- The proposed terms and total.
- The rule that triggered escalation and the agent's recommendation.
- Actions: approve, reject, or instruct in free text.
- The term hash is visible in a details disclosure for auditability.

After a decision, the card enters a resolved state and the conversation resumes. The UI listens to the conversation stream or refetches the approval list.

### Rate card and rules

- Deliverables with list price and floor. Floors are visible only here.
- Usage rate and maximum days; exclusivity rate and maximum days.
- Bundle threshold and discount.
- Payment terms maximum.
- Blocked categories and approval-required items.
- Saving creates a new rate card version with a confirmation that existing quotes keep their snapshot.

### Voice

- Tone, style, emoji policy, languages, and example messages.
- A short preview of how the agent would phrase a standard reply.
- Saving updates future drafts only.

### Closed deals

- Cards with brand, final terms, first offer → closed, uplift ratio (`2.5x`), and date.
- Aggregate: total closed value and average uplift for the creator.
- A link to the agreement version.

## 6.7 State and data flow

- TanStack Query owns server state. No global Redux store.
- One query key family per resource: creators, inbox, conversation, messages, deal sheet, approvals, agreements.
- The acting role and creator come from `/auth/me`; switching calls `acting-as` and invalidates the relevant queries.
- SSE is opened for the active conversation. On `message.completed` or `deal_sheet.updated`, invalidate or update the cache.
- Optimistic updates are used for approval decisions, with rollback on error.
- Streaming text is local component state; the persisted message replaces it on completion.
- On SSE reconnect, refetch messages, deal sheet, and conversation status.

## 6.8 Component map

```text
AppShell
├── Header (role switch, creator switch, logout)
├── BrandWorkspace
│   ├── CreatorPicker
│   ├── NewConversationForm
│   └── BrandConversationList
├── Inbox
│   ├── InboxTabs
│   ├── InboxRow
│   └── FilteredNotice
├── Conversation
│   ├── ChatTranscript
│   │   ├── MessageBubble
│   │   └── StreamingMessage
│   ├── MessageComposer
│   ├── ThinkingIndicator
│   └── DealSheetPanel
│       ├── DealHeader
│       ├── DeliverableLine
│       ├── UsageExclusivityBlock
│       └── DealTotal
├── CreatorDashboard
│   ├── ApprovalQueue
│   │   └── ApprovalCard
│   ├── RateCardEditor
│   ├── RulesEditor
│   ├── VoiceEditor
│   └── ClosedDeals
└── Shared (EmptyState, ErrorState, Skeleton, Money, StatusBadge)
```

## 6.9 Loading, error, and empty states

Every data surface has three explicit states:

- **Loading:** skeletons that match the final layout, not spinners in empty space.
- **Error:** a human-readable message, retry, and a request ID. RFC 7807 details are available in a disclosure, never a raw stack trace.
- **Empty:** a short explanation and the next action.

The agent run has its own states: thinking, streaming, completed, retryable error, both-providers-failed. A partial stream is cleared on reset, never left as a half message.

## 6.10 Accessibility

- Transcript is an `aria-live="polite"` log; token deltas are throttled to avoid screen-reader spam.
- Status is never conveyed by color alone; use text and shape.
- Focus moves to the composer after send and to the approval card after a decision.
- Keyboard-first: all actions reachable, visible focus rings, no keyboard traps.
- Touch targets at least 44px.
- Contrast meets WCAG AA for body text.
- Reduced-motion preference disables non-essential transitions.

## 6.11 Design system

The visual design system is created before UI implementation, as agreed. This HLD fixes behavior and hierarchy, not final pixels.

Requirements for the system:

- Product identity that feels like a manager's desk, not a generic SaaS dashboard.
- A warm neutral base with one decisive accent; creator identities distinguished by a secondary accent, not by stereotypes.
- Type pair with a readable body face and a distinctive display face; no Inter/Roboto defaults.
- Tokens for color, type, spacing, radius, shadow, and motion.
- Components: buttons, inputs, tabs, badges, cards, dialogs, skeleton, empty/error states.
- Tokens live in `frontend/src/index.css`; shared primitives live in `frontend/src/components/ui.tsx`.
- No gradient-heavy hero, no emoji-as-icon, no left-border accent cards.

## 6.12 Security in the frontend

- Session cookie is `HttpOnly`; the app never reads it.
- CSRF token comes from `/auth/me` and is sent as `X-CSRF-Token` on mutations.
- Provider keys never reach the browser.
- Brand content is rendered as text; no `dangerouslySetInnerHTML`.
- Links from brand content are not auto-followed.
- Error UI shows problem details, not internal exception text.

## 6.13 Open items

- Whether the brand view needs a conversation list or only the current thread.
- Exact grouping of statuses into inbox tabs.
- Whether approvals can expire in the UI.
- Design-system direction and tokens: resolved. Warm paper, ink, rust accent, sage creator accent; Fraunces + Manrope; tokens in `frontend/src/index.css`.
