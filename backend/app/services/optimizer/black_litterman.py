"""Black-Litterman return estimation engine.

Implements the standard Black-Litterman model (He & Litterman 1999):

    mu_BL = [(tau * Sigma)^-1 + P' * Omega^-1 * P]^-1
            * [(tau * Sigma)^-1 * Pi + P' * Omega^-1 * Q]

Where:
    Pi        = implied equilibrium returns (from market-cap weights via CAPM)
    P         = views pick matrix  (n_views × n_assets)
    Q         = view returns vector (n_views,)
    Omega     = diagonal view uncertainty matrix (n_views × n_views)
    tau       = scalar uncertainty in prior
    Sigma     = covariance matrix of asset returns

The ViewProvider is injected via the Strategy Pattern (ADR-015).
No concrete ViewProvider is imported here — only the protocol.
"""
from __future__ import annotations

import asyncio
import uuid

import numpy as np
import numpy.typing as npt

from app.domain.optimizer.entities import InvestorView, ViewProvider, ViewType


FloatArray = npt.NDArray[np.float64]


class BlackLittermanEngine:
    """Produces Black-Litterman adjusted expected returns from investor views.

    Usage:
        bl = BlackLittermanEngine(view_provider=UserViewProvider(...))
        bl_returns = await bl.compute_bl_returns(
            portfolio_id=...,
            user_id=...,
            price_matrix=...,
            market_cap_weights=...,
            risk_free_rate=0.04,
            tau=0.05,
        )
    """

    def __init__(self, view_provider: ViewProvider) -> None:
        """
        Args:
            view_provider: Any object satisfying the ViewProvider protocol.
                V1 = UserViewProvider; future = sentiment, forecast, etc.
        """
        self._view_provider = view_provider

    async def compute_bl_returns(
        self,
        portfolio_id: uuid.UUID,
        user_id: uuid.UUID,
        price_matrix: FloatArray,
        asset_ids: list[uuid.UUID],
        market_cap_weights: FloatArray | None = None,
        risk_free_rate: float = 0.04,
        tau: float = 0.05,
        trading_days: int = 252,
    ) -> FloatArray:
        """Compute BL posterior expected returns.

        Args:
            portfolio_id: portfolio identifier (passed to view_provider).
            user_id: authenticated user (passed to view_provider).
            price_matrix: shape (T, N) daily close prices, chronological.
            asset_ids: list of N asset UUIDs matching column order of price_matrix.
            market_cap_weights: shape (N,) market-cap weights for equilibrium prior.
                If None, uses equal weights as the equilibrium prior.
            risk_free_rate: annual risk-free rate (fraction).
            tau: BL uncertainty scalar (typically 0.01–0.10).
            trading_days: trading days per year (annualization factor).

        Returns:
            shape (N,) BL posterior expected annual returns.

        If no views are provided by the ViewProvider, returns the equilibrium
        prior (implied returns) — which makes BL degenerate to MVO with
        market-cap implied returns.
        """
        views = await self._view_provider.get_views(portfolio_id, user_id)

        return await asyncio.to_thread(
            self._compute_sync,
            price_matrix,
            asset_ids,
            views,
            market_cap_weights,
            risk_free_rate,
            tau,
            trading_days,
        )

    def _compute_sync(
        self,
        price_matrix: FloatArray,
        asset_ids: list[uuid.UUID],
        views: list[InvestorView],
        market_cap_weights: FloatArray | None,
        risk_free_rate: float,
        tau: float,
        trading_days: int,
    ) -> FloatArray:
        """CPU-bound computation (runs in thread pool)."""
        T, N = price_matrix.shape

        # ─── Step 1: Covariance matrix ─────────────────────────────────
        daily_returns = price_matrix[1:] / price_matrix[:-1] - 1.0
        Sigma = np.cov(daily_returns, rowvar=False, ddof=1) * trading_days  # annualized

        # ─── Step 2: Equilibrium implied returns (Pi) ───────────────────
        if market_cap_weights is None:
            w_mkt = np.full(N, 1.0 / N)
        else:
            w_mkt = np.array(market_cap_weights)
            w_mkt = w_mkt / w_mkt.sum()  # normalize

        # CAPM implied returns: Pi = lambda * Sigma @ w_mkt
        # lambda (risk aversion) = (E[Rm] - Rf) / Var(Rm)
        # We approximate with lambda = 2.5 (He & Litterman default)
        lam = 2.5
        Pi = lam * Sigma @ w_mkt  # shape (N,)

        if not views:
            # No views → return equilibrium prior
            return Pi

        # ─── Step 3: Build view matrices ───────────────────────────────
        asset_id_to_idx = {aid: i for i, aid in enumerate(asset_ids)}

        n_views = len(views)
        P = np.zeros((n_views, N))   # pick matrix
        Q = np.zeros(n_views)        # view returns
        omega_diag = np.zeros(n_views)  # view uncertainties

        valid_views: list[InvestorView] = []
        for view in views:
            if view.asset_id not in asset_id_to_idx:
                continue  # skip views for assets outside this universe
            if view.view_type == ViewType.RELATIVE and (
                view.reference_asset_id is None or
                view.reference_asset_id not in asset_id_to_idx
            ):
                continue  # skip malformed relative views
            valid_views.append(view)

        if not valid_views:
            return Pi

        n_valid = len(valid_views)
        P = np.zeros((n_valid, N))
        Q = np.zeros(n_valid)
        omega_diag = np.zeros(n_valid)

        for i, view in enumerate(valid_views):
            asset_idx = asset_id_to_idx[view.asset_id]
            Q[i] = float(view.expected_return)

            if view.view_type == ViewType.ABSOLUTE:
                P[i, asset_idx] = 1.0
            else:  # RELATIVE
                ref_idx = asset_id_to_idx[view.reference_asset_id]  # type: ignore[arg-type]
                P[i, asset_idx] = 1.0
                P[i, ref_idx] = -1.0

            # Omega diagonal: uncertainty is (1 - confidence) * P @ Sigma @ P'
            # Proportional uncertainty: confident views have low omega
            conf = float(view.confidence_level)
            conf = max(1e-3, min(conf, 1.0 - 1e-3))  # clamp to (0, 1)
            omega_diag[i] = (1.0 - conf) / conf * float(P[i] @ Sigma @ P[i])

        Omega = np.diag(omega_diag)

        # ─── Step 4: BL Master Formula ──────────────────────────────────
        # mu_BL = [(tau*Sigma)^-1 + P'*Omega^-1*P]^-1
        #         * [(tau*Sigma)^-1*Pi + P'*Omega^-1*Q]
        tau_Sigma = tau * Sigma
        tau_Sigma_inv = np.linalg.inv(tau_Sigma + 1e-8 * np.eye(N))
        Omega_inv = np.linalg.inv(Omega + 1e-8 * np.eye(n_valid))

        M1 = tau_Sigma_inv + P.T @ Omega_inv @ P   # (N, N)
        M2 = tau_Sigma_inv @ Pi + P.T @ Omega_inv @ Q  # (N,)

        mu_bl = np.linalg.solve(M1, M2)
        return mu_bl
