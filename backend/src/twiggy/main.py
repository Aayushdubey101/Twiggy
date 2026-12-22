"""FastAPI application entrypoint for Twiggy V1."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from twiggy.api.middleware.error_handler import register_exception_handlers
from twiggy.api.middleware.rate_limit import RateLimitMiddleware
from twiggy.api.middleware.request_id import RequestIDMiddleware
from twiggy.api.router import api_router
from twiggy.config import get_settings
from twiggy.lifespan import lifespan
from twiggy.modules.mcp.server import create_mcp_asgi_app


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        debug=settings.app_debug,
        lifespan=lifespan,
    )

    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)
    app.include_router(api_router)
    app.mount(settings.mcp_path, create_mcp_asgi_app())
    return app


app = create_app()
