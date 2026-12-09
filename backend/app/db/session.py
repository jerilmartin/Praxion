"""
Async SQLAlchemy engine + session factory.
"""

from __future__ import annotations

import logging
from typing import Any, AsyncGenerator
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from app.core.config import settings
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

logger = logging.getLogger(__name__)

LOCAL_SQLITE_URL = "sqlite+aiosqlite:///./praxion_local.db"


def _prepare_async_db_args(database_url: str) -> tuple[str, dict[str, Any]]:
    """
    Normalize async database URLs and build dialect-specific connect_args.

    Handles Supabase PostgreSQL URLs cleanly:
      - Translates `sslmode=require` into asyncpg's `ssl="require"`
      - Strips unsupported `pgbouncer` query params
      - Disables asyncpg statement cache when using Supabase pooler / port 6543
    """
    if database_url.startswith("sqlite"):
        return database_url, {"check_same_thread": False}

    parts = urlsplit(database_url)
    query_items = dict(parse_qsl(parts.query, keep_blank_values=True))
    connect_args: dict[str, Any] = {}

    sslmode = query_items.pop("sslmode", None)
    pgbouncer = query_items.pop("pgbouncer", None)
    hostname = (parts.hostname or "").lower()
    is_supabase = "supabase.co" in hostname or "supabase.com" in hostname

    if is_supabase or (sslmode and sslmode.lower() in {"require", "verify-ca", "verify-full"}):
        connect_args["ssl"] = "require"

    if is_supabase or pgbouncer == "true" or parts.port == 6543:
        connect_args["statement_cache_size"] = 0

    cleaned_url = urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urlencode(query_items), parts.fragment)
    )
    return cleaned_url, connect_args


def _build_engine(database_url: str) -> AsyncEngine:
    cleaned_url, connect_args = _prepare_async_db_args(database_url)
    return create_async_engine(
        cleaned_url,
        echo=settings.DEBUG,
        future=True,
        connect_args=connect_args,
    )


engine: AsyncEngine = _build_engine(settings.DATABASE_URL)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def init_database(base_metadata) -> None:
    """
    Create database tables on startup.
    In development mode, falls back to local SQLite if PostgreSQL is unreachable.
    """
    global engine, AsyncSessionLocal
    try:
        async with engine.begin() as conn:
            await conn.run_sync(base_metadata.create_all)
    except OSError as exc:
        if settings.APP_ENV != "development" or settings.DATABASE_URL.startswith("sqlite"):
            raise
        logger.warning(
            "PostgreSQL unreachable (%s); falling back to local SQLite at %s",
            exc,
            LOCAL_SQLITE_URL,
        )
        await engine.dispose()
        engine = _build_engine(LOCAL_SQLITE_URL)
        AsyncSessionLocal = async_sessionmaker(
            bind=engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )
        async with engine.begin() as conn:
            await conn.run_sync(base_metadata.create_all)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency that yields a database session."""
    async with AsyncSessionLocal() as session:
        yield session
