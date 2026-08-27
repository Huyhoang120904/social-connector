from fastapi import APIRouter

from app.api.v1.social.auth import router as auth_router
from app.api.v1.social.post import router as post_router

router = APIRouter(prefix="/social", tags=["social"])
router.include_router(auth_router)
router.include_router(post_router)
