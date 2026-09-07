from __future__ import annotations
from fastapi import APIRouter
from app.api.v1.endpoints import health, markets

api_router = APIRouter()
api_router.include_router(health.router, tags=["Health"])
api_router.include_router(markets.router, tags=["Markets"])
