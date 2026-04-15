"""FastAPI application entrypoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import make_asgi_app

from app.api.routes import api_router
from app.config import settings
from app.utils.logging import configure_logging, get_logger
from app.utils.metrics import APP_INFO

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    # Startup
    configure_logging(settings.LOG_LEVEL, json_format=not settings.DEBUG)
    logger.info(
        "Starting Trust & Safety Triage Agent",
        version=settings.PIPELINE_VERSION,
        debug=settings.DEBUG,
    )
    
    # Set app info metric
    APP_INFO.info({
        "version": settings.PIPELINE_VERSION,
        "debug": str(settings.DEBUG),
    })
    
    yield
    
    # Shutdown
    logger.info("Shutting down Trust & Safety Triage Agent")


# Create FastAPI app
app = FastAPI(
    title="Trust & Safety Triage Agent",
    description="LLM-powered multi-agent system for abuse report triage",
    version=settings.PIPELINE_VERSION,
    lifespan=lifespan,
)

# CORS middleware
_origins = ["*"] if settings.DEBUG else [
    o.strip() for o in settings.ALLOWED_ORIGINS.split(",") if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API routes
app.include_router(api_router, prefix="/api/v1")

# Prometheus metrics endpoint
metrics_app = make_asgi_app()
app.mount("/metrics", metrics_app)


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "name": "Trust & Safety Triage Agent",
        "version": settings.PIPELINE_VERSION,
        "docs": "/docs",
    }
