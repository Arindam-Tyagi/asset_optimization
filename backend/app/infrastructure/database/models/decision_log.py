"""Decision Engine ORM model: decision_log_entries."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Numeric, String, Text, func, text
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.database.models.base import Base
from app.infrastructure.database.models.optimization import OptimizationRunORM


class DecisionLogEntryORM(Base):
    __tablename__ = "decision_log_entries"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    optimization_run_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("optimization_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    iteration: Mapped[int] = mapped_column(nullable=False, server_default="1")
    rule_name: Mapped[str] = mapped_column(String(50), nullable=False)
    triggered: Mapped[bool] = mapped_column(Boolean, nullable=False)
    action_taken: Mapped[str | None] = mapped_column(Text, nullable=True)
    sharpe_before: Mapped[str | None] = mapped_column(Numeric(10, 6).with_variant(String, "sqlite"), nullable=True)
    sharpe_after: Mapped[str | None] = mapped_column(Numeric(10, 6).with_variant(String, "sqlite"), nullable=True)
    weight_changes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    optimization_run: Mapped[OptimizationRunORM] = relationship(
        "OptimizationRunORM", back_populates="decision_log_entries", lazy="raise"
    )
