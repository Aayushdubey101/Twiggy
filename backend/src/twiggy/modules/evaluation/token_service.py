"""Evaluation token provisioning service creating isolated eval users."""

import secrets
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.database.models.user import User
from twiggy.database.repositories.user_repository import UserRepository
from twiggy.modules.auth.password_service import hash_password_async
from twiggy.modules.auth.token_service import create_access_token
from twiggy.schemas.evaluation import EvalTokenRequest, EvalTokenResponse


class EvalTokenService:
    """Provisions isolated evaluation accounts with signed Bearer tokens."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._users = UserRepository(session)

    async def issue_eval_token(self, payload: EvalTokenRequest) -> EvalTokenResponse:
        eval_id = uuid4().hex
        user = User(
            email=f"eval_{eval_id}@eval.twiggy.local",
            full_name=f"Eval User {eval_id[:8]}",
            password_hash=await hash_password_async(secrets.token_urlsafe(24)),
            is_active=True,
            is_eval_user=True,
            diet=payload.diet.value,
            allergens=[a.strip().lower() for a in payload.allergens if a.strip()],
            city=payload.city.strip(),
            budget_paise=payload.budget * 100,
        )
        await self._users.add(user)
        await self._session.commit()

        token = create_access_token(user_id=user.id, is_eval_user=True)
        return EvalTokenResponse(token=token)
