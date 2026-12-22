"""Common shared API schemas."""

from pydantic import BaseModel, Field


class PaginationMeta(BaseModel):
    """Pagination metadata returned on list endpoints."""

    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)


class PaginatedResponse[T](BaseModel):
    """Generic paginated response container."""

    items: list[T]
    pagination: PaginationMeta
