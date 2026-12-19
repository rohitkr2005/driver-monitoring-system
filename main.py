"""Root FastAPI entrypoint for Vercel Python runtime and local uvicorn."""
from backend.main import app

__all__ = ["app"]
