"""Unit tests verifying MCP tool registration and Bearer authentication enforcement."""

from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from twiggy.core.exceptions import AuthenticationError
from twiggy.main import create_app
from twiggy.modules.mcp.context import (
    get_current_mcp_user_id,
    reset_current_mcp_user_id,
    set_current_mcp_user_id,
)
from twiggy.modules.mcp.server import EXTENDED_MCP_TOOLS, REQUIRED_MCP_TOOLS, mcp_server


@pytest.mark.asyncio
async def test_mcp_exposes_required_and_extended_tools() -> None:
    tools = await mcp_server.list_tools()
    tool_names = {tool.name for tool in tools}
    assert set(REQUIRED_MCP_TOOLS).issubset(tool_names)
    assert set(EXTENDED_MCP_TOOLS).issubset(tool_names)
    assert len(tool_names) == len(REQUIRED_MCP_TOOLS) + len(EXTENDED_MCP_TOOLS)


@pytest.mark.asyncio
async def test_mcp_endpoint_rejects_missing_and_invalid_bearer_token() -> None:
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        missing = await client.post(
            "/mcp/",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        )
        assert missing.status_code == 401
        assert missing.json()["error"]["code"] == "authentication_error"

        invalid = await client.post(
            "/mcp/",
            headers={"Authorization": "Bearer invalid.jwt.token"},
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        )
        assert invalid.status_code == 401
        assert invalid.json()["error"]["code"] == "authentication_error"


def test_mcp_context_fails_closed_and_resets_cleanly() -> None:
    with pytest.raises(AuthenticationError):
        get_current_mcp_user_id()

    user_id = uuid4()
    token = set_current_mcp_user_id(user_id)
    try:
        assert get_current_mcp_user_id() == user_id
    finally:
        reset_current_mcp_user_id(token)

    with pytest.raises(AuthenticationError):
        get_current_mcp_user_id()
