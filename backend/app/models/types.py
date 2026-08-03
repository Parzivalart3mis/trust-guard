"""Portable column types.

Production runs on PostgreSQL + pgvector. The test suite runs on SQLite so it
needs no external services, which means the Postgres-only types (``ENUM``,
``ARRAY``, ``vector``) have to degrade gracefully. Each helper below emits the
native Postgres type on Postgres and a portable equivalent everywhere else, so
the DDL in ``alembic/versions/`` stays byte-for-byte what production gets.
"""

from __future__ import annotations

from enum import Enum as PyEnum
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


def enum_column(enum_cls: type[PyEnum], name: str) -> sa.types.TypeEngine:
    """A Postgres ENUM that becomes a checked VARCHAR on other dialects.

    ``values_callable`` is essential: without it SQLAlchemy persists the enum
    *member name* (``P0_CRITICAL``) while the migration created the type with
    the *value* (``P0_critical``), and every insert fails.
    """
    return sa.Enum(
        enum_cls,
        name=name,
        values_callable=lambda obj: [e.value for e in obj],
        native_enum=True,
        create_constraint=False,
        # The types are created by migration 001; never emit CREATE TYPE.
        create_type=False,
    ).with_variant(
        sa.Enum(
            enum_cls,
            name=name,
            values_callable=lambda obj: [e.value for e in obj],
            native_enum=False,
            create_constraint=False,
        ),
        "sqlite",
    )


def json_column() -> sa.types.TypeEngine:
    """JSON that works on both Postgres and SQLite."""
    return postgresql.JSON(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite")


def vector_column(dimensions: int) -> sa.types.TypeEngine:
    """pgvector ``vector(n)`` on Postgres, JSON list elsewhere.

    Similarity search is a Postgres-only code path; on SQLite the column exists
    only so the ORM mapping and the seeding logic stay exercisable in tests.
    """
    from pgvector.sqlalchemy import Vector

    return Vector(dimensions).with_variant(sa.JSON(), "sqlite")


def enum_array_column(enum_cls: type[PyEnum], name: str) -> sa.types.TypeEngine:
    """Postgres ``ENUM[]``, JSON array elsewhere."""
    return postgresql.ARRAY(
        postgresql.ENUM(
            enum_cls,
            name=name,
            create_type=False,
            values_callable=lambda obj: [e.value for e in obj],
        )
    ).with_variant(sa.JSON(), "sqlite")


def uuid_column() -> Any:
    """UUID stored as text so the same value round-trips on either backend."""
    return postgresql.UUID(as_uuid=False).with_variant(sa.String(36), "sqlite")
