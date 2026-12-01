"""FastAPI ASGI Application Factory & Static Frontend Server (`web/main.py`).

Preloads `navigator` solution DAGs at server startup and exposes the versioned `/api/v1` API.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.navigator import load_all_graphs
from app.web.api.v1.router import api_v1_router

# ============================================================================
# 1. Application Lifespan & ASGI Factory Setup
# ============================================================================

# Workspace root (3 levels up from backend/app/web/main.py)
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Preload all solution DAGs into `navigator` at startup."""
    load_all_graphs()
    yield


app = FastAPI(
    title="Ainstein Socratic Math Tutor API",
    version="2.0.0",
    description="Deterministic Socratic Math Tutor Backend with Navigator DAG + SymPy + Tutor.",
    lifespan=lifespan,
)

# ============================================================================
# 2. Middleware & Versioned API Router Registration
# ============================================================================

# Enable CORS for local Vite dev server and multi-client frontend requests
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API v1 routes (/api/v1/problems, /api/v1/sessions)
app.include_router(api_v1_router)

# ============================================================================
# 3. Frontend SPA & Health Endpoints
# ============================================================================

# Static React build mounting
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"
STATIC_DIR = FRONTEND_DIST if FRONTEND_DIST.exists() else PROJECT_ROOT


@app.get("/", include_in_schema=False)
def serve_index():
    """Serve compiled React SPA index or fallback health JSON when running headless."""
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {"message": "Ainstein Socratic Math Tutor API is running."}


@app.get("/test/api")
def test_api():
    """Lightweight health check endpoint."""
    return {"message": "Testing FastAPI by my own"}


if STATIC_DIR.exists():
    app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
