"""Pydantic schemas for the required evaluation token contract."""

from pydantic import BaseModel, Field

from twiggy.core.enums import DietType


class EvalTokenRequest(BaseModel):
    """Contract payload accepted by POST /api/eval/token."""

    diet: DietType
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(min_length=1, max_length=100)
    # Budget is supplied in rupees by the evaluation harness contract.
    budget: int = Field(ge=0, le=100000)


class EvalTokenResponse(BaseModel):
    """Contract response returned by POST /api/eval/token."""

    token: str
