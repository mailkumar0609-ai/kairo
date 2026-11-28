"""Entry point for the hosted demo (Vercel). Set KAIRO_DEMO=1 in the host's environment.
Hospitals run:  uvicorn app.server.main:app --host 0.0.0.0 --port 8000"""
from app.server.main import app  # noqa: F401
