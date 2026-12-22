"""Root API router wiring health probes, eval contract, and versioned routes."""

from fastapi import APIRouter

from twiggy.api.v1.evaluation import router as evaluation_router
from twiggy.api.v1.health import router as health_router
from twiggy.api.v1.router import api_v1_router
from twiggy.config import get_settings

settings = get_settings()
api_router = APIRouter()

# Expose /health/live, /health/ready, and /api/eval/token at their exact contract paths.
api_router.include_router(health_router)
api_router.include_router(evaluation_router)
api_router.include_router(api_v1_router, prefix=settings.api_v1_prefix)
