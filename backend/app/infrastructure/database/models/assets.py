"""Assets domain ORM models: assets, asset_metadata."""
from __future__ import annotations

import uuid

from sqlalchemy import Boolean, ForeignKey, Numeric, String, Text, text
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.database.models.base import Base, TimestampMixin


class AssetORM(Base, TimestampMixin):
    __tablename__ = "assets"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    ticker: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    exchange: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    asset_class: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    sector: Mapped[str | None] = mapped_column(String(100), nullable=True)
    industry: Mapped[str | None] = mapped_column(String(100), nullable=True)
    country: Mapped[str] = mapped_column(String(2), nullable=False, server_default="US")
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="USD")
    isin: Mapped[str | None] = mapped_column(String(12), nullable=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")

    metadata_: Mapped["AssetMetadataORM | None"] = relationship(
        "AssetMetadataORM", back_populates="asset", uselist=False, lazy="raise"
    )
    positions: Mapped[list["PositionORM"]] = relationship(  # type: ignore[name-defined]
        "PositionORM", back_populates="asset", lazy="raise"
    )
    price_history: Mapped[list["PriceHistoryORM"]] = relationship(  # type: ignore[name-defined]
        "PriceHistoryORM", back_populates="asset", lazy="raise"
    )
    sentiment_scores: Mapped[list["AssetSentimentScoreORM"]] = relationship(  # type: ignore[name-defined]
        "AssetSentimentScoreORM", back_populates="asset", lazy="raise"
    )
    forecast_results: Mapped[list["ForecastResultORM"]] = relationship(  # type: ignore[name-defined]
        "ForecastResultORM", back_populates="asset", lazy="raise"
    )


class AssetMetadataORM(Base, TimestampMixin):
    __tablename__ = "asset_metadata"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("assets.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    expense_ratio: Mapped[str | None] = mapped_column(Numeric(6, 4).with_variant(String, "sqlite"), nullable=True)
    aum: Mapped[str | None] = mapped_column(Numeric(18, 2).with_variant(String, "sqlite"), nullable=True)
    inception_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    benchmark_index: Mapped[str | None] = mapped_column(String(100), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    asset: Mapped[AssetORM] = relationship("AssetORM", back_populates="metadata_", lazy="raise")
