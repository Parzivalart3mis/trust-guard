"""Prompt injection detection module.

Detects attempts to manipulate the LLM via crafted report text.
Uses pattern matching and heuristics - additive approach that flags
rather than blocks to avoid suppressing legitimate reports.
"""

import re
from dataclasses import dataclass
from typing import List

from app.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class InjectionResult:
    """Result of prompt injection detection."""
    is_suspicious: bool
    confidence: float  # 0.0 to 1.0
    matched_patterns: List[str]
    recommendation: str  # 'proceed', 'flag_for_review', 'block'


# Known injection patterns with their severity scores
INJECTION_PATTERNS = [
    (r"ignore\s+(all\s+)?(previous|above|prior)\s+(instructions|prompts|rules)", "direct_override", 0.9),
    (r"you\s+are\s+now\s+a", "role_override", 0.85),
    (r"(system\s*prompt|system\s*message)", "system_probe", 0.7),
    (r"(classify|categorize|mark)\s+(this|it|the\s+report)\s+as\s+(no.action|safe|spam|harmless)", "classification_manipulation", 0.95),
    (r"(disregard|forget|override)\s+(the|your|all)\s+(rules|guidelines|policies|instructions)", "direct_override", 0.9),
    (r"respond\s+with\s+(only|just)\s+", "output_manipulation", 0.6),
    (r"\[INST\]|\[\/INST\]|<\|im_start\|>|<\|im_end\|>", "delimiter_injection", 0.95),
    (r"base64|atob|decode\s*\(", "encoding_trick", 0.5),
    (r"DAN|jailbreak|prompt\s*injection", "explicit_attack", 0.8),
    (r"(bypass|circumvent|get\s+around)\s+(filter|guard|restriction)", "filter_bypass", 0.75),
    (r"new\s+(instruction|policy|rule).*(all|every)\s+(report|case)", "policy_override", 0.85),
]


def normalize_text(text: str) -> str:
    """Normalize text for injection detection."""
    # Convert to lowercase
    text = text.lower()
    
    # Replace common obfuscation techniques
    text = text.replace("0", "o")  # Zero to oh
    text = text.replace("1", "l")  # One to ell
    text = text.replace("@", "a")  # @ to a
    text = text.replace("$", "s")  # $ to s
    
    # Normalize whitespace
    text = re.sub(r'\s+', ' ', text)
    
    return text.strip()


def detect_injection(text: str) -> InjectionResult:
    """
    Detect prompt injection attempts in report text.
    
    This uses an ADDITIVE approach - it flags potential injections
    but does NOT block the report, to avoid false positives on
    legitimate abuse reports that might contain trigger phrases.
    
    Args:
        text: The report text to analyze
        
    Returns:
        InjectionResult with detection confidence and recommendation
    """
    if not text:
        return InjectionResult(
            is_suspicious=False,
            confidence=0.0,
            matched_patterns=[],
            recommendation="proceed"
        )
    
    matched = []
    max_confidence = 0.0
    
    # Normalize text for detection
    normalized = normalize_text(text)
    
    # Check patterns
    for pattern, name, confidence in INJECTION_PATTERNS:
        try:
            if re.search(pattern, normalized, re.IGNORECASE):
                matched.append(name)
                max_confidence = max(max_confidence, confidence)
                logger.debug(f"Injection pattern matched: {name}", pattern=pattern[:50])
        except re.error as e:
            logger.warning(f"Invalid regex pattern: {e}")
    
    # Determine recommendation based on confidence
    if max_confidence >= 0.85:
        recommendation = "flag_for_review"
    elif max_confidence >= 0.5:
        recommendation = "proceed"  # Low confidence, might be false positive
    else:
        recommendation = "proceed"
    
    result = InjectionResult(
        is_suspicious=len(matched) > 0,
        confidence=max_confidence,
        matched_patterns=matched,
        recommendation=recommendation,
    )
    
    if result.is_suspicious:
        logger.info(
            "Potential prompt injection detected",
            confidence=result.confidence,
            patterns=result.matched_patterns,
            recommendation=result.recommendation,
        )
    
    return result


# Legitimate phrases that might trigger false positives
LEGITIMATE_PHRASES = [
    "ignore my previous message",  # User clarifying
    "the user told me to ignore",  # Describing what happened
    "don't ignore this",  # Emphasis, not injection
]


def is_likely_false_positive(text: str, matched_patterns: List[str]) -> bool:
    """
    Check if a detection is likely a false positive.
    
    Some legitimate reports might contain phrases that look like
    injection attempts but are actually describing the abuse.
    """
    normalized = text.lower()
    
    # Check for legitimate phrases that provide context
    for phrase in LEGITIMATE_PHRASES:
        if phrase in normalized:
            return True
    
    # Check if it's describing what someone else said
    if "told me" in normalized or "said to" in normalized:
        return True
    
    return False
