"""PII (Personally Identifiable Information) redaction using regex patterns.

Lightweight replacement for Microsoft Presidio — no spaCy model required,
suitable for serverless deployment on Vercel.
"""

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from app.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class RedactionResult:
    """Result of PII redaction."""
    redacted_text: str
    redaction_map: Dict[str, str]  # placeholder -> original value
    entities_found: List[Dict]  # Entity types and counts (not values)

    def get_original(self, placeholder: str) -> Optional[str]:
        """Get the original value for a placeholder."""
        return self.redaction_map.get(placeholder)


# Ordered patterns: (compiled_regex, entity_type, placeholder_template)
# Order matters: more specific patterns before broader ones
_PATTERNS: List[Tuple[re.Pattern, str, str]] = [
    # Email addresses
    (
        re.compile(r'\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b'),
        "EMAIL_ADDRESS",
        "[EMAIL_REDACTED]",
    ),
    # SSN: 123-45-6789 or 123 45 6789
    (
        re.compile(r'\b\d{3}[-\s]\d{2}[-\s]\d{4}\b'),
        "US_SSN",
        "[SSN_REDACTED]",
    ),
    # Credit card: 16 digits with optional separators
    (
        re.compile(r'\b(?:\d{4}[-\s]?){3}\d{4}\b'),
        "CREDIT_CARD",
        "[CC_REDACTED]",
    ),
    # US phone: various formats
    (
        re.compile(r'\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b'),
        "PHONE_NUMBER",
        "[PHONE_REDACTED]",
    ),
    # IPv4 address
    (
        re.compile(
            r'\b(?:25[0-5]|2[0-4]\d|[01]?\d\d?)'
            r'(?:\.(?:25[0-5]|2[0-4]\d|[01]?\d\d?)){3}\b'
        ),
        "IP_ADDRESS",
        "[IP_REDACTED]",
    ),
    # Ethereum address
    (
        re.compile(r'\b0x[a-fA-F0-9]{40}\b'),
        "CRYPTO",
        "[CRYPTO_ADDRESS_REDACTED]",
    ),
    # Bitcoin address (legacy + bech32)
    (
        re.compile(r'\b(?:bc1|[13])[a-zA-HJ-NP-Z0-9]{25,39}\b'),
        "CRYPTO",
        "[CRYPTO_ADDRESS_REDACTED]",
    ),
    # IBAN (basic pattern)
    (
        re.compile(r'\b[A-Z]{2}\d{2}[A-Z0-9]{4}\d{7}(?:[A-Z0-9]{0,16})?\b'),
        "IBAN_CODE",
        "[BANK_ACCOUNT_REDACTED]",
    ),
]


def _redact(text: str) -> RedactionResult:
    """Apply all regex patterns to redact PII from text."""
    if not text:
        return RedactionResult(redacted_text="", redaction_map={}, entities_found=[])

    redacted = text
    redaction_map: Dict[str, str] = {}
    entity_counts: Dict[str, int] = {}
    # Track offset shift as we replace text
    offset = 0

    # Collect all matches across all patterns first (to handle overlaps)
    matches = []
    for pattern, entity_type, placeholder_template in _PATTERNS:
        for m in pattern.finditer(text):
            matches.append((m.start(), m.end(), entity_type, placeholder_template, m.group()))

    # Sort by start position; skip overlapping matches
    matches.sort(key=lambda x: x[0])
    filtered: List[Tuple[int, int, str, str, str]] = []
    last_end = -1
    for start, end, entity_type, placeholder_template, original in matches:
        if start >= last_end:
            filtered.append((start, end, entity_type, placeholder_template, original))
            last_end = end

    # Apply replacements right-to-left to preserve positions
    result_chars = list(text)
    for start, end, entity_type, placeholder_template, original in reversed(filtered):
        entity_counts[entity_type] = entity_counts.get(entity_type, 0) + 1
        count = entity_counts[entity_type]
        placeholder = (
            placeholder_template.replace("]", f"_{count}]")
            if count > 1
            else placeholder_template
        )
        redaction_map[placeholder] = original
        result_chars[start:end] = list(placeholder)

    redacted_text = "".join(result_chars)
    entities_found = [{"type": k, "count": v} for k, v in entity_counts.items()]

    if entities_found:
        logger.info(
            "PII redaction completed",
            entities_found=sum(v for v in entity_counts.values()),
            entity_types=list(entity_counts.keys()),
        )

    return RedactionResult(
        redacted_text=redacted_text,
        redaction_map=redaction_map,
        entities_found=entities_found,
    )


class PIIRedactor:
    """PII redaction using regex patterns (serverless-compatible)."""

    def __init__(self) -> None:
        logger.info("PII Redactor initialized (regex-based)")

    def redact(
        self,
        text: str,
        entities: Optional[List[str]] = None,
        language: str = "en",
    ) -> RedactionResult:
        """Redact PII from text."""
        return _redact(text)

    def redact_report(
        self,
        report_text: str,
        content_text: Optional[str] = None,
    ) -> Tuple[str, Optional[str], RedactionResult]:
        """Redact PII from a report and its associated content."""
        report_result = _redact(report_text)

        if content_text:
            content_result = _redact(content_text)
            combined = RedactionResult(
                redacted_text=report_result.redacted_text,
                redaction_map={**report_result.redaction_map, **content_result.redaction_map},
                entities_found=report_result.entities_found + content_result.entities_found,
            )
            return report_result.redacted_text, content_result.redacted_text, combined

        return report_result.redacted_text, None, report_result


# Global instance (lazy initialization)
_redactor: Optional[PIIRedactor] = None


def get_redactor() -> PIIRedactor:
    """Get or create the global PII redactor instance."""
    global _redactor
    if _redactor is None:
        _redactor = PIIRedactor()
    return _redactor
