import asyncio
import sys

from sqlalchemy import text

from app.db.session import session_factory
from app.workflows.seed_workflows import seed_initial_data

TABLES = (
    "agreements",
    "approval_decisions",
    "approvals",
    "deal_line_items",
    "deal_sheet_versions",
    "deal_sheets",
    "messages",
    "agent_runs",
    "conversations",
    "brands",
    "idempotency_keys",
    "audit_events",
    "auth_sessions",
)


async def main() -> None:
    if "--yes" not in sys.argv:
        print("Refusing to reset demo data without --yes")
        raise SystemExit(2)
    async with session_factory() as session:
        await session.execute(text(f"TRUNCATE TABLE {', '.join(TABLES)} RESTART IDENTITY CASCADE"))
        await session.commit()
    seeded = await seed_initial_data()
    print(f"Demo data reset complete. seeded={seeded}")


if __name__ == "__main__":
    asyncio.run(main())
