import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.encryption import decrypt_token, encrypt_token
from app.models.social_account import SocialAccount
from app.repositories.base import GenericRepository


class SocialAccountRepository(GenericRepository[SocialAccount]):
    def __init__(self, session: AsyncSession):
        super().__init__(SocialAccount, session)

    async def get_by_user_and_platform(
        self, user_id: uuid.UUID, platform: str
    ) -> SocialAccount | None:
        stmt = select(SocialAccount).where(
            SocialAccount.user_id == user_id,
            SocialAccount.platform == platform,
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def upsert_by_user_and_platform(
        self,
        user_id: uuid.UUID,
        platform: str,
        platform_user_id: str,
        access_token: str,
        refresh_token: str | None = None,
        token_expires_at: datetime | None = None,
        extra: dict | None = None,
    ) -> SocialAccount:
        encrypted_access = encrypt_token(access_token)
        encrypted_refresh = encrypt_token(refresh_token) if refresh_token else None

        existing = await self.get_by_user_and_platform(user_id, platform)
        if existing:
            existing.platform_user_id = platform_user_id
            existing.access_token = encrypted_access
            existing.refresh_token = encrypted_refresh
            existing.token_expires_at = token_expires_at
            if extra is not None:
                existing.extra = extra
            await self.session.flush()
            await self.session.refresh(existing)
            return existing
        account = SocialAccount(
            user_id=user_id,
            platform=platform,
            platform_user_id=platform_user_id,
            access_token=encrypted_access,
            refresh_token=encrypted_refresh,
            token_expires_at=token_expires_at,
            extra=extra,
        )
        return await self.create(account)

    async def get_decrypted(
        self, user_id: uuid.UUID, platform: str
    ) -> tuple[SocialAccount, str, str | None] | None:
        """Get account with decrypted tokens. Returns (account, access_token, refresh_token)."""
        account = await self.get_by_user_and_platform(user_id, platform)
        if account is None:
            return None
        return (
            account,
            decrypt_token(account.access_token),
            decrypt_token(account.refresh_token) if account.refresh_token else None,
        )
