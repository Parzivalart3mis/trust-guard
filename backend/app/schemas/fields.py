"""Shared schema field types."""

from datetime import UTC, datetime
from typing import Annotated

from pydantic import BeforeValidator


def _ensure_utc(value: object) -> object:
    """Stamp UTC onto a naive datetime.

    Timestamps are written as timezone-aware UTC, but SQLite (and any driver
    without native timezone support) hands them back naive. Serialised without
    an offset, the browser then reads them as *local* time — which rendered
    every report as having been submitted several hours in the future.
    """
    if isinstance(value, datetime) and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


#: A datetime that is always timezone-aware on the wire.
UTCDateTime = Annotated[datetime, BeforeValidator(_ensure_utc)]
