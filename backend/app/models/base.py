"""Base SQLAlchemy model configuration."""

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import DateTime, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.models.types import uuid_column


def utcnow() -> datetime:
    """Timezone-aware UTC timestamp.

    ``datetime.utcnow()`` returns a *naive* datetime, which SQLAlchemy then
    writes into ``TIMESTAMP WITH TIME ZONE`` columns as if it were local time.
    Every timestamp written by the old code was therefore off by the server's
    UTC offset, which also skewed the "reports today" dashboard counter.
    """
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""

    type_annotation_map = {
        str: String,
        datetime: DateTime(timezone=True),
    }


class TimestampMixin:
    """Mixin adding created_at / updated_at timestamps."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
        nullable=False,
    )


class UUIDMixin:
    """Mixin adding a UUID primary key."""

    id: Mapped[str] = mapped_column(
        uuid_column(),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
