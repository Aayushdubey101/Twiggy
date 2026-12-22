"""Authenticated user profile API routes."""

from fastapi import APIRouter

from twiggy.api.middleware.authentication import CurrentUserDep
from twiggy.dependencies import DbSessionDep
from twiggy.modules.profile.service import ProfileService
from twiggy.schemas.profile import ProfileResponse, ProfileUpdateRequest

router = APIRouter(prefix="/profile", tags=["profile"])


@router.get("", response_model=ProfileResponse)
async def get_profile(
    current_user: CurrentUserDep,
    session: DbSessionDep,
) -> ProfileResponse:
    """Return the authenticated user's profile and dietary preferences."""
    return await ProfileService(session).get_profile(current_user)


@router.patch("", response_model=ProfileResponse)
async def update_profile(
    payload: ProfileUpdateRequest,
    current_user: CurrentUserDep,
    session: DbSessionDep,
) -> ProfileResponse:
    """Update the authenticated user's profile and preferences."""
    return await ProfileService(session).update_profile(current_user, payload)
