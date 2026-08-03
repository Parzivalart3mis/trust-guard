"""Utility functions and configurations."""

from app.utils.exceptions import (
    DatabaseError,
    EmbeddingError,
    GuardrailError,
    InvalidOutputError,
    LLMError,
    PolicyNotFoundError,
    PromptInjectionDetected,
    RAGError,
    ReportNotFoundError,
    TriageError,
)
from app.utils.logging import bind_request_id, configure_logging, get_logger
from app.utils.metrics import (
    APP_INFO,
    AUTO_ACTIONS,
    CLASSIFICATION_CONFIDENCE,
    DB_QUERY_LATENCY,
    ESCALATIONS,
    GUARDRAIL_TRIGGERED,
    QUEUE_DEPTH,
    RAG_EMBEDDING_LATENCY,
    RAG_RETRIEVAL_LATENCY,
    REPORTS_BY_CATEGORY,
    REPORTS_BY_SEVERITY,
    TRIAGE_LATENCY,
    TRIAGE_REQUESTS,
    TRIAGE_TOKENS,
)

__all__ = [
    # Metrics
    "APP_INFO",
    "AUTO_ACTIONS",
    "CLASSIFICATION_CONFIDENCE",
    "DB_QUERY_LATENCY",
    "ESCALATIONS",
    "GUARDRAIL_TRIGGERED",
    "QUEUE_DEPTH",
    "RAG_EMBEDDING_LATENCY",
    "RAG_RETRIEVAL_LATENCY",
    "REPORTS_BY_CATEGORY",
    "REPORTS_BY_SEVERITY",
    "TRIAGE_LATENCY",
    "TRIAGE_REQUESTS",
    "TRIAGE_TOKENS",
    # Exceptions
    "DatabaseError",
    "EmbeddingError",
    "GuardrailError",
    "InvalidOutputError",
    "LLMError",
    "PolicyNotFoundError",
    "PromptInjectionDetected",
    "RAGError",
    "ReportNotFoundError",
    "TriageError",
    # Logging
    "bind_request_id",
    "configure_logging",
    "get_logger",
]
