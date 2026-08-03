"""Dependency injection for API routes."""

import time
from collections import defaultdict, deque
from collections.abc import AsyncGenerator

from fastapi import HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.utils.logging import get_logger

logger = get_logger(__name__)


def _engine_kwargs() -> dict:
    """Engine options tuned for the deployment target.

    Serverless (Vercel) invocations are stateless and must not hold pooled
    connections between requests, hence NullPool. Statement caching is disabled
    because Supabase's transaction pooler rejects prepared statements.
    """
    if settings.is_sqlite:
        return {"poolclass": NullPool}
    return {
        "poolclass": NullPool,
        "pool_pre_ping": True,
        "connect_args": {"statement_cache_size": 0},
    }


engine = create_async_engine(
    settings.async_database_url,
    echo=settings.DEBUG,
    future=True,
    **_engine_kwargs(),
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Provide a database session, committing on success."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


# ---------------------------------------------------------------------------
# Rate limiting
# ---------------------------------------------------------------------------
# In-process sliding window: enough for a single server or a low-traffic
# serverless deployment. A multi-instance production deployment should move
# this to Redis — noted in the README under remaining risks.
_buckets: dict[str, deque[float]] = defaultdict(deque)


def _client_key(request: Request, scope: str) -> str:
    """Identify the caller, honouring the proxy header Vercel sets."""
    forwarded = request.headers.get("x-forwarded-for", "")
    client_ip = forwarded.split(",")[0].strip() if forwarded else None
    if not client_ip and request.client:
        client_ip = request.client.host
    return f"{scope}:{client_ip or 'unknown'}"


def rate_limiter(scope: str, limit_per_hour: int):
    """Build a FastAPI dependency enforcing a per-IP hourly limit."""

    async def _dependency(request: Request) -> None:
        if not settings.RATE_LIMIT_ENABLED:
            return

        key = _client_key(request, scope)
        now = time.monotonic()
        window_start = now - 3600
        bucket = _buckets[key]

        while bucket and bucket[0] < window_start:
            bucket.popleft()

        if len(bucket) >= limit_per_hour:
            retry_after = int(bucket[0] + 3600 - now) + 1
            logger.warning("Rate limit exceeded", scope=scope, key=key)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(f"Rate limit exceeded: {limit_per_hour} {scope} requests per hour"),
                headers={"Retry-After": str(retry_after)},
            )

        bucket.append(now)

    return _dependency


def reset_rate_limits() -> None:
    """Clear all rate-limit buckets (used by tests)."""
    _buckets.clear()


triage_rate_limit = rate_limiter("triage", settings.TRIAGE_RATE_LIMIT_PER_HOUR)
write_rate_limit = rate_limiter("write", settings.WRITE_RATE_LIMIT_PER_HOUR)
