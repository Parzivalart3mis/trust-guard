"""Health and readiness routes.

Mounted without a prefix so the paths are ``/api/v1/health``, ``/api/v1/ready``
and ``/api/v1/live``. Previously the router was mounted under ``/health`` *and*
declared ``/health``, producing ``/api/v1/health/health`` — nothing that probes
a health endpoint would have found it.
"""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.config import settings

router = APIRouter()


@router.get("/health")
async def health_check() -> dict:
    """Liveness + build info. Never touches the database."""
    return {
        "status": "healthy",
        "version": settings.PIPELINE_VERSION,
        "llm_provider": "google-gemini",
        "llm_configured": settings.llm_configured,
    }


@router.get("/ready")
async def readiness_check(
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Readiness: database reachable and the model provider configured.

    Returns 503 when a dependency is missing so orchestrators and uptime checks
    react correctly — the previous version always returned 200.
    """
    checks: dict[str, str] = {}
    ready = True

    try:
        await db.execute(text("SELECT 1"))
        checks["database"] = "connected"
    except Exception as exc:
        checks["database"] = f"error: {exc}"
        ready = False

    if settings.llm_configured:
        checks["google_ai"] = "configured"
    else:
        checks["google_ai"] = "missing GOOGLE_API_KEY"
        ready = False

    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return {"status": "ready" if ready else "not_ready", "checks": checks}


@router.get("/live")
async def liveness_check() -> dict:
    """Kubernetes-style liveness probe."""
    return {"status": "alive"}
