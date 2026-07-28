"""V1 concrete ViewProvider — reads user-entered views from the database.

This is the only ViewProvider implementation in V1. Future providers
(news sentiment, analyst consensus, forecast models) are drop-in
replacements that implement the same ViewProvider protocol.

ViewProvider protocol is defined in app.domain.optimizer.entities.
"""
from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.optimizer.entities import InvestorView, ViewType
from app.infrastructure.database.models.optimization import InvestorViewORM


class UserViewProvider:
    """Reads Black-Litterman views that the user entered through the UI.

    This is a concrete implementation of the ViewProvider protocol.
    It is injected into BlackLittermanEngine at construction time.
    BlackLittermanEngine knows only the ViewProvider protocol — not this class.
    """

    def __init__(self, session: AsyncSession, optimization_run_id: uuid.UUID) -> None:
        """
        Args:
            session: async SQLAlchemy session.
            optimization_run_id: the optimization run whose views to load.
                Views are stored per-run, not per-portfolio, to allow
                different views for each optimization without overwriting history.
        """
        self._session = session
        self._run_id = optimization_run_id

    async def get_views(self, portfolio_id: uuid.UUID, user_id: uuid.UUID) -> list[InvestorView]:
        """Fetch all investor views for this optimization run from the database.

        Tenant isolation: investor_views are scoped to optimization_run_id,
        which is itself scoped to portfolio_id which is scoped to user_id.
        No additional user_id filter needed at this level.
        """
        result = await self._session.execute(
            select(InvestorViewORM).where(
                InvestorViewORM.optimization_run_id == self._run_id
            )
        )
        rows = result.scalars().all()

        views: list[InvestorView] = []
        for row in rows:
            views.append(
                InvestorView(
                    asset_id=row.asset_id,
                    view_type=ViewType(row.view_type),
                    expected_return=Decimal(row.expected_return),
                    confidence_level=Decimal(row.confidence_level),
                    reference_asset_id=row.reference_asset_id,
                )
            )
        return views
