"""User report history for recidivism tracking."""

from datetime import datetime

from sqlalchemy import DateTime, Integer, PrimaryKeyConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.enums import AbuseCategory
from app.models.types import enum_array_column


class UserReportHistory(Base):
    """Rolling history for a user, as reporter or as reported party.

    Feeds the severity agent: a first-time report and the fortieth upheld
    report about the same account should not score the same.
    """

    __tablename__ = "user_report_history"

    user_id: Mapped[str] = mapped_column(String(100), nullable=False)
    # "reporter" or "reported" — the same user id can hold both rows.
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    total_reports: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    upheld_reports: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    categories_seen: Mapped[list[AbuseCategory]] = mapped_column(
        enum_array_column(AbuseCategory, "abuse_category"),
        default=list,
        nullable=False,
    )
    last_report_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    risk_score: Mapped[float] = mapped_column(default=0.0, nullable=False)

    __table_args__ = (PrimaryKeyConstraint("user_id", "role"),)

    def __repr__(self) -> str:
        return (
            f"<UserReportHistory(user={self.user_id}, role={self.role}, "
            f"reports={self.total_reports})>"
        )
