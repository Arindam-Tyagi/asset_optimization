"""ARIMA Forecaster — ADF stationarity test + AIC-based order selection.

Pipeline per asset:
  1. Compute log price series (log(P_t)).
  2. Run ADF test → determine integration order d (0 or 1).
  3. Grid-search p ∈ [0..3], q ∈ [0..3] → select (p, d, q) minimizing AIC.
  4. Fit ARIMA(p, d, q) on the training log-price series.
  5. Generate 90-day forecast with 80% and 95% prediction intervals.
  6. Convert log-price forecast back to price domain via exp().

Dependencies: statsmodels (ARIMA + ADF).
All CPU-bound work runs in asyncio.to_thread.
"""
from __future__ import annotations

import asyncio
import uuid
import warnings
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float64]

DEFAULT_HORIZON_DAYS = 90
MAX_P = 3
MAX_Q = 3


@dataclass
class AssetPriceSeries:
    """Input price series for a single asset."""
    asset_id: uuid.UUID
    ticker: str
    dates: list[date]
    prices: list[float]


class ARIMAForecaster:
    """ADF-guided ARIMA order selection and 90-day price forecasting.

    For each asset:
    - Tests stationarity of log returns via ADF
    - Selects ARIMA(p, d, q) by AIC over a 4×2×4 grid
    - Fits model and generates forecast with prediction intervals
    - Returns ForecastPoint list (one per day)
    """

    async def forecast_asset(
        self,
        series: AssetPriceSeries,
        horizon_days: int = DEFAULT_HORIZON_DAYS,
    ):
        """Forecast a single asset's price 90 days forward.

        Returns an ARIMAForecastResult domain object.
        """
        from app.domain.risk.entities import ARIMAForecastResult, ForecastPoint
        return await asyncio.to_thread(
            self._forecast_sync, series, horizon_days
        )

    async def forecast_many(
        self,
        series_list: list[AssetPriceSeries],
        horizon_days: int = DEFAULT_HORIZON_DAYS,
    ) -> list:
        """Forecast multiple assets concurrently (each in its own thread)."""
        tasks = [self.forecast_asset(s, horizon_days) for s in series_list]
        return await asyncio.gather(*tasks)

    def _forecast_sync(self, series: AssetPriceSeries, horizon_days: int):
        from app.domain.risk.entities import ARIMAForecastResult, ForecastPoint
        from statsmodels.tsa.stattools import adfuller  # type: ignore[import-untyped]
        from statsmodels.tsa.arima.model import ARIMA  # type: ignore[import-untyped]

        prices = np.array(series.prices, dtype=np.float64)
        if len(prices) < 30:
            raise ValueError(f"Asset {series.ticker}: need ≥30 price observations for ARIMA.")

        # ── Log-transform ──────────────────────────────────────────────────
        log_prices = np.log(prices)

        # ── ADF stationarity test on log-returns ───────────────────────────
        log_returns = np.diff(log_prices)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            adf_result = adfuller(log_returns, autolag="AIC")
        adf_pvalue = float(adf_result[1])
        is_stationary = adf_pvalue < 0.05
        d = 0 if is_stationary else 1   # integration order

        # ── AIC grid search for (p, q) ────────────────────────────────────
        best_aic = float("inf")
        best_order = (1, d, 1)  # sensible default
        for p in range(MAX_P + 1):
            for q in range(MAX_Q + 1):
                if p == 0 and q == 0:
                    continue  # trivial model
                try:
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore")
                        model = ARIMA(log_prices, order=(p, d, q))
                        fit = model.fit()
                        if fit.aic < best_aic:
                            best_aic = fit.aic
                            best_order = (p, d, q)
                except Exception:
                    continue

        # ── Fit best model ────────────────────────────────────────────────
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            final_model = ARIMA(log_prices, order=best_order)
            final_fit = final_model.fit()

        # ── Forecast ──────────────────────────────────────────────────────
        forecast_obj = final_fit.get_forecast(steps=horizon_days)
        forecast_mean = forecast_obj.predicted_mean          # log-price scale
        conf_80 = forecast_obj.conf_int(alpha=0.20)          # 80% CI
        conf_95 = forecast_obj.conf_int(alpha=0.05)          # 95% CI

        # ── Build ForecastPoint list ──────────────────────────────────────
        last_date = series.dates[-1]
        points = []
        for i in range(horizon_days):
            forecast_date = last_date + timedelta(days=i + 1)
            pred_log = forecast_mean.iloc[i] if hasattr(forecast_mean, "iloc") else forecast_mean[i]
            lo80 = float(conf_80.iloc[i, 0]) if hasattr(conf_80, "iloc") else float(conf_80[i, 0])
            hi80 = float(conf_80.iloc[i, 1]) if hasattr(conf_80, "iloc") else float(conf_80[i, 1])
            lo95 = float(conf_95.iloc[i, 0]) if hasattr(conf_95, "iloc") else float(conf_95[i, 0])
            hi95 = float(conf_95.iloc[i, 1]) if hasattr(conf_95, "iloc") else float(conf_95[i, 1])

            # Convert from log-price back to price domain
            def _safe_exp(v: float) -> float:
                return float(np.exp(np.clip(v, -20, 20)))

            points.append(ForecastPoint(
                forecast_date=forecast_date,
                predicted_price=Decimal(str(round(_safe_exp(pred_log), 6))),
                lower_80=Decimal(str(round(_safe_exp(lo80), 6))),
                upper_80=Decimal(str(round(_safe_exp(hi80), 6))),
                lower_95=Decimal(str(round(_safe_exp(lo95), 6))),
                upper_95=Decimal(str(round(_safe_exp(hi95), 6))),
            ))

        return ARIMAForecastResult(
            asset_id=series.asset_id,
            ticker=series.ticker,
            arima_order=best_order,
            is_stationary=is_stationary,
            adf_pvalue=Decimal(str(round(adf_pvalue, 8))),
            aic=Decimal(str(round(best_aic, 4))),
            horizon_days=horizon_days,
            points=points,
        )
