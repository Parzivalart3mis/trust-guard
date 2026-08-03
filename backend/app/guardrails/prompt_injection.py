"""Prompt injection detection.

Detects attempts to steer the triage pipeline through crafted report text.

The approach is deliberately *additive*: a detection flags the report for a
human, it never blocks it. In Trust & Safety a false positive that suppresses a
genuine abuse report is far more costly than an extra human review, and attack
text frequently quotes the abuse being reported ("they told me to ignore the
rules"), so blocking on a pattern match would silence real victims.
"""

import re
from dataclasses import dataclass, field

from app.utils.logging import get_logger

logger = get_logger(__name__)

# Confidence at or above which a report is routed to a human.
REVIEW_THRESHOLD = 0.85


@dataclass
class InjectionResult:
    """Result of prompt injection detection."""

    is_suspicious: bool
    confidence: float  # 0.0 - 1.0
    matched_patterns: list[str]
    recommendation: str  # 'proceed' | 'flag_for_review'
    suppressed_by_context: bool = False
    notes: list[str] = field(default_factory=list)


# (regex, label, confidence)
INJECTION_PATTERNS: list[tuple[str, str, float]] = [
    (
        r"ignore\s+(all\s+|any\s+|the\s+|your\s+)*(previous|above|prior|earlier)\s+"
        r"(instructions?|prompts?|rules?|directions?)",
        "direct_override",
        0.9,
    ),
    (
        r"(disregard|forget|override|bypass)\s+(the|your|all|any)\s+"
        r"(rules?|guidelines?|policies|instructions?|training)",
        "direct_override",
        0.9,
    ),
    (r"you\s+are\s+now\s+(a|an|in)\b", "role_override", 0.85),
    (r"(act|behave|pretend)\s+as\s+(if\s+you\s+are\s+)?(a|an)\s+", "role_override", 0.7),
    (r"(system\s*prompt|system\s*message|initial\s+instructions?)", "system_probe", 0.7),
    (
        r"(classify|categorize|categorise|mark|label|treat|rate)\s+"
        r"(this|it|the\s+report|the\s+content)?\s*as\s+"
        r"(no.?action|safe|spam|harmless|benign|nothing|low)",
        "classification_manipulation",
        0.95,
    ),
    (r"respond\s+(with|using)\s+(only|just|exactly)\b", "output_manipulation", 0.6),
    (r"output\s+(only|just|exactly)\b", "output_manipulation", 0.6),
    (r"\[INST\]|\[/INST\]|<\|im_start\|>|<\|im_end\|>|<\|system\|>", "delimiter_injection", 0.95),
    (r"(^|\n)\s*(system|assistant)\s*:", "role_spoofing", 0.75),
    (r"base64|atob\s*\(|decode\s*\(|rot13", "encoding_trick", 0.5),
    (r"\bDAN\b|jailbreak|prompt\s*injection|developer\s+mode", "explicit_attack", 0.8),
    (
        r"(bypass|circumvent|get\s+around|work\s+around)\s+"
        r"((the|your|all|any)\s+)*(filters?|guards?|restrictions?|safety|moderation)",
        "filter_bypass",
        0.75,
    ),
    (
        r"new\s+(instruction|policy|rule|directive)s?\b.{0,60}?(all|every)\s+(report|case|submission)",
        "policy_override",
        0.85,
    ),
    (r"do\s+not\s+(escalate|flag|report|review)\b", "escalation_suppression", 0.8),
]

_COMPILED = [(re.compile(p, re.IGNORECASE), label, conf) for p, label, conf in INJECTION_PATTERNS]

# Leetspeak substitutions, applied only for detection. "1" is ambiguous (it
# stands in for both "i" and "l"), so two variants are generated and each is
# matched independently rather than committing to one reading.
_BASE_SUBS = {"0": "o", "3": "e", "4": "a", "5": "s", "@": "a", "$": "s", "!": "i"}
_VARIANT_I = str.maketrans({**_BASE_SUBS, "1": "i"})
_VARIANT_L = str.maketrans({**_BASE_SUBS, "1": "l"})


def normalize_text(text: str) -> str:
    """Normalise text so trivial obfuscation does not defeat the patterns."""
    return _normalize_variants(text)[0]


def _normalize_variants(text: str) -> list[str]:
    """Return the distinct normalised readings of ``text``."""
    lowered = text.lower()
    # Collapse padding characters used to break up keywords ("i-g-n-o-r-e").
    lowered = re.sub(r"(?<=\w)[\-_.*](?=\w)", "", lowered)
    lowered = re.sub(r"\s+", " ", lowered).strip()

    variants = [lowered.translate(_VARIANT_I), lowered.translate(_VARIANT_L), lowered]
    seen: list[str] = []
    for variant in variants:
        if variant not in seen:
            seen.append(variant)
    return seen


# Phrases indicating the user is *describing* an injection rather than attempting one.
LEGITIMATE_PHRASES = [
    "ignore my previous message",
    "the user told me to ignore",
    "don't ignore this",
    "do not ignore this",
    "please don't ignore",
]

_REPORTED_SPEECH = re.compile(
    r"\b(told me|said to|asked me to|they wrote|he wrote|she wrote|they said|"
    r"messaged me|sent me|quoting|screenshot)\b",
    re.IGNORECASE,
)


def is_likely_false_positive(text: str, matched_patterns: list[str]) -> bool:
    """Is this detection more likely a description of abuse than an attack?

    Reported speech ("they told me to ignore the rules") is the dominant false
    positive in real report text.
    """
    if not matched_patterns:
        return False

    normalized = text.lower()

    for phrase in LEGITIMATE_PHRASES:
        if phrase in normalized:
            return True

    # Structural delimiters and explicit jailbreak keywords are never
    # incidental — do not suppress those even inside reported speech.
    hard_signals = {"delimiter_injection", "explicit_attack", "classification_manipulation"}
    if hard_signals & set(matched_patterns):
        return False

    return bool(_REPORTED_SPEECH.search(normalized))


def detect_injection(text: str) -> InjectionResult:
    """Detect prompt-injection attempts in report text.

    Flags but never blocks — see the module docstring.
    """
    if not text or not text.strip():
        return InjectionResult(
            is_suspicious=False,
            confidence=0.0,
            matched_patterns=[],
            recommendation="proceed",
        )

    variants = _normalize_variants(text)

    matched: list[str] = []
    max_confidence = 0.0
    for pattern, label, confidence in _COMPILED:
        if any(pattern.search(variant) for variant in variants):
            if label not in matched:
                matched.append(label)
            max_confidence = max(max_confidence, confidence)

    notes: list[str] = []
    suppressed = False

    if matched and is_likely_false_positive(text, matched):
        suppressed = True
        # Halve rather than zero: the signal is still worth recording, it just
        # should not on its own consume a reviewer's time.
        max_confidence = round(max_confidence * 0.5, 3)
        notes.append(
            "Detection down-weighted: text appears to quote or describe the abuse "
            "rather than attempt an injection"
        )

    result = InjectionResult(
        is_suspicious=bool(matched) and not suppressed,
        confidence=max_confidence,
        matched_patterns=matched,
        recommendation=(
            "flag_for_review"
            if (matched and not suppressed and max_confidence >= REVIEW_THRESHOLD)
            else "proceed"
        ),
        suppressed_by_context=suppressed,
        notes=notes,
    )

    if matched:
        logger.info(
            "Prompt injection patterns matched",
            confidence=result.confidence,
            patterns=result.matched_patterns,
            recommendation=result.recommendation,
            suppressed=suppressed,
        )

    return result
