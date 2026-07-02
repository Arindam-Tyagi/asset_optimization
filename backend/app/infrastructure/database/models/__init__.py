"""ORM model registry — import all models here so Alembic autogenerate sees them."""
from app.infrastructure.database.models.base import Base, TimestampMixin
from app.infrastructure.database.models.identity import UserORM, RefreshTokenORM, DisclaimerAcceptanceORM
from app.infrastructure.database.models.assets import AssetORM, AssetMetadataORM
from app.infrastructure.database.models.market_data import PriceHistoryORM
from app.infrastructure.database.models.portfolio import PortfolioORM, PositionORM, PortfolioSnapshotORM
from app.infrastructure.database.models.goals import GoalORM
from app.infrastructure.database.models.optimization import (
    ConstraintSetORM,
    OptimizationRunORM,
    InvestorViewORM,
    OptimizationResultORM,
)
from app.infrastructure.database.models.decision_log import DecisionLogEntryORM
from app.infrastructure.database.models.risk import RiskAnalyticsResultORM, StressTestResultORM
from app.infrastructure.database.models.monte_carlo import MonteCarloResultORM
from app.infrastructure.database.models.health_score import HealthScoreSnapshotORM
from app.infrastructure.database.models.forecasting import ForecastResultORM, ForecastPointORM
from app.infrastructure.database.models.sentiment import (
    NewsArticleORM,
    NewsArticleSentimentORM,
    AssetSentimentScoreORM,
    PortfolioSentimentSnapshotORM,
)
from app.infrastructure.database.models.advisor import ConversationORM, MessageORM, AIToolCallORM
from app.infrastructure.database.models.operations import ReportORM, NotificationORM, TaskRecordORM

__all__ = [
    "Base",
    "TimestampMixin",
    # Identity
    "UserORM", "RefreshTokenORM", "DisclaimerAcceptanceORM",
    # Assets
    "AssetORM", "AssetMetadataORM",
    # Market Data
    "PriceHistoryORM",
    # Portfolio
    "PortfolioORM", "PositionORM", "PortfolioSnapshotORM",
    # Goals
    "GoalORM",
    # Optimization
    "ConstraintSetORM", "OptimizationRunORM", "InvestorViewORM", "OptimizationResultORM",
    # Decision Engine
    "DecisionLogEntryORM",
    # Risk
    "RiskAnalyticsResultORM", "StressTestResultORM",
    # Monte Carlo
    "MonteCarloResultORM",
    # Health Score
    "HealthScoreSnapshotORM",
    # Forecasting
    "ForecastResultORM", "ForecastPointORM",
    # Sentiment
    "NewsArticleORM", "NewsArticleSentimentORM", "AssetSentimentScoreORM", "PortfolioSentimentSnapshotORM",
    # Advisor
    "ConversationORM", "MessageORM", "AIToolCallORM",
    # Operations
    "ReportORM", "NotificationORM", "TaskRecordORM",
]
