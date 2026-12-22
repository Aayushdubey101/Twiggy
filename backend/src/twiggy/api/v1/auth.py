"""Authentication API routes (signup and login)."""

from fastapi import APIRouter, status

from twiggy.dependencies import DbSessionDep
from twiggy.modules.auth.service import AuthService
from twiggy.schemas.auth import AuthTokenResponse, LoginRequest, SignupRequest

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/signup", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
async def signup(payload: SignupRequest, session: DbSessionDep) -> AuthTokenResponse:
    """Register a new user account and return a Bearer token."""
    return await AuthService(session).signup(payload)


@router.post("/login", response_model=AuthTokenResponse)
async def login(payload: LoginRequest, session: DbSessionDep) -> AuthTokenResponse:
    """Authenticate an existing user and return a Bearer token."""
    return await AuthService(session).login(payload)
