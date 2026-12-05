"""Point every test at a temporary database before the app is imported."""
import os
import tempfile
from pathlib import Path

os.environ["MEDICINE_DB"] = str(Path(tempfile.mkdtemp()) / "test.db")
os.environ["DEMO_MODE"] = "true"
os.environ.pop("GEMINI_API_KEY", None)
