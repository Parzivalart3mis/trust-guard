"""Align the database with the ORM models.

Three drifts existed between migration 002 and the SQLAlchemy models:

1. ``triage_results`` inherits ``TimestampMixin`` (created_at + updated_at) but
   the table was created with ``created_at`` only. Every INSERT of a triage
   result failed with "column updated_at does not exist".
2. Reviewer notes were accepted by the API (``ReportUpdate.reviewer_notes``)
   and then silently dropped — there was nowhere to store them.
3. Confidence/grounding scores were ``NUMERIC(4,3)``, which round-trips as
   ``Decimal`` and truncates below 0.001. ``double precision`` matches the
   float-typed schemas the API actually returns.

Revision ID: 003
Revises: 002
Create Date: 2026-08-01 00:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_FLOAT_COLUMNS = [
    ("triage_results", "category_confidence", False),
    ("triage_results", "severity_confidence", False),
    ("triage_results", "action_confidence", False),
    ("triage_results", "grounding_score", True),
    ("user_report_history", "risk_score", False),
]


def upgrade() -> None:
    # 1. Missing updated_at on triage_results.
    op.add_column(
        "triage_results",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("NOW()"),
            nullable=False,
        ),
    )

    # 2. Reviewer notes on reports.
    op.add_column("reports", sa.Column("reviewer_notes", sa.Text(), nullable=True))

    # 3. NUMERIC(4,3) -> double precision.
    for table, column, nullable in _FLOAT_COLUMNS:
        op.alter_column(
            table,
            column,
            type_=sa.Float(precision=53),
            existing_type=sa.DECIMAL(precision=4, scale=3),
            existing_nullable=nullable,
            postgresql_using=f"{column}::double precision",
        )

    # Priority-ordered queues are the main reviewer workflow; without this the
    # "highest priority first" listing does a full scan of triage_results.
    op.create_index(
        "idx_triage_priority", "triage_results", ["priority_score"], unique=False
    )


def downgrade() -> None:
    op.drop_index("idx_triage_priority", table_name="triage_results")

    for table, column, nullable in _FLOAT_COLUMNS:
        op.alter_column(
            table,
            column,
            type_=sa.DECIMAL(precision=4, scale=3),
            existing_type=sa.Float(precision=53),
            existing_nullable=nullable,
            postgresql_using=f"{column}::numeric(4,3)",
        )

    op.drop_column("reports", "reviewer_notes")
    op.drop_column("triage_results", "updated_at")
