"""FastAPI application entrypoint."""

import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import make_asgi_app

from app.api.routes import api_router
from app.config import settings
from app.utils.exceptions import (
    EmbeddingError,
    LLMError,
    RAGError,
    ReportNotFoundError,
    TriageError,
)
from app.utils.logging import bind_request_id, configure_logging, get_logger
from app.utils.metrics import APP_INFO

logger = get_logger(__name__)

DESCRIPTION = """
Multi-agent LLM system that triages user abuse reports.

* **Classify** reports across 8 abuse categories with calibrated confidence
* **Score severity** (P0-P4) so imminent-harm reports surface first
* **Recommend enforcement** grounded in retrieved community-guideline text
* **Guardrails** — prompt-injection detection, PII redaction, hard escalation rules
* **Audit trail** — every agent decision is recorded for appeals and compliance

Powered by Google Gemini.
"""


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown."""
    configure_logging(settings.LOG_LEVEL, json_format=not settings.DEBUG)
    logger.info(
        "Starting TrustGuard triage agent",
        version=settings.PIPELINE_VERSION,
        debug=settings.DEBUG,
        primary_model=settings.PRIMARY_MODEL,
        llm_configured=settings.llm_configured,
    )

    if not settings.llm_configured:
        logger.warning("GOOGLE_API_KEY is not set — triage and policy indexing will return 503")

    APP_INFO.info(
        {
            "version": settings.PIPELINE_VERSION,
            "debug": str(settings.DEBUG),
            "llm_provider": "google-gemini",
            "primary_model": settings.PRIMARY_MODEL,
        }
    )

    yield

    logger.info("Shutting down TrustGuard triage agent")


app = FastAPI(
    title="TrustGuard — Trust & Safety Triage Agent",
    description=DESCRIPTION,
    version=settings.PIPELINE_VERSION,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

# ---------------------------------------------------------------------------
# Middleware
# ---------------------------------------------------------------------------
# `allow_credentials=True` with `allow_origins=["*"]` is rejected by browsers,
# so the wildcard is only used when credentials are off.
_origins = settings.allowed_origin_list
_allow_all = settings.DEBUG

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if _allow_all else _origins,
    allow_origin_regex=None if _allow_all else r"https://.*\.vercel\.app",
    allow_credentials=not _allow_all,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID", "X-Process-Time-Ms"],
)


@app.middleware("http")
async def request_context(request: Request, call_next):
    """Attach a request id and timing to every response and log line."""
    request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
    bind_request_id(request_id)
    start = time.monotonic()

    try:
        response = await call_next(request)
    except Exception:
        logger.exception(
            "Unhandled error",
            method=request.method,
            path=request.url.path,
            request_id=request_id,
        )
        raise

    elapsed_ms = int((time.monotonic() - start) * 1000)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Process-Time-Ms"] = str(elapsed_ms)

    if not request.url.path.startswith(("/metrics", "/docs", "/openapi")):
        logger.info(
            "request",
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            duration_ms=elapsed_ms,
            request_id=request_id,
        )
    return response


# ---------------------------------------------------------------------------
# Error handlers
# ---------------------------------------------------------------------------
def _error_body(message: str, error_type: str, detail: object = None) -> dict:
    body: dict = {"error": error_type, "message": message}
    if detail is not None:
        body["detail"] = detail
    return body


@app.exception_handler(ReportNotFoundError)
async def _report_not_found_handler(request: Request, exc: ReportNotFoundError):
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content=_error_body(exc.message, "not_found"),
    )


@app.exception_handler(EmbeddingError)
@app.exception_handler(RAGError)
async def _rag_error_handler(request: Request, exc: RAGError):
    logger.error("RAG failure", path=request.url.path, error=exc.message)
    return JSONResponse(
        status_code=status.HTTP_502_BAD_GATEWAY,
        content=_error_body(exc.message, "retrieval_error"),
    )


@app.exception_handler(LLMError)
async def _llm_error_handler(request: Request, exc: LLMError):
    logger.error("LLM failure", path=request.url.path, error=exc.message)
    return JSONResponse(
        status_code=status.HTTP_502_BAD_GATEWAY,
        content=_error_body(exc.message, "llm_error"),
    )


@app.exception_handler(TriageError)
async def _triage_error_handler(request: Request, exc: TriageError):
    logger.error("Triage failure", path=request.url.path, error=exc.message)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=_error_body(exc.message, "triage_error"),
    )


@app.exception_handler(RequestValidationError)
async def _validation_handler(request: Request, exc: RequestValidationError):
    # `exc.errors()` can carry the original exception object under `ctx`, which
    # is not JSON serialisable — jsonable_encoder normalises it.
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=_error_body(
            "Request validation failed",
            "validation_error",
            jsonable_encoder(exc.errors(), exclude={"ctx", "url"}),
        ),
    )


@app.exception_handler(Exception)
async def _unhandled_handler(request: Request, exc: Exception):
    """Last resort. Never leak internals to the client in production."""
    logger.exception("Unhandled exception", path=request.url.path)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=_error_body(
            str(exc) if settings.DEBUG else "An internal error occurred",
            "internal_error",
        ),
    )


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
app.include_router(api_router, prefix="/api/v1")

app.mount("/metrics", make_asgi_app())


@app.get("/", tags=["meta"])
async def root() -> dict:
    """Service metadata."""
    return {
        "name": "TrustGuard — Trust & Safety Triage Agent",
        "version": settings.PIPELINE_VERSION,
        "llm_provider": "google-gemini",
        "docs": "/docs",
        "health": "/api/v1/health",
    }
