from fastapi import APIRouter

from app.api.v1.auth.auth import router as auth_router
from app.api.v1.health import router as health_router
from app.api.v1.social import router as social_router
from app.api.v1.user.user import router as user_router

router = APIRouter(prefix="/api/v1")
router.include_router(health_router)
router.include_router(auth_router)
router.include_router(user_router)
router.include_router(social_router)
