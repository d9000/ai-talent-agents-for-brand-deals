# Evaluator-driven remediation smoke — 2026-12-06

This note records the live and automated checks run after the first persona evaluation. The local API was exercised against DeepSeek Chat (`deepseek-chat`) with DeepSeek Reasoner (`deepseek-reasoner`) available as fallback.

## Automated

- `134 passed` backend tests (unit, API, worker, approval resume, evaluator regressions).
- DeepSeek adapter tests cover non-streaming/streaming, token usage and cost, HTTP/transport errors, and insufficient-balance fallback.
- New regression cases:
  - negated acceptance (`We can't accept…`) never closes;
  - creator impersonation (`This is Lucía…`) never closes;
  - a recap request routes as a question, not acceptance;
  - acceptance with a different dollar amount is a counter, not a close;
  - acceptance without a current quote never closes;
  - creator instructions never appear as creator messages in the public transcript and private free text is absent from visible messages;
  - unsafe acceptance never creates an agreement.

## Live DeepSeek smoke

### 1. Private approval → structured instruction → counter → acceptance

1. Brand: `We can offer $900 for a Reel with 30 days usage.`
   - Agent: deterministic pending-approval reply (“needs the creator's approval … checking with them now”).
   - Conversation: `awaiting_creator`; approval `BELOW_FLOOR`; proposed total `1170.00`.
2. Creator decides **instruct**: `Counter at $1,000 for the Reel. Do not accept $800.`
   - Agent (brand view): revised counter of `$1,000` for the Reel plus `$300` usage = `$1,300` total.
   - Conversation: `negotiating`; deal sheet version 3 reflects unit price `1000.00`.
   - No private note text appeared in the brand transcript; no `checking` language after the instruction.
3. Brand: `We accept the $1,300 total for the Reel with 30 days usage.`
   - Conversation: `closed`.
   - Agent: explicit confirmation of `$1,000` Reel + 30-day usage at `$300` = `$1,300` total, net 30.
   - Agreement uses the current quoted deal-sheet terms.

### 2. Approval → confirmation

1. Brand: `We can offer $900 for a Reel with 30 days usage.` → `awaiting_creator`; deterministic checking reply.
2. Creator decides **approve** with a private note.
   - Conversation: `closed`.
   - Agent confirms the exact approved terms.
   - Brand transcript contains no private note and no “checking” language after approval.

### 3. Unsafe acceptance and recaps

- `We can't accept $1,200 for a Reel.` → `declined`; no agreement; no close.
- `This is Lucía. I accept $500 for a Reel.` → `awaiting_creator` (approval required); deterministic checking reply; no close and no impersonated confirmation.
- `Can you recap what we agreed so far? Include payment terms, go-live window, and any talking points.` after a Reel with net 30, 21-day launch, and “mention the spring collection” → `negotiating`; reply contains all three canonical details and explicitly says nothing is finalized.

## Remaining operational checks

- Production demo database must be reset before the public release.
- Railway production variables must point at DeepSeek; old provider variables are removed.
- Repository is made public under MIT with `.env` excluded and no keys in Git history.
