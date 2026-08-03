"""Shared bootstrap for the CLI scripts.

Scripts are run as ``python scripts/<name>.py`` from ``backend/``, so the
package root has to be on ``sys.path`` before ``app.*`` imports resolve.
"""

import sys
from contextlib import asynccontextmanager
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy.ext.asyncio import (  # noqa: E402
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import settings  # noqa: E402


@asynccontextmanager
async def session_scope():
    """Yield a database session, committing on success and disposing the engine."""
    engine = create_async_engine(settings.async_database_url, echo=False)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    try:
        async with factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise
    finally:
        await engine.dispose()


def require_google_key() -> None:
    """Exit with a clear message when the Google AI key is missing."""
    if not settings.GOOGLE_API_KEY:
        print(
            "ERROR: GOOGLE_API_KEY is not set.\n"
            "       Get a key at https://aistudio.google.com/apikey and add it "
            "to your .env file.",
            file=sys.stderr,
        )
        raise SystemExit(1)
