# Agent Instructions

Canonical backend rules live in `CODING_STANDARDS.md`. Read it and `DECISIONS.md` before planning or editing backend code.

Hard gates:

- Horizontal layers only: no `services/`, no repository classes, no SQL in controllers.
- Money is `Decimal` and travels as strings. Never `float`.
- Closing outside creator rules is forbidden without a matching approval.
- All model calls go through the gateway with configured primary/fallback per ADR-003; Sentry on retryable failure.
- Every backend change passes `ruff`, `mypy`, `lint-imports`, and `pytest`.

Do not duplicate standards here. Update `CODING_STANDARDS.md` first.
