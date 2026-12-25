"""Authenticated Twiggy Genie conversational ordering endpoints."""

import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from twiggy.api.middleware.authentication import CurrentUserDep
from twiggy.dependencies import DbSessionDep
from twiggy.modules.genie.agent import run_genie_turn
from twiggy.modules.genie.dependencies import GenieDeps
from twiggy.schemas.genie import GenieChatRequest, GenieChatResponse

router = APIRouter(prefix="/genie", tags=["genie"])


@router.post("/chat", response_model=GenieChatResponse)
async def chat_with_genie(
    payload: GenieChatRequest,
    current_user: CurrentUserDep,
    session: DbSessionDep,
) -> GenieChatResponse:
    """Run a single Genie turn and return the reply, tool trace, and live cart summary."""
    deps = GenieDeps(user=current_user, session=session)
    return await run_genie_turn(
        deps=deps,
        message=payload.message,
        conversation_id=payload.conversation_id,
    )


@router.post("/chat/stream")
async def stream_genie_chat(
    payload: GenieChatRequest,
    current_user: CurrentUserDep,
    session: DbSessionDep,
) -> StreamingResponse:
    """Stream Genie tool-call trace events and reply text as Server-Sent Events."""
    deps = GenieDeps(user=current_user, session=session)

    async def event_stream() -> AsyncIterator[str]:
        yield f"event: status\ndata: {json.dumps({'stage': 'thinking', 'message': 'Genie is checking Twiggy...'})}\n\n"
        task = asyncio.create_task(
            run_genie_turn(
                deps=deps,
                message=payload.message,
                conversation_id=payload.conversation_id,
            )
        )
        while not task.done():
            await asyncio.sleep(1.5)
            if not task.done():
                yield ": keep-alive\n\n"
        response = await task
        for item in response.tool_trace:
            yield f"event: tool\ndata: {json.dumps(item.model_dump(mode='json'))}\n\n"
        # Stream reply tokens cleanly in short chunks so UI renders progressively.
        words = response.reply.split(" ")
        for idx, word in enumerate(words):
            suffix = "" if idx == len(words) - 1 else " "
            yield f"event: delta\ndata: {json.dumps({'text': word + suffix})}\n\n"
            await asyncio.sleep(0.015)
        yield f"event: message\ndata: {json.dumps({'reply': response.reply})}\n\n"
        meta = {
            "conversation_id": response.conversation_id,
            "cart_item_count": response.cart_item_count,
            "cart_subtotal_paise": response.cart_subtotal_paise,
            "cards": [c.model_dump(mode="json") for c in response.cards],
            "grounded": response.grounded,
        }
        yield f"event: done\ndata: {json.dumps(meta)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
