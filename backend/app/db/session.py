"""
Async SQLAlchemy engine + session factory.
"""

from __future__ import annotations

import logging
from typing import AsyncGenerator

from app.core.config import settings
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

logger = logging.getLogger(__name__)

LOCAL_SQLITE_URL = "sqlite+aiosqlite:///./praxion_local.db"


def _build_engine(database_url: str) -> AsyncEngine:
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_async_engine(
        database_url,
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
