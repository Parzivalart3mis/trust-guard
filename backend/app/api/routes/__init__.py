"""API routes package."""

from fastapi import APIRouter

from app.api.routes import dashboard, health, policies, reports, triage

api_router = APIRouter()

# Health routes carry their own paths (/health, /ready, /live) so they are not
# double-prefixed.
api_router.include_router(health.router, tags=["health"])
api_router.include_router(reports.router, prefix="/reports", tags=["reports"])
api_router.include_router(triage.router, prefix="/triage", tags=["triage"])
api_router.include_router(policies.router, prefix="/policies", tags=["policies"])
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"])

__all__ = ["api_router"]
