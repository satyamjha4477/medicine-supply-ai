"""Creates the app: middleware, API routes and the built React frontend."""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from .database import Base, SessionLocal, engine
from .models import Facility
from .routes import intelligence, inventory
from .security import security_headers
from .services.seed import seed_database


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        empty = db.scalars(select(Facility)).first() is None
    if empty:
        seed_database()  # so a fresh deployment is never blank
    yield


app = FastAPI(title="Medicine Supply Intelligence", version="1.0.0", lifespan=lifespan)
app.middleware("http")(security_headers)
app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


app.include_router(inventory.router, prefix="/api")
app.include_router(intelligence.router, prefix="/api")

# Added last so that /api routes are matched first.
FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if FRONTEND.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
