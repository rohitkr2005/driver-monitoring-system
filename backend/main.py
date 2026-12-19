import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from backend import database
from backend.routes import alert, auth, contact, pages, vehicle

STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Database tables are initialized lazily on the first DB query (get_db / /api/health)
    # so cold starts for public pages on Vercel remain instant.
    yield


app = FastAPI(
    title="SafeDriveVisionAI",
    version="2.0.0",
    description="AI-powered driver monitoring web platform, fleet dashboard, and alert ingestion API.",
    lifespan=lifespan,
)

raw_origins = os.environ.get("ALLOWED_ORIGINS", "")
allowed_origins = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]
if not allowed_origins:
    allowed_origins = [
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        "http://localhost:3000",
    ]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=r"https://.*\.vercel\.app$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

app.include_router(pages.router)
app.include_router(auth.router)
app.include_router(vehicle.router)
app.include_router(alert.router)
app.include_router(contact.router)


@app.get("/api/health")
@app.get("/health", include_in_schema=False)
def health_check():
    status_info = database.get_db_status()
    if not status_info["initialized"]:
        database.init_db()
        status_info = database.get_db_status()

    if database.SessionLocal is None:
        return {
            "name": "SafeDriveVisionAI",
            "status": "degraded",
            "database": status_info["engine"],
            "error": status_info["error"] or status_info["warning"],
            "version": "2.0.0",
        }

    db = None
    try:
        db = database.SessionLocal()
        db.execute(text("SELECT 1"))
        return {
            "name": "SafeDriveVisionAI",
            "status": "healthy" if not status_info["warning"] else "warning",
            "database": status_info["engine"],
            "warning": status_info["warning"],
            "version": "2.0.0",
        }
    except Exception as exc:
        return {
            "name": "SafeDriveVisionAI",
            "status": "degraded",
            "database": status_info["engine"],
            "error": status_info["warning"] or str(exc),
            "version": "2.0.0",
        }
    finally:
        if db is not None:
            db.close()
