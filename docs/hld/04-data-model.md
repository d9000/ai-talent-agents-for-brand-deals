# 04 — Data Model

**Status:** Draft v0.1

---

## 4.1 Principles

- PostgreSQL is the product source of truth.
- Every creator-owned table has `creator_id`, indexed, and every query filters on it.
- Money is `Numeric(12,2)` and `Decimal`; never `float`. API payloads use strings.
- Rate cards are immutable and versioned. Quotes and agreements snapshot the version.
- Deal sheets are versioned and append-only. The current pointer is explicit.
- Approvals bind to a canonical hash of the exact terms.
- Audit events are append-only.
- LangGraph checkpoints live in their own tables; they are not read as product state.

## 4.2 ERD

```mermaid
erDiagram
    CREATORS ||--o{ RATE_CARDS : has
    CREATORS ||--o{ CREATOR_VOICES : has
    CREATORS ||--o{ ACTIVE_DEALS : holds
    CREATORS ||--o{ CONVERSATIONS : owns
    RATE_CARDS ||--o{ RATE_CARD_ITEMS : contains
    RATE_CARDS ||--|| CREATOR_RULES : defines
    BRANDS ||--o{ CONVERSATIONS : starts
    CONVERSATIONS ||--o{ MESSAGES : contains
    CONVERSATIONS ||--|| DEAL_SHEETS : has
    DEAL_SHEETS ||--o{ DEAL_SHEET_VERSIONS : versions
    DEAL_SHEET_VERSIONS ||--o{ DEAL_LINE_ITEMS : contains
    CONVERSATIONS ||--o{ APPROVALS : requests
    APPROVALS ||--o{ APPROVAL_DECISIONS : records
    CONVERSATIONS ||--o{ AGREEMENTS : closes
    CONVERSATIONS ||--o{ AGENT_RUNS : runs
    AUDIT_EVENTS }o--|| CONVERSATIONS : references
```

Auth sessions are outside the domain ERD; their shape is in ADR-004 and `CODING_STANDARDS.md` section 8. The demo has no user accounts.

## 4.3 Table catalog

### `creators`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid pk | |
| `slug` | text unique | `lucia-ferraro`, `tomas-ibarra` |
| `display_name` | text | |
| `vertical` | text | fitness, tech |
| `languages` | text[] | |
| `currency` | char(3) | USD |
| `timezone` | text | |
| `created_at`, `updated_at` | timestamptz | |

### `rate_cards`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid pk | |
| `creator_id` | uuid fk | |
| `version` | integer | unique with creator |
| `effective_from` | timestamptz | |
| `is_current` | boolean | one per creator |
| `created_at` | timestamptz | |

No updates to a published rate card. Edits create a new version.

### `rate_card_items`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid pk | |
| `rate_card_id` | uuid fk | |
| `kind` | text | reel, story_set, tiktok, yt_integration, yt_dedicated, yt_short, twitch_mention |
| `list_price` | numeric(12,2) | |
| `floor_price` | numeric(12,2) | never exposed in full to the brand |
| `unit` | text | deliverable, set, video |
| unique | (`rate_card_id`, `kind`) | |

### `creator_rules`

One row per rate card version.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid pk | |
| `rate_card_id` | uuid fk unique | |
| `usage_rate_pct` | numeric(5,2) | 30.00 or 20.00 |
| `usage_max_days` | integer | 90 or 180 |
| `exclusivity_rate_pct` | numeric(5,2) | 25.00 or 30.00 |
| `exclusivity_max_days` | integer | 60 or 90 |
| `bundle_min_items` | integer | 3 |
| `bundle_discount_pct` | numeric(5,2) | up to 10.00 |
| `payment_terms_max_days` | integer | 30 or 45 |
| `blocked_categories` | text[] | |
| `approval_categories` | text[] | |
| `approval_formats` | text[] | |
| `notes` | text | free-form creator guidance |

### `creator_voices`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid pk | |
| `creator_id` | uuid fk | |
| `tone` | text | warm, direct |
| `style` | text | short messages, dry humor |
| `emoji_policy` | text | occasional, none |
| `examples` | jsonb | sample messages |
| `updated_at` | timestamptz | |

### `active_deals`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid pk | |
| `creator_id` | uuid fk | |
| `brand_name` | text | Hidra, NovaGear |
| `category` | text | sports drinks, gaming peripherals |
| `exclusivity_scope` | text | category or none |
| `starts_at`, `ends_at` | date | |
| `notes` | text | |

### `brands`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid pk | |
| `name` | text | |
| `domain` | text nullable | |
| `created_at` | timestamptz | |

Brands are created on first outreach. No brand accounts.

### `conversations`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid pk | |
| `creator_id` | uuid fk | |
| `brand_id` | uuid fk | |
| `status` | text | see statuses |
| `priority_score` | numeric(5,2) | inbox sort |
| `first_offer_total` | numeric(12,2) nullable | |
| `current_offer_total` | numeric(12,2) nullable | |
| `currency` | char(3) | USD |
| `needs_attention` | boolean | creator queue |
| `filtered_reason` | text nullable | spam, blocked |
| `seed_key` | text unique nullable | idempotent seed key |
| `created_at`, `updated_at`, `last_message_at` | timestamptz | |

Indexes: (`creator_id`, `status`, `priority_score` desc), (`creator_id`, `last_message_at` desc).

### `messages`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid pk | |
| `conversation_id` | uuid fk | |
| `author` | text | brand, creator, agent, system |
| `body` | text | max 4,000 chars for inbound |
| `client_message_id` | text nullable | idempotency |
| `provider`, `model` | text nullable | agent messages |
| `fallback_used` | boolean | |
| `created_at` | timestamptz | |

Unique (`conversation_id`, `client_message_id`) where not null.

### `deal_sheets`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid pk | |
| `conversation_id` | uuid fk unique | |
| `current_version` | integer | |
| `status` | text | draft, quoted, negotiating, agreeing, closed, declined |
| `updated_at` | timestamptz | |

### `deal_sheet_versions`

Append-only snapshots.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid pk | |
| `deal_sheet_id` | uuid fk | |
| `version` | integer | unique with deal sheet |
| `terms` | jsonb | canonical snapshot |
| `subtotal`, `discount`, `usage_fee`, `exclusivity_fee`, `total` | numeric(12,2) | |
| `usage_days`, `exclusivity_days` | integer | snapshot |
| `currency` | char(3) | |
| `rate_card_version` | integer | |
| `created_by` | text | agent, creator, system |
| `created_at` | timestamptz | |

### `deal_line_items`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid pk | |
| `deal_sheet_version_id` | uuid fk | |
| `kind` | text | |
| `quantity` | integer | |
| `list_price`, `floor_price`, `discount`, `line_total` | numeric(12,2) | |
| `position` | integer | stable order |

Usage and exclusivity currently attach to the deal sheet, not to each line. This keeps the fee base equal to the discounted deliverable subtotal.

### `approvals`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid pk | |
| `conversation_id` | uuid fk | |
| `reason_code` | text | BELOW_FLOOR, USAGE_CAP, EXCLUSIVITY_CAP, PAYMENT_TERMS, APPROVAL_ITEM, AMBIGUOUS, POST_CLOSE_CHANGE |
| `proposed_terms` | jsonb | exact terms |
| `terms_hash` | text | canonical SHA-256 |
| `status` | text | pending, approved, rejected, superseded, expired |
| `agent_recommendation` | text | |
| `created_at`, `resolved_at` | timestamptz | |

Indexes: (`conversation_id`, `status`), (`terms_hash`).

### `approval_decisions`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid pk | |
| `approval_id` | uuid fk | |
| `decision` | text | approve, reject, instruct |
| `free_text` | text nullable | creator instruction |
| `created_by` | text | creator |
| `created_at` | timestamptz | |

### `agreements`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid pk | |
| `conversation_id` | uuid fk | |
| `version` | integer | amendments increment |
| `terms` | jsonb | |
| `terms_hash` | text | |
| `total` | numeric(12,2) | |
| `currency` | char(3) | |
| `first_offer_total` | numeric(12,2) | |
| `uplift_ratio` | numeric(8,4) | total / first offer |
| `status` | text | active, superseded |
| `created_at` | timestamptz | |

Unique (`conversation_id`, `version`).

### `agent_runs`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid pk | |
| `conversation_id` | uuid fk | |
| `inbound_message_id` | uuid fk unique | one run per inbound |
| `provider` | text | deepseek, deepseek |
| `model` | text | |
| `effort` | text | high, xhigh, medium |
| `fallback_used` | boolean | |
| `fallback_reason` | text nullable | |
| `status` | text | running, completed, failed |
| `prompt_tokens`, `completion_tokens` | integer | |
| `cached_input_tokens`, `reasoning_tokens` | integer | |
| `cost_usd` | numeric(12,6) | |
| `ttft_ms` | integer | |
| `latency_ms` | integer | |
| `error_code` | text nullable | |
| `started_at`, `finished_at` | timestamptz | |

### `audit_events`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid pk | |
| `actor_type`, `actor_id` | text | |
| `action` | text | |
| `entity_type`, `entity_id` | text | |
| `conversation_id` | uuid nullable | |
| `payload` | jsonb | redacted |
| `request_id` | text | |
| `created_at` | timestamptz | |

### `auth_sessions`

See ADR-004 and `CODING_STANDARDS.md` section 8. Stores token hash, acting role, acting creator, CSRF token, timestamps, revocation, user agent, IP.

### `idempotency_keys`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid pk | |
| `scope` | text | endpoint or operation |
| `key` | text | client key |
| `request_hash` | text | detect key reuse with different body |
| `response_body` | jsonb | replay result |
| `status` | integer | HTTP status |
| `created_at`, `expires_at` | timestamptz | |

Unique (`scope`, `key`).

## 4.4 Deal sheet shape

The live deal sheet is a projection of the current version:

```json
{
  "conversation_id": "6f0e...",
  "version": 4,
  "status": "negotiating",
  "creator": { "id": "lucia", "name": "Lucía Ferraro", "currency": "USD" },
  "brand": { "id": "hidra", "name": "Hidra" },
  "deliverables": [
    {
      "kind": "reel",
      "quantity": 1,
      "list_price": "1200.00",
      "floor_price": "950.00",
      "line_total": "1200.00"
    },
    {
      "kind": "story_set",
      "quantity": 1,
      "list_price": "450.00",
      "floor_price": "350.00",
      "line_total": "450.00"
    }
  ],
  "bundle": { "items": 2, "eligible": false, "discount": "0.00" },
  "usage": { "days": 30, "rate_pct": "30.00", "fee": "450.00" },
  "exclusivity": { "days": 0, "rate_pct": "25.00", "fee": "0.00" },
  "subtotal": "1650.00",
  "total": "1650.00",
  "payment_terms_days": 30,
  "rate_card_version": 1,
  "updated_at": "2026-12-01T15:00:00Z"
}
```

The agent updates the deal sheet through `update_deal_sheet`, never by editing JSON in a prompt.

## 4.5 Statuses

| Enum | Values |
|---|---|
| `ConversationStatus` | `new`, `qualifying`, `negotiating`, `awaiting_creator`, `awaiting_brand`, `closed`, `declined`, `filtered`, `stalled` |
| `DealSheetStatus` | `draft`, `quoted`, `negotiating`, `agreeing`, `closed`, `declined` |
| `ApprovalStatus` | `pending`, `approved`, `rejected`, `superseded`, `expired` |
| `AgreementStatus` | `active`, `superseded` |
| `MessageAuthor` | `brand`, `creator`, `agent`, `system` |
| `AgentRunStatus` | `running`, `completed`, `failed` |

Statuses are `text` columns plus Python `StrEnum` plus CHECK constraints. No PostgreSQL `ENUM` types. `stalled` is inactivity-driven, not round-driven.

## 4.6 Money and percentages

- `Numeric(12,2)` for money; `Decimal` in Python.
- Percentages are `Numeric(5,2)` and stored as points (`30.00`).
- Compute in this order: base list; bundle discount on the deliverable subtotal; usage fee on the discounted subtotal; exclusivity fee on the discounted subtotal; total = discounted subtotal + usage fee + exclusivity fee.
- Quantize each component and the total with `ROUND_HALF_UP`.
- Store the rate card version on every quote and agreement.
- Never expose the floor to the brand; it is for the agent, rules, and creator view only.

## 4.7 Seed data

At startup, idempotently upsert:

- Two creators with the brief's data.
- Rate card version 1 for each, with list and floor prices.
- Rules: usage, exclusivity, bundle, payment terms, blocked categories, approval items.
- Voices for each.
- Active deals: Hidra for Lucía, NovaGear for Tomás.
- Three to five sample conversations per creator across `new`, `negotiating`, `awaiting_creator`, `closed`, and `filtered`.
- Sample brands are fictional.

Natural keys: creator slug, rate card version, brand name, seed conversation key. Re-running the seed must not duplicate rows.

## 4.8 Constraints and indexes

- Unique current rate card per creator (partial index on `is_current`).
- Unique (`deal_sheet_id`, `version`).
- Unique (`conversation_id`, `client_message_id`) where not null.
- Unique (`conversation_id`, `version`) on agreements.
- Unique (`inbound_message_id`) on agent runs.
- Index every `creator_id`; index `conversations(creator_id, status, priority_score)`.
- Index `approvals(conversation_id, status)` and `approvals(terms_hash)`.
- Check money `>= 0`; check days `>= 0`; check status values.
- Cascade deletes only for messages and line items owned by a parent. Financial records restrict deletes.
- Audit events are never updated or deleted; a database trigger enforces this.

## 4.9 Retention

- Demo data is retained for the challenge.
- Expired sessions are purged lazily and by a periodic cleanup.
- Idempotency keys expire after 24 hours.
- Agent run records and audit events are retained for the demo's lifetime.

## 4.10 Open items

- Confirm sheet-level usage/exclusivity (assumed) versus per-line attachment.
- Seed conversation scenarios and brand names: resolved in `seed_commands.py` (five per creator across new, negotiating, awaiting_creator, closed, and filtered).
