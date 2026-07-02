"""Sentiment domain ORM models."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, Text, func, text
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.database.models.base import Base
from app.infrastructure.database.models.assets import AssetORM
from app.infrastructure.database.models.optimization import OptimizationRunORM


class NewsArticleORM(Base):
    __tablename__ = "news_articles"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("assets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    external_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    headline: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    sentiment: Mapped["NewsArticleSentimentORM | None"] = relationship(
        "NewsArticleSentimentORM", back_populates="article", uselist=False, lazy="raise"
    )


class NewsArticleSentimentORM(Base):
    __tablename__ = "news_article_sentiments"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    article_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("news_articles.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    compound_score: Mapped[str] = mapped_column(String(8), nullable=False)
    positive_score: Mapped[str] = mapped_column(String(8), nullable=False)
    negative_score: Mapped[str] = mapped_column(String(8), nullable=False)
    neutral_score: Mapped[str] = mapped_column(String(8), nullable=False)
    label: Mapped[str] = mapped_column(String(10), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    article: Mapped[NewsArticleORM] = relationship("NewsArticleORM", back_populates="sentiment", lazy="raise")


class AssetSentimentScoreORM(Base):
    __tablename__ = "asset_sentiment_scores"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    optimization_run_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("optimization_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("assets.id", ondelete="RESTRICT"), nullable=False
    )
    lookback_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default="7")
    article_count: Mapped[int] = mapped_column(Integer, nullable=False)
    avg_compound_score: Mapped[str] = mapped_column(String(8), nullable=False)
    label: Mapped[str] = mapped_column(String(10), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    asset: Mapped[AssetORM] = relationship("AssetORM", back_populates="sentiment_scores", lazy="raise")


class PortfolioSentimentSnapshotORM(Base):
    __tablename__ = "portfolio_sentiment_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    optimization_run_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("optimization_runs.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    weighted_avg_score: Mapped[str] = mapped_column(String(8), nullable=False)
    coverage_ratio: Mapped[str] = mapped_column(String(8), nullable=False)
    portfolio_label: Mapped[str] = mapped_column(String(10), nullable=False)
    data_available: Mapped[bool] = mapped_column(nullable=False, server_default="true")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    optimization_run: Mapped[OptimizationRunORM] = relationship(
        "OptimizationRunORM", back_populates="sentiment_snapshot", lazy="raise"
    )
