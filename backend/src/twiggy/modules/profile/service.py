"""User profile retrieval and preference update service."""

from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.database.models.user import User
from twiggy.schemas.profile import ProfileResponse, ProfileUpdateRequest


class ProfileService:
    """Manages profile reads and updates for the authenticated user."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_profile(self, user: User) -> ProfileResponse:
        return ProfileResponse.model_validate(user)

    async def update_profile(self, user: User, payload: ProfileUpdateRequest) -> ProfileResponse:
        if payload.full_name is not None:
            user.full_name = payload.full_name.strip()
        if payload.diet is not None:
            user.diet = payload.diet.value
        if payload.allergens is not None:
            user.allergens = [a.strip().lower() for a in payload.allergens if a.strip()]
        if payload.city is not None:
            user.city = payload.city.strip()
        if payload.address is not None:
            user.address = payload.address.strip() or None
        if payload.latitude is not None:
            user.latitude = payload.latitude
        if payload.longitude is not None:
            user.longitude = payload.longitude
        if payload.budget_paise is not None:
            user.budget_paise = payload.budget_paise
        if payload.favourite_dishes is not None:
            user.favourite_dishes = [d.strip() for d in payload.favourite_dishes if d.strip()][:15]
        if payload.usual_restaurants is not None:
            user.usual_restaurants = [r.strip() for r in payload.usual_restaurants if r.strip()][:10]
        if payload.preferred_spice_level is not None:
            user.preferred_spice_level = payload.preferred_spice_level

        await self._session.commit()
        await self._session.refresh(user)
        return ProfileResponse.model_validate(user)
