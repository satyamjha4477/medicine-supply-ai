"""Creates the app: middleware, API routes, async HTTP pool, and built React frontend."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from .database import Base, SessionLocal, engine
from .models import Facility
from .routes import auth, intelligence, inventory
from .schemas import HealthResponse
from .security import security_headers
from .services.explain import set_http_client
from .services.seed import seed_database


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Initialize database tables, demo seed data, and the shared async HTTP client."""
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        empty = db.scalars(select(Facility)).first() is None
    if empty:
        seed_database()  # so a fresh deployment is never blank
    async with httpx.AsyncClient(timeout=20.0) as client:
        set_http_client(client)
        try:
            yield
        finally:
            set_http_client(None)


def _docs_enabled() -> bool:
    return os.getenv("ENABLE_DOCS") == "true" or os.getenv("DEMO_MODE") == "true"


app = FastAPI(
    title="Medicine Supply Intelligence",
    version="2.0.0",
    lifespan=lifespan,
    docs_url="/docs" if _docs_enabled() else None,
    redoc_url="/redoc" if _docs_enabled() else None,
    openapi_url="/openapi.json" if _docs_enabled() else None,
)
app.middleware("http")(security_headers)
app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.get("/api/health", response_model=HealthResponse)
def health() -> dict[str, str]:
    """Return service liveness status."""
    return {"status": "ok"}


app.include_router(auth.router, prefix="/api")
app.include_router(inventory.router, prefix="/api")
app.include_router(intelligence.router, prefix="/api")

# Added last so that /api routes are matched first.
FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if FRONTEND.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
