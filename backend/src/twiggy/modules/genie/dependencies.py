"""Runtime dependency container injected into Twiggy Genie tool calls."""

import asyncio
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.database.models.user import User
from twiggy.schemas.genie import GenieCard, ToolCallTraceItem


@dataclass
class GenieDeps:
    """Per-request context shared with all Pydantic AI tool invocations."""

    user: User
    session: AsyncSession
    current_user_message: str = ""
    session_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    tool_trace: list[ToolCallTraceItem] = field(default_factory=list)
    tool_outputs: list[Any] = field(default_factory=list)
    cards: list[GenieCard] = field(default_factory=list)

    def record_tool(
        self,
        tool_name: str,
        *,
        arguments: dict[str, Any] | None = None,
        status: str = "ok",
        summary: str = "",
    ) -> None:
        self.tool_trace.append(
            ToolCallTraceItem(
                tool_name=tool_name,
                arguments=arguments or {},
                status=status,
                summary=summary,
            )
        )

    def record_output(self, payload: Any) -> None:
        self.tool_outputs.append(payload)

    def add_card(self, card_type: str, data: dict[str, Any]) -> None:
        if len(self.cards) >= 12:
            return
        dedupe_key = (
            card_type,
            str(
                data.get("id")
                or data.get("menu_item_id")
                or data.get("confirmation_id")
                or data.get("name")
                or data.get("dish_name")
                or ""
            ),
        )
        if dedupe_key[1]:
            for existing in self.cards:
                existing_key = (
                    existing.card_type,
                    str(
                        existing.data.get("id")
                        or existing.data.get("menu_item_id")
                        or existing.data.get("confirmation_id")
                        or existing.data.get("name")
                        or existing.data.get("dish_name")
                        or ""
                    ),
                )
                if existing_key == dedupe_key:
                    return
        self.cards.append(GenieCard(card_type=card_type, data=data))
