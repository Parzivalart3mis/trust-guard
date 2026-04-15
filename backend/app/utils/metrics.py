"""Prometheus metrics for monitoring."""

from prometheus_client import Counter, Histogram, Info, Gauge

# Application info
APP_INFO = Info("trust_safety_app", "Application information")

# Triage metrics
TRIAGE_REQUESTS = Counter(
    "triage_requests_total",
    "Total triage requests",
    ["status", "category"],
)

TRIAGE_LATENCY = Histogram(
    "triage_latency_seconds",
    "Triage pipeline latency in seconds",
    buckets=[0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0],
)

TRIAGE_TOKENS = Counter(
    "triage_tokens_total",
    "Total tokens used in triage",
    ["model"],
)

# Guardrail metrics
GUARDRAIL_TRIGGERED = Counter(
    "guardrail_triggered_total",
    "Total times guardrails were triggered",
    ["guardrail_type", "result"],
)

# RAG metrics
RAG_RETRIEVAL_LATENCY = Histogram(
    "rag_retrieval_latency_seconds",
    "RAG retrieval latency",
    buckets=[0.01, 0.05, 0.1, 0.5, 1.0],
)

RAG_EMBEDDING_LATENCY = Histogram(
    "rag_embedding_latency_seconds",
    "Embedding generation latency",
    buckets=[0.01, 0.05, 0.1, 0.5, 1.0],
)

# Database metrics
DB_QUERY_LATENCY = Histogram(
    "db_query_latency_seconds",
    "Database query latency",
    ["operation"],
    buckets=[0.001, 0.01, 0.1, 0.5, 1.0],
)

# Queue metrics
QUEUE_DEPTH = Gauge(
    "triage_queue_depth",
    "Current depth of the triage queue",
)

# Classification metrics
CLASSIFICATION_CONFIDENCE = Histogram(
    "classification_confidence",
    "Distribution of classification confidence scores",
    buckets=[0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0],
)

# Escalation metrics
ESCALATIONS = Counter(
    "escalations_total",
    "Total escalations to human review",
    ["reason"],
)

# Report metrics
REPORTS_BY_CATEGORY = Gauge(
    "reports_by_category",
    "Current count of reports by category",
    ["category"],
)

REPORTS_BY_SEVERITY = Gauge(
    "reports_by_severity",
    "Current count of reports by severity",
    ["severity"],
)

# Auto-action metrics
AUTO_ACTIONS = Counter(
    "auto_actions_total",
    "Total auto-actions taken",
    ["action_type"],
)
