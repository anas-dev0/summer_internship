"""
Test setup: give Settings dummy values for the required variables so the app
modules can be imported without a .env file (e.g. in CI). Real values from the
environment, if any, take precedence. Langfuse keys are blanked so tracing is
always disabled in tests.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

_DEFAULTS = {
    "ALGORITHM": "HS256",
    "S3_ENDPOINT": "http://localhost:8333",
    "S3_ACCESS_KEY": "test",
    "S3_SECRET_KEY": "test",
    "BUCKET_NAME": "test",
    "POSTGRES_USER": "test",
    "POSTGRES_PASSWORD": "test",
    "POSTGRES_DB": "test",
    "POSTGRES_PORT": "5432",
    "PADDLE_API_KEY": "test",
    "GEMENI_API_KEY": "test",
    "HUGGING_FACE_TOKEN": "test",
}
for key, value in _DEFAULTS.items():
    os.environ.setdefault(key, value)

os.environ["LANGFUSE_PUBLIC_KEY"] = ""
os.environ["LANGFUSE_SECRET_KEY"] = ""
