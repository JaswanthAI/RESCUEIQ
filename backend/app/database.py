"""SQLAlchemy 2 database engine, session management, and declarative base."""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    """Declarative base for all RESCUEIQ ORM models."""


def _build_engine():
    settings = get_settings()
    url = settings.database_url
    connect_args: dict = {}
    pool_kwargs: dict = {}

    if url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
    else:
        pool_kwargs = {
            "pool_size": settings.db_pool_size,
            "max_overflow": settings.db_max_overflow,
            "pool_pre_ping": True,
        }

    eng = create_engine(url, connect_args=connect_args, future=True, **pool_kwargs)

    if url.startswith("sqlite"):

        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()

    return eng


engine = _build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def check_postgis_available(db: Session) -> bool:
    """Return True if database supports PostGIS spatial extension."""
    if not str(engine.url).startswith("postgresql"):
        return False
    try:
        res = db.execute(text("SELECT PostGIS_Version()")).scalar()
        return bool(res)
    except Exception:
        return False


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a transactional database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create database tables and enable PostGIS if running against PostgreSQL."""
    import app.models.db_models  # noqa: F401

    if str(engine.url).startswith("postgresql"):
        try:
            with engine.begin() as conn:
                conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        except Exception as exc:
            import logging

            logging.getLogger("rescueiq.db").warning("PostGIS extension check skipped: %s", exc)
    Base.metadata.create_all(bind=engine)
