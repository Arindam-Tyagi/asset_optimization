"""Forecasting ORM models: forecast_results, forecast_points."""
from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, Numeric, String, func, text
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.database.models.base import Base
from app.infrastructure.database.models.assets import AssetORM
from app.infrastructure.database.models.optimization import OptimizationRunORM


class ForecastResultORM(Base):
    __tablename__ = "forecast_results"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    optimization_run_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("optimization_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("assets.id", ondelete="RESTRICT"), nullable=False
    )
    arima_order_p: Mapped[int] = mapped_column(Integer, nullable=False)
    arima_order_d: Mapped[int] = mapped_column(Integer, nullable=False)
    arima_order_q: Mapped[int] = mapped_column(Integer, nullable=False)
    is_stationary: Mapped[bool] = mapped_column(nullable=False)
    adf_pvalue: Mapped[str] = mapped_column(String(10), nullable=False)
    aic: Mapped[str] = mapped_column(String(12), nullable=False)
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default="90")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    optimization_run: Mapped[OptimizationRunORM] = relationship(
        "OptimizationRunORM", back_populates="forecast_results", lazy="raise"
    )
    asset: Mapped[AssetORM] = relationship("AssetORM", back_populates="forecast_results", lazy="raise")
    points: Mapped[list["ForecastPointORM"]] = relationship(
        "ForecastPointORM", back_populates="forecast_result", cascade="all, delete-orphan", lazy="raise"
    )


class ForecastPointORM(Base):
    __tablename__ = "forecast_points"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    forecast_result_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("forecast_results.id", ondelete="CASCADE"), nullable=False, index=True
    )
    forecast_date: Mapped[date] = mapped_column(Date, nullable=False)
    predicted_price: Mapped[str] = mapped_column(String(14), nullable=False)
    lower_80: Mapped[str] = mapped_column(String(14), nullable=False)
    upper_80: Mapped[str] = mapped_column(String(14), nullable=False)
    lower_95: Mapped[str] = mapped_column(String(14), nullable=False)
    upper_95: Mapped[str] = mapped_column(String(14), nullable=False)

    forecast_result: Mapped[ForecastResultORM] = relationship(
        "ForecastResultORM", back_populates="points", lazy="raise"
    )
