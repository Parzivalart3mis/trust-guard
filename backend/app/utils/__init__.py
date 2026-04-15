"""Utility functions and configurations."""

from app.utils.exceptions import (
    DatabaseError,
    EmbeddingError,
    GuardrailError,
    InvalidOutputError,
    PolicyNotFoundError,
    PromptInjectionDetected,
    RAGError,
    TriageError,
)
from app.utils.logging import configure_logging, get_logger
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
    # Exceptions
    "DatabaseError",
    "EmbeddingError",
    "GuardrailError",
    "InvalidOutputError",
    "PolicyNotFoundError",
    "PromptInjectionDetected",
    "RAGError",
    "TriageError",
    # Logging
    "configure_logging",
    "get_logger",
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
]
