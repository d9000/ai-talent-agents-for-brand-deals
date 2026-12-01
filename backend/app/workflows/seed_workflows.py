from app.commands import seed_commands
from app.db.session import session_factory


async def seed_initial_data() -> bool:
    async with session_factory() as session:
        try:
            seeded = await seed_commands.seed_initial_data(session)
            await session.commit()
            return seeded
        except Exception:
            await session.rollback()
            raise
