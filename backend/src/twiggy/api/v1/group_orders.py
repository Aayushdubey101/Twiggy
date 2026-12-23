"""Shared group orders backed by Redis (6-hour TTL, authoritative DB prices)."""

import json
import secrets
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from twiggy.api.middleware.authentication import CurrentUserDep
from twiggy.database.models.menu_item import MenuItem
from twiggy.database.models.restaurant import Restaurant
from twiggy.dependencies import DbSessionDep
from twiggy.integrations.redis import get_redis_client

router = APIRouter(prefix="/group-orders", tags=["group-orders"])

GROUP_TTL_SECONDS = 6 * 3600


def _group_key(code: str) -> str:
    return f"twiggy:group:{code.strip().lower()}"


class CreateGroupOrderRequest(BaseModel):
    restaurant_id: UUID | None = None
    title: str = Field(default="Group Food Order", min_length=1, max_length=100)


class AddGroupItemRequest(BaseModel):
    participant_name: str = Field(min_length=1, max_length=60)
    menu_item_id: UUID
    quantity: int = Field(default=1, ge=1, le=20)


async def _load_group(code: str) -> dict[str, Any]:
    raw = await get_redis_client().get(_group_key(code))
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group order link expired or not found.",
        )
    return json.loads(raw)  # type: ignore[no-any-return]


async def _save_group(code: str, data: dict[str, Any]) -> None:
    await get_redis_client().setex(_group_key(code), GROUP_TTL_SECONDS, json.dumps(data))


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_group_order(
    payload: CreateGroupOrderRequest,
    user: CurrentUserDep,
    session: DbSessionDep,
) -> dict[str, Any]:
    """Create a shareable group order session hosted by the authenticated user."""
    rest_name: str | None = None
    rest_city: str = user.city
    if payload.restaurant_id is not None:
        rest = await session.get(Restaurant, payload.restaurant_id)
        if rest is None:
            raise HTTPException(status_code=404, detail="Restaurant not found.")
        rest_name = rest.name
        rest_city = rest.city

    code = secrets.token_urlsafe(6).replace("_", "").replace("-", "").lower()[:8]
    data: dict[str, Any] = {
        "code": code,
        "title": payload.title.strip(),
        "host_user_id": str(user.id),
        "host_name": user.full_name,
        "restaurant_id": str(payload.restaurant_id) if payload.restaurant_id else None,
        "restaurant_name": rest_name,
        "city": rest_city,
        "items": [],
        "subtotal_paise": 0,
        "created_at": datetime.now(UTC).isoformat(),
    }
    await _save_group(code, data)
    return data


@router.get("/{code}")
async def get_group_order(code: str) -> dict[str, Any]:
    """Fetch a shared group order by its link code."""
    return await _load_group(code)


@router.post("/{code}/items")
async def add_group_item(
    code: str,
    payload: AddGroupItemRequest,
    session: DbSessionDep,
) -> dict[str, Any]:
    """Add an item to a shared group order using the authoritative database price."""
    data = await _load_group(code)
    stmt = select(MenuItem, Restaurant).join(
        Restaurant, MenuItem.restaurant_id == Restaurant.id
    ).where(MenuItem.id == payload.menu_item_id)
    row = (await session.execute(stmt)).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Menu item not found.")
    item, rest = row
    if not item.is_available or not rest.is_open or rest.status != "active":
        raise HTTPException(
            status_code=400, detail="Dish or restaurant is currently unavailable."
        )

    if data["restaurant_id"] and data["restaurant_id"] != str(rest.id):
        raise HTTPException(
            status_code=409,
            detail=f"This group order is locked to {data['restaurant_name']}.",
        )
    if not data["restaurant_id"]:
        data["restaurant_id"] = str(rest.id)
        data["restaurant_name"] = rest.name
        data["city"] = rest.city

    item_key = secrets.token_hex(4)
    line_total = int(item.price_paise) * payload.quantity
    data["items"].append(
        {
            "key": item_key,
            "participant_name": payload.participant_name.strip(),
            "menu_item_id": str(item.id),
            "dish_name": item.name,
            "quantity": payload.quantity,
            "unit_price_paise": int(item.price_paise),
            "line_total_paise": line_total,
        }
    )
    data["subtotal_paise"] = sum(int(i["line_total_paise"]) for i in data["items"])
    await _save_group(code, data)
    return data


@router.delete("/{code}/items/{item_key}")
async def remove_group_item(code: str, item_key: str) -> dict[str, Any]:
    """Remove an item from a shared group order."""
    data = await _load_group(code)
    data["items"] = [i for i in data["items"] if i.get("key") != item_key]
    data["subtotal_paise"] = sum(int(i["line_total_paise"]) for i in data["items"])
    await _save_group(code, data)
    return data
