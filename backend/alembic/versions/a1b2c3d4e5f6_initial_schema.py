"""Initial schema — all 30 tables.

Revision ID: a1b2c3d4e5f6
Revises:
Create Date: 2026-06-30 00:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op

revision: str = "a1b2c3d4e5f6"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ── Extensions ─────────────────────────────────────────────────────
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # ── 1. users ────────────────────────────────────────────────────────
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("hashed_password", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(255), nullable=True),
        sa.Column("risk_profile", sa.String(20), nullable=False, server_default="balanced"),
        sa.Column("base_currency", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("onboarding_complete", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("drift_alert_threshold", sa.Numeric(8, 4), nullable=False, server_default="0.0500"),
        sa.Column("health_score_alert_threshold", sa.Numeric(6, 2), nullable=False, server_default="5.00"),
        sa.Column("sentiment_alert_threshold", sa.Numeric(8, 4), nullable=False, server_default="-0.3000"),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_is_active", "users", ["is_active"])

    # ── 2. refresh_tokens ───────────────────────────────────────────────
    op.create_table(
        "refresh_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("jti", sa.String(36), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"])
    op.create_index("ix_refresh_tokens_jti", "refresh_tokens", ["jti"], unique=True)

    # ── 3. disclaimer_acceptances ────────────────────────────────────────
    op.create_table(
        "disclaimer_acceptances",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("disclaimer_version", sa.String(20), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_disclaimer_acceptances_user_id", "disclaimer_acceptances", ["user_id"])

    # ── 4. assets ───────────────────────────────────────────────────────
    op.create_table(
        "assets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("ticker", sa.String(20), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("exchange", sa.String(20), nullable=False),
        sa.Column("asset_class", sa.String(20), nullable=False),
        sa.Column("sector", sa.String(100), nullable=True),
        sa.Column("industry", sa.String(100), nullable=True),
        sa.Column("country", sa.String(2), nullable=False, server_default="US"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("isin", sa.String(12), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_assets_ticker", "assets", ["ticker"])
    op.create_index("ix_assets_exchange", "assets", ["exchange"])
    op.create_index("ix_assets_asset_class", "assets", ["asset_class"])
    op.create_index("ix_assets_isin", "assets", ["isin"])
    op.create_index("uq_assets_ticker_exchange", "assets", ["ticker", "exchange"], unique=True)

    # ── 5. asset_metadata ───────────────────────────────────────────────
    op.create_table(
        "asset_metadata",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("asset_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assets.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("expense_ratio", sa.Numeric(6, 4), nullable=True),
        sa.Column("aum", sa.Numeric(18, 2), nullable=True),
        sa.Column("inception_date", sa.String(10), nullable=True),
        sa.Column("benchmark_index", sa.String(100), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )

    # ── 6. price_history (RANGE partitioned by date) ─────────────────────
    # Must use raw DDL — Alembic does not natively support PARTITION BY RANGE
    op.execute("""
        CREATE TABLE price_history (
            id          UUID NOT NULL DEFAULT gen_random_uuid(),
            asset_id    UUID NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
            date        DATE NOT NULL,
            open        NUMERIC(14, 4) NOT NULL,
            high        NUMERIC(14, 4) NOT NULL,
            low         NUMERIC(14, 4) NOT NULL,
            close       NUMERIC(14, 4) NOT NULL,
            adj_close   NUMERIC(14, 4) NOT NULL,
            volume      BIGINT,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT  pk_price_history PRIMARY KEY (id, date),
            CONSTRAINT  uq_price_history_asset_date UNIQUE (asset_id, date)
        ) PARTITION BY RANGE (date)
    """)
    op.execute("CREATE INDEX ix_price_history_asset_id ON price_history (asset_id)")
    op.execute("CREATE INDEX ix_price_history_date ON price_history (date)")

    # Initial partitions: 2023-01 through 2026-12 (backfill coverage)
    partitions = [
        ("2023_01", "2023-01-01", "2023-02-01"), ("2023_02", "2023-02-01", "2023-03-01"),
        ("2023_03", "2023-03-01", "2023-04-01"), ("2023_04", "2023-04-01", "2023-05-01"),
        ("2023_05", "2023-05-01", "2023-06-01"), ("2023_06", "2023-06-01", "2023-07-01"),
        ("2023_07", "2023-07-01", "2023-08-01"), ("2023_08", "2023-08-01", "2023-09-01"),
        ("2023_09", "2023-09-01", "2023-10-01"), ("2023_10", "2023-10-01", "2023-11-01"),
        ("2023_11", "2023-11-01", "2023-12-01"), ("2023_12", "2023-12-01", "2024-01-01"),
        ("2024_01", "2024-01-01", "2024-02-01"), ("2024_02", "2024-02-01", "2024-03-01"),
        ("2024_03", "2024-03-01", "2024-04-01"), ("2024_04", "2024-04-01", "2024-05-01"),
        ("2024_05", "2024-05-01", "2024-06-01"), ("2024_06", "2024-06-01", "2024-07-01"),
        ("2024_07", "2024-07-01", "2024-08-01"), ("2024_08", "2024-08-01", "2024-09-01"),
        ("2024_09", "2024-09-01", "2024-10-01"), ("2024_10", "2024-10-01", "2024-11-01"),
        ("2024_11", "2024-11-01", "2024-12-01"), ("2024_12", "2024-12-01", "2025-01-01"),
        ("2025_01", "2025-01-01", "2025-02-01"), ("2025_02", "2025-02-01", "2025-03-01"),
        ("2025_03", "2025-03-01", "2025-04-01"), ("2025_04", "2025-04-01", "2025-05-01"),
        ("2025_05", "2025-05-01", "2025-06-01"), ("2025_06", "2025-06-01", "2025-07-01"),
        ("2025_07", "2025-07-01", "2025-08-01"), ("2025_08", "2025-08-01", "2025-09-01"),
        ("2025_09", "2025-09-01", "2025-10-01"), ("2025_10", "2025-10-01", "2025-11-01"),
        ("2025_11", "2025-11-01", "2025-12-01"), ("2025_12", "2025-12-01", "2026-01-01"),
        ("2026_01", "2026-01-01", "2026-02-01"), ("2026_02", "2026-02-01", "2026-03-01"),
        ("2026_03", "2026-03-01", "2026-04-01"), ("2026_04", "2026-04-01", "2026-05-01"),
        ("2026_05", "2026-05-01", "2026-06-01"), ("2026_06", "2026-06-01", "2026-07-01"),
        ("2026_07", "2026-07-01", "2026-08-01"), ("2026_08", "2026-08-01", "2026-09-01"),
        ("2026_09", "2026-09-01", "2026-10-01"), ("2026_10", "2026-10-01", "2026-11-01"),
        ("2026_11", "2026-11-01", "2026-12-01"), ("2026_12", "2026-12-01", "2027-01-01"),
    ]
    for suffix, start, end in partitions:
        op.execute(
            f"CREATE TABLE price_history_{suffix} PARTITION OF price_history "
            f"FOR VALUES FROM ('{start}') TO ('{end}')"
        )

    # ── 7. portfolios ───────────────────────────────────────────────────
    op.create_table(
        "portfolios",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("base_currency", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_portfolios_user_id", "portfolios", ["user_id"])

    # ── 8. positions ────────────────────────────────────────────────────
    op.create_table(
        "positions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("portfolio_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False),
        sa.Column("asset_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assets.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 6), nullable=True),
        sa.Column("target_weight", sa.Numeric(8, 4), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_positions_portfolio_id", "positions", ["portfolio_id"])
    op.create_index("uq_positions_portfolio_asset", "positions", ["portfolio_id", "asset_id"], unique=True)

    # ── 9. portfolio_snapshots ───────────────────────────────────────────
    op.create_table(
        "portfolio_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("portfolio_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False),
        sa.Column("snapshot_date", sa.Date(), nullable=False),
        sa.Column("total_value", sa.Numeric(18, 2), nullable=False),
        sa.Column("benchmark_value", sa.Numeric(18, 2), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_portfolio_snapshots_portfolio_id", "portfolio_snapshots", ["portfolio_id"])
    op.create_index("uq_portfolio_snapshots_date", "portfolio_snapshots", ["portfolio_id", "snapshot_date"], unique=True)

    # ── 10. goals ───────────────────────────────────────────────────────
    op.create_table(
        "goals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("portfolio_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False),
        sa.Column("goal_type", sa.String(30), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("target_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("target_date", sa.Date(), nullable=True),
        sa.Column("target_age", sa.Integer(), nullable=True),
        sa.Column("priority", sa.String(10), nullable=False, server_default="high"),
        sa.Column("current_progress_amount", sa.Numeric(18, 2), nullable=False, server_default="0.00"),
        sa.Column("monthly_contribution", sa.Numeric(18, 2), nullable=False, server_default="0.00"),
        sa.Column("risk_preference", sa.String(20), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("latest_goal_probability", sa.Numeric(6, 4), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_goals_portfolio_id", "goals", ["portfolio_id"])

    # ── 11. constraint_sets ──────────────────────────────────────────────
    op.create_table(
        "constraint_sets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("portfolio_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(255), nullable=True),
        sa.Column("risk_profile", sa.String(20), nullable=False, server_default="balanced"),
        sa.Column("max_single_asset_weight", sa.Numeric(8, 4), nullable=False, server_default="0.3000"),
        sa.Column("min_single_asset_weight", sa.Numeric(8, 4), nullable=False, server_default="0.0100"),
        sa.Column("max_portfolio_volatility", sa.Numeric(8, 4), nullable=True),
        sa.Column("min_expected_return", sa.Numeric(8, 4), nullable=True),
        sa.Column("max_cvar_95", sa.Numeric(8, 4), nullable=True),
        sa.Column("sector_limits", postgresql.JSONB(), nullable=True),
        sa.Column("excluded_asset_ids", postgresql.JSONB(), nullable=True),
        sa.Column("esg_filter_enabled", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_constraint_sets_portfolio_id", "constraint_sets", ["portfolio_id"])

    # ── 12. optimization_runs ────────────────────────────────────────────
    op.create_table(
        "optimization_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("portfolio_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False),
        sa.Column("goal_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("goals.id", ondelete="SET NULL"), nullable=True),
        sa.Column("algorithm", sa.String(20), nullable=False),
        sa.Column("objective", sa.String(30), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("iterations_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("fallback_strategy_used", sa.String(50), nullable=True),
        sa.Column("components_requested", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("components_completed", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("error_code", sa.String(50), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("user_accepted", sa.Boolean(), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("constraint_overrides", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_optimization_runs_portfolio_id", "optimization_runs", ["portfolio_id"])
    op.create_index("ix_optimization_runs_status", "optimization_runs", ["status"])

    # ── 13. investor_views ───────────────────────────────────────────────
    op.create_table(
        "investor_views",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("optimization_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("optimization_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("asset_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assets.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("view_type", sa.String(10), nullable=False),
        sa.Column("expected_return", sa.Numeric(8, 4), nullable=False),
        sa.Column("confidence_level", sa.Numeric(6, 4), nullable=False),
        sa.Column("reference_asset_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_investor_views_run_id", "investor_views", ["optimization_run_id"])

    # ── 14. optimization_results ─────────────────────────────────────────
    op.create_table(
        "optimization_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("optimization_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("optimization_runs.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("optimal_weights", postgresql.JSONB(), nullable=False),
        sa.Column("expected_return", sa.String(12), nullable=False),
        sa.Column("expected_volatility", sa.String(12), nullable=False),
        sa.Column("sharpe_ratio", sa.String(12), nullable=False),
        sa.Column("current_weights", postgresql.JSONB(), nullable=False),
        sa.Column("current_expected_return", sa.String(12), nullable=True),
        sa.Column("current_expected_volatility", sa.String(12), nullable=True),
        sa.Column("current_sharpe_ratio", sa.String(12), nullable=True),
        sa.Column("efficient_frontier", postgresql.JSONB(), nullable=True),
        sa.Column("risk_free_rate", sa.String(10), nullable=False),
        sa.Column("return_estimator_used", sa.String(30), nullable=False),
        sa.Column("covariance_estimator_used", sa.String(30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )

    # ── 15. decision_log_entries ─────────────────────────────────────────
    op.create_table(
        "decision_log_entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("optimization_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("optimization_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("iteration", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("rule_name", sa.String(50), nullable=False),
        sa.Column("triggered", sa.Boolean(), nullable=False),
        sa.Column("action_taken", sa.Text(), nullable=True),
        sa.Column("sharpe_before", sa.Numeric(10, 6), nullable=True),
        sa.Column("sharpe_after", sa.Numeric(10, 6), nullable=True),
        sa.Column("weight_changes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_decision_log_run_id", "decision_log_entries", ["optimization_run_id"])

    # ── 16. risk_analytics_results ───────────────────────────────────────
    op.create_table(
        "risk_analytics_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("optimization_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("optimization_runs.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("var_95_1d", sa.String(12), nullable=False),
        sa.Column("var_99_1d", sa.String(12), nullable=False),
        sa.Column("var_95_1m", sa.String(12), nullable=False),
        sa.Column("var_99_1m", sa.String(12), nullable=False),
        sa.Column("parametric_var_95_1d", sa.String(12), nullable=False),
        sa.Column("parametric_var_99_1d", sa.String(12), nullable=False),
        sa.Column("cvar_95", sa.String(12), nullable=False),
        sa.Column("cvar_99", sa.String(12), nullable=False),
        sa.Column("sharpe_ratio", sa.String(12), nullable=False),
        sa.Column("sortino_ratio", sa.String(12), nullable=False),
        sa.Column("calmar_ratio", sa.String(12), nullable=False),
        sa.Column("max_drawdown", sa.String(12), nullable=False),
        sa.Column("max_drawdown_duration_days", sa.String(6), nullable=True),
        sa.Column("beta_vs_benchmark", sa.String(12), nullable=True),
        sa.Column("benchmark_ticker", sa.String(20), nullable=True),
        sa.Column("annualized_return", sa.String(12), nullable=False),
        sa.Column("annualized_volatility", sa.String(12), nullable=False),
        sa.Column("return_distribution", postgresql.JSONB(), nullable=True),
        sa.Column("lookback_days", sa.Integer(), nullable=False, server_default="252"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )

    # ── 17. stress_test_results ──────────────────────────────────────────
    op.create_table(
        "stress_test_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("optimization_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("optimization_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("scenario_name", sa.String(50), nullable=False),
        sa.Column("scenario_start", sa.String(10), nullable=False),
        sa.Column("scenario_end", sa.String(10), nullable=False),
        sa.Column("portfolio_return", sa.String(12), nullable=False),
        sa.Column("benchmark_return", sa.String(12), nullable=True),
        sa.Column("max_drawdown", sa.String(12), nullable=False),
        sa.Column("recovery_days", sa.Integer(), nullable=True),
        sa.Column("asset_returns", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_stress_test_run_id", "stress_test_results", ["optimization_run_id"])

    # ── 18. monte_carlo_results ──────────────────────────────────────────
    op.create_table(
        "monte_carlo_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("optimization_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("optimization_runs.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("goal_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("goals.id", ondelete="SET NULL"), nullable=True),
        sa.Column("simulation_count", sa.Integer(), nullable=False, server_default="10000"),
        sa.Column("horizon_years", sa.Integer(), nullable=False),
        sa.Column("initial_value", sa.String(20), nullable=False),
        sa.Column("target_value", sa.String(20), nullable=True),
        sa.Column("goal_probability", sa.String(8), nullable=True),
        sa.Column("percentile_bands", postgresql.JSONB(), nullable=False),
        sa.Column("terminal_wealth_mean", sa.String(20), nullable=False),
        sa.Column("terminal_wealth_median", sa.String(20), nullable=False),
        sa.Column("terminal_wealth_p10", sa.String(20), nullable=False),
        sa.Column("terminal_wealth_p90", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )

    # ── 19. health_score_snapshots ───────────────────────────────────────
    op.create_table(
        "health_score_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("portfolio_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False),
        sa.Column("optimization_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("optimization_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("trigger", sa.String(30), nullable=False),
        sa.Column("overall_score", sa.String(8), nullable=False),
        sa.Column("grade", sa.String(2), nullable=False),
        sa.Column("benchmark_delta", sa.String(8), nullable=True),
        sa.Column("diversification_score", sa.String(8), nullable=True),
        sa.Column("risk_score", sa.String(8), nullable=True),
        sa.Column("liquidity_score", sa.String(8), nullable=True),
        sa.Column("concentration_score", sa.String(8), nullable=True),
        sa.Column("cost_efficiency_score", sa.String(8), nullable=True),
        sa.Column("stability_score", sa.String(8), nullable=True),
        sa.Column("historical_performance_score", sa.String(8), nullable=True),
        sa.Column("expected_performance_score", sa.String(8), nullable=True),
        sa.Column("goal_alignment_score", sa.String(8), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_health_score_portfolio_id", "health_score_snapshots", ["portfolio_id"])

    # ── 20. forecast_results ─────────────────────────────────────────────
    op.create_table(
        "forecast_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("optimization_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("optimization_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("asset_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assets.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("arima_order_p", sa.Integer(), nullable=False),
        sa.Column("arima_order_d", sa.Integer(), nullable=False),
        sa.Column("arima_order_q", sa.Integer(), nullable=False),
        sa.Column("is_stationary", sa.Boolean(), nullable=False),
        sa.Column("adf_pvalue", sa.String(10), nullable=False),
        sa.Column("aic", sa.String(12), nullable=False),
        sa.Column("horizon_days", sa.Integer(), nullable=False, server_default="90"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_forecast_results_run_id", "forecast_results", ["optimization_run_id"])

    # ── 21. forecast_points ──────────────────────────────────────────────
    op.create_table(
        "forecast_points",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("forecast_result_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("forecast_results.id", ondelete="CASCADE"), nullable=False),
        sa.Column("forecast_date", sa.Date(), nullable=False),
        sa.Column("predicted_price", sa.String(14), nullable=False),
        sa.Column("lower_80", sa.String(14), nullable=False),
        sa.Column("upper_80", sa.String(14), nullable=False),
        sa.Column("lower_95", sa.String(14), nullable=False),
        sa.Column("upper_95", sa.String(14), nullable=False),
    )
    op.create_index("ix_forecast_points_result_id", "forecast_points", ["forecast_result_id"])

    # ── 22. news_articles ────────────────────────────────────────────────
    op.create_table(
        "news_articles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("asset_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("external_id", sa.String(255), nullable=True),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("headline", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_news_articles_asset_id", "news_articles", ["asset_id"])
    op.create_index("ix_news_articles_published_at", "news_articles", ["published_at"])
    op.create_index("ix_news_articles_external_id", "news_articles", ["external_id"])

    # ── 23. news_article_sentiments ──────────────────────────────────────
    op.create_table(
        "news_article_sentiments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("article_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("news_articles.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("compound_score", sa.String(8), nullable=False),
        sa.Column("positive_score", sa.String(8), nullable=False),
        sa.Column("negative_score", sa.String(8), nullable=False),
        sa.Column("neutral_score", sa.String(8), nullable=False),
        sa.Column("label", sa.String(10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )

    # ── 24. asset_sentiment_scores ───────────────────────────────────────
    op.create_table(
        "asset_sentiment_scores",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("optimization_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("optimization_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("asset_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assets.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("lookback_days", sa.Integer(), nullable=False, server_default="7"),
        sa.Column("article_count", sa.Integer(), nullable=False),
        sa.Column("avg_compound_score", sa.String(8), nullable=False),
        sa.Column("label", sa.String(10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_asset_sentiment_run_id", "asset_sentiment_scores", ["optimization_run_id"])

    # ── 25. portfolio_sentiment_snapshots ────────────────────────────────
    op.create_table(
        "portfolio_sentiment_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("optimization_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("optimization_runs.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("weighted_avg_score", sa.String(8), nullable=False),
        sa.Column("coverage_ratio", sa.String(8), nullable=False),
        sa.Column("portfolio_label", sa.String(10), nullable=False),
        sa.Column("data_available", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )

    # ── 26. conversations ────────────────────────────────────────────────
    op.create_table(
        "conversations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("portfolio_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("portfolios.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(255), nullable=True),
        sa.Column("llm_provider", sa.String(20), nullable=False, server_default="ollama"),
        sa.Column("llm_model", sa.String(100), nullable=False, server_default="llama3.2"),
        sa.Column("message_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_tool_calls", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_conversations_user_id", "conversations", ["user_id"])

    # ── 27. messages ─────────────────────────────────────────────────────
    op.create_table(
        "messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(10), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=True),
        sa.Column("is_fabrication_flagged", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_messages_conversation_id", "messages", ["conversation_id"])
    op.create_index("ix_messages_created_at", "messages", ["created_at"])

    # ── 28. ai_tool_calls ────────────────────────────────────────────────
    op.create_table(
        "ai_tool_calls",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("message_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("messages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tool_name", sa.String(60), nullable=False),
        sa.Column("input_args", postgresql.JSONB(), nullable=False),
        sa.Column("output_result", postgresql.JSONB(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_ai_tool_calls_message_id", "ai_tool_calls", ["message_id"])

    # ── 29. reports ──────────────────────────────────────────────────────
    op.create_table(
        "reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("portfolio_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False),
        sa.Column("optimization_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("optimization_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("report_type", sa.String(20), nullable=False, server_default="full"),
        sa.Column("format", sa.String(10), nullable=False, server_default="pdf"),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("file_path", sa.Text(), nullable=True),
        sa.Column("file_size_bytes", sa.Integer(), nullable=True),
        sa.Column("sections_included", postgresql.JSONB(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_reports_user_id", "reports", ["user_id"])

    # ── 30. notifications ────────────────────────────────────────────────
    op.create_table(
        "notifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("notification_type", sa.String(40), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("metadata_", postgresql.JSONB(), nullable=True),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])
    op.create_index("ix_notifications_created_at", "notifications", ["created_at"])
    op.create_index("ix_notifications_is_read", "notifications", ["is_read"])

    # ── 31. task_records ─────────────────────────────────────────────────
    op.create_table(
        "task_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("arq_job_id", sa.String(36), nullable=True),
        sa.Column("task_type", sa.String(30), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("context_data", postgresql.JSONB(), nullable=True),
        sa.Column("error_code", sa.String(50), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_task_records_user_id", "task_records", ["user_id"])
    op.create_index("ix_task_records_arq_job_id", "task_records", ["arq_job_id"])
    op.create_index("ix_task_records_created_at", "task_records", ["created_at"])

    # ── updated_at trigger ───────────────────────────────────────────────
    op.execute("""
        CREATE OR REPLACE FUNCTION update_updated_at_column()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.updated_at = now();
            RETURN NEW;
        END;
        $$ language 'plpgsql'
    """)
    tables_with_updated_at = [
        "users", "refresh_tokens", "disclaimer_acceptances", "assets",
        "asset_metadata", "portfolios", "positions", "goals",
        "constraint_sets", "optimization_runs", "investor_views",
        "conversations", "reports",
    ]
    for tbl in tables_with_updated_at:
        op.execute(f"""
            CREATE TRIGGER trg_{tbl}_updated_at
            BEFORE UPDATE ON {tbl}
            FOR EACH ROW EXECUTE FUNCTION update_updated_at_column()
        """)


def downgrade() -> None:
    # Drop in reverse dependency order
    tables = [
        "task_records", "notifications", "reports", "ai_tool_calls", "messages",
        "conversations", "portfolio_sentiment_snapshots", "asset_sentiment_scores",
        "news_article_sentiments", "news_articles", "forecast_points",
        "forecast_results", "health_score_snapshots", "monte_carlo_results",
        "stress_test_results", "risk_analytics_results", "decision_log_entries",
        "optimization_results", "investor_views", "optimization_runs",
        "constraint_sets", "goals", "portfolio_snapshots", "positions",
        "portfolios", "asset_metadata", "asset_metadata",
        "refresh_tokens", "disclaimer_acceptances",
    ]
    for tbl in tables:
        op.execute(f"DROP TABLE IF EXISTS {tbl} CASCADE")

    op.execute("DROP TABLE IF EXISTS price_history CASCADE")
    op.execute("DROP TABLE IF EXISTS assets CASCADE")
    op.execute("DROP TABLE IF EXISTS users CASCADE")
    op.execute("DROP FUNCTION IF EXISTS update_updated_at_column() CASCADE")
