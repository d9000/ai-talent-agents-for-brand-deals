from uuid import UUID

from fastapi import APIRouter

from app.api.deps import CsrfDep, PrincipalDep, SessionDep
from app.controllers import creator_controller
from app.schemas.creator import (
    CreatorDetail,
    CreatorListResponse,
    RateCardRead,
    RateCardUpdate,
    RulesRead,
    RulesUpdate,
    VoiceRead,
    VoiceUpdate,
)

router = APIRouter(prefix="/creators", tags=["creators"])


@router.get("", response_model=CreatorListResponse)
async def list_creators(principal: PrincipalDep, session: SessionDep) -> CreatorListResponse:
    return await creator_controller.list_creators(session)


@router.get("/{creator_id}", response_model=CreatorDetail)
async def get_creator(
    creator_id: UUID,
    principal: PrincipalDep,
    session: SessionDep,
) -> CreatorDetail:
    return await creator_controller.get_creator(session, creator_id)


@router.get("/{creator_id}/rate-card", response_model=RateCardRead)
async def get_rate_card(
    creator_id: UUID,
    principal: PrincipalDep,
    session: SessionDep,
) -> RateCardRead:
    return await creator_controller.get_rate_card(session, principal, creator_id)


@router.put("/{creator_id}/rate-card", response_model=RateCardRead)
async def update_rate_card(
    creator_id: UUID,
    payload: RateCardUpdate,
    principal: PrincipalDep,
    _csrf: CsrfDep,
    session: SessionDep,
) -> RateCardRead:
    return await creator_controller.update_rate_card(session, principal, creator_id, payload)


@router.get("/{creator_id}/rules", response_model=RulesRead)
async def get_rules(
    creator_id: UUID,
    principal: PrincipalDep,
    session: SessionDep,
) -> RulesRead:
    return await creator_controller.get_rules(session, principal, creator_id)


@router.put("/{creator_id}/rules", response_model=RulesRead)
async def update_rules(
    creator_id: UUID,
    payload: RulesUpdate,
    principal: PrincipalDep,
    _csrf: CsrfDep,
    session: SessionDep,
) -> RulesRead:
    return await creator_controller.update_rules(session, principal, creator_id, payload)


@router.get("/{creator_id}/voice", response_model=VoiceRead)
async def get_voice(
    creator_id: UUID,
    principal: PrincipalDep,
    session: SessionDep,
) -> VoiceRead:
    return await creator_controller.get_voice(session, principal, creator_id)


@router.put("/{creator_id}/voice", response_model=VoiceRead)
async def update_voice(
    creator_id: UUID,
    payload: VoiceUpdate,
    principal: PrincipalDep,
    _csrf: CsrfDep,
    session: SessionDep,
) -> VoiceRead:
    return await creator_controller.update_voice(session, principal, creator_id, payload)
