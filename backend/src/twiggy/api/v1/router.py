"""API v1 router aggregation."""

from fastapi import APIRouter

from twiggy.api.v1.auth import router as auth_router
from twiggy.api.v1.cart import router as cart_router
from twiggy.api.v1.genie import router as genie_router
from twiggy.api.v1.group_orders import router as group_orders_router
from twiggy.api.v1.health import router as health_router
from twiggy.api.v1.menus import router as menus_router
from twiggy.api.v1.orders import router as orders_router
from twiggy.api.v1.payments import router as payments_router
from twiggy.api.v1.profile import router as profile_router
from twiggy.api.v1.restaurants import router as restaurants_router
from twiggy.api.v1.suggestions import router as suggestions_router
from twiggy.api.v1.support import router as support_router
from twiggy.api.v1.voice import router as voice_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(profile_router)
api_v1_router.include_router(restaurants_router)
api_v1_router.include_router(menus_router)
api_v1_router.include_router(cart_router)
api_v1_router.include_router(orders_router)
api_v1_router.include_router(payments_router)
api_v1_router.include_router(genie_router)
api_v1_router.include_router(voice_router)
api_v1_router.include_router(suggestions_router)
api_v1_router.include_router(support_router)
api_v1_router.include_router(group_orders_router)
