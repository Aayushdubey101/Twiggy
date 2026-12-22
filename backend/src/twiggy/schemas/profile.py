"""Pydantic schemas for user profile retrieval and updates."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from twiggy.core.enums import DietType


class ProfileResponse(BaseModel):
    """Authenticated user profile representation."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    full_name: str
    diet: str
    allergens: list[str] = Field(default_factory=list)
    city: str
    address: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    budget_paise: int = Field(ge=0)
    is_eval_user: bool = False


class ProfileUpdateRequest(BaseModel):
    """Fields a user may update on their own profile."""

    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    diet: DietType | None = None
    allergens: list[str] | None = None
    city: str | None = Field(default=None, min_length=1, max_length=100)
    address: str | None = Field(default=None, max_length=500)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    budget_paise: int | None = Field(default=None, ge=0)
