"""Database connection. Every other file gets its connection from here."""
import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# backend/medicine.db by default. Tests set MEDICINE_DB so they never touch it.
DEFAULT_PATH = Path(__file__).resolve().parent.parent / "medicine.db"
DB_PATH = Path(os.getenv("MEDICINE_DB", DEFAULT_PATH))

# check_same_thread=False: FastAPI may use a connection from another thread.
engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    """All table classes inherit from this."""


def get_db():
    """Open one session per API request and always close it afterwards."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
