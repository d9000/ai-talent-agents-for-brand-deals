"""allow deepseek as a model provider

Revision ID: 20261206_deepseek
Revises: af2f79a3e714
Create Date: 2026-12-06 22:40:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261206_deepseek"
down_revision: str | None = "af2f79a3e714"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(op.f("ck_messages_provider"), "messages", type_="check")
    op.create_check_constraint(
        op.f("ck_messages_provider"),
        "messages",
        "provider IS NULL OR provider IN ('openai', 'google', 'deepseek')",
    )
    op.drop_constraint(op.f("ck_agent_runs_provider"), "agent_runs", type_="check")
    op.create_check_constraint(
        op.f("ck_agent_runs_provider"),
        "agent_runs",
        "provider IN ('openai', 'google', 'deepseek')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_agent_runs_provider"), "agent_runs", type_="check")
    op.create_check_constraint(
        op.f("ck_agent_runs_provider"),
        "agent_runs",
        "provider IN ('openai', 'google')",
    )
    op.drop_constraint(op.f("ck_messages_provider"), "messages", type_="check")
    op.create_check_constraint(
        op.f("ck_messages_provider"),
        "messages",
        "provider IS NULL OR provider IN ('openai', 'google')",
    )
