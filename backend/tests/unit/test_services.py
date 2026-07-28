"""Unit tests for service layer — portfolio, goal, and auth services.

Uses fake repositories (no DB) to verify service-level business logic.
"""
from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest

from app.core.exceptions import (
    EmailAlreadyExistsError,
    InvalidCredentialsError,
    NotFoundError,
)
from app.domain.goals.entities import Goal, GoalPriority, GoalType
from app.domain.identity.entities import RiskProfile, User
from app.domain.portfolio.entities import Portfolio, Position
from app.services.auth_service import AuthService
from app.services.goal_service import GoalService
from app.services.portfolio_service import PortfolioService


def _now() -> datetime:
    return datetime.now(UTC)


# ══════════════════════════════════════════════════════════════════════════
# SHARED FAKE REPOS
# ══════════════════════════════════════════════════════════════════════════

def _user(user_id: uuid.UUID | None = None, email: str = "test@example.com") -> User:
    now = _now()
    return User(
        id=user_id or uuid.uuid4(),
        email=email,
        hashed_password="$2b$12$somehash",  # bcrypt-style fake
        full_name="Test User",
        risk_profile=RiskProfile.BALANCED,
        base_currency="USD",
        onboarding_complete=True,
        is_active=True,
        drift_alert_threshold="0.05",
        health_score_alert_threshold="5.0",
        sentiment_alert_threshold="-0.3",
        disclaimer_version_accepted=None,
        created_at=now,
        updated_at=now,
    )


def _portfolio(user_id: uuid.UUID | None = None) -> Portfolio:
    return Portfolio(
        id=uuid.uuid4(),
        user_id=user_id or uuid.uuid4(),
        name="Test Portfolio",
        description=None,
        base_currency="USD",
        is_active=True,
        created_at=_now(),
        updated_at=_now(),
    )


def _goal(portfolio_id: uuid.UUID) -> Goal:
    return Goal(
        id=uuid.uuid4(),
        portfolio_id=portfolio_id,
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


class FakeUserRepository:
    def __init__(self, user: User | None = None) -> None:
        self.user = user

    async def get_by_email(self, email: str) -> User | None:
        if self.user and self.user.email == email.lower():
            return self.user
        return None

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        if self.user and self.user.id == user_id:
            return self.user
        return None

    async def create(self, email, hashed_password, full_name, risk_profile, base_currency) -> User:
        from app.core.security import hash_password
        self.user = User(
            id=uuid.uuid4(),
            email=email.lower(),
            hashed_password=hashed_password,
            full_name=full_name,
            risk_profile=RiskProfile(risk_profile),
            base_currency=base_currency,
            onboarding_complete=False,
            is_active=True,
            drift_alert_threshold="0.05",
            health_score_alert_threshold="5.0",
            sentiment_alert_threshold="-0.3",
            disclaimer_version_accepted=None,
            created_at=_now(),
            updated_at=_now(),
        )
        return self.user


class FakeRefreshTokenRepository:
    def __init__(self) -> None:
        self.records: dict[str, dict] = {}

    async def create(self, user_id, jti, expires_at, user_agent) -> None:
        self.records[jti] = {
            "jti": jti, "user_id": user_id, "expires_at": expires_at,
            "revoked_at": None, "user_agent": user_agent,
        }

    async def get_by_jti(self, jti: str) -> dict | None:
        return self.records.get(jti)

    async def revoke(self, jti: str) -> None:
        if jti in self.records:
            self.records[jti]["revoked_at"] = _now()

    async def revoke_all_for_user(self, user_id: uuid.UUID) -> None:
        for rec in self.records.values():
            if rec["user_id"] == user_id:
                rec["revoked_at"] = _now()


class FakePortfolioRepository:
    def __init__(self, portfolio: Portfolio | None = None) -> None:
        self._portfolio = portfolio

    async def get_by_id(self, portfolio_id, user_id) -> Portfolio | None:
        if self._portfolio and self._portfolio.id == portfolio_id and self._portfolio.user_id == user_id:
            return self._portfolio
        return None

    async def list_for_user(self, user_id) -> list[Portfolio]:
        if self._portfolio and self._portfolio.user_id == user_id:
            return [self._portfolio]
        return []

    async def create(self, user_id, name, description, base_currency) -> Portfolio:
        self._portfolio = Portfolio(
            id=uuid.uuid4(), user_id=user_id, name=name, description=description,
            base_currency=base_currency, is_active=True, created_at=_now(), updated_at=_now(),
        )
        return self._portfolio

    async def update(self, portfolio_id, user_id, **kwargs) -> Portfolio:
        assert self._portfolio is not None
        return self._portfolio

    async def delete(self, portfolio_id, user_id) -> None:
        pass

    async def get_with_positions(self, portfolio_id, user_id) -> Portfolio | None:
        return await self.get_by_id(portfolio_id, user_id)


class FakePositionRepository:
    def __init__(self) -> None:
        self.positions: list[Position] = []

    async def list_for_portfolio(self, portfolio_id) -> list[Position]:
        return [p for p in self.positions if p.portfolio_id == portfolio_id]

    async def get_by_id(self, position_id, portfolio_id) -> Position | None:
        return next((p for p in self.positions if p.id == position_id), None)

    async def upsert(self, portfolio_id, asset_id, *, quantity=None, target_weight=None) -> Position:
        pos = Position(
            id=uuid.uuid4(), portfolio_id=portfolio_id, asset_id=asset_id,
            ticker="AAPL", quantity=quantity, target_weight=target_weight,
        )
        self.positions.append(pos)
        return pos

    async def delete(self, position_id, portfolio_id) -> None:
        self.positions = [p for p in self.positions if p.id != position_id]

    async def delete_all(self, portfolio_id) -> None:
        self.positions = [p for p in self.positions if p.portfolio_id != portfolio_id]


class FakeGoalRepository:
    def __init__(self, goal: Goal | None = None) -> None:
        self._goal = goal
        self.activated: uuid.UUID | None = None

    async def list_for_portfolio(self, portfolio_id) -> list[Goal]:
        if self._goal and self._goal.portfolio_id == portfolio_id:
            return [self._goal]
        return []

    async def get_by_id(self, goal_id, portfolio_id) -> Goal | None:
        if self._goal and self._goal.id == goal_id:
            return self._goal
        return None

    async def create(self, portfolio_id, goal_type, name, target_amount, target_date,
                     target_age, priority, monthly_contribution, risk_preference) -> Goal:
        self._goal = Goal(
            id=uuid.uuid4(), portfolio_id=portfolio_id, goal_type=GoalType(goal_type),
            name=name, target_amount=target_amount, target_date=target_date,
            target_age=target_age, priority=GoalPriority(priority),
            current_progress_amount=Decimal("0"), monthly_contribution=monthly_contribution,
            risk_preference=risk_preference, is_active=False,
            latest_goal_probability=None, created_at=_now(), updated_at=_now(),
        )
        return self._goal

    async def update(self, goal_id, portfolio_id, **kwargs) -> Goal:
        assert self._goal is not None
        return self._goal

    async def delete(self, goal_id, portfolio_id) -> None:
        self._goal = None

    async def set_active(self, goal_id, portfolio_id) -> None:
        self.activated = goal_id


# ══════════════════════════════════════════════════════════════════════════
# AUTH SERVICE TESTS
# ══════════════════════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_register_new_user() -> None:
    session = AsyncMock()
    users = FakeUserRepository()
    tokens = FakeRefreshTokenRepository()
    svc = AuthService(session=session, user_repo=users, token_repo=tokens)

    user, access, refresh = await svc.register(
        email="Alice@Example.com",
        password="Password123",  # noqa: S106
        full_name="Alice",
    )

    assert user.email == "alice@example.com"
    assert access
    assert refresh
    assert len(tokens.records) == 1
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_register_duplicate_email_raises() -> None:
    session = AsyncMock()
    svc = AuthService(
        session=session,
        user_repo=FakeUserRepository(user=_user()),
        token_repo=FakeRefreshTokenRepository(),
    )
    with pytest.raises(EmailAlreadyExistsError):
        await svc.register(
            email="test@example.com",
            password="Password123",  # noqa: S106
            full_name=None,
        )
    session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_login_wrong_password_raises() -> None:
    from app.core.security import hash_password
    now = _now()
    u = User(
        id=uuid.uuid4(),
        email="test@example.com",
        hashed_password=hash_password("Correct123"),
        full_name="Test",
        risk_profile=RiskProfile.BALANCED,
        base_currency="USD",
        onboarding_complete=True,
        is_active=True,
        drift_alert_threshold="0.05",
        health_score_alert_threshold="5.0",
        sentiment_alert_threshold="-0.3",
        disclaimer_version_accepted=None,
        created_at=now,
        updated_at=now,
    )
    session = AsyncMock()
    svc = AuthService(
        session=session,
        user_repo=FakeUserRepository(user=u),
        token_repo=FakeRefreshTokenRepository(),
    )
    with pytest.raises(InvalidCredentialsError):
        await svc.login("test@example.com", "WrongPass")
    session.rollback.assert_awaited_once()


# ══════════════════════════════════════════════════════════════════════════
# PORTFOLIO SERVICE TESTS
# ══════════════════════════════════════════════════════════════════════════

def _make_portfolio_service(portfolio: Portfolio | None = None, session=None):
    """Build a PortfolioService with fake repositories."""
    if session is None:
        session = AsyncMock()

    svc = PortfolioService(session=session)
    svc._portfolio_repo = FakePortfolioRepository(portfolio)
    svc._position_repo = FakePositionRepository()
    svc._asset_repo = AsyncMock()
    svc._asset_repo.get_by_id.return_value = AsyncMock(id=uuid.uuid4(), ticker="AAPL")
    return svc, session


@pytest.mark.asyncio
async def test_portfolio_create_commits() -> None:
    svc, session = _make_portfolio_service()
    user_id = uuid.uuid4()

    portfolio = await svc.create(
        user_id=user_id,
        name="Tech Focus",
        base_currency="USD",
    )

    assert portfolio.name == "Tech Focus"
    assert portfolio.user_id == user_id
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_portfolio_get_raises_if_not_found() -> None:
    svc, _ = _make_portfolio_service(portfolio=None)
    with pytest.raises(NotFoundError):
        await svc.get(uuid.uuid4(), uuid.uuid4())


@pytest.mark.asyncio
async def test_portfolio_get_raises_if_wrong_user() -> None:
    user_id = uuid.uuid4()
    portfolio = _portfolio(user_id=user_id)
    svc, _ = _make_portfolio_service(portfolio=portfolio)

    wrong_user = uuid.uuid4()
    with pytest.raises(NotFoundError):
        await svc.get(portfolio.id, wrong_user)


@pytest.mark.asyncio
async def test_portfolio_list_for_user() -> None:
    user_id = uuid.uuid4()
    portfolio = _portfolio(user_id=user_id)
    svc, _ = _make_portfolio_service(portfolio=portfolio)

    results = await svc.list_for_user(user_id)
    assert len(results) == 1
    assert results[0].id == portfolio.id


@pytest.mark.asyncio
async def test_portfolio_delete_commits() -> None:
    user_id = uuid.uuid4()
    portfolio = _portfolio(user_id=user_id)
    svc, session = _make_portfolio_service(portfolio=portfolio)

    await svc.delete(portfolio.id, user_id)
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_upsert_position_validates_weight_range() -> None:
    user_id = uuid.uuid4()
    portfolio = _portfolio(user_id=user_id)
    svc, _ = _make_portfolio_service(portfolio=portfolio)

    from app.core.exceptions import WealthPlatformError
    with pytest.raises(WealthPlatformError):
        await svc.upsert_position(
            portfolio_id=portfolio.id,
            user_id=user_id,
            asset_id=uuid.uuid4(),
            target_weight=Decimal("1.5"),  # > 1.0 — invalid
        )


# ══════════════════════════════════════════════════════════════════════════
# GOAL SERVICE TESTS
# ══════════════════════════════════════════════════════════════════════════

def _make_goal_service(portfolio: Portfolio | None = None, goal: Goal | None = None, session=None):
    if session is None:
        session = AsyncMock()
    user_id = portfolio.user_id if portfolio else uuid.uuid4()
    p = portfolio or _portfolio(user_id=user_id)

    svc = GoalService(session=session)
    svc._repo = FakeGoalRepository(goal)
    svc._portfolio_repo = FakePortfolioRepository(p)
    return svc, p, session


@pytest.mark.asyncio
async def test_goal_create_commits() -> None:
    svc, portfolio, session = _make_goal_service()

    goal = await svc.create(
        portfolio_id=portfolio.id,
        user_id=portfolio.user_id,
        goal_type="retirement",
        name="Retire at 60",
        target_amount=Decimal("1000000"),
        priority="high",
        monthly_contribution=Decimal("3000"),
    )

    assert goal.name == "Retire at 60"
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_goal_list_enforces_portfolio_ownership() -> None:
    portfolio = _portfolio()
    svc, p, _ = _make_goal_service(portfolio=portfolio)

    wrong_user = uuid.uuid4()
    with pytest.raises(NotFoundError):
        await svc.list(portfolio.id, wrong_user)


@pytest.mark.asyncio
async def test_goal_set_active_commits() -> None:
    portfolio = _portfolio()
    goal = _goal(portfolio_id=portfolio.id)
    svc, p, session = _make_goal_service(portfolio=portfolio, goal=goal)

    result = await svc.set_active(goal.id, portfolio.id, portfolio.user_id)
    assert result is not None
    assert svc._repo.activated == goal.id
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_goal_delete_raises_for_wrong_portfolio() -> None:
    portfolio = _portfolio()
    goal = _goal(portfolio_id=portfolio.id)
    svc, p, _ = _make_goal_service(portfolio=portfolio, goal=goal)

    with pytest.raises(NotFoundError):
        await svc.delete(goal.id, uuid.uuid4(), portfolio.user_id)  # wrong portfolio_id
