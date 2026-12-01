from fastapi import APIRouter

from app.api.v1 import approvals, auth, conversations, creators, system

router = APIRouter()
router.include_router(auth.router)
router.include_router(creators.router)
router.include_router(conversations.router)
router.include_router(approvals.router)
router.include_router(system.router)
