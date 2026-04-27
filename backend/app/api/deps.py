"""Dependency injection for API routes."""

from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.pool import NullPool

from app.config import settings
from app.models.base import Base
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

# NullPool is required for serverless (Vercel) — each invocation is stateless
# and must not hold open connections between requests.
engine = create_async_engine(
    settings.async_database_url,
    echo=settings.DEBUG,
    future=True,
    poolclass=NullPool,
)

# Session factory
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Get database session dependency."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
