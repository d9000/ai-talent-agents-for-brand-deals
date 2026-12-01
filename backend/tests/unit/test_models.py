from app.db import models  # noqa: F401
from app.db.base import Base

EXPECTED_TABLES = {
    "active_deals",
    "agent_runs",
    "agreements",
    "approval_decisions",
    "approvals",
    "audit_events",
    "auth_sessions",
    "brands",
    "conversations",
    "creator_rules",
    "creator_voices",
    "creators",
    "deal_line_items",
    "deal_sheet_versions",
    "deal_sheets",
    "idempotency_keys",
    "messages",
    "rate_card_items",
    "rate_cards",
}


def test_metadata_contains_all_domain_tables() -> None:
    assert set(Base.metadata.tables) == EXPECTED_TABLES


def test_agent_runs_has_effort_and_usage_columns() -> None:
    columns = Base.metadata.tables["agent_runs"].columns

    assert "effort" in columns
    assert "cached_input_tokens" in columns
    assert "reasoning_tokens" in columns
    assert "ttft_ms" in columns


def test_messages_has_idempotency_client_id() -> None:
    columns = Base.metadata.tables["messages"].columns

    assert "client_message_id" in columns
