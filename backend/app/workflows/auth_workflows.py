from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from secrets import compare_digest
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.commands import auth_commands
from app.config import Settings
from app.entities.auth import ActingRole, Principal
from app.lib.audit import audit
from app.lib.auth_tokens import hash_session_token, new_csrf_token, new_session_token
from app.queries import auth_queries
from app.types.errors import AppError


@dataclass(frozen=True, slots=True)
class AuthContext:
    username: str
    acting_role: ActingRole
    acting_creator_id: UUID | None
    csrf_token: str


@dataclass(frozen=True, slots=True)
class LoginResult:
    token: str
    context: AuthContext


async def login(
    session: AsyncSession,
    settings: Settings,
    username: str,
    password: str,
    *,
    user_agent: str | None = None,
    ip: str | None = None,
) -> LoginResult:
    username_ok = compare_digest(username, settings.demo_username)
    password_ok = compare_digest(password, settings.demo_password)
    if not username_ok or not password_ok:
        audit("auth.login_failed", actor=username, ip=ip)
        raise AppError(
            status_code=401,
            code="UNAUTHENTICATED",
            title="Invalid credentials",
            detail="The username or password is incorrect.",
        )

    now = datetime.now(tz=UTC)
    token = new_session_token()
    csrf_token = new_csrf_token()
    await auth_commands.create_session(
        session,
        username=settings.demo_username,
        token_hash=hash_session_token(token),
        csrf_token=csrf_token,
        last_seen_at=now,
        expires_at=now + timedelta(hours=settings.session_absolute_hours),
        user_agent=user_agent,
        ip=ip,
    )
    await session.commit()
    audit("auth.login_succeeded", actor=settings.demo_username, ip=ip)

    return LoginResult(
        token=token,
        context=AuthContext(
            username=settings.demo_username,
            acting_role="brand",
            acting_creator_id=None,
            csrf_token=csrf_token,
        ),
    )


async def logout(
    session: AsyncSession,
    principal: Principal,
) -> None:
    row = await auth_queries.get_session_by_id(session, principal.session_id)
    if row is None:
        return
    await auth_commands.revoke_session(session, row, datetime.now(tz=UTC))
    await session.commit()
    audit("auth.logout", actor=principal.username)


async def acting_as(
    session: AsyncSession,
    principal: Principal,
    acting_role: ActingRole,
    creator_id: UUID | None,
) -> AuthContext:
    row = await auth_queries.get_session_by_id(session, principal.session_id)
    if row is None:
        raise AppError(
            status_code=401,
            code="UNAUTHENTICATED",
            title="Session expired",
            detail="Sign in again.",
        )

    if acting_role == "brand":
        if creator_id is not None:
            raise AppError(
                status_code=422,
                code="BUSINESS_RULE_VIOLATION",
                title="Invalid acting context",
                detail="The brand view does not take a creator id.",
            )
        acting_creator_id = None
    else:
        if creator_id is None:
            raise AppError(
                status_code=422,
                code="BUSINESS_RULE_VIOLATION",
                title="Invalid acting context",
                detail="The creator view requires a creator id.",
            )
        creator = await auth_queries.get_creator_by_id(session, creator_id)
        if creator is None:
            raise AppError(
                status_code=404,
                code="NOT_FOUND",
                title="Creator not found",
                detail="That creator is not available.",
            )
        acting_creator_id = creator.id

    await auth_commands.update_acting(session, row, acting_role, acting_creator_id)
    await session.commit()
    audit(
        "auth.role_switched",
        actor=principal.username,
        acting_role=acting_role,
        acting_creator_id=str(acting_creator_id) if acting_creator_id else None,
    )
    return AuthContext(
        username=row.username,
        acting_role=acting_role,
        acting_creator_id=acting_creator_id,
        csrf_token=row.csrf_token,
    )


def context_from_principal(principal: Principal) -> AuthContext:
    return AuthContext(
        username=principal.username,
        acting_role=principal.acting_role,
        acting_creator_id=principal.acting_creator_id,
        csrf_token=principal.csrf_token,
    )
