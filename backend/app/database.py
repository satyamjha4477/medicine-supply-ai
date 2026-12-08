"""Database connection. Every other file gets its connection from here."""
import os
import threading
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# backend/medicine.db by default. Tests set MEDICINE_DB so they never touch it.
DEFAULT_PATH = Path(__file__).resolve().parent.parent / "medicine.db"
DB_PATH = Path(os.getenv("MEDICINE_DB", DEFAULT_PATH))

# check_same_thread=False: FastAPI may use a connection from another thread.
engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine)

# Serializes state-changing write transactions (decisions, POs, demo resets).
db_write_lock = threading.Lock()


@event.listens_for(engine, "connect")
def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()


class Base(DeclarativeBase):
    """All table classes inherit from this."""


def get_db():
    """Open one session per API request and always close it afterwards."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()