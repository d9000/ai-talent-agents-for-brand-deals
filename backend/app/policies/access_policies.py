from uuid import UUID

from app.entities.auth import Principal
from app.types.errors import AppError


def require_brand(principal: Principal) -> None:
    if principal.acting_role != "brand":
        raise _forbidden("This action is available in the brand view.")


def require_creator_scope(principal: Principal, creator_id: UUID) -> None:
    if principal.acting_role != "creator" or principal.acting_creator_id != creator_id:
        raise _forbidden("This action is available only for the acting creator.")


def require_creator_or_brand_for_creator(principal: Principal, creator_id: UUID) -> None:
    if principal.acting_role == "creator" and principal.acting_creator_id != creator_id:
        raise _forbidden("This creator is outside the current acting scope.")


def can_see_floor(principal: Principal) -> bool:
    return principal.acting_role == "creator"


def can_view_conversation(principal: Principal, creator_id: UUID) -> bool:
    if principal.acting_role == "brand":
        return True
    return principal.acting_creator_id == creator_id


def _forbidden(detail: str) -> AppError:
    return AppError(
        status_code=403,
        code="FORBIDDEN",
        title="Not allowed",
        detail=detail,
    )
