"""User report history for recidivism tracking."""

from typing import List, Optional
from datetime import datetime

from sqlalchemy import DateTime, DECIMAL, Integer, PrimaryKeyConstraint, String
from sqlalchemy.dialects.postgresql import ARRAY, ENUM
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.enums import AbuseCategory


class UserReportHistory(Base):
    """History of reports for a user (as reporter or reported)."""
    
    __tablename__ = "user_report_history"
    
    user_id: Mapped[str] = mapped_column(String(100), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    total_reports: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    upheld_reports: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    categories_seen: Mapped[List[AbuseCategory]] = mapped_column(
        ARRAY(ENUM(AbuseCategory, name="abuse_category", create_type=False)),
        default=list,
        nullable=False,
    )
    last_report_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    risk_score: Mapped[float] = mapped_column(
        DECIMAL(4, 3),
        default=0.0,
        nullable=False,
    )
    
    # Composite primary key
    __table_args__ = (
        PrimaryKeyConstraint("user_id", "role"),
    )
    
    def __repr__(self) -> str:
        return f"<UserReportHistory(user={self.user_id}, role={self.role}, reports={self.total_reports})>"
