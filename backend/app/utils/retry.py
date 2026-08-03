"""Retry helpers for Google AI calls.

Google's quota errors carry the exact wait the caller should observe, in two
redundant forms::

    "Please retry in 45.53052288s"
    {'@type': '...RetryInfo', 'retryDelay': '45s'}

Blind exponential backoff ignores that and gives up after a few seconds, which
is how a policy-seeding run fails against a per-minute quota that would have
cleared on its own. These helpers extract the server's figure and wait for it.
"""

from __future__ import annotations

import random
import re

# Server-suggested delays are honoured up to this ceiling. Beyond it the quota
# window is long enough that failing fast and surfacing the error is better
# than holding a request open.
MAX_HONOURED_DELAY_SECONDS = 65.0

_RETRY_DELAY_PATTERNS = (
    # Structured RetryInfo, as rendered into the exception string.
    re.compile(r"['\"]retryDelay['\"]\s*:\s*['\"](\d+(?:\.\d+)?)s['\"]"),
    # Human-readable form in the message body.
    re.compile(r"retry in (\d+(?:\.\d+)?)\s*s", re.IGNORECASE),
)


def parse_retry_delay(error: BaseException | str) -> float | None:
    """Return the delay Google asked us to wait, in seconds.

    Returns None when the error carries no retry hint.
    """
    message = str(error)
    for pattern in _RETRY_DELAY_PATTERNS:
        match = pattern.search(message)
        if match:
            try:
                return float(match.group(1))
            except ValueError:  # pragma: no cover - regex guarantees a number
                continue
    return None


def wait_from_retry_info(fallback):
    """A tenacity ``wait`` strategy that prefers the server's retry delay.

    Falls back to ``fallback`` (any tenacity wait strategy) when the error
    carries no hint, and adds jitter so concurrent workers do not all resume in
    the same instant.
    """

    def _wait(retry_state) -> float:
        outcome = retry_state.outcome
        if outcome is not None and outcome.failed:
            delay = parse_retry_delay(outcome.exception())
            if delay is not None:
                # A small margin avoids landing exactly on the boundary and
                # being rejected a second time.
                return min(delay + random.uniform(0.5, 2.0), MAX_HONOURED_DELAY_SECONDS)
        return fallback(retry_state)

    return _wait


def is_quota_error(error: BaseException | str) -> bool:
    """Whether this failure is a rate-limit / quota rejection."""
    message = str(error).lower()
    return "resource_exhausted" in message or "429" in message or "quota" in message
