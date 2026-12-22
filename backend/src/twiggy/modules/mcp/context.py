"""Request-scoped user identity context for MCP tool execution."""

from contextvars import ContextVar
from uuid import UUID

from twiggy.core.exceptions import AuthenticationError

_mcp_user_id_var: ContextVar[UUID | None] = ContextVar("mcp_user_id", default=None)


def set_current_mcp_user_id(user_id: UUID) -> object:
    """Bind the verified authenticated user ID for the current MCP request."""
    return _mcp_user_id_var.set(user_id)


def reset_current_mcp_user_id(token: object) -> None:
    """Reset the MCP user ID context after the request finishes."""
    _mcp_user_id_var.reset(token)  # type: ignore[arg-type]


def get_current_mcp_user_id() -> UUID:
    """Return the verified user ID for the active MCP request or raise."""
    user_id = _mcp_user_id_var.get()
    if user_id is None:
        raise AuthenticationError("Unauthenticated MCP request")
    return user_id
