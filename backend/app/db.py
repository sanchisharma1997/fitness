import os
from urllib.parse import quote_plus

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker


def _database_url() -> str:
    """Build the DB URL.

    Priority:
      1. DATABASE_URL (any SQLAlchemy URL, e.g. sqlite:///./dev.db for quick local runs)
      2. Cloud SQL unix socket (INSTANCE_CONNECTION_NAME set, as on Cloud Run)
      3. Plain MySQL host/port from DB_HOST etc.
    """
    url = os.getenv("DATABASE_URL")
    if url:
        return url
    user = os.getenv("DB_USER", "water")
    password = quote_plus(os.getenv("DB_PASS", "water"))
    name = os.getenv("DB_NAME", "water")
    instance = os.getenv("INSTANCE_CONNECTION_NAME")
    if instance:
        return (
            f"mysql+pymysql://{user}:{password}@/{name}"
            f"?unix_socket=/cloudsql/{instance}&charset=utf8mb4"
        )
    host = os.getenv("DB_HOST", "127.0.0.1")
    port = os.getenv("DB_PORT", "3306")
    return f"mysql+pymysql://{user}:{password}@{host}:{port}/{name}?charset=utf8mb4"


DATABASE_URL = _database_url()
_kwargs = {"pool_pre_ping": True}
if DATABASE_URL.startswith("sqlite"):
    _kwargs["connect_args"] = {"check_same_thread": False}
else:
    _kwargs["pool_recycle"] = 280
    # Keep the pool small when sharing a small Cloud SQL instance with other apps.
    _kwargs["pool_size"] = int(os.getenv("DB_POOL_SIZE", "5"))
    _kwargs["max_overflow"] = int(os.getenv("DB_MAX_OVERFLOW", "10"))

engine = create_engine(DATABASE_URL, **_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
