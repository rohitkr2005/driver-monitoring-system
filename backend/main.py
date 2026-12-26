import hmac
import os
import urllib.request
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend import database
from backend.models import KeepAlive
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


@app.get("/api/keep-alive")
def keep_alive(
    authorization: str | None = Header(default=None),
    db: Session = Depends(database.get_db),
):
    """Lightweight daily heartbeat for Vercel Cron to prevent Supabase free-tier inactivity pausing."""
    cron_secret = os.environ.get("CRON_SECRET", "").strip()
    if cron_secret:
        expected = f"Bearer {cron_secret}"
        if not authorization or not hmac.compare_digest(authorization, expected):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid cron authorization header.",
            )

    now = datetime.now(timezone.utc)
    row = db.query(KeepAlive).filter(KeepAlive.id == 1).first()
    if row is None:
        row = KeepAlive(id=1, last_ping_at=now, ping_count=1)
        db.add(row)
    else:
        row.last_ping_at = now
        row.ping_count = (row.ping_count or 0) + 1
    db.commit()

    # Optional: also ping Supabase REST API gateway if credentials are provided
    rest_pinged = False
    supabase_url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    supabase_key = os.environ.get("SUPABASE_ANON_KEY", "").strip()
    if supabase_url and supabase_key:
        try:
            req = urllib.request.Request(
                f"{supabase_url}/rest/v1/keep_alive?select=id&limit=1",
                headers={
                    "apikey": supabase_key,
                    "Authorization": f"Bearer {supabase_key}",
                },
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                rest_pinged = 200 <= resp.status < 300
        except Exception:
            rest_pinged = False

    return {
        "status": "ok",
        "database": "sqlite" if database.IS_SQLITE else "postgresql",
        "last_ping_at": now.isoformat(),
        "ping_count": row.ping_count,
        "supabase_rest_pinged": rest_pinged,
    }
