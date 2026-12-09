"""Point every test at an isolated temporary database and clean it up on exit."""

import atexit
import os
import shutil
import tempfile
from pathlib import Path

_TMP_DIR = Path(tempfile.mkdtemp(prefix="medicine_supply_test_"))
os.environ["MEDICINE_DB"] = str(_TMP_DIR / "test.db")
os.environ["DEMO_MODE"] = "true"
os.environ["SESSION_SECRET"] = "test-session-secret-key-for-ci"
os.environ["DEMO_RESET_TOKEN"] = "test-reset-token"
os.environ.pop("GEMINI_API_KEY", None)


def _cleanup() -> None:
    try:
        from app.database import engine

        engine.dispose()
    except Exception:
        pass
    shutil.rmtree(_TMP_DIR, ignore_errors=True)


atexit.register(_cleanup)
