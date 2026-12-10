"""
Collects all routers of API version 1 in one place.
When you add a new feature (users, orders...), register its router here.
"""
from fastapi import APIRouter

from app.api.routes import health, items

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(items.router)
