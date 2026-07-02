"""Market data ORM model: price_history (range-partitioned by month)."""
from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import BigInteger, Date, DateTime, ForeignKey, Numeric, String, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.database.models.base import Base
from app.infrastructure.database.models.assets import AssetORM


class PriceHistoryORM(Base):
    """Daily OHLCV price history.

    This table is RANGE partitioned by `date` in PostgreSQL (monthly partitions).
    The partition creation is managed by scripts/create_partition.py.
    Do NOT add a standard primary key — the composite (asset_id, date) is the
    logical primary key, but PostgreSQL partitioned tables require the partition
    key to be part of any unique constraint.
    """

    __tablename__ = "price_history"
    __table_args__ = (
        UniqueConstraint("asset_id", "date", name="uq_price_history_asset_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("assets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    date: Mapped[date] = mapped_column(Date, nullable=False)
    open: Mapped[str] = mapped_column(Numeric(14, 4).with_variant(String, "sqlite"), nullable=False)
    high: Mapped[str] = mapped_column(Numeric(14, 4).with_variant(String, "sqlite"), nullable=False)
    low: Mapped[str] = mapped_column(Numeric(14, 4).with_variant(String, "sqlite"), nullable=False)
    close: Mapped[str] = mapped_column(Numeric(14, 4).with_variant(String, "sqlite"), nullable=False)
    adj_close: Mapped[str] = mapped_column(Numeric(14, 4).with_variant(String, "sqlite"), nullable=False)
    volume: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    asset: Mapped[AssetORM] = relationship("AssetORM", back_populates="price_history", lazy="raise")
