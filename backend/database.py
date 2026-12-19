import os
from pathlib import Path
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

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


def _resolve_database_url() -> tuple[str, str | None]:
    """Return (normalized_url, warning_message)."""
    use_sqlite = os.environ.get("USE_SQLITE", "").strip().lower() in ("1", "true", "yes")
    raw_url = os.environ.get("DATABASE_URL", "").strip()

    if use_sqlite or not raw_url:
        if IS_VERCEL and not raw_url:
            return (
                "sqlite:////tmp/driver_monitoring.db",
                "DATABASE_URL is not set on Vercel. Using temporary /tmp SQLite (data resets on cold start). "
                "Add a PostgreSQL DATABASE_URL (Neon, Supabase, or Render External URL) in Vercel Environment Variables.",
            )
        sqlite_path = BASE_DIR / "driver_monitoring.db"
        return f"sqlite:///{sqlite_path.as_posix()}", None

    url = raw_url.strip().strip('"').strip("'")
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)

    if "dpg-" in url and "@" in url and ".render.com" not in url and not IS_RENDER:
        warning = (
            "DATABASE_URL uses a Render INTERNAL hostname (missing .render.com domain). "
            "It cannot be reached from Vercel or your local machine. Switch to your Render External Database URL "
            "or a Neon/Supabase PostgreSQL URL (or set USE_SQLITE=true for local development)."
        )
        print(f"[SafeDriveVisionAI WARNING] {warning}")
        return url, warning

    return url, None


DATABASE_URL, DB_CONFIG_WARNING = _resolve_database_url()
IS_SQLITE = DATABASE_URL.startswith("sqlite")

connect_args = {"check_same_thread": False} if IS_SQLITE else {"connect_timeout": 6}
engine_kwargs: dict = {
    "connect_args": connect_args,
    "pool_pre_ping": True,
}
if not IS_SQLITE:
    engine_kwargs["pool_recycle"] = 300
    engine_kwargs["pool_size"] = 5
    engine_kwargs["max_overflow"] = 10

engine = create_engine(DATABASE_URL, **engine_kwargs)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

_schema_initialized = False
_last_init_error: str | None = None


class Base(DeclarativeBase):
    pass


def get_db_status() -> dict:
    return {
        "initialized": _schema_initialized,
        "engine": "sqlite" if IS_SQLITE else "postgresql",
        "warning": DB_CONFIG_WARNING,
        "error": _last_init_error,
    }


def _ensure_column(table_name: str, column_name: str, ddl_type: str) -> None:
    inspector = inspect(engine)
    if table_name not in inspector.get_table_names():
        return
    existing_cols = {col["name"] for col in inspector.get_columns(table_name)}
    if column_name in existing_cols:
        return
    with engine.begin() as conn:
        conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {ddl_type}"))


def init_db() -> bool:
    """Create missing tables and safely migrate legacy columns. Never crashes app startup."""
    global _schema_initialized, _last_init_error
    try:
        import backend.models  # noqa: F401

        Base.metadata.create_all(bind=engine)

        bool_default = "BOOLEAN DEFAULT FALSE" if not IS_SQLITE else "BOOLEAN DEFAULT 0"
        _ensure_column("admins", "email", "VARCHAR(255)")
        _ensure_column("admins", "full_name", "VARCHAR(120)")
        _ensure_column("admins", "role", "VARCHAR(32) DEFAULT 'admin'")
        _ensure_column("admins", "created_at", "TIMESTAMP")

        _ensure_column("vehicles", "driver_name", "VARCHAR(120)")
        _ensure_column("vehicles", "vehicle_model", "VARCHAR(120)")
        _ensure_column("vehicles", "status", "VARCHAR(32) DEFAULT 'active'")
        _ensure_column("vehicles", "created_at", "TIMESTAMP")

        _ensure_column("alerts", "severity", "VARCHAR(32) DEFAULT 'warning'")
        _ensure_column("alerts", "details", "VARCHAR(500)")
        _ensure_column("alerts", "acknowledged", bool_default)
        _ensure_column("alerts", "acknowledged_at", "TIMESTAMP")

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

    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
