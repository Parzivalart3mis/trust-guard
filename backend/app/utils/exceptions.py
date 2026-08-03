"""Custom exception classes for the Trust & Safety system."""


class TriageError(Exception):
    """Base exception for triage errors."""

    def __init__(self, message: str, details: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class GuardrailError(TriageError):
    """Exception raised when a guardrail is triggered."""

    def __init__(self, guardrail_type: str, message: str, details: dict | None = None) -> None:
        super().__init__(message, details)
        self.guardrail_type = guardrail_type


class PromptInjectionDetected(GuardrailError):
    """Exception raised when prompt injection is detected."""

    def __init__(self, message: str, confidence: float, patterns: list[str]) -> None:
        super().__init__(
            "prompt_injection",
            message,
            {
                "confidence": confidence,
                "patterns": patterns,
            },
        )
        self.confidence = confidence
        self.patterns = patterns


class LLMError(TriageError):
    """Exception raised when a model provider call fails."""

    def __init__(self, message: str, details: dict | None = None) -> None:
        super().__init__(message, details)


class InvalidOutputError(LLMError):
    """Exception raised when LLM output is invalid."""

    def __init__(
        self,
        message: str,
        raw_output: str | None = None,
        validation_errors: list[str] | None = None,
    ) -> None:
        super().__init__(
            message,
            {
                "raw_output": raw_output,
                "validation_errors": validation_errors or [],
            },
        )
        self.raw_output = raw_output
        self.validation_errors = validation_errors or []


class RAGError(TriageError):
    """Exception raised during RAG operations."""

    def __init__(self, message: str, operation: str, details: dict | None = None) -> None:
        super().__init__(message, details)
        self.operation = operation


class PolicyNotFoundError(RAGError):
    """Exception raised when a policy is not found."""

    def __init__(self, policy_id: str) -> None:
        super().__init__(f"Policy not found: {policy_id}", "retrieve")
        self.policy_id = policy_id


class EmbeddingError(RAGError):
    """Exception raised during embedding generation."""

    def __init__(self, message: str, text_preview: str | None = None) -> None:
        super().__init__(message, "embed", {"text_preview": text_preview})


class DatabaseError(TriageError):
    """Exception raised for database operations."""

    def __init__(self, message: str, operation: str) -> None:
        super().__init__(message, {"operation": operation})
        self.operation = operation


class ReportNotFoundError(TriageError):
    """Exception raised when a report does not exist."""

    def __init__(self, report_id: str) -> None:
        super().__init__(f"Report not found: {report_id}", {"report_id": report_id})
        self.report_id = report_id
