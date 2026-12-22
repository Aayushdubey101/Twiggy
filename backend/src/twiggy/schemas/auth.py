"""Pydantic schemas for authentication requests and responses."""

from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from twiggy.core.enums import DietType


class SignupRequest(BaseModel):
    """Payload to register a new user account."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=120)
    diet: DietType = DietType.VEG
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(default="Prayagraj", min_length=1, max_length=100)
    address: str | None = Field(default=None, max_length=500)
    budget_paise: int = Field(default=50000, ge=0)


class LoginRequest(BaseModel):
    """Payload to authenticate an existing user."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class AuthTokenResponse(BaseModel):
    """Response containing a signed Bearer access token."""

    access_token: str
    token_type: str = "bearer"
    user_id: UUID
