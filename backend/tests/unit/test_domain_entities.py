"""Unit tests for domain entities — Phase 1 and Phase 2.

Tests cover pure business logic with no DB or network dependencies.
"""
from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from app.domain.assets.entities import Asset, AssetClass
from app.domain.identity.entities import RiskProfile, User
from app.domain.portfolio.entities import Portfolio, Position
from app.domain.goals.entities import Goal, GoalType, GoalPriority
from app.domain.constraints.entities import ConstraintSet


# ══════════════════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════════════════

def _now() -> datetime:
    return datetime.now(UTC)


def _user(**kwargs) -> User:
    defaults = dict(
        id=uuid.uuid4(),
        email="test@example.com",
        hashed_password="hashed",
        full_name="Test User",
        risk_profile=RiskProfile.BALANCED,
        base_currency="USD",
        onboarding_complete=True,
        is_active=True,
        drift_alert_threshold="0.05",
        health_score_alert_threshold="5.0",
        sentiment_alert_threshold="-0.3",
        disclaimer_version_accepted=None,
        created_at=_now(),
        updated_at=_now(),
    )
    defaults.update(kwargs)
    return User(**defaults)


def _asset(**kwargs) -> Asset:
    defaults = dict(
        id=uuid.uuid4(),
        ticker="AAPL",
        name="Apple Inc.",
        exchange="NASDAQ",
        asset_class=AssetClass.STOCK,
        sector="Technology",
        industry="Consumer Electronics",
        country="US",
        currency="USD",
        isin=None,
        is_active=True,
    )
    defaults.update(kwargs)
    return Asset(**defaults)


def _portfolio(user_id: uuid.UUID | None = None, **kwargs) -> Portfolio:
    defaults = dict(
        id=uuid.uuid4(),
        user_id=user_id or uuid.uuid4(),
        name="My Portfolio",
        description=None,
        base_currency="USD",
        is_active=True,
        created_at=_now(),
        updated_at=_now(),
    )
    defaults.update(kwargs)
    return Portfolio(**defaults)


def _position(portfolio_id: uuid.UUID | None = None, **kwargs) -> Position:
    defaults = dict(
        id=uuid.uuid4(),
        portfolio_id=portfolio_id or uuid.uuid4(),
        asset_id=uuid.uuid4(),
        ticker="AAPL",
        quantity=Decimal("10"),
        target_weight=Decimal("0.25"),
    )
    defaults.update(kwargs)
    return Position(**defaults)


def _goal(portfolio_id: uuid.UUID | None = None, **kwargs) -> Goal:
    defaults = dict(
        id=uuid.uuid4(),
        portfolio_id=portfolio_id or uuid.uuid4(),
        goal_type=GoalType.RETIREMENT,
        name="Retire at 60",
        target_amount=Decimal("1000000"),
        target_date=None,
        target_age=60,
        priority=GoalPriority.HIGH,
        current_progress_amount=Decimal("250000"),
        monthly_contribution=Decimal("3000"),
        risk_preference="balanced",
        is_active=True,
        latest_goal_probability=Decimal("0.72"),
        created_at=_now(),
        updated_at=_now(),
    )
    defaults.update(kwargs)
    return Goal(**defaults)


def _constraint_set(**kwargs) -> ConstraintSet:
    defaults = dict(
        id=uuid.uuid4(),
        portfolio_id=uuid.uuid4(),
        name="Default Constraints",
        risk_profile="balanced",
        max_single_asset_weight=Decimal("0.30"),
        min_single_asset_weight=Decimal("0.01"),
        max_portfolio_volatility=Decimal("0.15"),
        min_expected_return=None,
        max_cvar_95=None,
        sector_limits=None,
        excluded_asset_ids=None,
        esg_filter_enabled=False,
        created_at=_now(),
        updated_at=_now(),
    )
    defaults.update(kwargs)
    return ConstraintSet(**defaults)


# ══════════════════════════════════════════════════════════════════════════
# USER ENTITY TESTS
# ══════════════════════════════════════════════════════════════════════════

class TestUserEntity:

    def test_has_accepted_disclaimer_true(self) -> None:
        user = _user(disclaimer_version_accepted="1.0")
        assert user.has_accepted_disclaimer("1.0") is True

    def test_has_accepted_disclaimer_false_when_none(self) -> None:
        user = _user(disclaimer_version_accepted=None)
        assert user.has_accepted_disclaimer("1.0") is False

    def test_has_accepted_disclaimer_false_for_old_version(self) -> None:
        user = _user(disclaimer_version_accepted="1.0")
        assert user.has_accepted_disclaimer("2.0") is False

    def test_is_active_defaults_true(self) -> None:
        user = _user()
        assert user.is_active is True

    def test_risk_profile_enum_values(self) -> None:
        for rp in ["conservative", "balanced", "aggressive", "very_aggressive"]:
            RiskProfile(rp)  # Should not raise


# ══════════════════════════════════════════════════════════════════════════
# ASSET ENTITY TESTS
# ══════════════════════════════════════════════════════════════════════════

class TestAssetEntity:

    def test_asset_class_enum(self) -> None:
        assert AssetClass("stock") == AssetClass.STOCK
        assert AssetClass("etf") == AssetClass.ETF

    def test_asset_defaults_active(self) -> None:
        asset = _asset()
        assert asset.is_active is True

    def test_asset_is_frozen(self) -> None:
        asset = _asset()
        with pytest.raises((AttributeError, TypeError)):
            asset.ticker = "GOOG"  # type: ignore[misc]


# ══════════════════════════════════════════════════════════════════════════
# PORTFOLIO ENTITY TESTS
# ══════════════════════════════════════════════════════════════════════════

class TestPortfolioEntity:

    def test_total_weight_with_positions(self) -> None:
        pid = uuid.uuid4()
        p = _portfolio()
        p.positions = [
            _position(portfolio_id=pid, target_weight=Decimal("0.40")),
            _position(portfolio_id=pid, target_weight=Decimal("0.35")),
            _position(portfolio_id=pid, target_weight=Decimal("0.25")),
        ]
        assert p.total_weight == Decimal("1.00")

    def test_total_weight_empty_portfolio(self) -> None:
        p = _portfolio()
        assert p.total_weight == Decimal("0")

    def test_total_weight_ignores_null_weights(self) -> None:
        pid = uuid.uuid4()
        p = _portfolio()
        p.positions = [
            _position(portfolio_id=pid, target_weight=Decimal("0.50")),
            _position(portfolio_id=pid, target_weight=None),
        ]
        assert p.total_weight == Decimal("0.50")

    def test_weight_drift_calculation(self) -> None:
        asset_id = uuid.uuid4()
        pid = uuid.uuid4()
        p = _portfolio()
        p.positions = [_position(portfolio_id=pid, asset_id=asset_id, target_weight=Decimal("0.30"))]
        drift = p.weight_drift(asset_id, Decimal("0.25"))
        assert drift == Decimal("0.05")

    def test_weight_drift_zero_for_unknown_asset(self) -> None:
        p = _portfolio()
        p.positions = []
        assert p.weight_drift(uuid.uuid4(), Decimal("0.10")) == Decimal("0")


# ══════════════════════════════════════════════════════════════════════════
# POSITION ENTITY TESTS
# ══════════════════════════════════════════════════════════════════════════

class TestPositionEntity:

    def test_current_value_with_quantity_and_price(self) -> None:
        pos = _position(quantity=Decimal("10"), current_price=Decimal("150.00"))
        assert pos.current_value == Decimal("1500.00")

    def test_current_value_none_when_no_price(self) -> None:
        pos = _position(quantity=Decimal("10"), current_price=None)
        assert pos.current_value is None

    def test_current_value_none_when_no_quantity(self) -> None:
        pos = _position(quantity=None, current_price=Decimal("150.00"))
        assert pos.current_value is None


# ══════════════════════════════════════════════════════════════════════════
# GOAL ENTITY TESTS
# ══════════════════════════════════════════════════════════════════════════

class TestGoalEntity:

    def test_progress_pct_calculation(self) -> None:
        goal = _goal(
            target_amount=Decimal("1000000"),
            current_progress_amount=Decimal("250000"),
        )
        assert goal.progress_pct == Decimal("25.00")

    def test_remaining_amount(self) -> None:
        goal = _goal(
            target_amount=Decimal("1000000"),
            current_progress_amount=Decimal("250000"),
        )
        assert goal.remaining_amount == Decimal("750000")

    def test_remaining_amount_zero_when_complete(self) -> None:
        goal = _goal(
            target_amount=Decimal("100000"),
            current_progress_amount=Decimal("120000"),  # over-funded
        )
        assert goal.remaining_amount == Decimal("0")

    def test_progress_pct_zero_when_zero_target(self) -> None:
        goal = _goal(target_amount=Decimal("0"), current_progress_amount=Decimal("0"))
        assert goal.progress_pct == Decimal("0")

    def test_goal_type_enum_coverage(self) -> None:
        for gt in ["retirement", "education", "house", "emergency_fund",
                   "travel", "wedding", "wealth_building", "other"]:
            GoalType(gt)  # Should not raise


# ══════════════════════════════════════════════════════════════════════════
# CONSTRAINT ENTITY TESTS
# ══════════════════════════════════════════════════════════════════════════

class TestConstraintSetEntity:

    def test_valid_constraint_set_returns_no_errors(self) -> None:
        cs = _constraint_set()
        assert cs.validate_internal_consistency() == []

    def test_min_greater_than_max_weight_is_conflict(self) -> None:
        cs = _constraint_set(
            min_single_asset_weight=Decimal("0.40"),
            max_single_asset_weight=Decimal("0.30"),
        )
        errors = cs.validate_internal_consistency()
        assert len(errors) == 1
        assert "min_single_asset_weight" in errors[0]

    def test_zero_volatility_is_conflict(self) -> None:
        cs = _constraint_set(max_portfolio_volatility=Decimal("0"))
        errors = cs.validate_internal_consistency()
        assert any("volatility" in e for e in errors)

    def test_sector_limits_sum_below_one_is_conflict(self) -> None:
        cs = _constraint_set(sector_limits={"Technology": "0.30", "Finance": "0.20"})
        errors = cs.validate_internal_consistency()
        assert any("sector" in e.lower() for e in errors)

    def test_sector_limits_sum_at_one_is_valid(self) -> None:
        cs = _constraint_set(
            sector_limits={"Technology": "0.50", "Finance": "0.30", "Healthcare": "0.20"}
        )
        errors = cs.validate_internal_consistency()
        # No sector error (sum = 1.0)
        assert not any("sector" in e.lower() for e in errors)

    def test_min_return_percentage_raises_error(self) -> None:
        cs = _constraint_set(min_expected_return=Decimal("8"))  # 800% — likely intended as 8%
        errors = cs.validate_internal_consistency()
        assert any("fraction" in e for e in errors)
