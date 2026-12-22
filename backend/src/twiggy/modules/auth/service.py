"""Authentication domain service handling signup and login."""

from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.core.exceptions import AuthenticationError, ConflictError
from twiggy.database.models.user import User
from twiggy.database.repositories.user_repository import UserRepository
from twiggy.modules.auth.password_service import hash_password_async, verify_password_async
from twiggy.modules.auth.token_service import create_access_token
from twiggy.schemas.auth import AuthTokenResponse, LoginRequest, SignupRequest


class AuthService:
    """Registers users and verifies credentials against PostgreSQL."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._users = UserRepository(session)

    async def signup(self, payload: SignupRequest) -> AuthTokenResponse:
        normalized_email = payload.email.lower()
        existing = await self._users.get_by_email(normalized_email)
        if existing is not None:
            raise ConflictError("An account with this email already exists", code="email_exists")

        user = User(
            email=normalized_email,
            full_name=payload.full_name.strip(),
            password_hash=await hash_password_async(payload.password),
            diet=payload.diet.value,
            allergens=[a.strip().lower() for a in payload.allergens if a.strip()],
            city=payload.city.strip(),
            address=payload.address.strip() if payload.address else None,
            budget_paise=payload.budget_paise,
            is_eval_user=False,
        )
        await self._users.add(user)
        await self._session.commit()

        token = create_access_token(user_id=user.id, is_eval_user=False)
        return AuthTokenResponse(access_token=token, user_id=user.id)

    async def login(self, payload: LoginRequest) -> AuthTokenResponse:
        user = await self._users.get_by_email(payload.email.lower())
        if user is None or not user.is_active:
            raise AuthenticationError("Invalid email or password")
        if not await verify_password_async(payload.password, user.password_hash):
            raise AuthenticationError("Invalid email or password")

        token = create_access_token(user_id=user.id, is_eval_user=user.is_eval_user)
        return AuthTokenResponse(access_token=token, user_id=user.id)
