"""API routes package."""

from fastapi import APIRouter

from app.api.routes import dashboard, health, policies, reports, triage

api_router = APIRouter()

api_router.include_router(reports.router, prefix="/reports", tags=["reports"])
api_router.include_router(triage.router, prefix="/triage", tags=["triage"])
api_router.include_router(policies.router, prefix="/policies", tags=["policies"])
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"])
api_router.include_router(health.router, prefix="/health", tags=["health"])

__all__ = ["api_router"]
