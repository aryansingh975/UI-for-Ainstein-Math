"""FastAPI v1 Router Registry (`web/api/v1/router.py`)."""

from fastapi import APIRouter

from .problems import router as problems_router
from .sessions import router as sessions_router

# Compose versioned FastAPI sub-routers under /api/v1
api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(problems_router, tags=["Problems"])
api_v1_router.include_router(sessions_router, tags=["Sessions"])
