import os
from pathlib import Path
from urllib.parse import quote, unquote

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import NullPool

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv_file() -> None:
    """Load key=value pairs from .env without requiring external packages."""
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        return

    try:
        from dotenv import load_dotenv  # type: ignore

        load_dotenv(env_path)
        return
    except ImportError:
        pass

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv_file()

IS_VERCEL = bool(os.environ.get("VERCEL"))
IS_RENDER = bool(os.environ.get("RENDER"))


def _sanitize_postgres_url(url: str) -> str:
    """Normalize postgres:// scheme, enforce psycopg2 driver, and safely percent-encode password chars."""
    url = url.strip().strip('"').strip("'")
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+psycopg2://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg2://", 1)
    elif url.startswith("postgresql+psycopg://"):
        try:
            import psycopg  # type: ignore  # noqa: F401
        except ImportError:
            url = url.replace("postgresql+psycopg://", "postgresql+psycopg2://", 1)

    if "://" not in url or "@" not in url:
        return url

    scheme, rest = url.split("://", 1)
    auth, host_part = rest.rsplit("@", 1)
    if ":" not in auth:
        return f"{scheme}://{auth}@{host_part}"

    user, raw_password = auth.split(":", 1)
    safe_password = quote(unquote(raw_password), safe="")
    return f"{scheme}://{user}:{safe_password}@{host_part}"


def _resolve_database_url() -> tuple[str, str | None]:
    """Return (normalized_url, warning_message)."""
    use_sqlite = os.environ.get("USE_SQLITE", "").strip().lower() in ("1", "true", "yes")
    raw_url = os.environ.get("DATABASE_URL", "").strip()

    if use_sqlite or not raw_url:
        if IS_VERCEL and not raw_url:
            return (
                "sqlite:////tmp/driver_monitoring.db",
                "DATABASE_URL is not set on Vercel. Using temporary /tmp SQLite (data resets on cold start). "
                "Add your Supabase PostgreSQL DATABASE_URL in Vercel Environment Variables.",
            )
        sqlite_path = BASE_DIR / "driver_monitoring.db"
        return f"sqlite:///{sqlite_path.as_posix()}", None

    url = _sanitize_postgres_url(raw_url)

    if "[YOUR-PASSWORD]" in raw_url or "[your-password]" in raw_url.lower():
        return url, "DATABASE_URL still contains the placeholder [YOUR-PASSWORD]. Replace it with your actual Supabase database password."

    if "dpg-" in url and "@" in url and ".render.com" not in url and not IS_RENDER:
        warning = (
            "DATABASE_URL uses a Render INTERNAL hostname (missing .render.com domain). "
            "It cannot be reached from Vercel or your local machine. Switch to Supabase or your Render External Database URL."
        )
        print(f"[SafeDriveVisionAI WARNING] {warning}")
        return url, warning

    return url, None


DATABASE_URL, DB_CONFIG_WARNING = _resolve_database_url()
IS_SQLITE = DATABASE_URL.startswith("sqlite")

engine = None
SessionLocal = None
_schema_initialized = False
_last_init_error: str | None = None

try:
    connect_args = {"check_same_thread": False} if IS_SQLITE else {"connect_timeout": 8}
    engine_kwargs: dict = {
        "connect_args": connect_args,
        "pool_pre_ping": True,
    }
    if not IS_SQLITE:
        if IS_VERCEL:
            engine_kwargs["poolclass"] = NullPool
        else:
            engine_kwargs["pool_recycle"] = 300
            engine_kwargs["pool_size"] = 5
            engine_kwargs["max_overflow"] = 10

    engine = create_engine(DATABASE_URL, **engine_kwargs)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
except Exception as exc:
    _last_init_error = DB_CONFIG_WARNING or f"Invalid DATABASE_URL: {exc}"
    print(f"[SafeDriveVisionAI DB INIT ERROR] {_last_init_error}")


class Base(DeclarativeBase):
    pass


def get_db_status() -> dict:
    return {
        "initialized": _schema_initialized,
        "engine": "sqlite" if IS_SQLITE else "postgresql",
        "warning": DB_CONFIG_WARNING,
        "error": _last_init_error,
    }


def _apply_legacy_migrations() -> None:
    """Safely add any missing columns to pre-existing tables in a single fast round-trip."""
    if engine is None:
        return

    if not IS_SQLITE:
        # PostgreSQL supports ADD COLUMN IF NOT EXISTS natively — 1 fast batch execution
        stmts = [
            "ALTER TABLE admins ADD COLUMN IF NOT EXISTS email VARCHAR(255)",
            "ALTER TABLE admins ADD COLUMN IF NOT EXISTS full_name VARCHAR(120)",
            "ALTER TABLE admins ADD COLUMN IF NOT EXISTS role VARCHAR(32) DEFAULT 'admin'",
            "ALTER TABLE admins ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ",
            "ALTER TABLE vehicles ADD COLUMN IF NOT EXISTS driver_name VARCHAR(120)",
            "ALTER TABLE vehicles ADD COLUMN IF NOT EXISTS vehicle_model VARCHAR(120)",
            "ALTER TABLE vehicles ADD COLUMN IF NOT EXISTS status VARCHAR(32) DEFAULT 'active'",
            "ALTER TABLE vehicles ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ",
            "ALTER TABLE alerts ADD COLUMN IF NOT EXISTS severity VARCHAR(32) DEFAULT 'warning'",
            "ALTER TABLE alerts ADD COLUMN IF NOT EXISTS details VARCHAR(500)",
            "ALTER TABLE alerts ADD COLUMN IF NOT EXISTS acknowledged BOOLEAN DEFAULT FALSE",
            "ALTER TABLE alerts ADD COLUMN IF NOT EXISTS acknowledged_at TIMESTAMPTZ",
        ]
        with engine.begin() as conn:
            conn.execute(text("; ".join(stmts)))
        return

    # SQLite fallback: inspect each table once
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    migrations = {
        "admins": [
            ("email", "VARCHAR(255)"),
            ("full_name", "VARCHAR(120)"),
            ("role", "VARCHAR(32) DEFAULT 'admin'"),
            ("created_at", "TIMESTAMP"),
        ],
        "vehicles": [
            ("driver_name", "VARCHAR(120)"),
            ("vehicle_model", "VARCHAR(120)"),
            ("status", "VARCHAR(32) DEFAULT 'active'"),
            ("created_at", "TIMESTAMP"),
        ],
        "alerts": [
            ("severity", "VARCHAR(32) DEFAULT 'warning'"),
            ("details", "VARCHAR(500)"),
            ("acknowledged", "BOOLEAN DEFAULT 0"),
            ("acknowledged_at", "TIMESTAMP"),
        ],
    }
    with engine.begin() as conn:
        for table_name, cols in migrations.items():
            if table_name not in existing_tables:
                continue
            existing_cols = {c["name"] for c in inspector.get_columns(table_name)}
            for col_name, ddl_type in cols:
                if col_name not in existing_cols:
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {ddl_type}"))


def init_db() -> bool:
    """Create missing tables and safely migrate legacy columns. Never crashes app startup."""
    global _schema_initialized, _last_init_error
    if engine is None or SessionLocal is None:
        return False

    try:
        import backend.models  # noqa: F401

        Base.metadata.create_all(bind=engine)
        _apply_legacy_migrations()

        _schema_initialized = True
        _last_init_error = None
        return True
    except Exception as exc:
        _schema_initialized = False
        _last_init_error = DB_CONFIG_WARNING or str(exc)
        print(f"[SafeDriveVisionAI DB ERROR] {_last_init_error}")
        return False


def get_db():
    """FastAPI dependency that ensures schema is ready and always closes the DB session."""
    from fastapi import HTTPException

    if not _schema_initialized:
        ok = init_db()
        if not ok:
            raise HTTPException(
                status_code=503,
                detail=f"Database unavailable: {_last_init_error or 'Unable to connect to database.'}",
            )

    if SessionLocal is None:
        raise HTTPException(status_code=503, detail="Database session factory is not initialized.")

    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
